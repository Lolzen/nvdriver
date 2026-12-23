"""Comparison report for wip/nvrs-perf.py: nvdriver against the stock reference, as one HTML file with SVG charts.

Standard library only (the user's machine has no matplotlib). Input: the nvdriver result (one JSON object, the
output of nvrs-perf.py) and the stock reference (JSON or JSONL, one object per run, as the Ada trial's
`reference-perf.jsonl`). Several stock runs are reduced to their median; the runs themselves feed the run chart.
"""
from __future__ import annotations

import html
import json
import math
import statistics
from pathlib import Path

STOCK = "#5b6770"
NV = "#76b900"
ACCENT = "#1aa3b8"
WORSE = "#d1453b"
LIGHT = "#c9ced3"
GRID = "#e3e6e9"

# key -> (label, unit, higher is better, category)
METRICS = {
    "hbm_d2d_gbps": ("D2D copy", "GB/s", True, "Bandbreite"),
    "pcie_h2d_gbps": ("PCIe H2D", "GB/s", True, "Bandbreite"),
    "pcie_d2h_gbps": ("PCIe D2H", "GB/s", True, "Bandbreite"),
    "pcie_h2d_queued_gbps": ("PCIe H2D (Stream)", "GB/s", True, "Bandbreite"),
    "pcie_d2h_queued_gbps": ("PCIe D2H (Stream)", "GB/s", True, "Bandbreite"),
    "stream_triad_gbps": ("STREAM Triad", "GB/s", True, "Bandbreite"),
    "fp16_gemm_tflops": ("FP16 GEMM", "TFLOPS", True, "Rechenleistung"),
    "fp32_gemm_tflops": ("FP32 GEMM", "TFLOPS", True, "Rechenleistung"),
    "eager_launch_us": ("Kernel-Launch", "µs", False, "Latenz"),
    "cuda_graph_50ops_us": ("CUDA Graph (50 Ops)", "µs", False, "Latenz"),
    "membound_ln_gelu_ms": ("LayerNorm+GELU", "ms", False, "Workload"),
    "transformer_fwdbwd_ms": ("Transformer fwd+bwd", "ms", False, "Workload"),
    "llama_pp512_tps": ("llama.cpp pp512", "tok/s", True, "Workload"),
    "llama_tg128_tps": ("llama.cpp tg128", "tok/s", True, "Workload"),
}
CATEGORIES = ["Bandbreite", "Rechenleistung", "Latenz", "Workload"]
SAME = 2.0  # percent band counted as "gleich"


def load_runs(path: Path) -> list[dict]:
    """The objects of a JSON or JSONL file; lines that are no JSON object are skipped."""
    text = path.read_text()
    try:
        data = json.loads(text)
        return [d for d in (data if isinstance(data, list) else [data]) if isinstance(d, dict)]
    except json.JSONDecodeError:
        runs = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                runs.append(obj)
        return runs


def median_run(runs: list[dict]) -> dict:
    """One result from several runs: the per-metric median of the runs that have it; other fields from the first.
    `nv_runs` says how many runs went in."""
    out = dict(runs[0])
    for key in METRICS:
        vals = [x for x in (_num(r.get(key)) for r in runs) if x is not None]
        if vals:
            out[key] = statistics.median(vals)
    out["nv_runs"] = len(runs)
    return out


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def compare(nv: dict, stock_runs: list[dict]) -> list[dict]:
    """One row per metric both sides measured: values, performance in percent of stock (above 100 = nvdriver
    better, whatever the direction of the metric) and the stock runs."""
    rows = []
    for key, (label, unit, higher, cat) in METRICS.items():
        n = _num(nv.get(key))
        runs = [x for x in (_num(r.get(key)) for r in stock_runs) if x is not None]
        if n is None or not runs:
            continue
        s = statistics.median(runs)
        pct = (n / s if higher else s / n) * 100.0
        rows.append(dict(key=key, label=label, unit=unit, higher=higher, cat=cat, nv=n, stock=s, runs=runs, pct=pct))
    return rows


