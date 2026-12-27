#!/usr/bin/env python3
"""HMM H3 check for nvidia_rs: a CUDA kernel on malloc()/mmap() memory (pageable memory access).

Run as the desktop user while nvidia_rs is loaded with uvm_kchan=1 uvm_r620_faults=3. Prints one line per check
and "RESULT PASS" or "RESULT FAIL (n)". The read-only check comes last: a cancelled write fault ends the CUDA
context, as it does with the stock driver.
"""
import ctypes as C
import mmap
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
MADV_DONTNEED = 4
PROT_READ = 1
N = 1 << 20  # 4 MiB of u32: two HMM blocks and more
# Private anonymous memory, as malloc() gives: Python's mmap(-1, ...) is MAP_SHARED (shmem), where MADV_DONTNEED keeps
# the data, so the DONTNEED check could neither see zero pages nor tell a stale GPU mapping from a correct one.
PRIVATE = mmap.MAP_PRIVATE  # Python adds MAP_ANONYMOUS for fileno -1

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {got!r} (want {want!r})", flush=True)
    return ok


cuda = C.CDLL("libcuda.so.1")
libc = C.CDLL(None, use_errno=True)
libc.mprotect.argtypes = (C.c_void_p, C.c_size_t, C.c_int)
libc.madvise.argtypes = (C.c_void_p, C.c_size_t, C.c_int)


def cu(name, *args):
    status = getattr(cuda, name)(*args)
    if status != 0:
        print(f"{name} -> {status}", flush=True)
    return status


def launch(function, address, count):
    pointer = C.c_uint64(address)
    n = C.c_uint32(count)
    params = (C.c_void_p * 2)(C.addressof(pointer), C.addressof(n))
    status = cu("cuLaunchKernel", function, (count + 255) // 256, 1, 1, 256, 1, 1, 0, None, params, None)
    if status == 0:
        status = cu("cuCtxSynchronize")
    return status


def words(buffer, count):
    return (C.c_uint32 * count).from_buffer(buffer)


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
function = C.c_void_p()
cu("cuModuleGetFunction", C.byref(function), module, b"add_one")

# 1. memory the CPU wrote first: the GPU maps the pages where they are
heap = mmap.mmap(-1, N * 4, flags=PRIVATE)
values = words(heap, N)
for i in range(0, N, 4097):
    values[i] = i
values[N - 1] = 7
address = C.addressof(values)
check("kernel on CPU-written memory", launch(function, address, N), 0)
check("GPU added 1 (first page)", values[0], 1)
check("GPU added 1 (spot)", values[4097], 4098)
check("GPU added 1 (last page)", values[N - 1], 8)

# 2. memory nobody touched yet: hmm_range_fault faults the pages in for the GPU
fresh = mmap.mmap(-1, N * 4, flags=PRIVATE)
fresh_values = words(fresh, N)
check("kernel on untouched memory", launch(function, C.addressof(fresh_values), N), 0)
check("untouched pages read 0 then 1", (fresh_values[0], fresh_values[N // 2], fresh_values[N - 1]), (1, 1, 1))

# 3. the CPU drops the pages (MADV_DONTNEED invalidates): the GPU must not keep the old ones
check("madvise DONTNEED", libc.madvise(C.c_void_p(C.addressof(fresh_values)), N * 4, MADV_DONTNEED), 0)
check("pages are zero again on the CPU", fresh_values[0], 0)
check("kernel after the invalidation", launch(function, C.addressof(fresh_values), N), 0)
check("GPU saw the new zero pages", (fresh_values[0], fresh_values[N - 1]), (1, 1))

# 4. ten rounds over the same memory (faults only on the first; the mapping stays valid)
for _ in range(10):
    launch(function, address, N)
check("ten more rounds", values[0], 11)

# 5. last: a write to read-only memory is a fatal fault (the context ends, as with the stock driver)
before = fresh_values[0]
check("mprotect read-only", libc.mprotect(C.c_void_p(C.addressof(fresh_values)), N * 4, PROT_READ), 0)
status = launch(function, C.addressof(fresh_values), N)
print(f"INFO write to read-only memory: status {status} (stock: 700 CUDA_ERROR_ILLEGAL_ADDRESS)", flush=True)
check("read-only memory unchanged on the CPU", fresh_values[0], before)

print("RESULT", "PASS" if fails == 0 else f"FAIL ({fails})", flush=True)
sys.exit(1 if fails else 0)
