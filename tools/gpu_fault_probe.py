#!/usr/bin/env python3
"""Deliberate GPU fault and recovery check (driver API, no CUDA toolkit needed).

    timeout -k 10 120 python3 tools/gpu_fault_probe.py [--rounds N] > fault-probe.json

It opens `/dev/nvidia*`, so it runs under its own `timeout` after the health checks of AGENTS.md section 2 (taint
unchanged, no task in state D), like every tool that touches the GPU; a probe that times out is a stop signal.

Each round:
1. A context loads a one-instruction PTX kernel that stores to the address it is given and launches it with an
   unmapped address (`--address`, default 0x10). The GPU raises an MMU fault, the RM tears the channel down (a
   robust-channel recovery, logged by the driver as an Xid), and the context reports
   `CUDA_ERROR_ILLEGAL_ADDRESS` (700) at the next synchronize. That context is then unusable by design and is
   destroyed.
2. A fresh context runs the same kernel on its own allocation and reads the value back: the GPU and the driver
   recovered when it matches.

Exit status: 0 when every round faulted as expected and recovered, 1 otherwise. The JSON on stdout records each
call's status; the driver's fault report is in the kernel log (`dmesg | grep -i xid`), which the trial scripts
save after every step.
"""
import argparse
import ctypes
import json
import sys

CUDA_ERROR_ILLEGAL_ADDRESS = 700

PTX = b"""
.version 6.0
.target sm_50
.address_size 64
.visible .entry poke(.param .u64 addr, .param .u32 val)
{
    .reg .b64 %rd<2>;
    .reg .b32 %r<2>;
    ld.param.u64 %rd1, [addr];
    ld.param.u32 %r1, [val];
    st.global.u32 [%rd1], %r1;
    ret;
}
\0"""


def bind(cuda):
    p, c_int, c_uint, u64 = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint64
    sigs = {
        "cuInit": [c_uint],
        "cuDeviceGet": [ctypes.POINTER(c_int), c_int],
        "cuCtxCreate_v2": [ctypes.POINTER(p), c_uint, c_int],
        "cuCtxDestroy_v2": [p],
        "cuCtxSynchronize": [],
        "cuModuleLoadData": [ctypes.POINTER(p), ctypes.c_char_p],
        "cuModuleGetFunction": [ctypes.POINTER(p), p, ctypes.c_char_p],
        "cuLaunchKernel": [p, c_uint, c_uint, c_uint, c_uint, c_uint, c_uint, c_uint, p,
                           ctypes.POINTER(p), ctypes.POINTER(p)],
        "cuMemAlloc_v2": [ctypes.POINTER(u64), ctypes.c_size_t],
        "cuMemFree_v2": [u64],
        "cuMemcpyDtoH_v2": [p, u64, ctypes.c_size_t],
        "cuMemsetD32_v2": [u64, c_uint, ctypes.c_size_t],
    }
    for name, args in sigs.items():
        fn = getattr(cuda, name)
        fn.argtypes = args
        fn.restype = c_int
    return cuda


def launch_poke(cuda, ctx_log, address, value):
    """Loads the kernel in the current context and launches it once; returns the launch status."""
    module, func = ctypes.c_void_p(), ctypes.c_void_p()
    ctx_log["module"] = cuda.cuModuleLoadData(ctypes.byref(module), PTX)
    if ctx_log["module"]:
        return ctx_log["module"]
    ctx_log["function"] = cuda.cuModuleGetFunction(ctypes.byref(func), module, b"poke")
    if ctx_log["function"]:
        return ctx_log["function"]
    addr, val = ctypes.c_uint64(address), ctypes.c_uint32(value)
    params = (ctypes.c_void_p * 2)(ctypes.cast(ctypes.byref(addr), ctypes.c_void_p),
                                   ctypes.cast(ctypes.byref(val), ctypes.c_void_p))
    ctx_log["launch"] = cuda.cuLaunchKernel(func, 1, 1, 1, 1, 1, 1, 0, None, params, None)
    return ctx_log["launch"]


def one_round(cuda, dev, address):
    out = {"fault": {}, "recovery": {}}
    # 1. the deliberate fault
    f = out["fault"]
    ctx = ctypes.c_void_p()
    f["ctx_create"] = cuda.cuCtxCreate_v2(ctypes.byref(ctx), 0, dev)
    if f["ctx_create"]:
        return out, False
    if launch_poke(cuda, f, address, 0xDEAD) == 0:
        f["synchronize"] = cuda.cuCtxSynchronize()
    f["ctx_destroy"] = cuda.cuCtxDestroy_v2(ctx)
    faulted = f.get("synchronize") == CUDA_ERROR_ILLEGAL_ADDRESS
    # 2. recovery: a fresh context computes again
    r = out["recovery"]
    ctx = ctypes.c_void_p()
    r["ctx_create"] = cuda.cuCtxCreate_v2(ctypes.byref(ctx), 0, dev)
    if r["ctx_create"]:
        return out, False
    buf = ctypes.c_uint64()
    recovered = False
    try:
        r["alloc"] = cuda.cuMemAlloc_v2(ctypes.byref(buf), 4096)
        if r["alloc"] == 0:
            r["memset"] = cuda.cuMemsetD32_v2(buf.value, 0, 1024)
            if launch_poke(cuda, r, buf.value + 64, 0x600DF00D) == 0:
                r["synchronize"] = cuda.cuCtxSynchronize()
                word = ctypes.c_uint32()
                r["readback"] = cuda.cuMemcpyDtoH_v2(ctypes.byref(word), buf.value + 64, 4)
                r["value"] = hex(word.value)
                recovered = r["synchronize"] == 0 and r["readback"] == 0 and word.value == 0x600DF00D
    finally:
        if buf.value:
            r["free"] = cuda.cuMemFree_v2(buf.value)
        r["ctx_destroy"] = cuda.cuCtxDestroy_v2(ctx)
    out["faulted_as_expected"] = faulted
    out["recovered"] = recovered
    return out, faulted and recovered


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--address", type=lambda v: int(v, 0), default=0x10,
                    help="the unmapped GPU virtual address the faulting store targets (default 0x10)")
    args = ap.parse_args()
    cuda = bind(ctypes.CDLL("libcuda.so.1"))
    result = {"rounds": [], "address": hex(args.address)}
    rc = cuda.cuInit(0)
    result["init"] = rc
    dev = ctypes.c_int()
    if rc == 0:
        rc = cuda.cuDeviceGet(ctypes.byref(dev), 0)
        result["device_get"] = rc
    passed = rc == 0
    if passed:
        for _ in range(args.rounds):
            r, ok = one_round(cuda, dev.value, args.address)
            result["rounds"].append(r)
            passed = passed and ok
            if not ok:
                break
    result["passed"] = passed
    print(json.dumps(result, indent=1))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