def geomean(values):
    values = [v for v in values if v > 0]
    return math.exp(sum(math.log(v) for v in values) / len(values)) if values else 0.0


def category_scores(rows):
    return [(c, geomean([r["pct"] for r in rows if r["cat"] == c])) for c in CATEGORIES
            if any(r["cat"] == c for r in rows)]


def color(pct):
    return NV if pct >= 100 - SAME else WORSE


# ---------- SVG helpers ----------

W, H = 460, 300
L, R, T, B = 46, 14, 16, 64  # plot margins


def _svg(body: str, w=W, h=H) -> str:
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" '
            f'font-family="DejaVu Sans, Arial, sans-serif" font-size="10">{body}</svg>')


def _t(x, y, s, size=10, anchor="middle", fill="#24292f", weight="normal", rotate=None):
    rot = f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate is not None else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
            f'font-weight="{weight}"{rot}>{html.escape(str(s))}</text>')


def _axes(ymax, ticks=5, unit="%"):
    out, ph = [], H - T - B
    for i in range(ticks + 1):
        v = ymax * i / ticks
        y = T + ph - ph * i / ticks
        out.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="{GRID}"/>')
        out.append(_t(L - 5, y + 3, f"{v:.0f}{unit}", 9, "end", "#57606a"))
    return "".join(out)


def _xlabels(labels, xs):
    return "".join(_t(x, H - B + 12, lab, 9, "end", "#57606a", rotate=-35) for lab, x in zip(labels, xs))


def _y(v, ymax):
    ph = H - T - B
    return T + ph - ph * min(v, ymax) / ymax


def _ymax(vals, floor=120):
    return max(floor, math.ceil(max(vals) / 20) * 20 + 10)


def _slots(n):
    pw = W - L - R
    step = pw / max(n, 1)
    return [L + step * (i + 0.5) for i in range(n)], step


def _arc(cx, cy, r, a0, a1, r_in=0.0):
    """Annular sector path from angle a0 to a1 (degrees, 0 = up, clockwise)."""
    def pt(rad, a):
        t = math.radians(a - 90)
        return cx + rad * math.cos(t), cy + rad * math.sin(t)
    large = 1 if (a1 - a0) % 360 > 180 else 0
    if a1 - a0 >= 359.999:
        a1 = a0 + 359.999
    x0, y0 = pt(r, a0)
    x1, y1 = pt(r, a1)
    if r_in <= 0:
        return f"M{cx:.1f},{cy:.1f} L{x0:.1f},{y0:.1f} A{r},{r} 0 {large} 1 {x1:.1f},{y1:.1f} Z"
    xi1, yi1 = pt(r_in, a1)
    xi0, yi0 = pt(r_in, a0)
    return (f"M{x0:.1f},{y0:.1f} A{r},{r} 0 {large} 1 {x1:.1f},{y1:.1f} L{xi1:.1f},{yi1:.1f} "
            f"A{r_in},{r_in} 0 {large} 0 {xi0:.1f},{yi0:.1f} Z")


def _legend(items, x=L, y=H - 8):
    out = []
    for name, col in items:
        out.append(f'<rect x="{x}" y="{y - 8}" width="10" height="10" fill="{col}"/>')
        out.append(_t(x + 14, y + 1, name, 9, "start"))
        x += 14 + 7 * len(name) + 16
    return "".join(out)


# ---------- the 16 charts ----------

def c_grouped_bars(rows):
    xs, step = _slots(len(rows))
    ymax = _ymax([r["pct"] for r in rows])
    bw = min(16, step / 3)
    body = [_axes(ymax)]
    for r, x in zip(rows, xs):
        for v, col, dx in ((100, STOCK, -bw / 2 - 1), (r["pct"], NV, bw / 2 + 1)):
            y = _y(v, ymax)
            body.append(f'<rect x="{x + dx - bw / 2:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{H - B - y:.1f}" fill="{col}"/>')
    body.append(_xlabels([r["label"] for r in rows], xs))
    body.append(_legend([("Stock = 100 %", STOCK), ("nvdriver", NV)], y=12 + 0, x=W - 190))
    return _svg("".join(body))


