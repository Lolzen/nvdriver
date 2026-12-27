#!/usr/bin/env python3
"""HMM step 3 check: cuMemPrefetchAsync (UVM_MIGRATE) on malloc()/mmap() memory, to the GPU and back.

Run as the desktop user. Under the stock driver it shows what stock does on an explicit prefetch of pageable memory
(migrate or not); under nvidia_rs it shows whether UVM_MIGRATE takes HMM ranges at all (before step 3 it answers
NV_ERR_INVALID_ADDRESS, which CUDA reports as an error). Values are checked; whether pages moved is reported as INFO
from the CPU page faults on read-back (a page in video memory faults when the CPU reads it, one in system memory does
not). Prints "RESULT PASS" or "RESULT FAIL (n)".
"""
import ctypes as C
import mmap
import resource
import struct
import sys

PTX = rb"""
.version 7.0
.target sm_52
.address_size 64
.visible .entry add_one(.param .u64 p, .param .u32 n)
{
    .reg .pred %p<2>;
    .reg .b32 %r<8>;
    .reg .b64 %rd<4>;
    ld.param.u64 %rd1, [p];
    ld.param.u32 %r1, [n];
    mov.u32 %r2, %ctaid.x;
    mov.u32 %r3, %ntid.x;
    mov.u32 %r4, %tid.x;
    mad.lo.s32 %r5, %r2, %r3, %r4;
    setp.ge.u32 %p1, %r5, %r1;
    @%p1 bra DONE;
    mul.wide.u32 %rd2, %r5, 4;
    add.s64 %rd3, %rd1, %rd2;
    ld.global.u32 %r6, [%rd3];
    add.u32 %r7, %r6, 1;
    st.global.u32 [%rd3], %r7;
DONE:
    ret;
}
"""

CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS = 88
CU_DEVICE_CPU = -1
WORDS_PER_PAGE = 1024
N = 16 << 18  # 16 MiB of u32
PRIVATE = mmap.MAP_PRIVATE

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {got!r} (want {want!r})", flush=True)
    return ok


def info(text):
    print(f"INFO {text}", flush=True)


cuda = C.CDLL("libcuda.so.1")


def cu(name, *args):
    status = getattr(cuda, name)(*args)
    if status != 0:
        print(f"{name} -> {status}", flush=True)
    return status


def residency(address, size):
    """Where the pages of [address, address + size) are, from /proc/self/pagemap, without touching them: (in system
    memory, swap-type entry, not populated). This test swaps nothing, so a swap-type entry is a device-private page
    (in video memory, migrate_to_ram on a CPU access). The same helper is in hmm_migrate_check.py and
    hmm_prefetch_check.py: both run with python3 -I, which puts no script directory on the import path."""
    first, count = address >> 12, size >> 12
    with open("/proc/self/pagemap", "rb") as pagemap:
        pagemap.seek(first * 8)
        data = pagemap.read(count * 8)
    present = swapped = 0
    for (entry,) in struct.iter_unpack("<Q", data):
        if entry >> 63 & 1:
            present += 1
        elif entry >> 62 & 1:
            swapped += 1
    return present, swapped, count - present - swapped


def where(label, address, size):
    present, device, none = residency(address, size)
    info(f"pages {label}: {device} device-private (video memory), {present} in system memory, {none} not populated")


def cpu_faults():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_minflt + usage.ru_majflt  # stock reports a migration back as a major fault


