#!/usr/bin/env python3
"""nvrs-sustain: sustained FP16 tensor-core GEMM and, as the control without tensor cores, FP32 GEMM (8192^2, as
tools/perf_bench.py), each for SECONDS, throughput per ~100 ms segment; nvdiag 32 samples nvidia-smi every 100 ms
alongside and puts both on one time axis.

    python3 nvrs-sustain.py run OUTDIR [SECONDS]      (needs the CUDA venv) -> OUTDIR/sustain.json
    python3 nvrs-sustain.py summary OUTDIR            reads sustain.json + clocks.csv -> summary.json, prints it
    python3 nvrs-sustain.py --compare STOCK_DIR NVDRIVER_DIR

Per phase the summary gives the median throughput, the median SM clock, power and temperature of the samples inside
the phase, TFLOPS per GHz, the throughput's spread, and how often each clocks_event_reasons value was active.
The same clock at a lower TFLOPS per GHz means less work per clock; a lower clock or clock dips mean throttling.
"""
import json, statistics, sys, time
from datetime import datetime
from pathlib import Path

M = 8192
FLOP = 2.0 * M * M * M


def run(out: Path, seconds: float):
    import torch
    dev = torch.device("cuda:0")
    torch.manual_seed(42)
    phases = []
    for name, dt in (("fp16_gemm", torch.float16), ("fp32_gemm", torch.float32)):
        x = torch.randn((M, M), dtype=dt, device=dev); y = torch.randn((M, M), dtype=dt, device=dev)
        for _ in range(5):
            torch.mm(x, y)
        torch.cuda.synchronize()
        # iterations per ~100 ms segment from one timed batch
        s, e = torch.cuda.Event(enable_timing=True), torch.cuda.Event(enable_timing=True)
        s.record(); [torch.mm(x, y) for _ in range(5)]; e.record(); torch.cuda.synchronize()
        k = max(1, round(100.0 / (s.elapsed_time(e) / 5)))
        segs, t0 = [], time.time()
        while time.time() - t0 < seconds:
            s.record()
            for _ in range(k):
                torch.mm(x, y)
            e.record(); e.synchronize()
            ms = s.elapsed_time(e)
            segs.append({"t": round(time.time(), 3), "ms": round(ms, 3), "tflops": round(k * FLOP / (ms / 1e3) / 1e12, 2)})
        phases.append({"name": name, "iters_per_segment": k, "t0": t0, "t1": time.time(), "segments": segs})
        del x, y
        torch.cuda.empty_cache()
        time.sleep(3)  # cool-down gap between the phases, visible in the clock samples
    out.mkdir(parents=True, exist_ok=True)
    (out / "sustain.json").write_text(json.dumps({"device": torch.cuda.get_device_name(0), "phases": phases}))
    print(json.dumps({p["name"]: statistics.median(s["tflops"] for s in p["segments"]) for p in phases}))


def num(v):
    try:
        return float(v.split()[0])
    except (ValueError, IndexError):
        return None


def samples(csv: Path):
    rows = []
    lines = csv.read_text().splitlines()
    if not lines:
        return rows
    head = [h.strip() for h in lines[0].split(",")]
    for l in lines[1:]:
        c = [x.strip() for x in l.split(",")]
        if len(c) != len(head):
            continue
        try:
            t = datetime.strptime(c[0], "%Y/%m/%d %H:%M:%S.%f").timestamp()
        except ValueError:
            continue
        rows.append(dict(zip(head, c), _t=t))
    return rows


def col(rows, prefix):
    for k in (rows[0] if rows else {}):
        if k.startswith(prefix):
            return k
    return None


def summary(d: Path):
    sus = json.loads((d / "sustain.json").read_text())
    rows = samples(d / "clocks.csv")
    ksm, kpw, ktp, krs, kps = (col(rows, p) for p in ("clocks.current.sm", "power.draw", "temperature.gpu",
                                                         "clocks_event_reasons", "pstate"))
    out = {}
    for p in sus["phases"]:
        tf = [s["tflops"] for s in p["segments"][2:]] or [s["tflops"] for s in p["segments"]]  # skip ramp-up
        inside = [r for r in rows if p["t0"] + 0.3 <= r["_t"] <= p["t1"]]
        sm = [v for v in (num(r[ksm]) for r in inside) if v] if ksm else []
        pw = [v for v in (num(r[kpw]) for r in inside) if v] if kpw else []
        tp = [v for v in (num(r[ktp]) for r in inside) if v] if ktp else []
        rs = {}
        for r in inside:
            rs[r.get(krs, "?")] = rs.get(r.get(krs, "?"), 0) + 1
        ps = {}
        for r in inside:
            ps[r.get(kps, "?")] = ps.get(r.get(kps, "?"), 0) + 1
        med_tf = statistics.median(tf)
        med_sm = statistics.median(sm) if sm else None
        out[p["name"]] = {
            "segments": len(p["segments"]), "samples": len(inside),
            "tflops_median": round(med_tf, 2), "tflops_min": min(tf), "tflops_max": max(tf),
            "tflops_first_last_s": [round(statistics.mean(tf[:10]), 2), round(statistics.mean(tf[-10:]), 2)],
            "sm_mhz_median": med_sm, "sm_mhz_min": min(sm) if sm else None,
            "power_w_median": round(statistics.median(pw), 1) if pw else None,
            "temp_c_max": max(tp) if tp else None,
            "tflops_per_ghz": round(med_tf / (med_sm / 1000), 2) if med_sm else None,
            "reasons": rs, "pstates": ps,
        }
    (d / "summary.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return out


def compare(a: Path, b: Path):
    s, n = (json.loads((x / "summary.json").read_text()) for x in (a, b))
    keys = ("tflops_median", "tflops_min", "tflops_first_last_s", "sm_mhz_median", "sm_mhz_min", "power_w_median",
            "temp_c_max", "tflops_per_ghz", "pstates", "reasons")
    for ph in s:
        print(f"\n## {ph}\n| Wert | Stock | nvdriver |\n|---|---|---|")
        for k in keys:
            print(f"| {k} | {s[ph].get(k)} | {n.get(ph, {}).get(k)} |")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) in (2, 3) and a[0] == "run":
        run(Path(a[1]), float(a[2]) if len(a) == 3 else 15.0)
    elif len(a) == 2 and a[0] == "summary":
        summary(Path(a[1]))
    elif len(a) == 3 and a[0] == "--compare":
        compare(Path(a[1]), Path(a[2]))
    else:
        sys.exit(__doc__)
