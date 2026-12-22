#!/usr/bin/env python3
"""nvrs-tlb: is the tensor-core gap under nvdriver a GPU page-size/TLB effect? Two measurements, under whichever
driver is loaded:

  1. FP16 GEMM n x n for n = 1024 .. 16384 (TFLOPS). Small matrices fit the TLB's reach whatever the page size;
     a TLB effect leaves them equal and grows with n.
  2. Random 4-byte gathers (torch.take, 16M per point) inside a region of 8 MiB .. 8 GiB of one allocation (ns per
     access). Up to the L2 (72 MiB) both drivers must match; past it every access is a DRAM access, and once the
     region outgrows the TLB's reach each one also misses the TLB. With smaller pages that knee comes at a smaller
     region.

    python3 nvrs-tlb.py OUTDIR                        (needs the CUDA venv; nvdiag 33 runs it) -> OUTDIR/tlb.json
    python3 nvrs-tlb.py --compare STOCK.json NVDRIVER.json
"""
import json, sys
from pathlib import Path

SIZES = (1024, 2048, 4096, 6144, 8192, 12288, 16384)
REGIONS_MIB = (8, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192)
GATHERS = 16 * 1024 * 1024


def timed(torch, fn, warmup, iters):
    for _ in range(warmup):
        fn()
    torch.cuda.synchronize()
    s, e = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
    s.record()
    for _ in range(iters):
        fn()
    e.record(); e.synchronize()
    return s.elapsed_time(e) / iters / 1e3  # seconds per call


def run(out: Path):
    import torch
    dev = torch.device("cuda:0")
    torch.manual_seed(42)
    res = {"device": torch.cuda.get_device_name(0), "gemm_fp16_tflops": {}, "gather_ns": {}}
    for n in SIZES:
        x = torch.randn((n, n), dtype=torch.float16, device=dev); y = torch.randn((n, n), dtype=torch.float16, device=dev)
        iters = max(3, min(2000, int(1.6e13 / (2.0 * n ** 3))))  # ~100 ms of work at 160 TFLOPS, at least 3 calls
        dt = timed(torch, lambda x=x, y=y: torch.mm(x, y), 3, iters)
        res["gemm_fp16_tflops"][str(n)] = round(2.0 * n ** 3 / dt / 1e12, 2)
        del x, y
    torch.cuda.empty_cache()
    big = REGIONS_MIB[-1] * 1024 * 1024 // 4
    buf = torch.ones(big, dtype=torch.int32, device=dev)  # one allocation, so every region is inside it
    for r in REGIONS_MIB:
        elems = r * 1024 * 1024 // 4
        idx = torch.randint(0, elems, (GATHERS,), dtype=torch.int64, device=dev)
        dt = timed(torch, lambda buf=buf, idx=idx: torch.take(buf, idx), 2, 10)
        res["gather_ns"][str(r)] = round(dt / GATHERS * 1e9, 4)
        del idx
    del buf
    out.mkdir(parents=True, exist_ok=True)
    (out / "tlb.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res))


def compare(a: Path, b: Path):
    s, n = json.loads(a.read_text()), json.loads(b.read_text())
    print("## FP16 GEMM n x n (TFLOPS)\n| n | Stock | nvdriver | nvdriver/Stock |\n|---|---|---|---|")
    for k, v in s["gemm_fp16_tflops"].items():
        w = n["gemm_fp16_tflops"].get(k)
        print(f"| {k} | {v} | {w} | {w / v:.3f} |" if w else f"| {k} | {v} | - | - |")
    print("\n## Zufällige 4-Byte-Zugriffe (ns je Zugriff, niedriger ist besser)\n"
          "| Bereich MiB | Stock | nvdriver | nvdriver/Stock |\n|---|---|---|---|")
    for k, v in s["gather_ns"].items():
        w = n["gather_ns"].get(k)
        print(f"| {k} | {v} | {w} | {w / v:.3f} |" if w else f"| {k} | {v} | - | - |")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--compare":
        compare(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 2:
        run(Path(sys.argv[1]))
    else:
        sys.exit(__doc__)