def c_result_donut(rows):
    better = sum(r["pct"] > 100 + SAME for r in rows)
    worse = sum(r["pct"] < 100 - SAME for r in rows)
    same = len(rows) - better - worse
    parts = [(better, "besser", NV), (same, "gleich (±2 %)", LIGHT), (worse, "schlechter", WORSE)]
    return _donut(parts, len(rows), "Messwerte")


def _donut(parts, total, center, r_in=55):
    cx, cy, r = 150, 145, 100
    body, a = [], 0.0
    for n, name, col in parts:
        if n <= 0:
            continue
        a1 = a + 360 * n / total
        body.append(f'<path d="{_arc(cx, cy, r, a, a1, r_in)}" fill="{col}" stroke="#fff" stroke-width="2"/>')
        mid = math.radians((a + a1) / 2 - 90)
        body.append(_t(cx + (r + 18) * math.cos(mid), cy + (r + 18) * math.sin(mid) + 4, f"{100 * n / total:.0f} %", 11,
                       fill=col if col != LIGHT else "#57606a", weight="bold"))
        a = a1
    body.append(_t(cx, cy + 4, f"{total} {center}", 11, weight="bold"))
    ly = 60
    for n, name, col in parts:
        body.append(f'<rect x="300" y="{ly - 9}" width="12" height="12" fill="{col}"/>')
        body.append(_t(318, ly + 1, f"{name}: {n}", 10, "start"))
        ly += 22
    return _svg("".join(body))


def c_area_profile(rows):
    xs, _ = _slots(len(rows))
    ymax = _ymax([r["pct"] for r in rows])
    base = H - B
    def area(vals, col, op):
        pts = " ".join(f"{x:.1f},{_y(v, ymax):.1f}" for x, v in zip(xs, vals))
        return f'<polygon points="{xs[0]:.1f},{base} {pts} {xs[-1]:.1f},{base}" fill="{col}" fill-opacity="{op}"/>'
    body = [_axes(ymax), area([100] * len(rows), STOCK, 0.85), area([r["pct"] for r in rows], NV, 0.75),
            _xlabels([r["label"] for r in rows], xs),
            _legend([("Stock", STOCK), ("nvdriver", NV)], y=12, x=W - 150)]
    return _svg("".join(body))


def c_block_columns(rows):
    xs, step = _slots(len(rows))
    bw = min(20, step * 0.6)
    bh = (H - T - B) / 16
    body = []
    for r, x in zip(rows, xs):
        blocks = max(1, min(15, round(r["pct"] / 10)))
        for i in range(blocks):
            y = H - B - (i + 1) * bh
            col = NV if i < 10 else ACCENT
            if r["pct"] < 100 - SAME and i >= blocks - 1:
                col = WORSE
            body.append(f'<rect x="{x - bw / 2:.1f}" y="{y + 1:.1f}" width="{bw:.1f}" height="{bh - 2:.1f}" fill="{col}"/>')
    y100 = H - B - 10 * bh
    body.append(f'<line x1="{L}" y1="{y100:.1f}" x2="{W - R}" y2="{y100:.1f}" stroke="{STOCK}" stroke-dasharray="4 3"/>')
    body.append(_t(L - 4, y100 + 3, "Stock", 9, "end", STOCK))
    body.append(_xlabels([r["label"] for r in rows], xs))
    return _svg("".join(body))


