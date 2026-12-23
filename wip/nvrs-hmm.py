#!/usr/bin/env python3
"""nvrs-hmm: a CUDA kernel on ordinary (pageable, malloc/mmap) host memory, the HMM path (H3).

Checks CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS (88), then runs p[i] = p[i] * 2 + 1 on host memory that CUDA never
registered, in four cases:
  small    4 pages of a private anonymous mmap, filled by the CPU first
  large    64 MiB of a private anonymous mmap
  zapped   the small buffer after madvise(MADV_DONTNEED): a private anonymous mapping drops its pages, so the GPU must
           see fresh zero pages (result 1) and not the old ones it had mapped (that would mean the invalidation, H3c,
           did not reach the GPU)
  shared   4 pages of a shared anonymous mmap (shmem), run, MADV_DONTNEED, run again: shmem keeps its contents
           (madvise(2)), so the second run must see the first run's results (4i+3): the GPU and the CPU agree on
           the page after the invalidation
Python's mmap.mmap(-1, n) is MAP_SHARED: the private cases pass MAP_PRIVATE.
Each case prints ok / FAIL with the CUDA status. Run under `timeout`: a fault the driver never resolves stalls the
kernel.

    LD_LIBRARY_PATH=<cu12 libs> python3 nvrs-hmm.py
"""
import ctypes, glob, mmap, sys, time
from pathlib import Path

SRC = rb'''
extern "C" __global__ void twice_plus_one(int* p, long long n) {
    long long i = (long long)blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) p[i] = p[i] * 2 + 1;
}
'''


def nvrtc():
    for n in ("libnvrtc.so.12", "libnvrtc.so"):
        try:
            return ctypes.CDLL(n)
        except OSError:
            pass
    for d in sys.path:
        for p in sorted(glob.glob(str(Path(d) / "nvidia" / "cuda_nvrtc" / "lib" / "libnvrtc.so*"))):
            try:
                return ctypes.CDLL(p)
            except OSError:
                pass
    raise OSError("no libnvrtc found (LD_LIBRARY_PATH)")


cu = ctypes.CDLL("libcuda.so.1")


def chk(r, what):
    if r != 0:
        raise RuntimeError(f"{what}: CUDA status {r}")


def main():
    chk(cu.cuInit(0), "cuInit")
    dev = ctypes.c_int()
    chk(cu.cuDeviceGet(ctypes.byref(dev), 0), "cuDeviceGet")
    attr = lambda a: (lambda v: (cu.cuDeviceGetAttribute(ctypes.byref(v), a, dev), v.value)[1])(ctypes.c_int())
    pageable, major, minor = attr(88), attr(75), attr(76)
    print(f"attribute 88 (pageable memory access) = {pageable}, sm_{major}{minor}")
    ctx = ctypes.c_void_p()
    chk(cu.cuDevicePrimaryCtxRetain(ctypes.byref(ctx), dev), "cuDevicePrimaryCtxRetain")
    chk(cu.cuCtxSetCurrent(ctx), "cuCtxSetCurrent")
    rt = nvrtc()
    prog = ctypes.c_void_p()
    chk(rt.nvrtcCreateProgram(ctypes.byref(prog), SRC, b"hmm.cu", 0, None, None), "nvrtcCreateProgram")
    opts = (ctypes.c_char_p * 1)(f"--gpu-architecture=compute_{major}{minor}".encode())
    chk(rt.nvrtcCompileProgram(prog, 1, opts), "nvrtcCompileProgram")
    sz = ctypes.c_size_t()
    chk(rt.nvrtcGetPTXSize(prog, ctypes.byref(sz)), "nvrtcGetPTXSize")
    ptx = ctypes.create_string_buffer(sz.value)
    chk(rt.nvrtcGetPTX(prog, ptx), "nvrtcGetPTX")
    mod, fn = ctypes.c_void_p(), ctypes.c_void_p()
    chk(cu.cuModuleLoadData(ctypes.byref(mod), ptx), "cuModuleLoadData")
    chk(cu.cuModuleGetFunction(ctypes.byref(fn), mod, b"twice_plus_one"), "cuModuleGetFunction")

    def run(addr, n):
        p, cnt = ctypes.c_uint64(addr), ctypes.c_longlong(n)
        args = (ctypes.c_void_p * 2)(ctypes.cast(ctypes.byref(p), ctypes.c_void_p),
                                     ctypes.cast(ctypes.byref(cnt), ctypes.c_void_p))
        blocks = (n + 255) // 256
        t0 = time.time()
        r = cu.cuLaunchKernel(fn, blocks, 1, 1, 256, 1, 1, 0, None, args, None)
        if r == 0:
            r = cu.cuCtxSynchronize()
        return r, time.time() - t0

    failed = 0

    def case(name, buf, n, expect):
        nonlocal failed
        arr = (ctypes.c_int * n).from_buffer(buf)
        r, dt = run(ctypes.addressof(arr), n)
        bad = -1 if r != 0 else next((i for i in range(0, n, max(1, n // 4096)) if arr[i] != expect(i)), -1)
        ok = r == 0 and bad < 0
        failed += not ok
        print(f"{name:7s} {'ok' if ok else 'FAIL'}  status {r}  {dt * 1000:.1f} ms"
              + (f"  first wrong index {bad}: {arr[bad]} != {expect(bad)}" if r == 0 and bad >= 0 else ""))
        del arr

    small = mmap.mmap(-1, 4 * 4096, flags=mmap.MAP_PRIVATE)
    n_small = len(small) // 4
    a = (ctypes.c_int * n_small).from_buffer(small)
    for i in range(n_small):
        a[i] = i
    del a
    case("small", small, n_small, lambda i: i * 2 + 1)
    large = mmap.mmap(-1, 64 << 20, flags=mmap.MAP_PRIVATE)
    case("large", large, len(large) // 4, lambda i: 1)
    small.madvise(mmap.MADV_DONTNEED)
    case("zapped", small, n_small, lambda i: 1)
    shared = mmap.mmap(-1, 4 * 4096)
    a = (ctypes.c_int * n_small).from_buffer(shared)
    for i in range(n_small):
        a[i] = i
    r, _ = run(ctypes.addressof(a), n_small)
    del a
    if r != 0:
        print(f"shared  FAIL  status {r} (first run)")
        failed += 1
    else:
        shared.madvise(mmap.MADV_DONTNEED)
        case("shared", shared, n_small, lambda i: 4 * i + 3)
    print("result:", "all ok" if failed == 0 else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
