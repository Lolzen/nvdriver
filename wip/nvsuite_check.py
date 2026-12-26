#!/usr/bin/env python3
"""Verdicts for wip/nvsuite.py: each function reads what a test wrote and returns (VERDICT, text).

VERDICT is PASS, FAIL, SKIP or INFO (INFO = recorded, not counted: a known gap of the build, not a regression).
Also usable by hand: python3 nvsuite_check.py <name> FILE... prints "VERDICT text". Branch wip-tools only.
"""
import json
import os
import re
import sys
import zipfile


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return None


def cuda(*files):
    """cuda_basic.py outputs: every status 0 and roundtrip_match True."""
    bad = []
    for p in files:
        t = read(p)
        name = os.path.basename(p)
        if t is None:
            bad.append(f"{name}: fehlt")
            continue
        nonzero = [f"{n}={s}" for n, s in re.findall(r"^(cu\w+): (-?\d+)$", t, re.M) if s != "0"]
        if nonzero or "roundtrip_match True" not in t:
            bad.append(f"{name}: {' '.join(nonzero) or 'kein roundtrip_match True'}")
    if bad:
        return "FAIL", f"{len(bad)} von {len(files)}: " + "; ".join(bad[:4])
    return "PASS", f"{len(files)} Läufe, alle Status 0, Daten zurück gleich"


def mm(path):
    """uvm_mm_check.py: PASS, or INFO when the build has no VA-space mm (HMM not in it)."""
    t = read(path)
    if t is None:
        return "FAIL", "keine Ausgabe"
    if "RESULT PASS" in t:
        return "PASS", "UVM_MM_INITIALIZE wie Stock"
    if re.search(r"UVM_MM_INITIALIZE binds.*: 0x10006 ", t):
        return "INFO", "UVM_MM_INITIALIZE = WARN_NOTHING_TO_DO: Build ohne VA-Space-mm (HMM H1-H4 nicht drin)"
    m = re.search(r"^RESULT (.*)$", t, re.M)
    return "FAIL", m.group(1) if m else "kein RESULT"


def fb_reference(path):
    """probe_fb_stats.py output under stock: INFO (kept as the release's reference) when it carries the heap CUDA
    reports (NV2080_CTRL_FB_INFO_INDEX 0x9, KiB), FAIL otherwise."""
    try:
        with open(path) as f:
            got = json.load(f)
    except (OSError, ValueError) as e:
        return "FAIL", f"fb-stats nicht lesbar: {e}"
    heap = (got.get("fb_info_kib") or {}).get("0x9")
    if heap is None:
        return "FAIL", f"kein Heap (fb_info_status {got.get('fb_info_status')})"
    return "INFO", f"Stock-Heap {heap * 1024} Bytes"


def result(path):
    """A helper's last "RESULT ..." line: PASS/MATCH -> PASS, SKIP -> SKIP, anything else -> FAIL."""
    t = read(path)
    if t is None:
        return "FAIL", "keine Ausgabe"
    lines = re.findall(r"^RESULT\s+(.*)$", t, re.M)
    if not lines:
        return "FAIL", "kein RESULT"
    r = lines[-1].strip()
    if r.startswith(("PASS", "MATCH")):
        return "PASS", r
    if r.startswith("SKIP"):
        return "SKIP", r
    fails = [line for line in t.splitlines() if line.startswith("FAIL")]
    return "FAIL", r + ("; " + "; ".join(fails[:3]) if fails else "")


def glx(path):
    """glxinfo -B: NVIDIA renderer with direct rendering."""
    t = read(path) or ""
    ren = re.search(r"OpenGL renderer string: (.*)", t)
    direct = "direct rendering: Yes" in t
    if ren and "NVIDIA" in ren.group(1) and direct:
        ver = re.search(r"OpenGL version string: (.*)", t)
        return "PASS", f"{ren.group(1)}, {ver.group(1) if ver else '?'}"
    return "FAIL", f"Renderer {ren.group(1) if ren else 'fehlt'}, direct rendering {'ja' if direct else 'nein'}"


def vulkan(path):
    """vulkaninfo: an NVIDIA device."""
    t = read(path) or ""
    devs = [d.strip() for d in re.findall(r"deviceName\s*=\s*(.*)", t)]
    nv = [d for d in devs if "NVIDIA" in d]
    if nv:
        drv = re.search(r"driverInfo\s*=\s*(.*)", t)
        return "PASS", f"{nv[0]}, {drv.group(1).strip() if drv else '?'}"
    return "FAIL", f"kein NVIDIA-Gerät ({', '.join(devs) or 'keine Geräte'})"


