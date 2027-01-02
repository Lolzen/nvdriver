#!/usr/bin/env python3
"""Checks what the staging of 2027-01 adds to the RM API of nvidia_rs: RC watchdog, cgroup limits, I2C, caps nodes.

Usage (root, alias nvtpunkte): timeout -k 10 120 python3 rm_points_check.py
                               timeout 600 python3 rm_points_check.py watchdog STOPFILE
Each line starts with OK, FAIL, OFFEN (could not be tested here) or INFO; the last one is RESULT. "watchdog" keeps the
watchdog enabled until STOPFILE exists (a system sleep comes in between) and then wants it running again.
The RM calls are those of tools/probe_fb_stats.py. The I2C transfers are only sent to see them refused.
"""
import os
import signal
import struct
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import probe_fb_stats as rm

MIB = 1 << 20
INFO, DISABLE, ENABLE, RELEASE, PAUSE = 0x20802209, 0x2080220A, 0x2080220B, 0x2080220C, 0x20802216
DISABLED, RUNNING, INITIALIZED, PAUSED = 1, 2, 4, 8
SET_LIMITS, GET_LIMITS, GET_IMPL = 0x3D0D, 0x3D0E, 0x3D0F
HARD_LIMIT_EXCEEDED = 0x8D
CHILD = 0x5AA50100
bad = 0


def line(ok, text):
    global bad
    bad += not ok
    print(f"{'OK   ' if ok else 'FAIL '} {text}", flush=True)
    return ok


def watchdog_flags(ctl, client, sub):
    st, raw = rm.control(ctl, client, sub, INFO, 4)
    return -st if st else struct.unpack("<I", raw)[0]


def until(ctl, client, sub, want, seconds):
    """The watchdog's flags once all of `want` are set, or those after `seconds`."""
    end = time.monotonic() + seconds
    while True:
        flags = watchdog_flags(ctl, client, sub)
        if flags >= 0 and flags & want == want or time.monotonic() > end:
            return flags
        time.sleep(0.25)


def watchdog(ctl, client, sub):
    print(f"INFO  Watchdog vorher: Flags {watchdog_flags(ctl, client, sub)}")
    st, _ = rm.control(ctl, client, sub, ENABLE, 0)
    line(st == 0, f"Watchdog einschalten: Status {st:#x}")
    flags = until(ctl, client, sub, RUNNING | INITIALIZED, 15)
    if line(flags == RUNNING | INITIALIZED, f"Watchdog läuft: Flags {flags} (erwartet 6)"):
        time.sleep(12)  # longer than the interval of its checks
        flags = watchdog_flags(ctl, client, sub)
        line(flags == RUNNING | INITIALIZED, f"Watchdog läuft 12 s später noch: Flags {flags}")
    st, _ = rm.control(ctl, client, sub, PAUSE, 0)
    flags = watchdog_flags(ctl, client, sub)
    line(st == 0 and flags >= 0 and flags & PAUSED != 0, f"Watchdog anhalten: Status {st:#x}, Flags {flags}")
    st, _ = rm.control(ctl, client, sub, RELEASE, 0)
    flags = watchdog_flags(ctl, client, sub)
    line(st == 0 and flags >= 0 and flags & PAUSED == 0, f"Watchdog freigeben: Status {st:#x}, Flags {flags}")
    st, _ = rm.control(ctl, client, sub, DISABLE, 0)
    flags = watchdog_flags(ctl, client, sub)
    line(st == 0 and flags >= 0 and flags & (DISABLED | RUNNING) == DISABLED,
         f"Watchdog ausschalten: Status {st:#x}, Flags {flags}")


def hold(stop):
    """query() that keeps the watchdog enabled until the file `stop` exists."""
    def query(ctl, client, sub, _out):
        st, _ = rm.control(ctl, client, sub, ENABLE, 0)
        flags = until(ctl, client, sub, RUNNING | INITIALIZED, 15)
        line(st == 0 and flags == RUNNING | INITIALIZED, f"Watchdog vor dem Schlaf: Status {st:#x}, Flags {flags}")
        print("READY", flush=True)
        while not os.path.exists(stop):
            time.sleep(0.25)
        # a channel that could not be made is tried again after a minute
        start = time.monotonic()
        flags = until(ctl, client, sub, RUNNING | INITIALIZED, 75)
        line(flags == RUNNING | INITIALIZED,
             f"Watchdog nach dem Schlaf: Flags {flags} (erwartet 6), nach {time.monotonic() - start:.1f} s")
    return query