def launch(function, address, count):
    pointer = C.c_uint64(address)
    n = C.c_uint32(count)
    params = (C.c_void_p * 2)(C.addressof(pointer), C.addressof(n))
    status = cu("cuLaunchKernel", function, (count + 255) // 256, 1, 1, 256, 1, 1, 0, None, params, None)
    if status == 0:
        status = cu("cuCtxSynchronize")
    return status


def prefetch(address, nbytes, device):
    """cuMemPrefetchAsync on the null stream, then a synchronize: the prefetch's own status and the sync's."""
    status = cu("cuMemPrefetchAsync", C.c_uint64(address), C.c_size_t(nbytes), C.c_int(device), None)
    sync = cu("cuCtxSynchronize") if status == 0 else None
    return status, sync


def sample_faults(values):
    """Reads one word per page; (CPU faults while reading, first word)."""
    before = cpu_faults()
    first = values[0]
    for page in range(N // WORDS_PER_PAGE):
        _ = values[page * WORDS_PER_PAGE]
    return cpu_faults() - before, first


if cu("cuInit", 0) != 0:
    sys.exit(1)
device = C.c_int()
cu("cuDeviceGet", C.byref(device), 0)
pageable = C.c_int(-1)
cu("cuDeviceGetAttribute", C.byref(pageable), CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS, device)
check("pageableMemoryAccess", pageable.value, 1)
if pageable.value != 1:
    print("RESULT FAIL (pageable memory access is off: nvidia_rs needs uvm_kchan=1 uvm_r620_faults=3)", flush=True)
    sys.exit(1)
context = C.c_void_p()
cu("cuCtxCreate_v2", C.byref(context), 0, device)
module = C.c_void_p()
if cu("cuModuleLoadData", C.byref(module), C.c_char_p(PTX)) != 0:
    sys.exit(1)
add_one = C.c_void_p()
cu("cuModuleGetFunction", C.byref(add_one), module, b"add_one")

buf = mmap.mmap(-1, N * 4, flags=PRIVATE)
values = (C.c_uint32 * N).from_buffer(buf)
address = C.addressof(values)
for page in range(N // WORDS_PER_PAGE):
    values[page * WORDS_PER_PAGE] = page

# 1. CPU-written memory, prefetched to the GPU
status, sync = prefetch(address, N * 4, device.value)
info(f"prefetch to GPU: status {status}, sync {sync} (stock: 0, 0; nvidia_rs before step 3: an error)")
where("after the prefetch to GPU", address, N * 4)
check("GPU adds 1 after the prefetch", launch(add_one, address, N), 0)
where("after the prefetch to GPU and the kernel", address, N * 4)
faults, first = sample_faults(values)
info(f"CPU faults reading back after prefetch to GPU and kernel: {faults} -> "
     f"{'MIGRATED' if faults >= 8 else 'not migrated'}")
check("values after prefetch and kernel", (first, values[WORDS_PER_PAGE * 5]), (1, 6))

# 2. after another GPU pass, prefetched back to the CPU: reading then must not fault
check("GPU adds 1 again", launch(add_one, address, N), 0)
status, sync = prefetch(address, N * 4, CU_DEVICE_CPU)
info(f"prefetch to CPU: status {status}, sync {sync}")
where("after the prefetch to CPU", address, N * 4)
faults, first = sample_faults(values)
info(f"CPU faults reading back after prefetch to CPU: {faults} (want about 0)")
check("values after prefetch to CPU", (first, values[WORDS_PER_PAGE * 5]), (2, 7))

# 3. prefetch of untouched memory to the GPU, then the GPU writes it
fresh = mmap.mmap(-1, N * 4, flags=PRIVATE)
fresh_values = (C.c_uint32 * N).from_buffer(fresh)
status, sync = prefetch(C.addressof(fresh_values), N * 4, device.value)
info(f"prefetch of untouched memory to GPU: status {status}, sync {sync}")
where("of untouched memory after the prefetch to GPU", C.addressof(fresh_values), N * 4)
check("GPU adds 1 to prefetched untouched memory", launch(add_one, C.addressof(fresh_values), N), 0)
where("of that memory after the kernel", C.addressof(fresh_values), N * 4)
check("its values", (fresh_values[0], fresh_values[N - 1]), (1, 1))

print("RESULT", "PASS" if fails == 0 else f"FAIL ({fails})", flush=True)
sys.exit(1 if fails else 0)