GEOM = re.compile(r"^(\S+) connected (?:primary )?(\d+)x(\d+)\+(\d+)\+(\d+)")


def active(xrandr_text):
    """[(name, w, h, x, y, rate)] of the outputs with a mode, from plain `xrandr` output (rate None if no '*')."""
    res, cur = [], None
    for line in (xrandr_text or "").splitlines():
        m = GEOM.match(line)
        if m:
            cur = [m.group(1), *m.group(2, 3, 4, 5), None]
            res.append(cur)
        elif not line.startswith(" "):
            cur = None
        elif cur is not None and cur[5] is None:
            r = re.search(r"(\d+\.\d+)\*", line)
            if r:
                cur[5] = r.group(1)
    return [tuple(x) for x in res]


def outputs(xr, conns):
    """Every DRM connector that is connected is an active X output with a current mode."""
    xt, ct = read(xr), read(conns)
    if xt is None or ct is None:
        return "FAIL", "xrandr oder Connector-Liste fehlt"
    drm = re.findall(r"^(\S+) status=connected", ct, re.M)
    act = active(xt)
    text = f"DRM verbunden {len(drm)}, X aktiv {len(act)}: " + ", ".join(f"{a[0]} {a[1]}x{a[2]}@{a[5]}" for a in act)
    ok = drm and len(act) == len(drm) and all(a[5] for a in act)
    return ("PASS" if ok else "FAIL"), text


def same_geom(before, after):
    """The active outputs and their geometry are the same as before."""
    b, a = active(read(before)), active(read(after))

    def key(x):
        return sorted(o[:5] for o in x)

    if b and key(b) == key(a) and all(o[5] for o in a):
        return "PASS", f"{len(a)} Ausgänge aktiv, Lage und Auflösung wie vorher"
    return "FAIL", f"vorher {[o[0] for o in b]}, nachher {[(o[0], o[1] + 'x' + o[2], o[5]) for o in a]}"


def _fps(path):
    v = [float(x) for x in re.findall(r"= ([0-9.]+) FPS", read(path) or "")]
    return v[1:] or v  # the first 5 s include the start