def i2c(ctl, client, sub):
    obj, st = rm.alloc(ctl, client, sub, CHILD, 0x402C)
    if not line(st == 0, f"I2C-Objekt 0x402c: Status {st:#x}"):
        return
    for cmd, size, name in ((0x402C0101, 16, "GET_PORT_INFO"), (0x402C0103, 64, "GET_PORT_SPEED"),
                            (0x402C0104, 194, "TABLE_GET_DEV_INFO")):
        st, raw = rm.control(ctl, client, obj, cmd, size)
        line(st == 0, f"I2C {name}: Status {st:#x}, {raw[:32].hex()}")
    for cmd, size, name in ((0x402C0102, 32, "INDEXED"), (0x402C0105, 96, "TRANSACTION")):
        st, _ = rm.control(ctl, client, obj, cmd, size)
        line(st == 0x1F, f"I2C {name} wird abgelehnt (SD-294): Status {st:#x} (erwartet 0x1f)")


def cgroup_root():
    """The mount point of the cgroup hierarchy with the "misc" controller, which the limits go by, and its version."""
    with open("/proc/mounts") as mounts:
        entries = [entry.split()[1:4] for entry in mounts]
    for where, kind, options in entries:
        if kind == "cgroup" and "misc" in options.split(","):
            return where, 1
    for where, kind, _ in entries:
        if kind == "cgroup2":
            with open(f"{where}/cgroup.controllers") as names:
                if "misc" in names.read().split():
                    return where, 2
    return None, 0


def limits(ctl, client, fd, gpu):
    st, raw = rm.control(ctl, client, client, GET_LIMITS, 1032, struct.pack("<i", fd))
    count = struct.unpack_from("<I", raw, 4)[0]
    found = {}
    for i in range(min(count, 32)):
        gpu_id, soft, hard, current = struct.unpack_from("<I4xQQQ", raw, 8 + 32 * i)
        found[gpu_id] = (soft, hard, current)
    return st, found.get(gpu)


def video(ctl, client, device, handle, size):
    """Allocates `size` bytes of video memory (NV01_MEMORY_LOCAL_USER); the status."""
    params = bytearray(256)
    struct.pack_into("<Q", params, 64, size)
    return rm.alloc(ctl, client, device, handle, 0x40, params)[1]


def limited(where, gpu):
    """In a process of its own inside the cgroup `where`: what the limits do to its allocations."""
    def query(ctl, client, _sub, _out):
        st, now = limits(ctl, client, -1, gpu)
        line(st == 0 and now == (64 * MIB, 256 * MIB, 0), f"Grenzen im Programm: Status {st:#x}, {now}")
        device = 0x5AA50020
        st = video(ctl, client, device, CHILD, 128 * MIB)
        line(st == 0, f"128 MiB unter der Grenze von 256 MiB: Status {st:#x}")
        st, now = limits(ctl, client, -1, gpu)
        line(st == 0 and now is not None and now[2] == 128 * MIB, f"verbucht: {now and now[2] >> 20} MiB (soll 128)")
        st = video(ctl, client, device, CHILD + 1, 200 * MIB)
        line(st == HARD_LIMIT_EXCEEDED, f"weitere 200 MiB werden abgelehnt: Status {st:#x} (erwartet 0x8d)")
        rm.ioctl(ctl, rm.ESC_FREE, struct.pack("<IIII", client, device, CHILD, 0))
        st, now = limits(ctl, client, -1, gpu)
        line(st == 0 and now is not None and now[2] == 0, f"nach dem Freigeben: {now and now[2] >> 20} MiB (soll 0)")
        st = video(ctl, client, device, CHILD + 2, 200 * MIB)
        line(st == 0, f"200 MiB passen jetzt: Status {st:#x}")

    with open(f"{where}/cgroup.procs", "w") as procs:
        procs.write(str(os.getpid()))
    run(query)