def c_marker_lines(rows):
    xs, _ = _slots(len(rows))
    ymax = _ymax([r["pct"] for r in rows])
    body = [_axes(ymax)]
    for vals, col in (([100] * len(rows), STOCK), ([r["pct"] for r in rows], NV)):
        pts = [(x, _y(v, ymax)) for x, v in zip(xs, vals)]
        body.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{col}" stroke-width="2.5"/>')
        body.extend(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#fff" stroke="{col}" stroke-width="2.5"/>' for x, y in pts)
    body.append(_xlabels([r["label"] for r in rows], xs))
    body.append(_legend([("Stock", STOCK), ("nvdriver", NV)], y=12, x=W - 150))
    return _svg("".join(body))


def c_lollipop_ramp(rows):
    srt = sorted(rows, key=lambda r: r["pct"])
    xs, _ = _slots(len(srt))
    ymax = _ymax([r["pct"] for r in srt])
    base = H - B
    pts = " ".join(f"{x:.1f},{_y(r['pct'] * 0.55, ymax):.1f}" for x, r in zip(xs, srt))
    body = [f'<polygon points="{xs[0]:.1f},{base} {pts} {xs[-1]:.1f},{base}" fill="{ACCENT}" fill-opacity="0.35"/>']
    for x, r in zip(xs, srt):
        y = _y(r["pct"], ymax)
        col = color(r["pct"])
        body.append(f'<line x1="{x:.1f}" y1="{base}" x2="{x:.1f}" y2="{y:.1f}" stroke="{col}" stroke-width="3"/>')
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{col}"/>')
        body.append(_t(x, y - 10, f"{r['pct']:.0f} %", 9, fill=col, weight="bold"))
    body.append(_xlabels([r["label"] for r in srt], xs))
    return _svg("".join(body))


def c_arrow_delta(rows):
    xs, step = _slots(len(rows))
    deltas = [r["pct"] - 100 for r in rows]
    m = max(10, math.ceil(max(abs(d) for d in deltas) / 5) * 5)
    mid = T + (H - T - B) / 2
    scale = (H - T - B) / 2 / m
    bw = min(18, step * 0.55)
    body = [f'<line x1="{L}" y1="{mid:.1f}" x2="{W - R}" y2="{mid:.1f}" stroke="{STOCK}"/>',
            _t(L - 4, mid + 3, "Stock", 9, "end", STOCK), _t(L - 4, T + 8, f"+{m} %", 9, "end", "#57606a"),
            _t(L - 4, H - B, f"-{m} %", 9, "end", "#57606a")]
    for x, d in zip(xs, deltas):
        h = abs(d) * scale
        col = NV if d >= -SAME else WORSE
        tip = 7
        if d >= 0:
            y0, y1 = mid, mid - h
            body.append(f'<polygon points="{x - bw / 2:.1f},{y0:.1f} {x - bw / 2:.1f},{y1 + tip:.1f} {x:.1f},{y1:.1f} '
                        f'{x + bw / 2:.1f},{y1 + tip:.1f} {x + bw / 2:.1f},{y0:.1f}" fill="{col}"/>')
            body.append(_t(x, y1 - 4, f"{d:+.1f}", 8, fill=col))
        else:
            y0, y1 = mid, mid + h
            body.append(f'<polygon points="{x - bw / 2:.1f},{y0:.1f} {x - bw / 2:.1f},{y1 - tip:.1f} {x:.1f},{y1:.1f} '
                        f'{x + bw / 2:.1f},{y1 - tip:.1f} {x + bw / 2:.1f},{y0:.1f}" fill="{col}"/>')
            body.append(_t(x, y1 + 11, f"{d:+.1f}", 8, fill=col))
    body.append(_xlabels([r["label"] for r in rows], xs))
    return _svg("".join(body))


def c_time_pie(rows):
    us = {"µs": 1.0, "ms": 1000.0}
    timed = [r for r in rows if r["unit"] in us]
    if not timed:
        return None
    st = sum(r["stock"] * us[r["unit"]] for r in timed)
    nv = sum(r["nv"] * us[r["unit"]] for r in timed)
    cx, cy, r = 150, 145, 105
    a1 = 360 * st / (st + nv)
    body = [f'<path d="{_arc(cx, cy, r, 0, a1)}" fill="{STOCK}" stroke="#fff" stroke-width="2"/>',
            f'<path d="{_arc(cx, cy, r, a1, 360)}" fill="{NV}" stroke="#fff" stroke-width="2"/>']
    for a0, a, name, v, col in ((0, a1, "Stock", st, "#fff"), (a1, 360, "nvdriver", nv, "#fff")):
        m = math.radians((a0 + a) / 2 - 90)
        body.append(_t(cx + r * 0.58 * math.cos(m), cy + r * 0.58 * math.sin(m) + 4, f"{100 * v / (st + nv):.0f} %", 12,
                       fill=col, weight="bold"))
    body.append(_t(310, 70, "Summe der Zeit-Messwerte", 10, "start", weight="bold"))
    body.append(_t(310, 90, f"Stock: {st / 1000:.2f} ms", 10, "start", STOCK))
    body.append(_t(310, 108, f"nvdriver: {nv / 1000:.2f} ms", 10, "start", NV))
    body.append(_t(310, 130, "kleiner = schneller", 9, "start", "#57606a"))
    return _svg("".join(body))


def c_category_rings(rows):
    cats = category_scores(rows)
    cx, cy = 150, 150
    cols = [NV, ACCENT, STOCK, "#9bbf3a"]
    body = []
    for i, (c, s) in enumerate(cats):
        r = 120 - i * 22
        body.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GRID}" stroke-width="12"/>')
        sweep = 360 * min(s, 150) / 150
        a = math.radians(sweep - 90)
        large = 1 if sweep > 180 else 0
        x1, y1 = cx + r * math.cos(a), cy + r * math.sin(a)
        if sweep >= 359.9:
            body.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{cols[i % 4]}" stroke-width="12"/>')
        else:
            body.append(f'<path d="M{cx},{cy - r} A{r},{r} 0 {large} 1 {x1:.1f},{y1:.1f}" fill="none" '
                        f'stroke="{cols[i % 4]}" stroke-width="12" stroke-linecap="round"/>')
        body.append(_t(300, 60 + i * 24, f"{c}: {s:.0f} %", 11, "start", cols[i % 4], "bold"))
    body.append(_t(300, 60 + len(cats) * 24 + 10, "voller Ring = 150 % von Stock", 9, "start", "#57606a"))
    a100 = math.radians(240 - 90)
    body.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + 130 * math.cos(a100):.1f}" y2="{cy + 130 * math.sin(a100):.1f}" '
                f'stroke="{WORSE}" stroke-dasharray="3 3"/>')
    body.append(_t(cx + 138 * math.cos(a100), cy + 138 * math.sin(a100), "100 %", 9, fill=WORSE))
    return _svg("".join(body))


