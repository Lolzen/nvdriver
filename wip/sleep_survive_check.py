#!/usr/bin/env python3
"""A CUDA program that lives through a system sleep (nvidia_rs with sleep_save_vram=1).

Started before the sleep it fills two 256 MiB buffers with 8 GiB between them, prints READY and then runs a small kernel
every 50 ms on a third buffer. When the file STOP exists it checks every word of the first two buffers and the sum of
all launches in the third, prints RESULT and ends. "once" as STOP: fill and check at once, as a new program after the
sleep.
"""

import array
import ctypes as C
import os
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


def main():
    stop = sys.argv[1]
    cu("cuInit", 0)
    device, context, module = C.c_int(), C.c_void_p(), C.c_void_p()
    cu("cuDeviceGet", C.byref(device), 0)
    cu("cuCtxCreate_v2", C.byref(context), 0, device)
    cu("cuModuleLoadData", C.byref(module), C.c_char_p(PTX))
    store, add_one = C.c_void_p(), C.c_void_p()
    cu("cuModuleGetFunction", C.byref(store), module, b"store")
    cu("cuModuleGetFunction", C.byref(add_one), module, b"add_one")
    first = allocate(BYTES)
    if stop != "once":
        allocate(SPACER)
    second, small = allocate(BYTES), allocate(SMALL)
    launch(store, first, 0x1000_0000, BYTES)
    launch(store, second, 0x7000_0000, BYTES)
    cu("cuMemsetD32_v2", C.c_uint64(small), 0, C.c_size_t(SMALL // 4))
    cu("cuCtxSynchronize")
    print("READY", flush=True)
    launches, longest, last = 0, 0.0, time.clock_gettime(time.CLOCK_BOOTTIME)
    while stop != "once" and not os.path.exists(stop):
        launch(add_one, small, 0, SMALL)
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
    print(f"INFO launches {launches}, longest gap between two {longest:.1f} s", flush=True)
    print(f"INFO wrong parts (first buffer, second buffer, counter): {bad}", flush=True)
    print("RESULT PASS" if not any(bad) else "RESULT FAIL wrong data", flush=True)
    return 1 if any(bad) else 0


sys.exit(main())