def _median(v):
    v = sorted(v)
    return v[len(v) // 2] if v else 0.0


def vsync(vs, nvs, xr):
    """glxgears: with vsync the refresh rate of an active output (3 %), without vsync more than twice that."""
    v, n = _fps(vs), _fps(nvs)
    rates = sorted({float(a[5]) for a in active(read(xr)) if a[5]})
    if not v or not n:
        return "FAIL", f"keine FPS-Zeilen (vsync {len(v)}, ohne {len(n)})"
    mv, mn = _median(v), _median(n)
    hit = [r for r in rates if abs(mv - r) <= 0.03 * r]
    text = f"vsync {mv:.1f} FPS (Bildraten {', '.join(f'{r:g}' for r in rates) or '?'}), ohne vsync {mn:.0f} FPS"
    return ("PASS" if hit and mn > 2 * mv else "FAIL"), text


def vsync_only(vs, xr):
    """glxgears with vsync only (after DPMS or a re-enable): vblank events still arrive at the refresh rate."""
    v = _fps(vs)
    rates = sorted({float(a[5]) for a in active(read(xr)) if a[5]})
    if not v:
        return "FAIL", "keine FPS-Zeilen"
    mv = _median(v)
    hit = [r for r in rates if abs(mv - r) <= 0.03 * r]
    return ("PASS" if hit else "FAIL"), f"vsync {mv:.1f} FPS (Bildraten {', '.join(f'{r:g}' for r in rates) or '?'})"


HWMON_NEED = ("temp1_input", "power1_average", "gpc_clock_mhz", "mem_clock_mhz", "pstate")


def hwmon(path):
    """hwmon reads: temperature, power, clocks and P-state plausible in every read."""
    rows = [dict(re.findall(r"(\w+)=(\S+)", line)) for line in (read(path) or "").splitlines()]
    rows = [r for r in rows if r]
    if not rows:
        return "FAIL", "keine Lesungen"
    errs, absent = [], set()
    for i, r in enumerate(rows, 1):
        for k in HWMON_NEED:
            v = r.get(k, "ERR")
            ok = v != "ERR"
            if ok and k == "temp1_input":
                ok = 15000 <= int(v) <= 100000
            elif ok and k == "power1_average":
                cap = r.get("power1_cap", "ERR")
                ok = 0 < int(v) <= (int(cap) if cap != "ERR" else 10**12)
            elif ok and k.endswith("clock_mhz"):
                ok = int(v) > 0
            elif ok and k == "pstate":
                ok = re.fullmatch(r"P\d+", v) is not None
            if not ok:
                errs.append(f"#{i} {k}={v}")
        absent |= {k for k, v in r.items() if v == "ERR" and k not in HWMON_NEED}
    last = rows[-1]
    temp = last.get("temp1_input", "ERR")
    text = (f"{len(rows)} Lesungen, zuletzt {int(temp) / 1000 if temp != 'ERR' else '?'} °C, "
            f"{last.get('power1_average', '?')} µW, GPC {last.get('gpc_clock_mhz', '?')} MHz, {last.get('pstate', '?')}")
    if absent:
        text += f"; ohne Wert (bekannt): {', '.join(sorted(absent))}"
    return ("FAIL", "; ".join(errs[:6]) + " | " + text) if errs else ("PASS", text)


def dpms(path):
    """xset q after "force on": the monitors are on."""
    m = re.search(r"Monitor is (\w+)", read(path) or "")
    return ("PASS" if m and m.group(1) == "On" else "FAIL"), f"Monitor is {m.group(1) if m else '?'}"


def screen():
    """Root window of $DISPLAY (XAUTHORITY from the environment) not completely black, read over Xlib with ctypes
    (no xwd needed); every 7th pixel in both directions (odd, so a dither pattern cannot hide). Nothing of the picture is written anywhere."""
    import ctypes
    import ctypes.util
    x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
    x.XDefaultScreen.argtypes = [ctypes.c_void_p]
    x.XRootWindow.restype, x.XRootWindow.argtypes = ctypes.c_ulong, [ctypes.c_void_p, ctypes.c_int]
    x.XDisplayWidth.argtypes = x.XDisplayHeight.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x.XGetImage.restype = ctypes.c_void_p
    x.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
                            ctypes.c_ulong, ctypes.c_int]
    x.XGetPixel.restype, x.XGetPixel.argtypes = ctypes.c_ulong, [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    x.XDestroyImage.argtypes = [ctypes.c_void_p]
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]
    dpy = x.XOpenDisplay(None)
    if not dpy:
        return "FAIL", "X-Display nicht erreichbar"
    try:
        scr = x.XDefaultScreen(dpy)
        w, h = x.XDisplayWidth(dpy, scr), x.XDisplayHeight(dpy, scr)
        img = x.XGetImage(dpy, x.XRootWindow(dpy, scr), 0, 0, w, h, ctypes.c_ulong(-1).value, 2)  # AllPlanes, ZPixmap
        if not img:
            return "FAIL", f"XGetImage {w}x{h} gescheitert"
        lit = total = 0
        for yy in range(0, h, 7):
            for xx in range(0, w, 7):
                total += 1
                lit += (x.XGetPixel(img, xx, yy) & 0xFFFFFF) != 0
        x.XDestroyImage(img)
    finally:
        x.XCloseDisplay(dpy)
    return ("PASS" if lit else "FAIL"), f"{w}x{h}, {100.0 * lit / max(total, 1):.1f} % der Stichprobe nicht schwarz"


def gl_errors(*files):
    """sddm/greeter/Xorg logs without the GL failures of the 2026-12-17 black greeter."""
    hits, seen = [], 0
    for p in files:
        t = read(p)
        if t is None:
            continue
        seen += 1
        for line in t.splitlines():
            if re.search(r"BadAlloc|X_GLXMakeCurrent|GLXBadContext|failed to create .*context", line, re.I):
                hits.append(f"{os.path.basename(p)}: {line.strip()[:120]}")
    if hits:
        return "FAIL", "; ".join(hits[:3])
    return ("PASS" if seen else "SKIP"), f"{seen} Logs ohne BadAlloc/GLXMakeCurrent"


KCHAN_BAD = ("build failed", "push not completed", "client free not confirmed", "TLB invalidate after free failed",
             "not on this GPU")