def c_peaks(rows):
    xs, step = _slots(len(rows))
    ymax = _ymax([r["pct"] for r in rows])
    base = H - B
    hw = step * 0.85
    body = [_axes(ymax)]
    for x, r in zip(xs, rows):
        body.append(f'<polygon points="{x - hw / 2 - 3:.1f},{base} {x - 3:.1f},{_y(100, ymax):.1f} {x + hw / 2 - 3:.1f},{base}" '
                    f'fill="{STOCK}" fill-opacity="0.8"/>')
        body.append(f'<polygon points="{x - hw / 2 + 3:.1f},{base} {x + 3:.1f},{_y(r["pct"], ymax):.1f} {x + hw / 2 + 3:.1f},{base}" '
                    f'fill="{color(r["pct"])}" fill-opacity="0.8"/>')
    body.append(_xlabels([r["label"] for r in rows], xs))
    body.append(_legend([("Stock", STOCK), ("nvdriver", NV)], y=12, x=W - 150))
    return _svg("".join(body))


def c_exploded_index(rows):
    idx = geomean([r["pct"] for r in rows])
    share = idx / (idx + 100)
    cx, cy, r = 150, 150, 105
    a1 = 360 * share
    m = math.radians(a1 / 2 - 90)
    dx, dy = 14 * math.cos(m), 14 * math.sin(m)
    body = [f'<path d="{_arc(cx + dx, cy + dy, r, 0, a1)}" fill="{NV}"/>',
            f'<path d="{_arc(cx, cy, r, a1, 360)}" fill="{STOCK}"/>',
            _t(cx + dx + r * 0.55 * math.cos(m), cy + dy + r * 0.55 * math.sin(m) + 4, "nvdriver", 11, fill="#fff",
               weight="bold")]
    m2 = math.radians((a1 + 360) / 2 - 90)
    body.append(_t(cx + r * 0.55 * math.cos(m2), cy + r * 0.55 * math.sin(m2) + 4, "Stock", 11, fill="#fff", weight="bold"))
    body.append(_t(300, 80, "Gesamtindex", 12, "start", weight="bold"))
    body.append(_t(300, 108, f"{idx:.1f} %", 26, "start", color(idx), "bold"))
    body.append(_t(300, 130, "geometrisches Mittel aller", 9, "start", "#57606a"))
    body.append(_t(300, 143, "Messwerte, Stock = 100 %", 9, "start", "#57606a"))
    return _svg("".join(body))


