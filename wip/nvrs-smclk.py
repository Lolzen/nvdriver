#!/usr/bin/env python3
"""nvrs-smclk: the SM clock a kernel really runs at, measured inside the kernel, next to the clock nvidia-smi reports;
idle, under sustained FP16 tensor-core GEMM and under FP32 GEMM (8192^2).

A probe kernel (one thread, compiled at run time with NVRTC) spins a fixed number of SM cycles (clock64) and reads
%globaltimer (ns) before and after: cycles / ns is the clock of the SM it ran on. Under load it runs on a
high-priority stream between the GEMM's blocks. nvdiag 34 samples nvidia-smi every 100 ms alongside.

    python3 nvrs-smclk.py run OUTDIR [SECONDS]          (needs the CUDA venv) -> OUTDIR/smclk.json
    python3 nvrs-smclk.py summary OUTDIR                smclk.json + clocks.csv -> summary.json, prints it
    python3 nvrs-smclk.py --compare STOCK_DIR NVDRIVER_DIR

An effective clock below the reported one means the SMs are slowed without it being reported; the same clock with
fewer TFLOPS means the tensor-core work itself is limited.
"""
import ctypes, glob, importlib.util, json, os, statistics, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
M = 8192
SPIN = 20_000_000  # ~7 ms at 2.7 GHz
SRC = rb'''
extern "C" __global__ void probe(unsigned long long* out, long long spin, int i) {
    unsigned long long g0, g1; unsigned int sm;
    asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(g0));
    long long c0 = clock64(), c1;
    do { c1 = clock64(); } while (c1 - c0 < spin);
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(g1));
    out[3 * i] = c1 - c0; out[3 * i + 1] = g1 - g0; out[3 * i + 2] = sm;
}
'''


def nvrtc():
    names = ["libnvrtc.so.12", "libnvrtc.so"]
    for n in names:
        try:
            return ctypes.CDLL(n)
        except OSError:
            pass
    import torch
    base = Path(torch.__file__).resolve().parent.parent / "nvidia"
    for p in sorted(glob.glob(str(base / "cuda_nvrtc" / "lib" / "libnvrtc.so*"))):
        try:
            return ctypes.CDLL(p)
        except OSError:
            pass
    raise OSError("no libnvrtc found (LD_LIBRARY_PATH or the torch wheel's nvidia/cuda_nvrtc)")


def check(r, what):
    if r != 0:
        raise RuntimeError(f"{what} failed: {r}")


class Probe:
    def __init__(self, torch, n):
        rt = nvrtc()
        prog = ctypes.c_void_p()
        check(rt.nvrtcCreateProgram(ctypes.byref(prog), SRC, b"probe.cu", 0, None, None), "nvrtcCreateProgram")
        major, minor = torch.cuda.get_device_capability(0)
        opts = (ctypes.c_char_p * 1)(f"--gpu-architecture=compute_{major}{minor}".encode())
        r = rt.nvrtcCompileProgram(prog, 1, opts)
        if r != 0:
            sz = ctypes.c_size_t(); rt.nvrtcGetProgramLogSize(prog, ctypes.byref(sz))
            log = ctypes.create_string_buffer(sz.value); rt.nvrtcGetProgramLog(prog, log)
            raise RuntimeError("nvrtc: " + log.value.decode(errors="replace"))
        sz = ctypes.c_size_t(); check(rt.nvrtcGetPTXSize(prog, ctypes.byref(sz)), "nvrtcGetPTXSize")
        ptx = ctypes.create_string_buffer(sz.value); check(rt.nvrtcGetPTX(prog, ptx), "nvrtcGetPTX")
        self.cu = ctypes.CDLL("libcuda.so.1")
        mod, self.fn = ctypes.c_void_p(), ctypes.c_void_p()
        check(self.cu.cuModuleLoadData(ctypes.byref(mod), ptx), "cuModuleLoadData")
        check(self.cu.cuModuleGetFunction(ctypes.byref(self.fn), mod, b"probe"), "cuModuleGetFunction")
        self.buf = torch.zeros(3 * n, dtype=torch.int64, device="cuda")
        self.n, self.i = n, 0
        self.stream = torch.cuda.Stream(priority=-1)  # high priority: the probe goes between the GEMM's blocks
        self.launched = []

    def launch(self):
        if self.i >= self.n:
            return
        out = ctypes.c_uint64(self.buf.data_ptr()); spin = ctypes.c_longlong(SPIN); idx = ctypes.c_int(self.i)
        args = (ctypes.c_void_p * 3)(ctypes.cast(ctypes.byref(out), ctypes.c_void_p),
                                     ctypes.cast(ctypes.byref(spin), ctypes.c_void_p),
                                     ctypes.cast(ctypes.byref(idx), ctypes.c_void_p))
        check(self.cu.cuLaunchKernel(self.fn, 1, 1, 1, 1, 1, 1, 0, ctypes.c_void_p(self.stream.cuda_stream), args, None),
              "cuLaunchKernel")
        self.launched.append(round(time.time(), 3))
        self.i += 1

    def results(self, first):
        v = self.buf.cpu().tolist()
        out = []
        for i in range(first, self.i):
            cyc, ns, sm = v[3 * i: 3 * i + 3]
            if ns > 0:
                out.append({"t": self.launched[i], "mhz": round(cyc / ns * 1000, 1), "sm": sm})
        return out


