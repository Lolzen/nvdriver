#!/usr/bin/env python3
"""nvrs-prec: tensor-core GEMM throughput per precision, n = 4096 (short, below the power limit) and 8192, under
whichever driver is loaded. Thesis: nvdriver's ~160 TFLOPS FP16 ceiling is GeForce Ada's half rate (FP16 inputs with
FP32 accumulation); if FP16 with reduced-precision (FP16) reduction, BF16, INT8 and FP8 are capped the same way while
stock is not, the tensor cores run at the half rate under nvdriver.

    python3 nvrs-prec.py OUTDIR                     (needs the CUDA venv; nvdiag 35 runs it) -> OUTDIR/prec.json
    python3 nvrs-prec.py --compare STOCK.json NVDRIVER.json
"""
import json, sys
from pathlib import Path

SIZES = (4096, 8192)


def bench(torch, fn, n):
    for _ in range(3):
        fn()
    torch.cuda.synchronize()
    iters = max(3, min(500, int(1.6e13 / (2.0 * n ** 3))))
    s, e = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
    s.record()
    for _ in range(iters):
        fn()
    e.record(); e.synchronize()
    return round(2.0 * n ** 3 / (s.elapsed_time(e) / iters / 1e3) / 1e12, 2)


def cases(torch, n):
    dev = "cuda"
    b = torch.backends.cuda.matmul
    a16, b16 = torch.randn((n, n), dtype=torch.float16, device=dev), torch.randn((n, n), dtype=torch.float16, device=dev)
    abf, bbf = a16.to(torch.bfloat16), b16.to(torch.bfloat16)
    a32, b32 = a16.float(), b16.float()

    def flag(name, value, fn):
        def run():
            old = getattr(b, name)
            setattr(b, name, value)
            try:
                return fn()
            finally:
                setattr(b, name, old)
        return run

    yield "fp16_reduced_reduction", flag("allow_fp16_reduced_precision_reduction", True, lambda: torch.mm(a16, b16))
    yield "fp16_fp32_reduction", flag("allow_fp16_reduced_precision_reduction", False, lambda: torch.mm(a16, b16))
    yield "bf16", lambda: torch.mm(abf, bbf)
    yield "tf32", flag("allow_tf32", True, lambda: torch.mm(a32, b32))
    yield "fp32", flag("allow_tf32", False, lambda: torch.mm(a32, b32))
    i8a = torch.randint(-8, 8, (n, n), dtype=torch.int8, device=dev)
    i8b = torch.randint(-8, 8, (n, n), dtype=torch.int8, device=dev).t().contiguous().t()
    yield "int8", lambda: torch._int_mm(i8a, i8b)
    if hasattr(torch, "float8_e4m3fn") and hasattr(torch, "_scaled_mm"):
        f8a = a16.to(torch.float8_e4m3fn)
        f8b = b16.to(torch.float8_e4m3fn).t().contiguous().t()
        one = torch.ones((), dtype=torch.float32, device=dev)
        yield "fp8_e4m3", lambda: torch._scaled_mm(f8a, f8b, scale_a=one, scale_b=one, out_dtype=torch.float16)


def run(out: Path):
    import torch
    torch.manual_seed(42)
    res = {"device": torch.cuda.get_device_name(0), "torch": torch.__version__, "tflops": {}, "errors": {}}
    for n in SIZES:
        for name, fn in cases(torch, n):
            key = f"{name}@{n}"
            try:
                res["tflops"][key] = bench(torch, fn, n)
            except Exception as e:  # a precision this torch/GPU lacks is recorded, not fatal
                res["errors"][key] = f"{type(e).__name__}: {e}"[:300]
        torch.cuda.empty_cache()
    out.mkdir(parents=True, exist_ok=True)
    (out / "prec.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res["tflops"]))


def compare(a: Path, b: Path):
    s, n = json.loads(a.read_text()), json.loads(b.read_text())
    print("## Tensor-Core-Durchsatz je Präzision (TFLOPS bzw. TOPS)\n| Präzision@n | Stock | nvdriver | nvdriver/Stock |\n|---|---|---|---|")
    for k in sorted(set(s["tflops"]) | set(n["tflops"]), key=lambda k: (int(k.split("@")[1]), k)):
        v, w = s["tflops"].get(k), n["tflops"].get(k)
        r = f"{w / v:.3f}" if v and w else "-"
        print(f"| {k} | {v if v is not None else s['errors'].get(k, '-')} | {w if w is not None else n['errors'].get(k, '-')} | {r} |")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--compare":
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 2:
        run(Path(sys.argv[1]))
    else:
        sys.exit(__doc__)
