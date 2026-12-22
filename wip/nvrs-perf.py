#!/usr/bin/env python3
"""nvrs-perf: master's CUDA transfer and PyTorch benchmarks in the running session, one JSON object on stdout.

    python3 nvrs-perf.py <repo> [--stock FILE] [--report FILE]
    python3 nvrs-perf.py --compare NVDRIVER.json[l] --stock FILE [--report FILE]   (no GPU needed)

--compare takes one result or several (JSONL, one run per line, as `>> file` collects them); several runs are
reduced to their per-metric median, as the stock runs are.

When a stock reference is there (--stock, else the Ada trial's reference-perf.jsonl under
$NVRS_BASE or ~/nvdriver-baseline/nvrs-ada), a comparison report with charts is written as HTML (--report, default
~/nvrs-perf-report.html; nvrs_perf_charts.py). The JSON on stdout is unchanged, so nvdiag's perf.json stays as it was;
a report that cannot be written only says so on stderr.
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def default_stock():
    base = os.environ.get("NVRS_BASE") or os.path.expanduser("~/nvdriver-baseline")
    p = Path(base) / "nvrs-ada" / "reference-perf.jsonl"
    return p if p.is_file() else None


def run_bench(repo):
    sys.path.insert(0, str(Path(repo) / "tools"))
    import torch
    import perf_bench as p
    torch.empty(1, device="cuda")
    torch.cuda.synchronize()
    r = {"device": torch.cuda.get_device_name(0), "torch": torch.__version__}
    r.update(p.bench_pcie_and_d2d())
    r.update(p.bench_pytorch())
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", nargs="?", help="nvdriver checkout (its tools/ hold perf_bench.py)")
    ap.add_argument("--compare", metavar="JSON", help="compare an existing nvrs-perf result instead of measuring")
    ap.add_argument("--stock", metavar="FILE", help="stock reference (JSON or JSONL, one object per run)")
    ap.add_argument("--report", metavar="HTML", default=os.path.expanduser("~/nvrs-perf-report.html"),
                    help="report path (default ~/nvrs-perf-report.html)")
    a = ap.parse_args()
    sys.path.insert(0, str(HERE))
    import nvrs_perf_charts as charts
    if a.compare:
        runs = charts.load_runs(Path(a.compare))
        if not runs:
            ap.error(f"{a.compare} holds no result")
        nv = charts.median_run(runs)
    elif a.repo:
        nv = run_bench(a.repo)
        print(json.dumps(nv))
    else:
        ap.error("give the repository to measure, or --compare with an existing result")
    stock = Path(a.stock) if a.stock else default_stock()
    if not stock:
        print("nvrs-perf: no stock reference, no comparison report", file=sys.stderr)
        return 0
    page = charts.render_report(nv, charts.load_runs(stock))
    if page is None:
        print(f"nvrs-perf: {stock} has no metric in common with this run, no report", file=sys.stderr)
        return 0
    try:
        Path(a.report).write_text(page)
    except OSError as e:
        print(f"nvrs-perf: report not written ({e})", file=sys.stderr)
        return 0
    print(f"nvrs-perf: comparison report {Path(a.report).resolve()} (stock: {stock})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