def run(out: Path, seconds: float):
    import torch
    torch.zeros(1, device="cuda"); torch.cuda.synchronize()
    pr = Probe(torch, 2000)
    phases = []
    # idle: probe alone
    t0, first = time.time(), pr.i
    for _ in range(20):
        pr.launch(); pr.stream.synchronize(); time.sleep(0.05)
    phases.append({"name": "idle", "t0": t0, "t1": time.time(), "probes": pr.results(first), "tflops": None})
    for name, dt in (("fp16_gemm", torch.float16), ("fp32_gemm", torch.float32)):
        time.sleep(3)
        x = torch.randn((M, M), dtype=dt, device="cuda"); y = torch.randn((M, M), dtype=dt, device="cuda")
        for _ in range(3):
            torch.mm(x, y)
        torch.cuda.synchronize()
        first, n, t0 = pr.i, 0, time.time()
        nxt = t0
        while time.time() - t0 < seconds:
            torch.mm(x, y); n += 1
            if time.time() >= nxt:
                pr.launch(); nxt = time.time() + 0.05
            if n % 8 == 0:
                torch.cuda.current_stream().synchronize()  # keep the queue short so probes land inside the load
        torch.cuda.synchronize()
        t1 = time.time()
        phases.append({"name": name, "t0": t0, "t1": t1, "probes": pr.results(first),
                       "tflops": round(n * 2.0 * M ** 3 / (t1 - t0) / 1e12, 2)})
        del x, y; torch.cuda.empty_cache()
    out.mkdir(parents=True, exist_ok=True)
    (out / "smclk.json").write_text(json.dumps({"device": torch.cuda.get_device_name(0), "spin_cycles": SPIN,
                                                "phases": phases}))
    print(json.dumps({p["name"]: (statistics.median(q["mhz"] for q in p["probes"]) if p["probes"] else None,
                                  p["tflops"]) for p in phases}))


def sustain():
    spec = importlib.util.spec_from_file_location("nvrs_sustain", HERE / "nvrs-sustain.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def summary(d: Path):
    s = sustain()  # its nvidia-smi CSV reader: one parser for cases 32 and 34
    data = json.loads((d / "smclk.json").read_text())
    rows = s.samples(d / "clocks.csv")
    ksm, krs = s.col(rows, "clocks.current.sm"), s.col(rows, "clocks_event_reasons")
    out = {}
    for p in data["phases"]:
        mhz = [q["mhz"] for q in p["probes"]]
        inside = [r for r in rows if p["t0"] + 0.3 <= r["_t"] <= p["t1"]]
        rep = [v for v in (s.num(r[ksm]) for r in inside) if v] if ksm else []
        rs = {}
        for r in inside:
            rs[r.get(krs, "?")] = rs.get(r.get(krs, "?"), 0) + 1
        eff = statistics.median(mhz) if mhz else None
        red = statistics.median(rep) if rep else None
        out[p["name"]] = {
            "probes": len(mhz), "effective_mhz_median": eff,
            "effective_mhz_min": min(mhz) if mhz else None, "effective_mhz_max": max(mhz) if mhz else None,
            "reported_mhz_median": red, "effective_over_reported": round(eff / red, 3) if eff and red else None,
            "tflops": p["tflops"],
            "tflops_per_effective_ghz": round(p["tflops"] / (eff / 1000), 2) if p["tflops"] and eff else None,
            "sms_seen": len({q["sm"] for q in p["probes"]}), "reasons": rs,
        }
    (d / "summary.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def compare(a: Path, b: Path):
    s, n = (json.loads((x / "summary.json").read_text()) for x in (a, b))
    keys = ("probes", "effective_mhz_median", "effective_mhz_min", "effective_mhz_max", "reported_mhz_median",
            "effective_over_reported", "tflops", "tflops_per_effective_ghz", "sms_seen", "reasons")
    for ph in s:
        print(f"\n## {ph}\n| Wert | Stock | nvdriver |\n|---|---|---|")
        for k in keys:
            print(f"| {k} | {s[ph].get(k)} | {n.get(ph, {}).get(k)} |")


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) in (2, 3) and a[0] == "run":
        run(Path(a[1]), float(a[2]) if len(a) == 3 else 10.0)
    elif len(a) == 2 and a[0] == "summary":
        summary(Path(a[1]))
    elif len(a) == 3 and a[0] == "--compare":
        compare(Path(a[1]), Path(a[2]))
    else:
        sys.exit(__doc__)
