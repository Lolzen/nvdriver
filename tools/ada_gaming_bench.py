#!/usr/bin/env python3
"""Track A2 gaming numbers: the same benchmarks on the stock driver and on nvidia_rs, and their comparison.

    python3 tools/ada_gaming_bench.py run --label stock-615 --out ~/nvdriver-baseline/gaming/stock-615
    python3 tools/ada_gaming_bench.py run --label rs-580 --out ~/nvdriver-baseline/gaming/rs-580   (in MODE=session)
    python3 tools/ada_gaming_bench.py soak --minutes 60 --out DIR      (sustained load, then the kernel log's Xids)
    python3 tools/ada_gaming_bench.py mangohud LOG.csv [LOG.csv ...]    (FPS and frame-time summary of game logs)
    python3 tools/ada_gaming_bench.py compare STOCK_DIR RS_DIR          (side by side, with the relative change)

`run` executes whichever of these are installed, each windowed on the current X display, each under its own
timeout, and records the score or FPS, the full output and the GL/Vulkan renderer strings:
- glmark2 (OpenGL), its overall score;
- vkmark (Vulkan), its overall score;
- Xonotic's `-benchmark` timedemo (OpenGL), the FPS it prints (`XONOTIC_DEMO`, default demos/the-big-keybench).
Steam/Proton games are measured with MangoHud (`MANGOHUD=1 MANGOHUD_CONFIG=output_folder=DIR,autostart_log=5,
log_duration=60 %command%` as the game's launch option) and summarised with `mangohud`; put the CSVs into the run's
directory under mangohud/ and `compare` includes them.

The machine's stock driver is whatever is installed (615.71.09 on the RTX 4090 machine), not 580: the label names
it. Results: DIR/bench.json, the outputs beside it. It only reads what the benchmarks print; it changes nothing.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import time


def sh(cmd, timeout, out: Path):
    """Runs `cmd`, its output into `out`; (exit status, text). A timeout is status 124."""
    t0 = time.monotonic()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        text, rc = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        text = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        rc = 124
    out.write_text(text)
    return rc, text, round(time.monotonic() - t0, 1)


def renderer_info(out: Path) -> dict:
    info = {}
    if shutil.which("glxinfo"):
        _, t, _ = sh(["glxinfo", "-B"], 30, out / "glxinfo.txt")
        for key in ("OpenGL renderer string", "OpenGL version string", "OpenGL vendor string"):
            m = re.search(rf"{key}:\s*(.+)", t)
            if m:
                info[key] = m.group(1).strip()
    if shutil.which("vulkaninfo"):
        _, t, _ = sh(["vulkaninfo", "--summary"], 30, out / "vulkaninfo.txt")
        m = re.search(r"deviceName\s*=\s*(.+)", t)
        d = re.search(r"driverInfo\s*=\s*(.+)", t)
        if m:
            info["vulkan device"] = m.group(1).strip()
        if d:
            info["vulkan driver"] = d.group(1).strip()
    for p in ("/proc/driver/nvidia/version", "/proc/driver/nvidia_rs/version"):
        try:
            info.setdefault("kernel driver", Path(p).read_text().splitlines()[0].strip())
        except OSError:
            pass
    return info


def bench_glmark2(out: Path):
    if not shutil.which("glmark2"):
        return None
    rc, t, secs = sh(["glmark2", "--size", "1920x1080"], 900, out / "glmark2.txt")
    m = re.search(r"glmark2 Score:\s*(\d+)", t)
    return {"rc": rc, "seconds": secs, "score": int(m.group(1)) if m else None}


def bench_vkmark(out: Path):
    if not shutil.which("vkmark"):
        return None
    rc, t, secs = sh(["vkmark", "--size", "1920x1080"], 900, out / "vkmark.txt")
    m = re.search(r"vkmark Score:\s*(\d+)", t)
    return {"rc": rc, "seconds": secs, "score": int(m.group(1)) if m else None}


def bench_xonotic(out: Path):
    exe = shutil.which("xonotic-glx") or shutil.which("xonotic-sdl") or shutil.which("xonotic")
    if not exe:
        return None
    demo = os.environ.get("XONOTIC_DEMO", "demos/the-big-keybench")
    rc, t, secs = sh([exe, "-benchmark", demo, "+vid_fullscreen", "0", "+vid_width", "1920", "+vid_height", "1080"],
                     900, out / "xonotic.txt")
    # darkplaces prints "N frames S seconds F fps, one-second fps min/avg/max: ..."
    m = re.search(r"(\d+) frames\s+([\d.]+) seconds\s+([\d.]+) fps", t)
    mm = re.search(r"one-second fps min/avg/max:\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)", t)
    r = {"rc": rc, "seconds": secs, "demo": demo, "fps": float(m.group(3)) if m else None}
    if mm:
        r.update({"fps_min": float(mm.group(1)), "fps_max": float(mm.group(3))})
    return r


def cmd_run(args) -> int:
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    if not os.environ.get("DISPLAY"):
        sys.exit("no DISPLAY: run this inside the X session")
    result = {"label": args.label, "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "renderer": renderer_info(out),
              "benchmarks": {}}
    for name, fn in (("glmark2", bench_glmark2), ("vkmark", bench_vkmark), ("xonotic", bench_xonotic)):
        print(f"== {name}", flush=True)
        r = fn(out)
        result["benchmarks"][name] = r if r is not None else "not installed"
        print(f"   {r}", flush=True)
    (out / "bench.json").write_text(json.dumps(result, indent=1) + "\n")
    print(f"results: {out / 'bench.json'}")
    return 0


def xid_lines() -> list:
    try:
        t = subprocess.run(["dmesg"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ["(dmesg not readable)"]
    return [line for line in t.splitlines() if re.search(r"\bXid\b|rc_recover|robust channel", line, re.I)]


def cmd_soak(args) -> int:
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    tools = [t for t in (["glmark2", "--run-forever"], ["vkmark", "--run-forever"]) if shutil.which(t[0])]
    if not tools:
        sys.exit("neither glmark2 nor vkmark is installed")
    before = xid_lines()
    end = time.monotonic() + args.minutes * 60
    rounds, failed = 0, []
    while time.monotonic() < end:
        for t in tools:
            left = max(1, int(end - time.monotonic()))
            # --run-forever until the time slice ends: a timeout (124) is the normal end of a slice
            rc, _, _ = sh(t, min(left, 600), out / f"soak-{t[0]}-{rounds}.txt")
            if rc not in (0, 124):
                failed.append({"tool": t[0], "round": rounds, "rc": rc})
            if time.monotonic() >= end:
                break
        rounds += 1
    after = xid_lines()
    new = [x for x in after if x not in before]
    result = {"minutes": args.minutes, "rounds": rounds, "failed": failed, "new_xid_lines": new,
              "passed": not failed and not new}
    (out / "soak.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))
    return 0 if result["passed"] else 1


def summarize_mangohud(path: Path) -> dict:
    """FPS and frame times of one MangoHud CSV log (the header row is the one naming fps and frametime)."""
    rows = list(csv.reader(path.read_text(errors="replace").splitlines()))
    head = next((i for i, r in enumerate(rows) if "fps" in r and "frametime" in r), None)
    if head is None:
        return {"file": path.name, "error": "no fps/frametime header"}
    cols = rows[head]
    fi, ti = cols.index("fps"), cols.index("frametime")
    fps, ft = [], []
    for r in rows[head + 1:]:
        try:
            fps.append(float(r[fi]))
            ft.append(float(r[ti]))
        except (ValueError, IndexError):
            continue
    if not ft:
        return {"file": path.name, "error": "no samples"}
    ft_sorted = sorted(ft)
    p99 = ft_sorted[min(len(ft_sorted) - 1, int(0.99 * len(ft_sorted)))]
    low1 = sorted(fps)[: max(1, len(fps) // 100)]
    return {"file": path.name, "samples": len(ft), "fps_avg": round(statistics.fmean(fps), 1),
            "fps_1pct_low": round(statistics.fmean(low1), 1), "frametime_avg_ms": round(statistics.fmean(ft), 2),
            "frametime_p99_ms": round(p99, 2), "frametime_max_ms": round(max(ft), 2)}


def cmd_mangohud(args) -> int:
    print(json.dumps([summarize_mangohud(Path(p)) for p in args.logs], indent=1))
    return 0


def load_dir(d: Path) -> dict:
    data = json.loads((d / "bench.json").read_text()) if (d / "bench.json").is_file() else {"benchmarks": {}}
    data["mangohud"] = {p.name: summarize_mangohud(p) for p in sorted((d / "mangohud").glob("*.csv"))} \
        if (d / "mangohud").is_dir() else {}
    return data


def cmd_compare(args) -> int:
    a, b = load_dir(Path(args.stock).expanduser()), load_dir(Path(args.rs).expanduser())
    print(f"{'measure':40} {a.get('label', 'A'):>14} {b.get('label', 'B'):>14} {'change':>9}")

    def line(name, x, y):
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and x:
            print(f"{name:40} {x:>14} {y:>14} {100.0 * (y - x) / x:>+8.1f}%")
        else:
            print(f"{name:40} {str(x):>14} {str(y):>14}")
    for bench in sorted(set(a["benchmarks"]) | set(b["benchmarks"])):
        ra, rb = a["benchmarks"].get(bench), b["benchmarks"].get(bench)
        key = "fps" if bench == "xonotic" else "score"
        line(f"{bench} {key}", ra.get(key) if isinstance(ra, dict) else ra, rb.get(key) if isinstance(rb, dict) else rb)
    for log in sorted(set(a["mangohud"]) | set(b["mangohud"])):
        ma, mb = a["mangohud"].get(log, {}), b["mangohud"].get(log, {})
        for k in ("fps_avg", "fps_1pct_low", "frametime_p99_ms"):
            line(f"{log} {k}", ma.get(k), mb.get(k))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--label", required=True)
    r.add_argument("--out", required=True)
    s = sub.add_parser("soak")
    s.add_argument("--minutes", type=int, default=60)
    s.add_argument("--out", required=True)
    m = sub.add_parser("mangohud")
    m.add_argument("logs", nargs="+")
    c = sub.add_parser("compare")
    c.add_argument("stock")
    c.add_argument("rs")
    args = ap.parse_args()
    return {"run": cmd_run, "soak": cmd_soak, "mangohud": cmd_mangohud, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