def kchan(path):
    """v3-7a kernel log of one load: the kernel channel came up (init push errno 0; the rpc/built lines are checked
    when the build logs them), nothing of its failure lines, the replayable buffer registered."""
    t = read(path) or ""
    lines = [line for line in t.splitlines() if "uvm kchan:" in line or "uvm r620:" in line]
    push = re.findall(r"uvm kchan: init push \(errno, ce class, payload\) (\S+) (\S+) (\S+)", t)
    rpcs = re.findall(r"uvm kchan: rpc \(step, object or cmd, status, errno\) (\S+) (\S+) (\S+) (\S+)", t)
    bad = [line.strip()[:120] for line in lines if any(b in line for b in KCHAN_BAD)]
    bad += [f"rpc {' '.join(r)}" for r in rpcs if r[2] != "0" or r[3] != "0"]
    bad += [f"init push errno {p[0]}" for p in push if p[0] != "0"]
    up = bool(push) or "uvm kchan: built" in t
    reg = "replayable buffer registered" in t
    cancelled = len(re.findall(r"uvm r620: fault cancelled", t))
    text = (f"Kanal {'aufgebaut' if up else 'NICHT aufgebaut'} (init push {len(push)}, rpc {len(rpcs)}), "
            f"Fault-Puffer {'registriert' if reg else 'NICHT registriert'}, {cancelled} Faults abgebrochen")
    if up and reg and not bad:
        return "PASS", text
    return "FAIL", text + ("; " + "; ".join(bad[:3]) if bad else "")


BAD_KLOG = re.compile(r"Oops|BUG:|WARNING:|Call Trace|lost RPCs|general protection|kernel NULL pointer|"
                      r"soft lockup|blocked for more than")


KLOG_KEEP = re.compile(r"nvidia|NVRM|nvrs|nvsuite|\[drm\]|Xid|Oops|BUG:|WARNING:|Call Trace")


def trim_klog(path):
    """The kernel log of the run only: from the "nvsuite start" marker on; before it only the driver lines (the
    boot log names every device of the machine, with serial numbers)."""
    t = read(path)
    if t is None:
        return
    lines = t.splitlines()
    start = next((i for i, line in enumerate(lines) if "nvsuite start" in line), 0)
    pre = [line for line in lines[:start] if KLOG_KEEP.search(line)]
    with open(path, "w") as f:
        if pre:
            f.write("# vor dem Start der Suite, nur Treiberzeilen\n" + "\n".join(pre) + "\n# Start der Suite\n")
        f.write("\n".join(lines[start:]) + "\n")


def klog(path):
    """From the start marker on: no Oops/BUG/WARNING/Call Trace/lost RPCs; Xid only between the xid-allowed markers."""
    t = read(path)
    if t is None:
        return "FAIL", "kein Kernel-Log"
    cut = t.find("nvsuite start")
    if cut >= 0:
        t = t[t.rfind("\n", 0, cut) + 1:]
    allowed, bad, xid_out, xid_in = False, [], [], 0
    for line in t.splitlines():
        if "nvsuite xid-allowed-begin" in line:
            allowed = True
        elif "nvsuite xid-allowed-end" in line:
            allowed = False
        if BAD_KLOG.search(line):
            bad.append(line.strip()[:140])
        if "Xid" in line:
            if allowed:
                xid_in += 1
            else:
                xid_out.append(line.strip()[:140])
    text = f"{len(bad)} Fehlerzeilen, Xid außerhalb der Fault-Tests {len(xid_out)}, in den Fault-Tests {xid_in}"
    return ("FAIL", text + " | " + "; ".join((bad + xid_out)[:3])) if bad or xid_out else ("PASS", text)


def make_zip(src, dst):
    src = os.path.abspath(src)
    top = os.path.basename(src)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(src):
            dirs.sort()
            for name in sorted(files):
                p = os.path.join(root, name)
                if not os.path.islink(p):
                    z.write(p, os.path.join(top, os.path.relpath(p, src)))


CHECKS = {f.__name__: f for f in (cuda, mm, result, glx, vulkan, outputs, same_geom, vsync, vsync_only, hwmon, dpms,
                                  screen, gl_errors, kchan, klog)}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CHECKS:
        print("Aufruf: nvsuite_check.py <" + "|".join(CHECKS) + "> FILE...")
        sys.exit(2)
    v, text = CHECKS[sys.argv[1]](*sys.argv[2:])
    print(f"{v} {text}")
