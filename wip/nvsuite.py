#!/usr/bin/env python3
"""nvsuite: the common card tests in one command, without any input; ends with one line naming a dated .zip.

    sudo python3 /home/gee/nvdriver/wip/nvsuite.py [AUSWAHL...] [--with suspend] [--loaded] [--list] [--dry-run]
    (alias nvsuite in wip/aliases passes the desktop's DISPLAY/XAUTHORITY)

Each test declares what it needs instead of following a fixed case script:
  env     any      runs wherever the suite is (console or desktop), needs no X server
          x        an X server on the GPU: the desktop the suite was started from, else its own Xorg on :1
          xown     its own Xorg on :1 (changes outputs, so never on the user's desktop): sddm is stopped
          greeter  sddm running on the freshly loaded module (the login screen is the object of the test)
          nox      no X server at all (sddm stopped)
  params  nvidia_rs load parameters the test needs (e.g. uvm_kchan=Y uvm_r620_faults=2); tests without params run
          on the default load. The planner groups tests by their parameter set and reloads Stage 1 once per set
          (tools/reload_stage1.sh), the default set first; at the end the default load and sddm are restored.
  tools   programs the test needs; a missing one makes the test SKIP.
A parameter the build does not have (modinfo) makes its tests SKIP. Under the stock driver nothing is reloaded: tests
run as the comparison where that makes sense (stock=True), the others SKIP.

AUSWAHL: test names or prefixes (cuda, display, uvm.faults, ...); default all except opt-in tests (suspend).
--loaded tests the loaded module as it is (no reload; tests that need other parameters SKIP).
Started from a desktop terminal, a plan that reloads or stops sddm detaches itself (the desktop goes away and comes
back with the login screen). It then waits for the next desktop login and shows the result as a notification that
stays until closed; the first terminal after the login prints it once as well (wip/aliases), and
/home/gee/nvrs-suite-letztes.txt keeps it.
Between tests: a task in D state or a new Oops/warning taint stops everything that would open the GPU again.
Results: /home/gee/nvrs-suite/<datum>/ (suite.log, results.txt, summary.txt, one folder per test, dmesg.txt), masked
(GPU UUIDs, MAC addresses, host name, home path) and packed into /home/gee/<stem>.zip, the verdict as /home/gee/<stem>.json
(stem = nvrs-suite-<datum>-<release>-<build-id>-<commit>). The user uploads the zip to the session, which commits
it to the branch `evidence` (evidence/<arch>/<stem>.json, fulllogs/<stem>.zip); with --publish the suite commits
and pushes itself (worktree ~/nvdriver-evidence, needs GitHub credentials).
Expectations per driver release (profile): a run under the stock driver of a release keeps its results as that
release's reference (~/nvdriver-baseline/nvsuite-stock/<release>/: results.json, reference-fb-stats.json). A later
nvdriver run that presents the same release (/proc/driver/nvidia/version) is held against it: a FAIL that the stock
run of that release had as well is recorded as INFO ("wie Stock"), not counted; system.* is never relaxed. fb.heap
compares only with the stock FB split of the same release (else the trial's reference when its REF_DRIVER is that
release, else SKIP). Without a stock run of the release, suite.expect says so and every verdict stands as it is.
Branch wip-tools only, never upstream.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nvsuite_check as chk  # noqa: E402

NVR = "/home/gee/nvdriver"
WIP = f"{NVR}/wip"
LIB = f"{WIP}/nvlib.sh"
USER = "gee"
HOME = "/home/gee"
PCI = os.environ.get("NV_SUITE_PCI", "0000:0d:00.0")
CUDA_BASIC = f"{NVR}/tools/ioctl_capture/cuda_basic.py"
VIDEO = f"{HOME}/nvrs-test.mp4"
EVID = f"{HOME}/nvdriver-evidence"  # worktree of the branch `evidence` (fork Lolzen/nvdriver)
EVID_URL = "https://github.com/Lolzen/nvdriver.git"  # pushed by URL: a remote with an old spelling gets "moved" notes
OWN_DISPLAY = ":1"
ENV_ORDER = {"greeter": 0, "any": 1, "x": 2, "xown": 3, "nox": 4}
TAINT_STOP = 0x80 | 0x200 | 0x4000  # D (oops), W (warning), L (soft lockup)
STOCK_REF = f"{HOME}/nvdriver-baseline/nvsuite-stock"  # <release>/results.json, <release>/reference-fb-stats.json
TRIAL_PREP = f"{HOME}/nvdriver-baseline/nvrs-ada"  # tools/ada_single_gpu_trial.sh prepare (config: REF_DRIVER=)
NEVER_RELAXED = ("system.", "suite")  # verdicts a stock failure never turns into INFO


# --------------------------------------------------------------------------------------------------------------------
# Test registry


class Test:
    def __init__(self, fn, name, env, params, tools, opt_in, stock):
        self.fn, self.name, self.env, self.params = fn, name, env, dict(params or {})
        self.tools, self.opt_in, self.stock = tuple(tools), opt_in, stock
        self.doc = (fn.__doc__ or "").strip().splitlines()[0]


TESTS = []


def test(name, env="any", params=None, tools=(), opt_in=False, stock=True):
    def deco(fn):
        TESTS.append(Test(fn, name, env, params, tools, opt_in, stock))
        return fn
    return deco


# --------------------------------------------------------------------------------------------------------------------
# Runner context


class Abort(Exception):
    pass


class Suite:
    def __init__(self, out, args):
        self.out, self.args = out, args
        self.log = open(os.path.join(out, "suite.log"), "a", buffering=1)
        self.results = []
        self.aborted = None
        self.own_x = None
        self.desk = None  # (DISPLAY, XAUTHORITY) of the desktop the suite was started from, while it lives
        self.greeter = None  # (DISPLAY, XAUTHORITY) of sddm's X server
        self.fresh_greeter = False  # sddm was (re)started on the current load and nobody logged in since
        self.greeter_marks = {}  # log sizes when sddm was last started for a fresh greeter (greeter_logs)
        self.reloaded = False
        self.current = None  # (test, params of the load, env) while a test runs
        self.loads = []
        self.started = datetime.datetime.now().astimezone()
        self.dmesg = None
        self.final_line = ""
        self.taint0 = self.taint()
        self.dm_was_running = self.dm_running()

    # ---- output
    def say(self, text):
        line = f"{time.strftime('%H:%M:%S')} {text}"
        print(line, flush=True)
        self.log.write(line + "\n")

    def res(self, tid, verdict, text=""):
        t, params, env = self.current or (None, None, None)
        self.results.append({"id": tid, "verdict": verdict, "text": text, "test": t, "load_params": params,
                             "env": env, "time": time.strftime("%H:%M:%S")})
        self.say(f"  {verdict:<5} {tid}: {text}")
        with open(os.path.join(self.out, "results.txt"), "a") as f:
            f.write(f"{tid:<26} {verdict:<5} {text}\n")

    def kmsg(self, text):
        try:
            with open("/dev/kmsg", "w") as f:
                f.write(f"nvsuite {text}\n")
        except OSError:
            pass

    # ---- processes
    def run(self, cmd, out=None, timeout=60, user=True, display=None, env=None, append=False):
        """Runs cmd (list), stdout+stderr to out (a path) or the suite log; returns the exit status (124 = timeout)."""
        full = list(cmd)
        envs = dict(env or {})
        if display:
            envs.update({"DISPLAY": display[0], "XAUTHORITY": display[1] or ""})
        if user:
            envs.setdefault("XDG_RUNTIME_DIR", self.xdg())
            full = ["sudo", "-H", "-u", USER, "env"] + [f"{k}={v}" for k, v in envs.items()] + full
        elif envs:
            full = ["env"] + [f"{k}={v}" for k, v in envs.items()] + full
        fh = open(out, "a" if append else "w") if out else self.log
        try:
            return subprocess.run(full, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            fh.write(f"\n[nvsuite: Zeitlimit {timeout} s]\n")
            return 124
        except OSError as e:
            fh.write(f"\n[nvsuite: {e}]\n")
            return 127
        finally:
            if out:
                fh.close()

    def capture(self, cmd, timeout=30):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL).stdout
        except (subprocess.TimeoutExpired, OSError):
            return ""

    def lib(self, fn, *args, out=None, user=False, display=None, timeout=60):
        """A function of wip/nvlib.sh (shared with nvdiag.sh)."""
        return self.run(["bash", "-c", '. "$0"; "$@"', LIB, fn, *args], out=out, user=user, display=display,
                        timeout=timeout)

    def xdg(self):
        d = f"/tmp/nvsuite-xdg-{USER}"
        if not os.path.isdir(d):
            os.makedirs(d, mode=0o700, exist_ok=True)
            shutil.chown(d, USER, USER)
        return d

    def tdir(self, name):
        d = os.path.join(self.out, name)
        os.makedirs(d, exist_ok=True)
        shutil.chown(d, USER, USER)
        return d

    # ---- state
    @staticmethod
    def driver():
        if os.path.isdir("/sys/module/nvidia_rs"):
            return "nvdriver"
        return "stock" if os.path.isdir("/sys/module/nvidia") else "none"

    @staticmethod
    def release():
        """The release the loaded driver presents (/proc/driver/nvidia/version), e.g. 615.71.09; None without one."""
        m = re.search(r"\s(\d+\.\d+\.\d+)\s", Suite.read1("/proc/driver/nvidia/version"))
        return m.group(1) if m else None

    @staticmethod
    def taint():
        try:
            return int(open("/proc/sys/kernel/tainted").read().split()[0])
        except (OSError, ValueError, IndexError):
            return 0

    def stuck(self):
        return self.capture(["bash", "-c", '. "$0"; nv_stuck', LIB]).strip()

    def health(self, where):
        """Stops the suite (Abort) on a task in D state or a new oops/warning taint."""
        st = self.stuck()
        new = self.taint() & ~self.taint0 & TAINT_STOP
        if st or new:
            why = (f"Prozess im D-Zustand nach {where}: {st}" if st else
                   f"neues Taint-Bit {new:#x} nach {where} (Oops/Warnung im Kernel-Log)")
            raise Abort(why)

    @staticmethod
    def param(name):
        try:
            return open(f"/sys/module/nvidia_rs/parameters/{name}").read().strip()
        except OSError:
            return None

    @staticmethod
    def build_params():
        out = subprocess.run(["modinfo", "-F", "parm", f"{NVR}/kernel-open/nvidia_rs.ko"], capture_output=True,
                             text=True).stdout
        return {line.split(":", 1)[0] for line in out.splitlines() if ":" in line}

    @staticmethod
    def same_build():
        loaded = Suite.read1("/sys/module/nvidia_rs/srcversion")
        repo = subprocess.run(["modinfo", "-F", "srcversion", f"{NVR}/kernel-open/nvidia_rs.ko"], capture_output=True,
                              text=True).stdout.strip()
        return bool(loaded) and loaded == repo

    @staticmethod
    def read1(path):
        try:
            return open(path).read().strip()
        except OSError:
            return ""

    # ---- display manager and X servers
    @staticmethod
    def dm(action):
        if shutil.which("sv") and os.path.isdir("/var/service/sddm"):
            cmd = ["sv", {"start": "start", "stop": "stop"}[action], "sddm"]
        else:
            cmd = ["systemctl", action, "sddm"]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

    @staticmethod
    def dm_running():
        return subprocess.run(["pgrep", "-x", "sddm"], stdout=subprocess.DEVNULL).returncode == 0

    def sddm_x(self):
        """(DISPLAY, XAUTHORITY) of the X server sddm started, from its command line. sddm usually starts X with
        `-displayfd` and no display number: then the display is the one of the X sockets that answers with that
        server's authority."""
        for line in self.capture(["ps", "-eo", "args"]).splitlines():
            if re.match(r"^\S*X(org)?\s", line) and " -auth " in line:
                d = re.search(r"\s(:\d+)", line)
                a = re.search(r"-auth\s+(\S+)", line)
                if not a:
                    continue
                if d:
                    return d.group(1), a.group(1)
                try:
                    socks = sorted(os.listdir("/tmp/.X11-unix"))
                except OSError:
                    socks = []
                for sock in socks:
                    if re.fullmatch(r"X\d+", sock) and self.x_alive((":" + sock[1:], a.group(1))):
                        return ":" + sock[1:], a.group(1)
        return None

    def x_alive(self, disp):
        return self.run(["xset", "q"], out=os.devnull, user=False, display=disp, timeout=10) == 0

    def stop_own_x(self):
        if self.own_x:
            self.own_x.terminate()
            try:
                self.own_x.wait(15)
            except subprocess.TimeoutExpired:
                self.own_x.kill()
            self.own_x = None
            time.sleep(2)

    def ensure(self, env):
        """Brings the machine into the environment a test needs."""
        if env == "any":
            return None
        if env == "greeter":
            self.stop_own_x()
            if not self.fresh_greeter:
                # a running sddm may already carry a logged-in desktop: restart it for a fresh login screen
                self.say("sddm neu starten (frischer Login-Bildschirm); bitte nicht anmelden, bis der Test fertig ist")
                self.desk = None
                if self.dm_running():
                    self.dm("stop")
                    time.sleep(5)
                # the logs grow across sessions: the test reads only what this greeter writes
                self.greeter_marks = {f: os.path.getsize(f) for f in greeter_logs()}
                self.dm("start")
                self.fresh_greeter = True
            for _ in range(30):
                self.greeter = self.sddm_x()
                if self.greeter and self.x_alive(self.greeter):
                    return self.greeter
                time.sleep(2)
            return None
        if env == "x" and self.desk and self.x_alive(self.desk):
            return self.desk
        if env in ("x", "xown"):
            if self.own_x and self.own_x.poll() is None:
                return (OWN_DISPLAY, "")
            self.desk = None
            self.fresh_greeter = False
            if self.dm_running():
                self.say("sddm stoppen (eigener X-Server)")
                self.dm("stop")
                time.sleep(5)
            self.say(f"eigener Xorg auf {OWN_DISPLAY}")
            log = os.path.join(self.out, "xorg-own.log")
            self.own_x = subprocess.Popen(["Xorg", OWN_DISPLAY, "-noreset", "-nolisten", "tcp", "-logfile", log],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(20):
                time.sleep(1)
                if self.x_alive((OWN_DISPLAY, "")):
                    time.sleep(2)
                    return (OWN_DISPLAY, "")
            return None
        if env == "nox":
            self.stop_own_x()
            self.desk = None
            self.fresh_greeter = False
            if self.dm_running():
                self.say("sddm stoppen (ohne X)")
                self.dm("stop")
                time.sleep(5)
            return None
        raise ValueError(env)

    # ---- module loads
    def reload(self, params):
        extra = " ".join(f"{k}={v}" for k, v in sorted(params.items()))
        self.say(f"Stage 1 laden ({extra or 'Standard'})")
        self.stop_own_x()
        self.desk = None
        self.kmsg(f"reload {extra or 'default'}")
        env = {"NV_RS_PCI_TARGET": PCI, "NV_RS_ALLOW_UNSIGNED": "1", "NV_RS_EXTRA_ARGS": extra}
        self.greeter_marks = {f: os.path.getsize(f) for f in greeter_logs()}  # the reload restarts sddm
        rc = self.run(["bash", f"{NVR}/tools/reload_stage1.sh"], out=os.path.join(self.out, "reload.log"),
                      append=True, user=False, env=env, timeout=600)
        self.reloaded = True
        self.say(f"reload_stage1.sh rc={rc}")
        time.sleep(5)
        self.fresh_greeter = self.dm_running()
        self.loads.append({"params": dict(params), "reload_rc": rc, "time": time.strftime("%H:%M:%S"),
                           "srcversion": self.read1("/sys/module/nvidia_rs/srcversion") or None})
        return rc

    def config_matches(self, params, known):
        """The loaded nvidia_rs runs with exactly these parameters (the others of `known` at their default)."""
        if self.driver() != "nvdriver":
            return False
        for k in known:
            v = self.param(k)
            want = params.get(k)
            if want is None:
                if v not in (None, "N", "0"):
                    return False
            elif v != want:
                return False
        return True


# --------------------------------------------------------------------------------------------------------------------
# Tests (each writes into its own folder and reports one or more verdicts)


def cuda_runs(s, d, prefix, n, parallel=False, timeout=120):
    files = [os.path.join(d, f"{prefix}{i}.txt") for i in range(1, n + 1)]
    if parallel:
        handles = [open(f, "w") for f in files]
        procs = [subprocess.Popen(["sudo", "-H", "-u", USER, "env", f"XDG_RUNTIME_DIR={s.xdg()}", "timeout",
                                   str(timeout), "python3", CUDA_BASIC], stdout=h, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL) for h in handles]
        for p, h in zip(procs, handles):
            p.wait()
            h.close()
    else:
        for f in files:
            s.run(["timeout", str(timeout), "python3", CUDA_BASIC], out=f, timeout=timeout + 10)
    return files


def greeter_logs():
    """The X and sddm logs the greeter test reads, as far as they exist."""
    return [f for f in ["/var/log/Xorg.0.log", "/var/log/sddm.log"] + [
        os.path.join(r, f) for r, _, fs in os.walk("/var/lib/sddm") for f in fs if f.endswith(".log")]
        if os.path.isfile(f)]


@test("desktop.greeter", env="greeter", tools=("glxinfo",))
def t_greeter(s, d, disp):
    """Login-Bildschirm (sddm) auf dem frisch geladenen Modul: X lebt, Greeter stabil, GLX, Bild nicht schwarz"""
    if not disp:
        return s.res("desktop.greeter", "FAIL", "kein X-Server von sddm nach 60 s")
    g1 = s.capture(["pgrep", "-f", "sddm-greeter"]).split()
    time.sleep(10)
    g2 = s.capture(["pgrep", "-f", "sddm-greeter"]).split()
    stable = bool(g1) and g1 == g2
    marks = s.greeter_marks

    def since_start(src):
        """The part of `src` written since sddm was started for this test (all of it if it is new or was cut)."""
        with open(src, "rb") as f:
            start = marks.get(src, 0)
            f.seek(start if start <= os.path.getsize(src) else 0)
            return f.read()

    logged_in = any(b"LoginSucceeded" in since_start(f) for f in greeter_logs())
    if not stable and logged_in:
        # the greeter ends when someone logs in: that says nothing about the driver
        s.res("desktop.greeter.process", "INFO", f"Anmeldung während des Tests (Greeter vorher {g1})")
    else:
        s.res("desktop.greeter.process", "PASS" if stable else "FAIL",
              f"Greeter-PID {' '.join(g2) or 'fehlt'}{'' if stable else f' (vorher {g1})'}")
    s.run(["glxinfo", "-B"], out=os.path.join(d, "glxinfo.txt"), user=False, display=disp, timeout=30)
    s.res("desktop.greeter.glx", *chk.glx(os.path.join(d, "glxinfo.txt")))
    # root window over Xlib, sampled in memory: only the verdict is kept, never the picture
    s.run([sys.executable, os.path.join(WIP, "nvsuite_check.py"), "screen"], out=os.path.join(d, "screen.txt"),
          user=False, display=disp, timeout=60)
    line = (chk.read(os.path.join(d, "screen.txt")) or "FAIL keine Ausgabe").strip().splitlines()[-1]
    s.res("desktop.greeter.picture", *(line.split(" ", 1) + [""])[:2])
    logs = []
    for src in greeter_logs():
        if time.time() - os.path.getmtime(src) < 600:
            dst = os.path.join(d, src.strip("/").replace("/", "_"))
            with open(dst, "wb") as f:
                f.write(since_start(src))
            logs.append(dst)
    s.res("desktop.greeter.logs", *chk.gl_errors(*logs))


@test("cuda.basic")
def t_cuda(s, d, disp):
    """CUDA-Grundlauf (cuda_basic.py): 5 nacheinander, 3 gleichzeitig"""
    files = cuda_runs(s, d, "seq", 5) + cuda_runs(s, d, "par", 3, parallel=True)
    s.res("cuda.basic", *chk.cuda(*files))


@test("uvm.mm")
def t_uvm_mm(s, d, disp):
    """UVM_INITIALIZE / UVM_MM_INITIALIZE / PAGEABLE_MEM_ACCESS direkt (uvm_mm_check.py)"""
    s.run(["timeout", "60", "python3", f"{WIP}/uvm_mm_check.py"], out=os.path.join(d, "uvm_mm_check.txt"), timeout=70)
    s.res("uvm.mm", *chk.mm(os.path.join(d, "uvm_mm_check.txt")))


@test("fb.heap")
def t_heap(s, d, disp):
    """FB-Region und CUDA-Heap gegen die Stock-Referenz (probe_fb_stats.py, heap_check.py)"""
    stats = os.path.join(d, "fb-stats.txt")
    s.run(["timeout", "60", "python3", f"{NVR}/tools/probe_fb_stats.py"], out=stats, timeout=70)
    rel = s.release()
    if s.driver() == "stock":
        # this run is the reference of later nvdriver runs of the same release
        v, text = chk.fb_reference(stats)
        if v == "INFO" and rel:
            dst = os.path.join(stock_dir(rel), "reference-fb-stats.json")
            shutil.copy(stats, dst)
            shutil.chown(dst, USER, USER)
            text += f", als Stock-Referenz für {rel} abgelegt"
        return s.res("fb.heap", v, text)
    ref = fb_reference_of(rel)
    if not ref:
        return s.res("fb.heap", "SKIP", f"keine Stock-Referenz für {rel or 'unbekannte Release'} (nvsuite fb.heap "
                                        f"unter Stock {rel or ''} oder trial prepare auf diesem Treiber)")
    s.run(["python3", f"{WIP}/heap_check.py", stats, ref], out=os.path.join(d, "heap.txt"), user=False)
    v, text = chk.result(os.path.join(d, "heap.txt"))
    s.res("fb.heap", v, f"{text} (Referenz {os.path.relpath(ref, HOME)})")


@test("hwmon.sensors", stock=False)
def t_hwmon(s, d, disp):
    """hwmon (RUSD): Werte da, plausibel, bei hwmon_poll_ms 500 und 5000"""
    hw = None
    for n in sorted(os.listdir("/sys/class/hwmon")):
        if s.read1(f"/sys/class/hwmon/{n}/name") == "nvdriver":
            hw = f"/sys/class/hwmon/{n}"
    pp = "/sys/module/nvidia_rs/parameters/hwmon_poll_ms"
    if not hw or not os.path.exists(pp):
        return s.res("hwmon.sensors", "SKIP", "kein nvdriver-hwmon oder kein hwmon_poll_ms")
    keys = ["temp1_input", "temp1_max", "temp1_crit", "power1_average", "power1_cap", "in0_input", "gpc_clock_mhz",
            "mem_clock_mhz", "pstate"]

    def sample():
        vals = []
        for k in keys:
            try:
                vals.append(f"{k}={open(f'{hw}/{k}').read().strip() or 'ERR'}")
            except OSError:
                vals.append(f"{k}=ERR")
        return " ".join(vals)

    t0 = time.time()
    while time.time() - t0 < 20 and "temp1_input=ERR" in sample():
        time.sleep(1)
    s.res("hwmon.first-data", "INFO", f"erste Daten nach {time.time() - t0:.0f} s Wartezeit im Test")
    old = s.read1(pp)
    with open(os.path.join(d, "reads.txt"), "w") as f:
        for ms in ("500", "5000"):
            open(pp, "w").write(ms)
            for _ in range(4):
                f.write(f"poll_ms={ms} {sample()}\n")
                time.sleep(3)
    open(pp, "w").write(old or "500")
    s.run(["sensors"], out=os.path.join(d, "sensors.txt"), user=False, timeout=20)
    s.res("hwmon.sensors", *chk.hwmon(os.path.join(d, "reads.txt")))


@test("gl.info", env="x", tools=("glxinfo",))
def t_glx(s, d, disp):
    """OpenGL (glxinfo -B)"""
    s.run(["glxinfo", "-B"], out=os.path.join(d, "glxinfo.txt"), display=disp, timeout=30)
    s.res("gl.info", *chk.glx(os.path.join(d, "glxinfo.txt")))


@test("vk.info", env="x", tools=("vulkaninfo",))
def t_vk(s, d, disp):
    """Vulkan (vulkaninfo) und gleiche GPU-UUID in CUDA und Vulkan"""
    s.run(["vulkaninfo"], out=os.path.join(d, "vulkaninfo.txt"), display=disp, timeout=60)
    s.res("vk.info", *chk.vulkan(os.path.join(d, "vulkaninfo.txt")))
    s.run(["timeout", "30", "python3", f"{WIP}/uuid_check_running.py", os.path.join(d, "vulkaninfo.txt")],
          out=os.path.join(d, "uuid.txt"), display=disp, timeout=40)
    s.res("vk.uuid", *chk.result(os.path.join(d, "uuid.txt")))


@test("vk.cube", env="x", tools=("vkcube",))
def t_vkcube(s, d, disp):
    """vkcube 10 s (Präsentation über Vulkan-WSI)"""
    rc = s.run(["timeout", "10", "vkcube"], out=os.path.join(d, "vkcube.txt"), display=disp, timeout=20)
    s.res("vk.cube", "PASS" if rc == 124 else "FAIL", "lief 10 s" if rc == 124 else f"beendet mit rc {rc}")


def xrandr(s, disp, path):
    s.run(["xrandr"], out=path, display=disp, timeout=20)
    return path


def gears(s, disp, path, sync, secs=16):
    s.run(["timeout", str(secs), "glxgears"], out=path, display=disp, env={"__GL_SYNC_TO_VBLANK": sync},
          timeout=secs + 10)
    return path


@test("display.vsync", env="x", tools=("xrandr", "glxgears"))
def t_display(s, d, disp):
    """Ausgänge und Modi (DRM gegen X), glxgears mit und ohne Vsync gegen die Bildrate"""
    s.lib("nv_conns", out=os.path.join(d, "connectors.txt"))
    s.lib("nv_xrandr", out=os.path.join(d, "xrandr-verbose.txt"), user=True, display=disp)
    xr = xrandr(s, disp, os.path.join(d, "xrandr.txt"))
    s.res("display.outputs", *chk.outputs(xr, os.path.join(d, "connectors.txt")))
    s.res("display.vsync", *chk.vsync(gears(s, disp, os.path.join(d, "gears-vsync.txt"), "1"),
                                      gears(s, disp, os.path.join(d, "gears-novsync.txt"), "0"), xr))


@test("display.dpms", env="x", tools=("xset", "xrandr", "glxgears"))
def t_dpms(s, d, disp):
    """DPMS aus und wieder an: Monitore an, Ausgänge wie vorher, Vsync läuft"""
    before = xrandr(s, disp, os.path.join(d, "xrandr-before.txt"))
    s.kmsg("dpms off")
    s.run(["xset", "dpms", "force", "off"], display=disp, timeout=10)
    time.sleep(15)
    s.kmsg("dpms on")
    s.run(["xset", "dpms", "force", "on"], display=disp, timeout=10)
    time.sleep(8)
    s.run(["xset", "q"], out=os.path.join(d, "xset-q.txt"), display=disp, timeout=10)
    s.res("display.dpms.on", *chk.dpms(os.path.join(d, "xset-q.txt")))
    after = xrandr(s, disp, os.path.join(d, "xrandr-after.txt"))
    s.res("display.dpms.outputs", *chk.same_geom(before, after))
    s.res("display.dpms.vsync", *chk.vsync_only(gears(s, disp, os.path.join(d, "gears.txt"), "1", 11), after))


@test("display.reenable", env="xown", tools=("xrandr", "glxgears"))
def t_reenable(s, d, disp):
    """Jeden Ausgang per xrandr aus- und wieder einschalten (Modeset-Pfad des DP-dunkel-Fehlers)"""
    before = xrandr(s, disp, os.path.join(d, "xrandr-before.txt"))
    outs = [a for a in chk.active(chk.read(before)) if a[5]]
    for name, w, h, x, y, rate in outs:
        s.kmsg(f"reenable {name} off")
        s.run(["xrandr", "--output", name, "--off"], out=os.path.join(d, "xrandr-cmds.txt"), append=True,
              display=disp, timeout=20)
        time.sleep(3)
        s.kmsg(f"reenable {name} on")
        s.run(["xrandr", "--output", name, "--mode", f"{w}x{h}", "--rate", rate, "--pos", f"{x}x{y}"],
              out=os.path.join(d, "xrandr-cmds.txt"), append=True, display=disp, timeout=20)
        time.sleep(5)
    after = xrandr(s, disp, os.path.join(d, "xrandr-after.txt"))
    s.res("display.reenable.outputs", *chk.same_geom(before, after))
    s.res("display.reenable.vsync", *chk.vsync_only(gears(s, disp, os.path.join(d, "gears.txt"), "1", 11), after))


@test("video.ffmpeg", tools=("ffmpeg", "ffprobe"))
def t_ffmpeg(s, d, disp):
    """NVDEC bitgenau gegen Software, NVENC h264/hevc/av1, Transcode im Grafikspeicher (ffmpeg_check.sh)"""
    if not os.path.exists(VIDEO):
        return s.res("video.ffmpeg", "SKIP", f"Testvideo {VIDEO} fehlt")
    s.run(["bash", f"{WIP}/ffmpeg_check.sh", VIDEO, d], out=os.path.join(d, "run.txt"), timeout=900)
    s.res("video.ffmpeg", *chk.result(os.path.join(d, "ffmpeg_check.txt")))


@test("uvm.faults", params={"uvm_kchan": "Y", "uvm_r620_faults": "2"})
def t_faults(s, d, disp):
    """Ungültige Adresse muss mit ILLEGAL_ADDRESS enden (UVM-Kernel-Kanal + Replayable Faults, fault_check.py)"""
    s.kmsg("xid-allowed-begin")
    s.run(["timeout", "120", "python3", f"{WIP}/fault_check.py"], out=os.path.join(d, "fault_check.txt"), timeout=130)
    s.kmsg("xid-allowed-end")
    s.res("uvm.faults", *chk.result(os.path.join(d, "fault_check.txt")))
    files = cuda_runs(s, d, "cuda-after", 2)
    s.res("uvm.faults.cuda", *chk.cuda(*files))
    if s.driver() == "nvdriver":
        log = s.capture(["dmesg"])
        cut = log.rfind("nvsuite reload")  # only the lines of the load this test ran on
        with open(os.path.join(d, "dmesg-load.txt"), "w") as f:
            f.write(log[log.rfind("\n", 0, cut) + 1:] if cut >= 0 else log)
        s.res("uvm.faults.kchan", *chk.kchan(os.path.join(d, "dmesg-load.txt")))


@test("power.suspend", env="nox", tools=("rtcwake", "nvidia-smi"), opt_in=True)
def t_suspend(s, d, disp):
    """Suspend to RAM 20 s ohne Desktop (rtcwake), nvidia-smi davor und danach"""
    rc0 = s.run(["timeout", "30", "nvidia-smi"], out=os.path.join(d, "smi-before.txt"), user=False, timeout=40)
    s.kmsg("suspend")
    os.sync()
    rc = s.run(["rtcwake", "-m", "mem", "-s", "20"], out=os.path.join(d, "rtcwake.txt"), user=False, timeout=120)
    s.kmsg("resumed")
    time.sleep(5)
    s.health("Resume")
    rc1 = s.run(["timeout", "60", "nvidia-smi"], out=os.path.join(d, "smi-after.txt"), user=False, timeout=70)
    ok = rc0 == 0 and rc == 0 and rc1 == 0
    s.res("power.suspend", "PASS" if ok else "FAIL", f"nvidia-smi vorher rc {rc0}, rtcwake rc {rc}, nachher rc {rc1}")


# --------------------------------------------------------------------------------------------------------------------
# Expectations per release: the stock run of the same release


def stock_dir(rel):
    d = os.path.join(STOCK_REF, rel)
    for p in (os.path.dirname(STOCK_REF), STOCK_REF, d):
        os.makedirs(p, exist_ok=True)
        shutil.chown(p, USER, USER)
    return d


def fb_reference_of(rel):
    """The stock FB split of release `rel`: nvsuite's own stock run, else the trial's when it was recorded on `rel`."""
    if not rel:
        return None
    own = os.path.join(STOCK_REF, rel, "reference-fb-stats.json")
    if os.path.isfile(own):
        return own
    trial = os.path.join(TRIAL_PREP, "reference-fb-stats.json")
    conf = chk.read(os.path.join(TRIAL_PREP, "config")) or ""
    ref_driver = ([line.split("=", 1)[1] for line in conf.splitlines() if line.startswith("REF_DRIVER=")] or [""])[-1]
    return trial if ref_driver.strip() == rel and os.path.isfile(trial) else None


def expectations(s, stamp):
    """Under stock: merge this run's results into the release's reference. Under nvdriver: a FAIL the stock run of the
    same release had too becomes INFO; suite.expect names the reference (or its absence)."""
    rel, drv = s.release(), s.driver()
    if not rel or drv == "none":
        return
    path = os.path.join(STOCK_REF, rel, "results.json")
    try:
        with open(path) as f:
            ref = json.load(f)
    except (OSError, ValueError):
        ref = {}
    if drv == "stock":
        if s.aborted:
            return
        for r in s.results:
            if not r["id"].startswith(NEVER_RELAXED) and r["verdict"] != "SKIP":
                ref[r["id"]] = {"verdict": r["verdict"], "text": r["text"], "stamp": stamp}
        tmp = os.path.join(stock_dir(rel), "results.json.tmp")
        with open(tmp, "w") as f:
            json.dump(ref, f, indent=1, ensure_ascii=False, sort_keys=True)
            f.write("\n")
        shutil.chown(tmp, USER, USER)
        os.replace(tmp, path)
        return s.res("suite.expect", "INFO", f"Stock-Referenz für {rel} abgelegt ({len(ref)} Ergebnisse)")
    if not ref:
        return s.res("suite.expect", "INFO", f"kein Stock-Lauf von {rel}: Ergebnisse ohne Stock-Vergleich")
    relaxed = []
    for r in s.results:
        st = ref.get(r["id"])
        if r["verdict"] == "FAIL" and st and st["verdict"] == "FAIL" and not r["id"].startswith(NEVER_RELAXED):
            r.update(verdict="INFO", raw_verdict="FAIL", text=f"wie Stock {rel} ({st['stamp']}): {r['text']}")
            relaxed.append(r["id"])
            s.say(f"  INFO  {r['id']}: scheitert auch unter Stock {rel}, nicht gezählt")
    stamps = sorted({v["stamp"] for v in ref.values()})
    s.res("suite.expect", "INFO", f"Stock-Referenz {rel} ({len(ref)} Ergebnisse, {', '.join(stamps[-3:])})"
                                  + (f"; wie Stock: {', '.join(relaxed)}" if relaxed else ""))


# --------------------------------------------------------------------------------------------------------------------
# Planning


def select(args):
    chosen = []
    for t in TESTS:
        picked = any(t.name == p or t.name.startswith(p.rstrip(".") + ".") or t.name.startswith(p)
                     for p in args.select) if args.select else not t.opt_in
        if t.opt_in and any(t.name.startswith(w) or t.name.split(".")[1] == w for w in args.with_):
            picked = True
        if picked:
            chosen.append(t)
    return chosen


def plan(s, tests, args):
    """[(params or None for 'as loaded', [tests])] in run order, plus the SKIPs decided up front."""
    drv = s.driver()
    skips, runnable = [], []
    have = s.build_params() if drv == "nvdriver" or not args.loaded else set()
    for t in tests:
        missing = [x for x in t.tools if not shutil.which(x)]
        if missing:
            skips.append((t, f"nicht installiert: {', '.join(missing)}"))
        elif drv == "stock" and not t.stock:
            skips.append((t, "nur unter nvdriver"))
        elif drv != "stock" and t.params and not set(t.params) <= have:
            skips.append((t, f"Build ohne Parameter {', '.join(sorted(set(t.params) - have))}"))
        else:
            runnable.append(t)
    known = sorted({k for t in runnable for k in t.params})
    if drv == "stock" or args.loaded:
        cur = sorted((t for t in runnable if drv == "stock" or s.config_matches(t.params, known)),
                     key=lambda t: ENV_ORDER[t.env])
        skips += [(t, "Modul läuft mit anderen Parametern (--loaded lädt nicht neu)") for t in runnable if t not in cur]
        return [(None, cur)] if cur else [], skips, known
    groups = {}
    for t in runnable:
        groups.setdefault(tuple(sorted(t.params.items())), []).append(t)
    order = sorted(groups, key=lambda k: (len(k), k))  # the default load (no parameters) first
    steps = [(dict(k), sorted(groups[k], key=lambda t: ENV_ORDER[t.env])) for k in order]
    return steps, skips, known


def disruptive(s, steps, args):
    if any(p is not None for p, _ in steps) or s.driver() == "none":
        return True
    return any(t.env in ("xown", "nox", "greeter") or (t.env == "x" and not args.display)
               for _, ts in steps for t in ts)


def on_console():
    try:
        return re.fullmatch(r"/dev/tty\d+", os.ttyname(0)) is not None
    except OSError:
        return False


# --------------------------------------------------------------------------------------------------------------------
# Main


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("select", nargs="*", help="Testnamen oder Präfixe (Standard: alle außer opt-in)")
    ap.add_argument("--with", dest="with_", action="append", default=[], help="opt-in-Tests dazu (suspend)")
    ap.add_argument("--loaded", action="store_true", help="geladenes Modul testen, nicht neu laden")
    ap.add_argument("--list", action="store_true", help="Tests mit Bedarf auflisten")
    ap.add_argument("--dry-run", action="store_true", help="nur den Plan zeigen")
    ap.add_argument("--publish", action="store_true",
                    help="selbst auf den Branch evidence committen und pushen (braucht GitHub-Zugang)")
    ap.add_argument("--display", default="", help="DISPLAY des Desktops, aus dem gestartet wurde")
    ap.add_argument("--xauth", default="", help="XAUTHORITY dazu")
    ap.add_argument("--detached", default="", help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.list:
        for t in TESTS:
            need = [f"Umgebung {t.env}"] + [f"{k}={v}" for k, v in t.params.items()] + list(t.tools)
            print(f"{t.name:<18} {'(opt-in) ' if t.opt_in else ''}{t.doc}\n{'':<18} braucht: {', '.join(need)}")
        return 0
    if os.geteuid() != 0:
        print("nvsuite braucht root: sudo python3 " + os.path.abspath(__file__))
        return 2

    stamp = args.detached or datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    base = f"{HOME}/nvrs-suite"
    out = os.path.join(base, stamp)
    os.makedirs(out, exist_ok=True)
    for p in (base, out):
        shutil.chown(p, USER, USER)
    s = Suite(out, args)
    if args.display and not args.detached:
        s.desk = (args.display, args.xauth)

    tests = select(args)
    if args.select and not tests:
        # a mistyped name would otherwise run nothing and still end as BESTANDEN
        sys.exit(f"nvsuite: kein Test passt zu {', '.join(args.select)} (alle Namen: nvsuite --list)")
    steps, skips, known = plan(s, tests, args)
    s.say(f"nvsuite {stamp}: Treiber {s.driver()}, {sum(len(ts) for _, ts in steps)} Tests geplant, "
          f"{len(skips)} übersprungen")
    for p, ts in steps:
        label = "wie geladen" if p is None else (" ".join(f"{k}={v}" for k, v in p.items()) or "Standard-Laden")
        s.say(f"  [{label}] " + ", ".join(f"{t.name}({t.env})" for t in ts))
    if args.dry_run:
        shutil.rmtree(out, ignore_errors=True)
        return 0

    if not args.detached and disruptive(s, steps, args) and not on_console() and s.desk:
        s.say("Der Plan lädt neu oder stoppt sddm: läuft jetzt abgekoppelt weiter, der Desktop geht gleich weg.")
        s.say("Nach dem nächsten Login kommt das Ergebnis als Benachrichtigung (und im ersten Terminal). "
              f"Fortschritt von der Konsole: tail -f {out}/suite.log")
        cmd = [sys.executable, os.path.abspath(__file__), "--detached", stamp] + [
            a for a in sys.argv[1:] if a not in ("--display", "--xauth", args.display, args.xauth)]
        os.sync()
        subprocess.Popen(["setsid", "-f"] + cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return 0
    signal.signal(signal.SIGHUP, signal.SIG_IGN)

    s.dmesg = subprocess.Popen(["dmesg", "-w"], stdout=open(os.path.join(out, "dmesg.txt"), "w"),
                               stderr=subprocess.STDOUT)
    time.sleep(1)
    s.kmsg("start")
    with open(os.path.join(out, "taint-before.txt"), "w") as f:
        f.write(f"{s.taint0}\n")
    for t, why in skips:
        s.res(t.name, "SKIP", why)
    try:
        s.health("Start")
        for params, ts in steps:
            if params is not None and not (not s.reloaded and s.same_build() and s.config_matches(params, known)):
                rc = s.reload(params)
                if rc == 2:
                    raise Abort("reload_stage1.sh rc=2: Treiberstapel unvollständig")
                ok = s.driver() == "nvdriver" and s.config_matches(params, known) and os.path.exists("/dev/nvidia-uvm")
                if not ok:
                    for t in ts:
                        s.res(t.name, "FAIL", f"Laden mit {params or 'Standard'} gescheitert (rc {rc}, reload.log)")
                    continue
                s.health("Laden")
            if not os.path.exists(os.path.join(out, "env.txt")):
                s.lib("nv_env", out, timeout=30)
            for t in ts:
                s.say(f"== {t.name}: {t.doc}")
                disp = s.ensure(t.env)
                if t.env in ("x", "xown") and not disp:
                    s.res(t.name, "FAIL", "kein X-Server")
                    continue
                s.kmsg(f"{t.name} start")
                s.current = (t.name, params, t.env)
                try:
                    t.fn(s, s.tdir(t.name), disp)
                except Abort:
                    raise
                except Exception as e:  # a test bug must not end the suite
                    s.res(t.name, "FAIL", f"Testfehler {type(e).__name__}: {e}")
                s.current = None
                s.kmsg(f"{t.name} end")
                s.health(t.name)
        # back to the default load and the login screen when the suite changed anything
        if s.reloaded and steps and steps[-1][0]:
            s.reload({})
            s.health("Rückkehr zum Standard-Laden")
    except Abort as e:
        s.current = None
        s.aborted = str(e)
        s.res("suite", "ABORT", s.aborted)
    finally:
        if not s.aborted:
            s.stop_own_x()
            if (s.dm_was_running or s.reloaded) and not s.dm_running():
                s.dm("start")
        s.kmsg("end")
        time.sleep(1)
        if s.dmesg:
            s.dmesg.terminate()
        with open(os.path.join(out, "taint-after.txt"), "w") as f:
            f.write(f"{s.taint()}\n")
        chk.trim_klog(os.path.join(out, "dmesg.txt"))
        s.res("system.klog", *chk.klog(os.path.join(out, "dmesg.txt")))
        new = s.taint() & ~s.taint0
        s.res("system.taint", "FAIL" if new else "PASS", f"neu {new:#x}" if new else f"unverändert {s.taint0}")
        st = s.stuck()
        s.res("system.health", "FAIL" if st else "PASS", st or "kein Prozess im D-Zustand")
        finish(s, stamp)
    if args.detached:
        notify_after_login(s)
    return 0


DESKTOP_PROCS = {"plasmashell", "kwin_x11", "kwin_wayland", "startplasma-x11", "startplasma-wayland", "gnome-shell",
                 "xfce4-session", "xfce4-panel", "lxqt-session", "mate-session", "cinnamon", "openbox", "i3"}


def user_session(uid, since):
    """Environment (DISPLAY, XAUTHORITY, DBUS_SESSION_BUS_ADDRESS) of a desktop session of the user started after
    `since` (epoch seconds), or None."""
    boot = time.time() - float(open("/proc/uptime").read().split()[0])
    hz = os.sysconf("SC_CLK_TCK")
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            comm = open(f"/proc/{pid}/comm").read().strip()
            if comm not in DESKTOP_PROCS:
                continue
            started = boot + int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[19]) / hz
            if started < since:
                continue
            env = dict(kv.split("=", 1) for kv in open(f"/proc/{pid}/environ").read().split("\0") if "=" in kv)
        except (OSError, ValueError, IndexError):
            continue
        if env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"):
            env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{uid}/bus")
            return {k: env[k] for k in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS",
                                        "XDG_RUNTIME_DIR") if k in env}
    return None


def notify_after_login(s, wait_hours=4):
    """A detached run has no terminal left: wait for the next desktop login and show the result there, as a
    notification that stays until it is closed (urgency critical). The first terminal shows it too (wip/aliases)."""
    import pwd
    uid = pwd.getpwnam(USER).pw_uid
    since = time.time()
    s.say("warte auf die nächste Desktop-Anmeldung, um das Ergebnis dort zu zeigen")
    deadline = since + wait_hours * 3600
    while time.time() < deadline:
        env = user_session(uid, since)
        if env:
            time.sleep(10)  # let the notification service come up
            title = s.final_line.splitlines()[0].split(" (")[0]
            body = s.final_line.split(" (", 1)[-1]
            cmd = (["notify-send", "-u", "critical", "-a", "nvsuite", title, body] if shutil.which("notify-send") else
                   ["kdialog", "--title", "nvsuite", "--msgbox", s.final_line] if shutil.which("kdialog") else None)
            if cmd:
                rc = subprocess.run(["sudo", "-H", "-u", USER, "env", *[f"{k}={v}" for k, v in env.items()], *cmd],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600).returncode
                s.say(f"Ergebnis als Benachrichtigung gezeigt (rc {rc})")
            else:
                s.say("weder notify-send noch kdialog installiert: Ergebnis nur im ersten Terminal")
            return
        time.sleep(5)
    s.say("keine Anmeldung innerhalb von 4 h: Ergebnis nur in nvrs-suite-letztes.txt")


def arch_of(gpu):
    """Chip family folder from the PCI name: AD102 -> ad10x, GA104 -> ga10x, TU102 -> tu10x."""
    m = re.search(r"\b([A-Z]{2})(\d)\d{2}(?:[A-Z]{0,2}\b|\b)", gpu or "")
    return f"{m.group(1).lower()}{m.group(2)}0x" if m else "unbekannt"


def publish(s, stem, ev, z, arch, verdict):
    """Commits the JSON (evidence/<arch>/) and the zip (fulllogs/) on the branch `evidence` and pushes, as the user."""
    if not s.args.publish:
        return "Zip in die Session hochladen, der Agent committet sie auf evidence (--publish: selbst pushen)"

    def git(*a, cwd=EVID):
        try:
            return subprocess.run(["sudo", "-H", "-u", USER, "git", "-C", cwd, *a], capture_output=True, text=True,
                                  timeout=180, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(a, 124, "", "Zeitlimit")

    if not os.path.exists(os.path.join(EVID, ".git")):
        remotes = git("remote", "-v", cwd=NVR).stdout
        m = re.search(r"^(\S+)\s+\S*lolzen/nvdriver\S*\s+\(fetch\)", remotes, re.M | re.I)
        remote = m.group(1) if m else "origin"
        r = git("fetch", remote, "evidence", cwd=NVR)
        if r.returncode:
            return f"nicht veröffentlicht: git fetch {remote} evidence: {r.stderr.strip()[:160]}"
        r = git("worktree", "add", "-B", "evidence", EVID, f"{remote}/evidence", cwd=NVR)
        if r.returncode:
            return f"nicht veröffentlicht: worktree: {r.stderr.strip()[:160]}"
        git("branch", "--set-upstream-to", f"{remote}/evidence", "evidence")
    else:
        git("pull", "-q", "--ff-only")
    rel_j, rel_z = os.path.join("evidence", arch, stem + ".json"), os.path.join("fulllogs", stem + ".zip")
    for src, rel in ((ev, rel_j), (z, rel_z)):
        dst = os.path.join(EVID, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.chown(os.path.dirname(dst), USER, USER)
        shutil.copy(src, dst)
        shutil.chown(dst, USER, USER)
    git("add", rel_j, rel_z)
    r = git("commit", "-q", "-m", f"evidence: {stem} {verdict}")
    if r.returncode:
        return f"nicht committet: {(r.stderr or r.stdout).strip()[:160]}"
    r = git("push", "-q", EVID_URL, "evidence")
    if r.returncode:
        s.say("git push: " + r.stderr.strip().replace("\n", " | "))
        why = [l for l in r.stderr.splitlines() if re.search(r"fatal|error|denied|Authentication|could not read", l, re.I)]
        return (f"committet in {EVID}, Push fehlgeschlagen (später: nvevidence-push): "
                f"{(why[-1] if why else r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'rc ' + str(r.returncode)).strip()[:200]}")
    return f"gepusht: {rel_j}"


def build_id_loaded(mod):
    """GNU build-id of the loaded module (/sys/module/<mod>/notes, an ELF note: namesz, descsz, type, name, desc)."""
    try:
        raw = open(f"/sys/module/{mod}/notes/.note.gnu.build-id", "rb").read()
    except OSError:
        return None
    namesz, descsz = int.from_bytes(raw[0:4], "little"), int.from_bytes(raw[4:8], "little")
    off = 12 + ((namesz + 3) & ~3)
    return raw[off:off + descsz].hex() or None


def build_id_file(path):
    out = subprocess.run(["readelf", "-n", path], capture_output=True, text=True).stdout
    m = re.search(r"Build ID:\s*([0-9a-f]+)", out)
    return m.group(1) if m else None


def identity(s):
    """Which driver build ran: release, srcversion and the commit it was built from."""
    drv = s.driver()
    mod = "nvidia_rs" if drv == "nvdriver" else "nvidia"
    version = s.read1("/proc/driver/nvidia/version")
    git = lambda *a: subprocess.run(["git", "-C", NVR, *a], capture_output=True, text=True).stdout.strip()
    gpu = s.capture(["lspci", "-s", PCI, "-nn"]).strip()
    dirty_files = [line[3:] for line in git("status", "--porcelain", "--untracked-files=no").splitlines()]
    return {
        "driver": drv,
        "rm_release": s.release(),
        "proc_version": version.splitlines()[0] if version else None,
        "module": mod,
        "srcversion_loaded": s.read1(f"/sys/module/{mod}/srcversion") or None,
        "srcversion_repo_build": subprocess.run(["modinfo", "-F", "srcversion", f"{NVR}/kernel-open/nvidia_rs.ko"],
                                                capture_output=True, text=True).stdout.strip() or None,
        # srcversion hashes the C sources only; the GNU build-id covers the linked module including the Rust core
        "build_id_loaded": build_id_loaded(mod),
        "build_id_repo_build": build_id_file(f"{NVR}/kernel-open/nvidia_rs.ko"),
        "repo_build_mtime": (datetime.datetime.fromtimestamp(os.path.getmtime(f"{NVR}/kernel-open/nvidia_rs.ko"))
                             .astimezone().isoformat(timespec="seconds")
                             if os.path.exists(f"{NVR}/kernel-open/nvidia_rs.ko") else None),
        "commit": git("rev-parse", "HEAD") or None,
        "commit_subject": git("log", "-1", "--format=%s") or None,
        "branch": git("rev-parse", "--abbrev-ref", "HEAD") or None,
        "worktree_dirty": bool(dirty_files),
        "dirty_files": dirty_files[:50],
        "kernel": os.uname().release,
        "pci": PCI,
        "gpu": gpu or None,
        "arch": arch_of(gpu),
    }


def finish(s, stamp):
    expectations(s, stamp)
    counts = {}
    for r in s.results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    failed = counts.get("FAIL", 0) + counts.get("ABORT", 0)
    verdict = "BESTANDEN" if not failed and counts.get("PASS") else "NICHT BESTANDEN"
    count_text = ", ".join(f"{counts[k]} {k}" for k in ("PASS", "FAIL", "ABORT", "INFO", "SKIP") if k in counts)
    ident = identity(s)
    # file stem: date, release, build-id (srcversion when the module has none) and commit of the build that ran
    parts = [stamp, ident["rm_release"] or "unbekannt",
             (ident["build_id_loaded"] or ident["srcversion_loaded"] or "nomod")[:8],
             (ident["commit"] or "nogit")[:8] + ("-dirty" if ident["worktree_dirty"] else "")]
    stem = "nvrs-suite-" + "-".join(parts) + ("-stock" if ident["driver"] == "stock" else "")
    with open(os.path.join(s.out, "summary.txt"), "w") as f:
        f.write(f"nvsuite {stamp}, Treiber {ident['driver']} {ident['rm_release']}, build-id {ident['build_id_loaded']}"
                f" (Repo-Build {ident['build_id_repo_build']}), srcversion {ident['srcversion_loaded']}, Commit "
                f"{ident['commit']}{' (dirty: ' + ', '.join(ident['dirty_files'][:5]) + ')' if ident['worktree_dirty'] else ''}\n")
        f.write(chk.read(os.path.join(s.out, "env.txt")) or "")
        f.write("\n")
        for r in s.results:
            f.write(f"{r['id']:<26} {r['verdict']:<5} {r['text']}\n")
        f.write(f"\nZählung: {count_text}\nGESAMT: {verdict}\n")
        if s.aborted:
            f.write("\nABGEBROCHEN. Nichts mehr auf der GPU starten. Neustart über die Notfall-Route aus einer schon "
                    f"offenen Root-Shell: sudo sh {NVR}/tools/emergency_reboot.sh --confirm\n")
    evidence = {
        "schema": "nvsuite-evidence/1",
        "category": "HW",
        "started": s.started.isoformat(timespec="seconds"),
        "finished": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "stamp": stamp,
        "build": ident,
        "selection": {"tests": s.args.select or "alle", "with": s.args.with_, "loaded_only": s.args.loaded},
        "loads": s.loads,
        "results": s.results,
        "counts": counts,
        "verdict": "PASS" if verdict == "BESTANDEN" else "FAIL",
        "aborted": s.aborted,
        "archive": stem + ".zip",
    }
    ev_in = os.path.join(s.out, "evidence.json")
    with open(ev_in, "w") as f:
        json.dump(evidence, f, indent=1, ensure_ascii=False)
        f.write("\n")
    s.lib("nv_mask", s.out)  # GPU UUIDs out of every text file, evidence.json included
    z = f"{HOME}/{stem}.zip"
    chk.make_zip(s.out, z)
    with open(ev_in) as f:
        evidence = json.load(f)  # the masked copy
    evidence["archive_sha256"] = hashlib.sha256(open(z, "rb").read()).hexdigest()
    ev = f"{HOME}/{stem}.json"
    with open(ev, "w") as f:
        json.dump(evidence, f, indent=1, ensure_ascii=False)
        f.write("\n")
    for root, dirs, files in os.walk(s.out):
        for n in dirs + files:
            shutil.chown(os.path.join(root, n), USER, USER)
    for p in (z, ev):
        shutil.chown(p, USER, USER)
    pub = publish(s, stem, ev, z, ident["arch"], verdict)
    line = f"nvsuite: {verdict} ({count_text}) -> {z} + {os.path.basename(ev)}\nEvidenz: {pub}"
    if s.aborted:
        line += f"\nABGEBROCHEN: {s.aborted}\nNotfall-Neustart: sudo sh {NVR}/tools/emergency_reboot.sh --confirm"
    s.say(line)
    s.final_line = line
    with open(f"{HOME}/nvrs-suite-letztes.txt", "w") as f:
        f.write(line + "\n")
    shutil.chown(f"{HOME}/nvrs-suite-letztes.txt", USER, USER)
    os.sync()


if __name__ == "__main__":
    sys.exit(main())
