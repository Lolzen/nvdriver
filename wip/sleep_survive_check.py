#!/usr/bin/env python3
"""A CUDA program that lives through a system sleep (nvidia_rs with sleep_save_vram=1).

Started before the sleep it fills two 256 MiB buffers with 8 GiB between them, prints READY and then runs a small kernel
every 50 ms on a third buffer. When the file STOP exists it checks every word of the first two buffers and the sum of
all launches in the third, prints RESULT and ends. "once" as STOP: fill and check at once, as a new program after the
sleep. "hmm" as second argument (nvidia_rs with uvm_r620_faults=3, uvm_hmm_migration=1): the same with memory of mmap()
as well: one buffer only the GPU has written before the sleep, one that the GPU and the CPU have used, and one that the
GPU touches for the first time after the sleep, so that new faults are needed. "compr" as second argument (with
ga10x_raw_compr=1): the first two buffers are compressible video memory (cuMemCreate with
CU_MEM_ALLOCATION_COMP_GENERIC), and the allocation must still say so.
"""

import array
import ctypes as C
import mmap
import os
import struct
import sys
import time

PTX = rb"""
.version 7.0
.target sm_52
.address_size 64
.visible .entry store(.param .u64 p, .param .u32 seed)
{
    .reg .b32 %r<8>;
    .reg .b64 %rd<4>;
    ld.param.u64 %rd1, [p];
    ld.param.u32 %r1, [seed];
    mov.u32 %r2, %ctaid.x;
    mov.u32 %r3, %ntid.x;
    mov.u32 %r4, %tid.x;
    mad.lo.s32 %r5, %r2, %r3, %r4;
    mul.wide.u32 %rd2, %r5, 4;
    add.s64 %rd3, %rd1, %rd2;
    add.u32 %r6, %r5, %r1;
    st.global.u32 [%rd3], %r6;
    ret;
}
.visible .entry add_one(.param .u64 p, .param .u32 unused)
{
    .reg .b32 %r<8>;
    .reg .b64 %rd<4>;
    ld.param.u64 %rd1, [p];
    mov.u32 %r2, %ctaid.x;
    mov.u32 %r3, %ntid.x;
    mov.u32 %r4, %tid.x;
    mad.lo.s32 %r5, %r2, %r3, %r4;
    mul.wide.u32 %rd2, %r5, 4;
    add.s64 %rd3, %rd1, %rd2;
    ld.global.u32 %r6, [%rd3];
    add.u32 %r7, %r6, 1;
    st.global.u32 [%rd3], %r7;
    ret;
}
"""

BYTES = 256 << 20
SPACER = 8 << 30
SMALL = 1 << 20
CHUNK = 16 << 20
PAGEABLE = 128 << 20
KEEP = []

cuda = C.CDLL("libcuda.so.1")


def cu(name, *args):
    status = getattr(cuda, name)(*args)
    if status:
        print(f"RESULT FAIL {name} -> {status}", flush=True)
        os._exit(1)  # a broken context may not end cleanly


def allocate(size):
    address = C.c_uint64()
    cu("cuMemAlloc_v2", C.byref(address), C.c_size_t(size))
    return address.value


def compressible(size):
    """Mapped compressible video memory of `size` bytes, a multiple of 2 MiB; ends the program when CUDA gives none."""
    device, offered = C.c_int(), C.c_int()
    cu("cuDeviceGet", C.byref(device), 0)
    cu("cuDeviceGetAttribute", C.byref(offered), 107, device)  # GENERIC_COMPRESSION_SUPPORTED
    # CUmemAllocationProp: type PINNED, no handle types, location DEVICE 0, no Win32 data, compressionType GENERIC
    wanted = (C.c_char * 32).from_buffer_copy(struct.pack("<IIIIQB7x", 1, 0, 1, device.value, 0, 1))
    got = (C.c_char * 32)()
    handle, address = C.c_uint64(), C.c_uint64()
    cu("cuMemCreate", C.byref(handle), C.c_size_t(size), wanted, C.c_uint64(0))
    cu("cuMemGetAllocationPropertiesFromHandle", got, handle)
    print(f"INFO compression: offered {offered.value}, the allocation has type {got.raw[24]} (should be 1)", flush=True)
    if not offered.value or got.raw[24] != 1:
        print("RESULT FAIL no compressible memory", flush=True)
        os._exit(1)
    cu("cuMemAddressReserve", C.byref(address), C.c_size_t(size), C.c_size_t(0), C.c_uint64(0), C.c_uint64(0))
    cu("cuMemMap", address, C.c_size_t(size), C.c_size_t(0), handle, C.c_uint64(0))
    access = (C.c_uint32 * 3)(1, device.value, 3)  # DEVICE, read and write
    cu("cuMemSetAccess", address, C.c_size_t(size), access, C.c_size_t(1))
    return address.value