def c_run_lines(rows):
    nruns = max(len(r["runs"]) for r in rows)
    xs, _ = _slots(len(rows))
    def norm(r, v):
        return (v / r["stock"] if r["higher"] else r["stock"] / v) * 100
    series = []
    for i in range(nruns):
        series.append((f"Stock Lauf {i + 1}", [norm(r, r["runs"][i]) if i < len(r["runs"]) else None for r in rows],
                       [STOCK, LIGHT, ACCENT, "#3d4750"][i % 4]))
    series.append(("nvdriver", [r["pct"] for r in rows], NV))
    allv = [v for _, vs, _ in series for v in vs if v is not None]
    lo = max(0, math.floor(min(allv) / 10) * 10 - 10)
    hi = math.ceil(max(allv) / 10) * 10 + 10
    ph = H - T - B
    def y(v):
        return T + ph - ph * (v - lo) / (hi - lo)
    body = []
    for i in range(6):
        v = lo + (hi - lo) * i / 5
        body.append(f'<line x1="{L}" y1="{y(v):.1f}" x2="{W - R}" y2="{y(v):.1f}" stroke="{GRID}"/>')
        body.append(_t(L - 5, y(v) + 3, f"{v:.0f}%", 9, "end", "#57606a"))
    for name, vals, col in series:
        pts = [f"{x:.1f},{y(v):.1f}" for x, v in zip(xs, vals) if v is not None]
        w = 3 if name == "nvdriver" else 1.8
        body.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="{w}"/>')
    body.append(_xlabels([r["label"] for r in rows], xs))
    body.append(_legend([(n, c) for n, _, c in series][:5], y=12, x=L))
    return _svg("".join(body))


