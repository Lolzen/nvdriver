#!/usr/bin/env python3
"""v3-7a check: a GPU fault on an invalid address must end the CUDA context, not hang it.

Run as the desktop user. Under nvidia_rs loaded with uvm_kchan=1 uvm_r620_faults=2 the replayable fault is cancelled
by the servicer on the UVM kernel channel; under the stock driver it is the comparison run. Prints one line per check
and "RESULT PASS" or "RESULT FAIL (n)". ILLEGAL_ADDRESS is sticky for the whole process (CUDA documents it so, the
same under stock), so the check that the GPU still works afterwards runs in a new process (`--fresh`).
"""
import ctypes as C
import subprocess
import sys
import time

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

CUDA_ERROR_ILLEGAL_ADDRESS = 700
# an address no allocation of a fresh context has: below the first 64 MiB the driver never hands out
INVALID = 0x0000_0000_0010_0000
N = 4096

fails = 0
cuda = C.CDLL("libcuda.so.1")


def check(name, ok, info=""):
    global fails
    if not ok:
        fails += 1
    print(f"{'OK  ' if ok else 'FAIL'} {name} {info}".rstrip(), flush=True)


def cu(name, *args):
    st = getattr(cuda, name)(*args)
    if st != 0:
        print(f"{name} -> {st}", flush=True)
    return st


def launch(fn, address, count):
    p = C.c_uint64(address)
    n = C.c_uint32(count)
    params = (C.c_void_p * 2)(C.addressof(p), C.addressof(n))
    st = cu("cuLaunchKernel", fn, (count + 255) // 256, 1, 1, 256, 1, 1, 0, None, params, None)
    return st if st != 0 else cu("cuCtxSynchronize")


if sys.argv[1:] == ["--fresh"]:
    # the GPU after the fault, in a process of its own: a context, the module, a valid kernel
    dev, ctx, mod, fn, mem = C.c_int(), C.c_void_p(), C.c_void_p(), C.c_void_p(), C.c_uint64()
    ok = (cu("cuInit", 0) == 0 and cu("cuDeviceGet", C.byref(dev), 0) == 0
          and cu("cuCtxCreate_v2", C.byref(ctx), 0, dev) == 0
          and cu("cuModuleLoadData", C.byref(mod), C.c_char_p(PTX)) == 0
          and cu("cuModuleGetFunction", C.byref(fn), mod, b"add_one") == 0
          and cu("cuMemAlloc_v2", C.byref(mem), N * 4) == 0
          and launch(fn, mem.value, N) == 0)
    sys.exit(0 if ok else 1)

check("cuInit", cu("cuInit", 0) == 0)
dev = C.c_int()
check("cuDeviceGet", cu("cuDeviceGet", C.byref(dev), 0) == 0)
ctx = C.c_void_p()
check("cuCtxCreate", cu("cuCtxCreate_v2", C.byref(ctx), 0, dev) == 0)
mod = C.c_void_p()
check("cuModuleLoadData", cu("cuModuleLoadData", C.byref(mod), C.c_char_p(PTX)) == 0)
fn = C.c_void_p()
check("cuModuleGetFunction", cu("cuModuleGetFunction", C.byref(fn), mod, b"add_one") == 0)

# a valid access first: the GPU and the context work
mem = C.c_uint64()
check("cuMemAlloc", cu("cuMemAlloc_v2", C.byref(mem), N * 4) == 0)
cu("cuMemsetD32_v2", mem, 41, N)
check("valid kernel", launch(fn, mem.value, N) == 0)
out = (C.c_uint32 * N)()
cu("cuMemcpyDtoH_v2", out, mem, N * 4)
check("valid result", all(v == 42 for v in out), f"(first {out[0]})")

# the invalid access: a fault the driver must cancel; the call returns ILLEGAL_ADDRESS instead of hanging
t0 = time.monotonic()
st = launch(fn, INVALID, N)
dt = time.monotonic() - t0
check("invalid kernel ends with ILLEGAL_ADDRESS", st == CUDA_ERROR_ILLEGAL_ADDRESS, f"(status {st}, {dt:.2f} s)")
check("invalid kernel ends within 10 s", dt < 10, f"({dt:.2f} s)")

# a new process afterwards works: the fault did not wedge the GPU
try:
    rc = subprocess.run([sys.executable, "-I", __file__, "--fresh"], timeout=60).returncode
except subprocess.TimeoutExpired:
    rc = "timeout"
check("new process after the fault works", rc == 0, f"(rc {rc})")

print(f"RESULT {'PASS' if fails == 0 else f'FAIL ({fails})'}", flush=True)
sys.exit(0 if fails == 0 else 1)