def launch(function, address, seed, size):
    pointer, word = C.c_uint64(address), C.c_uint32(seed)
    params = (C.c_void_p * 2)(C.addressof(pointer), C.addressof(word))
    cu("cuLaunchKernel", function, size // 4 // 256, 1, 1, 256, 1, 1, 0, None, params, None)


def wrong_chunks(address, size, expected):
    """Number of CHUNK-sized (or shorter) parts of the buffer that differ from expected(first word, words)."""
    wrong = 0
    host = (C.c_char * CHUNK)()
    for at in range(0, size, CHUNK):
        length = min(CHUNK, size - at)
        cu("cuMemcpyDtoH_v2", host, C.c_uint64(address + at), C.c_size_t(length))
        if memoryview(host)[:length].cast("B") != memoryview(expected(at // 4, length // 4)).cast("B"):
            wrong += 1
    return wrong


def counting(seed):
    return lambda first, words: array.array("I", range(seed + first, seed + first + words))


def pageable(size):
    """The address of fresh private memory. The mapping is never unmapped."""
    memory = mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE)
    KEEP.append((memory, (C.c_char * size).from_buffer(memory)))
    return C.addressof(KEEP[-1][1])


def wrong_pageable(address, size, expected):
    """wrong_chunks() for memory of pageable(), read by the CPU."""
    wrong = 0
    for at in range(0, size, CHUNK):
        length = min(CHUNK, size - at)
        if C.string_at(address + at, length) != expected(at // 4, length // 4).tobytes():
            wrong += 1
    return wrong


def in_video(address, size):
    """Pages of [address, address + size) in video memory: swap-type entries of /proc/self/pagemap (no swap is used)."""
    with open("/proc/self/pagemap", "rb") as pagemap:
        pagemap.seek((address >> 12) * 8)
        data = pagemap.read((size >> 12) * 8)
    return sum(entry >> 62 & 1 for (entry,) in struct.iter_unpack("<Q", data))


def fresh_nonzero(size):
    """Parts of new video memory that are not zero, for the log: the driver gives it out zeroed."""
    address, zero = allocate(size), bytes(CHUNK)
    host, wrong = (C.c_char * CHUNK)(), 0
    for at in range(0, size, CHUNK):
        cu("cuMemcpyDtoH_v2", host, C.c_uint64(address + at), C.c_size_t(CHUNK))
        wrong += host.raw != zero
    return wrong


def main():
    stop, hmm = sys.argv[1], sys.argv[2:] == ["hmm"]
    buffer = compressible if sys.argv[2:] == ["compr"] else allocate
    cu("cuInit", 0)
    device, context, module = C.c_int(), C.c_void_p(), C.c_void_p()
    cu("cuDeviceGet", C.byref(device), 0)
    cu("cuCtxCreate_v2", C.byref(context), 0, device)
    cu("cuModuleLoadData", C.byref(module), C.c_char_p(PTX))
    store, add_one = C.c_void_p(), C.c_void_p()
    cu("cuModuleGetFunction", C.byref(store), module, b"store")
    cu("cuModuleGetFunction", C.byref(add_one), module, b"add_one")
    if stop == "once":
        print(f"INFO parts of 1 GiB of new video memory that are not zero: {fresh_nonzero(1 << 30)} of 64", flush=True)
    first = buffer(BYTES)
    if stop != "once":
        allocate(SPACER)
    second, small = buffer(BYTES), allocate(SMALL)
    launch(store, first, 0x1000_0000, BYTES)
    launch(store, second, 0x7000_0000, BYTES)
    cu("cuMemsetD32_v2", C.c_uint64(small), 0, C.c_size_t(SMALL // 4))
    cu("cuCtxSynchronize")
    if hmm:
        gpu_only, both, late = pageable(PAGEABLE), pageable(SMALL), pageable(PAGEABLE)
        C.memset(both, 0, SMALL)
        launch(store, gpu_only, 0x2000_0000, PAGEABLE)
        cu("cuCtxSynchronize")
        print(f"INFO pages in video memory before: {in_video(gpu_only, PAGEABLE)} of {PAGEABLE >> 12}", flush=True)
    print("READY", flush=True)
    launches, longest, last = 0, 0.0, time.clock_gettime(time.CLOCK_BOOTTIME)
    while stop != "once" and not os.path.exists(stop):
        launch(add_one, small, 0, SMALL)
        if hmm:
            launch(add_one, both, 0, SMALL)
        cu("cuCtxSynchronize")
        launches += 1
        now = time.clock_gettime(time.CLOCK_BOOTTIME)
        longest, last = max(longest, now - last), now
        time.sleep(0.05)
    bad = [
        wrong_chunks(first, BYTES, counting(0x1000_0000)),
        wrong_chunks(second, BYTES, counting(0x7000_0000)),
        wrong_chunks(small, SMALL, lambda _, words: array.array("I", [launches]) * words),
    ]
    names = "first buffer, second buffer, counter"
    if hmm:
        print(f"INFO pages in video memory after: {in_video(gpu_only, PAGEABLE)} of {PAGEABLE >> 12}", flush=True)
        launch(add_one, gpu_only, 0, PAGEABLE)  # through the page tables that came back
        launch(store, late, 0x3000_0000, PAGEABLE)
        cu("cuCtxSynchronize")
        bad += [
            wrong_pageable(gpu_only, PAGEABLE, counting(0x2000_0001)),
            wrong_pageable(both, SMALL, lambda _, words: array.array("I", [launches]) * words),
            wrong_pageable(late, PAGEABLE, counting(0x3000_0000)),
        ]
        names += "; mmap(): GPU only, both, new after the sleep"
    print(f"INFO launches {launches}, longest gap between two {longest:.1f} s", flush=True)
    print(f"INFO wrong parts ({names}): {bad}", flush=True)
    print("RESULT PASS" if not any(bad) else "RESULT FAIL wrong data", flush=True)
    return 1 if any(bad) else 0


sys.exit(main())