def c_bars_line(rows):
    xs, step = _slots(len(rows))
    ymax = _ymax([r["pct"] for r in rows])
    bw = min(14, step / 3)
    body = [_axes(ymax)]
    for r, x in zip(rows, xs):
        for v, col, dx in ((100, STOCK, -bw / 2), (r["pct"], color(r["pct"]), bw / 2)):
            y = _y(v, ymax)
            body.append(f'<rect x="{x + dx - bw / 2:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{H - B - y:.1f}" fill="{col}"/>')
    # running geometric mean as the trend line
    run, pts = [], []
    for r, x in zip(rows, xs):
        run.append(r["pct"])
        pts.append((x, _y(geomean(run), ymax)))
    body.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" stroke="{ACCENT}" stroke-width="2.5"/>')
    body.extend(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{ACCENT}"/>' for x, y in pts)
    body.append(_xlabels([r["label"] for r in rows], xs))
    body.append(_legend([("Stock", STOCK), ("nvdriver", NV), ("laufendes Mittel", ACCENT)], y=12, x=W - 270))
    return _svg("".join(body))


def c_category_donut(rows):
    cats = category_scores(rows)
    cx, cy, r = 150, 150, 105
    cols = [NV, ACCENT, STOCK, "#9bbf3a"]
    body, a = [], 0.0
    seg = 360 / len(cats)
    for i, (c, s) in enumerate(cats):
        body.append(f'<path d="{_arc(cx, cy, r, a, a + seg, 62)}" fill="{cols[i % 4]}" stroke="#fff" stroke-width="3"/>')
        m = math.radians(a + seg / 2 - 90)
        body.append(_t(cx + 84 * math.cos(m), cy + 84 * math.sin(m) + 4, f"{s:.0f} %", 11, fill="#fff", weight="bold"))
        body.append(_t(300, 70 + i * 22, c, 10, "start", cols[i % 4], "bold"))
        a += seg
    body.append(_t(cx, cy + 4, "je Kategorie", 10, weight="bold"))
    return _svg("".join(body))


def c_pyramid(rows):
    cats = sorted(category_scores(rows), key=lambda cs: cs[1], reverse=True)
    n = len(cats)
    cx, top, bottom, half = 170, 20, 270, 150
    cols = [NV, ACCENT, STOCK, LIGHT]
    body = []
    for i, (c, s) in enumerate(cats):
        y0 = top + (bottom - top) * i / n
        y1 = top + (bottom - top) * (i + 1) / n
        w0 = half * i / n
        w1 = half * (i + 1) / n
        body.append(f'<polygon points="{cx - w0:.1f},{y0:.1f} {cx + w0:.1f},{y0:.1f} {cx + w1:.1f},{y1 - 2:.1f} '
                    f'{cx - w1:.1f},{y1 - 2:.1f}" fill="{cols[i % 4]}"/>')
        body.append(_t(cx, (y0 + y1) / 2 + 8, f"{s:.0f} %", 11, fill="#fff" if i < 3 else "#24292f", weight="bold"))
        body.append(_t(340, (y0 + y1) / 2 + 4, f"{i + 1}. {c}", 10, "start", cols[i % 4] if i < 3 else "#57606a", "bold"))
    return _svg("".join(body))


def c_horizontal_abs(rows):
    n = len(rows)
    h = 40 + n * 30
    left, right = 150, W - 70
    body = []
    for i, r in enumerate(rows):
        y = 20 + i * 30
        mx = max(r["nv"], r["stock"])
        for j, (v, col) in enumerate(((r["stock"], STOCK), (r["nv"], NV))):
            w = (right - left) * v / mx
            body.append(f'<rect x="{left}" y="{y + j * 11:.1f}" width="{w:.1f}" height="9" rx="4" fill="{col}"/>')
            body.append(_t(left + w + 4, y + j * 11 + 8, f"{v:.4g} {r['unit']}", 8, "start", col))
        body.append(_t(left - 6, y + 14, r["label"], 9, "end"))
    body.append(_legend([("Stock", STOCK), ("nvdriver", NV)], y=h - 6, x=left))
    return _svg("".join(body), h=h)


CHARTS = [
    ("Stock vs. nvdriver je Messwert", "gruppierte Balken, Stock = 100 %", c_grouped_bars),
    ("Ergebnis der Messwerte", "Donut: besser, gleich (±2 %), schlechter", c_result_donut),
    ("Leistungsprofil", "überlagerte Flächen", c_area_profile),
    ("Leistung in 10-%-Blöcken", "Blocksäulen, gestrichelt = Stock", c_block_columns),
    ("Verlauf über die Messwerte", "Linien mit Punkten", c_marker_lines),
    ("Sortiert nach Abstand zu Stock", "Lollipop-Rampe", c_lollipop_ramp),
    ("Abweichung zu Stock (Prozentpunkte)", "Pfeilsäulen", c_arrow_delta),
    ("Zeit-Messwerte zusammen", "Torte: Stock gegen nvdriver", c_time_pie),
    ("Kategorien", "konzentrische Ringe", c_category_rings),
    ("Spitzen je Messwert", "Dreiecke, grau = Stock", c_peaks),
    ("Gesamtindex", "Torte mit herausgezogenem Stück", c_exploded_index),
    ("Streuung der Stock-Läufe", "Mehrfachlinien, je Stock-Lauf eine Linie", c_run_lines),
    ("Balken mit Trend", "Balken plus laufendes geometrisches Mittel", c_bars_line),
    ("Kategorien im Kreis", "segmentierter Donut", c_category_donut),
    ("Rangfolge der Kategorien", "Pyramide", c_pyramid),
    ("Absolute Werte", "horizontale Balken, je Paar auf den größeren skaliert", c_horizontal_abs),
]


def render_report(nv: dict, stock_runs: list[dict], title: str = "nvrs-perf: nvdriver gegen Stock") -> str | None:
    """The HTML report, or None when no metric was measured on both sides."""
    rows = compare(nv, stock_runs)
    if not rows:
        return None
    idx = geomean([r["pct"] for r in rows])
    cards = []
    for name, sub, fn in CHARTS:
        svg = fn(rows)
        if svg:
            cards.append(f'<div class="card"><h2>{html.escape(name)}</h2><p>{html.escape(sub)}</p>{svg}</div>')
    table = "".join(
        f"<tr><td>{html.escape(r['label'])}</td><td>{r['stock']:.4g} {r['unit']}</td><td>{r['nv']:.4g} {r['unit']}</td>"
        f"<td style='color:{color(r['pct'])};font-weight:bold'>{r['pct']:.1f} %</td>"
        f"<td>{'höher' if r['higher'] else 'niedriger'} ist besser</td><td>{len(r['runs'])}</td></tr>"
        for r in rows)
    dev = html.escape(str(nv.get("device", nv.get("device_name", "?"))))
    return f"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
body{{font-family:"DejaVu Sans",Arial,sans-serif;color:#24292f;margin:24px auto;max-width:1240px;padding:0 12px}}
h1{{font-size:22px;border-bottom:3px solid {NV};padding-bottom:6px}}
.sum{{display:flex;gap:28px;align-items:baseline;margin:8px 0 18px}} .big{{font-size:34px;font-weight:bold;color:{color(idx)}}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(380px,1fr));gap:16px}}
.card{{border:1px solid #e3e6e9;border-radius:8px;padding:10px 12px;break-inside:avoid}}
.card h2{{font-size:14px;margin:0}} .card p{{font-size:11px;color:#57606a;margin:2px 0 6px}}
table{{border-collapse:collapse;margin-top:20px;font-size:12px;width:100%}} th,td{{border:1px solid #d0d7de;padding:4px 8px;text-align:left}}
th{{background:#eef6e0}}
</style></head><body>
<h1>{html.escape(title)}</h1>
<div class="sum"><div><div class="big">{idx:.1f} %</div>Gesamtindex (Stock = 100 %)</div>
<div>GPU: {dev}<br>Messwerte: {len(rows)} · Stock-Läufe: {max(len(r['runs']) for r in rows)} (Median) · nvdriver-Läufe: {nv.get('nv_runs', 1)}{' (Median)' if nv.get('nv_runs', 1) > 1 else ''}</div></div>
<div class="grid">{''.join(cards)}</div>
<table><tr><th>Messwert</th><th>Stock (Median)</th><th>nvdriver</th><th>Leistung</th><th>Richtung</th><th>Stock-Läufe</th></tr>{table}</table>
</body></html>"""