def memacct(ctl, client, _sub, gpu):
    st, raw = rm.control(ctl, client, client, GET_IMPL, 4)
    impl = struct.unpack("<I", raw)[0]
    print(f"INFO  Speichergrenzen: Status {st:#x}, Art {impl} (1 = eigene Zählung, 0 = Kernel ohne misc-Controller)")
    root, version = cgroup_root()
    if root is None:
        line(st == 0 and impl == 0, "ohne misc-Controller keine Grenzen")
        print("OFFEN Speichergrenzen: dieser Kernel bietet keinen eingehängten misc-Controller")
        return
    if not line(st == 0 and impl == 1, f"Speichergrenzen vorhanden (cgroup v{version} unter {root})"):
        return
    where, control = f"{root}/nvrs-grenze", f"{root}/cgroup.subtree_control"
    enabled = True
    if version == 2:
        with open(control) as names:
            enabled = "misc" in names.read().split()
        if not enabled:
            with open(control, "w") as names:
                names.write("+misc")
    made = not os.path.isdir(where)
    if made:
        os.mkdir(where)
    fd = os.open(where, os.O_RDONLY)
    try:
        st, _ = rm.control(ctl, client, client, SET_LIMITS, 24, struct.pack("<iIQQ", fd, gpu, 64 * MIB, 256 * MIB))
        if not line(st == 0, f"Grenzen setzen: Status {st:#x}"):
            return
        sys.stdout.flush()
        child = os.fork()
        if child == 0:
            global bad
            bad = 1
            try:
                bad = 0
                limited(where, gpu)
            except (OSError, struct.error) as error:
                line(False, f"Programm in der cgroup: {error}")
            finally:
                sys.stdout.flush()
                os._exit(1 if bad else 0)
        _, status = os.waitpid(child, 0)
        line(status == 0, f"Programm in der cgroup: Status {status}")
        st, now = limits(ctl, client, fd, gpu)
        line(st == 0 and now is not None and now[2] == 0, f"nach dem Ende des Programms: {now}")
    finally:
        os.close(fd)
        if made:
            os.rmdir(where)
        if not enabled:
            with open(control, "w") as names:
                names.write("-misc")


def caps():
    for minor in (1, 2):
        path = f"/dev/nvidia-caps/nvidia-cap{minor}"
        try:
            st = os.stat(path)
            print(f"INFO  {path}: {os.major(st.st_rdev)}:{os.minor(st.st_rdev)}, Modus {st.st_mode & 0o777:o}")
        except OSError:
            print(f"INFO  {path} fehlt (kommt mit dem nächsten Kaltstart in Stage 1, Prüfung dann mit nvd39)")


def run(query):
    """query(ctl, client, sub, out) with a client, a device and a subdevice on GPU 0."""
    out = {}
    rm.run_subdevice_probe(0, out, query)
    if "error" in out:
        line(False, f"RM: {out['error']}")


def everything(ctl, client, sub, out):
    gpu = int(out["gpu_id"], 16)
    parts = (("Watchdog", lambda: watchdog(ctl, client, sub)), ("I2C", lambda: i2c(ctl, client, sub)),
             ("Speichergrenzen", lambda: memacct(ctl, client, sub, gpu)))
    for name, part in parts:
        try:
            part()
        except (OSError, struct.error) as error:
            line(False, f"{name}: {error}")
    caps()


if __name__ == "__main__":
    if sys.argv[1:2] == ["watchdog"]:
        run(hold(sys.argv[2]))
    else:
        signal.signal(signal.SIGALRM, rm._expired)
        signal.alarm(90)
        try:
            run(everything)
        except rm.DeadlineExpired:
            line(False, "keine Antwort in 90 s")
    print("RESULT PASS" if not bad else f"RESULT FAIL ({bad})", flush=True)
    sys.exit(1 if bad else 0)
