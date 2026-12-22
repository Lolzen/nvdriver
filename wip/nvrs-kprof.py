#!/usr/bin/env python3
"""nvrs-kprof: which GPU kernels cuBLAS/PyTorch run for master's FP16 GEMM, FP32 GEMM and Transformer fwd+bwd
(tools/perf_bench.py bench_pytorch, same shapes), and for FP16, TF32 and FP8 GEMMs of 4096^2 (the precisions that
run at half rate under nvdriver, nvdiag 35), and how long each takes, under whichever driver is loaded.

    python3 nvrs-kprof.py OUTDIR                     (needs the CUDA venv; nvdiag 31 runs it)
    python3 nvrs-kprof.py --compare STOCK.json NVDRIVER.json

OUTDIR gets kprof.json (per workload: wall time per iteration from CUDA events, and per kernel: count, total and
mean device time, grid, block, registers per thread, shared memory, estimated occupancy, from the profiler's
Chrome trace) and trace-<workload>.json. Set CUBLAS_LOGINFO_DBG=1 CUBLAS_LOGDEST_DBG=<file> (and the CUBLASLT_LOG_*
variables) before the start to have cuBLAS log the configuration it picks; nvdiag 31 does.
--compare prints a table: the same kernels at a different speed point at the context/hardware set-up, different
kernels at the library's choice.
"""
import json, os, sys, time
from pathlib import Path

ARGS = ("grid", "block", "registers per thread", "shared memory", "est. achieved occupancy %")


def workloads(torch):
    dev = torch.device("cuda:0")
    torch.manual_seed(42)
    m = 8192
    x16 = torch.randn((m, m), dtype=torch.float16, device=dev); y16 = torch.randn((m, m), dtype=torch.float16, device=dev)
    x32 = torch.randn((m, m), dtype=torch.float32, device=dev); y32 = torch.randn((m, m), dtype=torch.float32, device=dev)
    enc = torch.nn.TransformerEncoderLayer(d_model=1024, nhead=16, dim_feedforward=4096, dropout=0.0,
                                           batch_first=True, device=dev, dtype=torch.float16)
    inp = torch.randn((16, 512, 1024), dtype=torch.float16, device=dev, requires_grad=True)

    def tx():
        enc.zero_grad(set_to_none=True)
        inp.grad = None
        enc(inp).sum().backward()

    n4 = 4096
    a4, b4 = torch.randn((n4, n4), dtype=torch.float16, device=dev), torch.randn((n4, n4), dtype=torch.float16, device=dev)
    t4a, t4b = a4.float(), b4.float()
    mm = torch.backends.cuda.matmul

    def tf32():
        old = mm.allow_tf32
        mm.allow_tf32 = True
        try:
            torch.mm(t4a, t4b)
        finally:
            mm.allow_tf32 = old

    out = [("fp16_gemm", lambda: torch.mm(x16, y16)), ("fp32_gemm", lambda: torch.mm(x32, y32)),
           ("transformer", tx), ("fp16_gemm_4096", lambda: torch.mm(a4, b4)), ("tf32_gemm_4096", tf32)]
    if hasattr(torch, "float8_e4m3fn") and hasattr(torch, "_scaled_mm"):
        f8a = a4.to(torch.float8_e4m3fn)
        f8b = b4.to(torch.float8_e4m3fn).t().contiguous().t()
        one = torch.ones((), dtype=torch.float32, device=dev)
        out.append(("fp8_gemm_4096", lambda: torch._scaled_mm(f8a, f8b, scale_a=one, scale_b=one, out_dtype=torch.float16)))
    return out


def run(out: Path):
    import torch
    from torch.profiler import ProfilerActivity, profile
    out.mkdir(parents=True, exist_ok=True)
    res = {"device": torch.cuda.get_device_name(0), "torch": torch.__version__,
           "cuda": torch.version.cuda, "cublas_env": {k: v for k, v in os.environ.items() if k.startswith("CUBLAS")},
           "workloads": {}}
    for name, fn in workloads(torch):
        for _ in range(5):
            fn()
        torch.cuda.synchronize()
        s, e = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        s.record()
        for _ in range(20):
            fn()
        e.record(); torch.cuda.synchronize()
        wall_ms = s.elapsed_time(e) / 20
        with profile(activities=[ProfilerActivity.CUDA]) as prof:
            for _ in range(10):
                fn()
            torch.cuda.synchronize()
        tp = out / f"trace-{name}.json"
        prof.export_chrome_trace(str(tp))
        kern = {}
        for ev in json.loads(tp.read_text()).get("traceEvents", []):
            if ev.get("cat") != "kernel":
                continue
            k = kern.setdefault(ev["name"], {"count": 0, "total_us": 0.0, "args": {a: ev.get("args", {}).get(a) for a in ARGS}})
            k["count"] += 1
            k["total_us"] += float(ev.get("dur", 0))
        for k in kern.values():
            k["mean_us"] = round(k["total_us"] / k["count"], 3)
            k["total_us"] = round(k["total_us"], 3)
        res["workloads"][name] = {"wall_ms_per_iter": round(wall_ms, 4), "kernels": kern}
    (out / "kprof.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({w: v["wall_ms_per_iter"] for w, v in res["workloads"].items()}))


def short(n, w=70):
    return n if len(n) <= w else n[: w - 3] + "..."


def compare(a: Path, b: Path):
    s, n = json.loads(a.read_text()), json.loads(b.read_text())
    for w in s["workloads"]:
        ws, wn = s["workloads"][w], n["workloads"].get(w, {"kernels": {}, "wall_ms_per_iter": 0})
        print(f"\n## {w}: {ws['wall_ms_per_iter']} ms (Stock) / {wn['wall_ms_per_iter']} ms (nvdriver) pro Iteration")
        print("| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |")
        print("|---|---|---|---|---|---|")
        names = sorted(set(ws["kernels"]) | set(wn["kernels"]),
                       key=lambda k: -(ws["kernels"].get(k, {}).get("total_us", 0) + wn["kernels"].get(k, {}).get("total_us", 0)))
        for k in names:
            ks, kn = ws["kernels"].get(k), wn["kernels"].get(k)
            if ks and kn:
                ratio = f"{kn['mean_us'] / ks['mean_us']:.3f}" if ks["mean_us"] else "-"
                same = "gleich" if ks["args"] == kn["args"] else f"S {ks['args']} / N {kn['args']}"
                print(f"| `{short(k)}` | {ks['count']}/{kn['count']} | {ks['mean_us']} | {kn['mean_us']} | {ratio} | {same} |")
            else:
                x = ks or kn
                who = "nur Stock" if ks else "nur nvdriver"
                print(f"| `{short(k)}` | {who}: {x['count']} | {x['mean_us'] if ks else ''} | {x['mean_us'] if kn else ''} | - | {x['args']} |")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--compare":
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 2:
        run(Path(sys.argv[1]))
    else:
        sys.exit(__doc__)
