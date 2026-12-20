#!/usr/bin/env python3
"""DRM removal check (nvdiag 29): a DRM client that holds the native nvidia_rs_drm device must not hold the GPU's
removal, and after the removal its mappings and ioctls must be dead.

Run as root by nvdiag.sh case 29, with the GPU's card node and a work directory:

    drm_removal_check.py /dev/dri/cardN DIR

Phase 1 (device present): opens the card, creates a dumb buffer, maps it through the card (MAP_DUMB) and through an
exported DMA-BUF, writes a pattern and reads it back. Then writes DIR/ready and waits for DIR/phase, which nvdiag
writes once the unbind of the GPU returned ("after-unbind") or did not return in time ("timeout").

Phase 2: probes each mapping in a child process (SIGBUS expected once the device is gone), issues ioctls (ENODEV
expected), then closes everything and writes DIR/closed with the time. One line per check: "CHECK <name>: <value>",
then "RESULT PASS" or "RESULT FAIL (n)". Under "timeout" the device is still there (the old behaviour: the removal
waits for this client), which the checks report as such.
"""
import ctypes as C
import errno
import mmap
import os
import signal
import sys
import time

LIBC = C.CDLL(None, use_errno=True)
LIBC.ioctl.argtypes = [C.c_int, C.c_ulong, C.c_void_p]
LIBC.ioctl.restype = C.c_int


def _iowr(nr, size):
    return (3 << 30) | (size << 16) | (ord("d") << 8) | nr


def _iow(nr, size):
    return (1 << 30) | (size << 16) | (ord("d") << 8) | nr


class DrmVersion(C.Structure):
    _fields_ = [("major", C.c_int), ("minor", C.c_int), ("patch", C.c_int),
                ("name_len", C.c_size_t), ("name", C.c_void_p),
                ("date_len", C.c_size_t), ("date", C.c_void_p),
                ("desc_len", C.c_size_t), ("desc", C.c_void_p)]


class CreateDumb(C.Structure):
    _fields_ = [("height", C.c_uint32), ("width", C.c_uint32), ("bpp", C.c_uint32), ("flags", C.c_uint32),
                ("handle", C.c_uint32), ("pitch", C.c_uint32), ("size", C.c_uint64)]


class MapDumb(C.Structure):
    _fields_ = [("handle", C.c_uint32), ("pad", C.c_uint32), ("offset", C.c_uint64)]


class PrimeHandle(C.Structure):
    _fields_ = [("handle", C.c_uint32), ("flags", C.c_uint32), ("fd", C.c_int32)]


class GemClose(C.Structure):
    _fields_ = [("handle", C.c_uint32), ("pad", C.c_uint32)]


class CardRes(C.Structure):
    _fields_ = [("fb_id_ptr", C.c_uint64), ("crtc_id_ptr", C.c_uint64), ("connector_id_ptr", C.c_uint64),
                ("encoder_id_ptr", C.c_uint64), ("count_fbs", C.c_uint32), ("count_crtcs", C.c_uint32),
                ("count_connectors", C.c_uint32), ("count_encoders", C.c_uint32), ("min_width", C.c_uint32),
                ("max_width", C.c_uint32), ("min_height", C.c_uint32), ("max_height", C.c_uint32)]


DRM_IOCTL_VERSION = _iowr(0x00, C.sizeof(DrmVersion))
DRM_IOCTL_GEM_CLOSE = _iow(0x09, C.sizeof(GemClose))
DRM_IOCTL_PRIME_HANDLE_TO_FD = _iowr(0x2D, C.sizeof(PrimeHandle))
DRM_IOCTL_MODE_GETRESOURCES = _iowr(0xA0, C.sizeof(CardRes))
DRM_IOCTL_MODE_CREATE_DUMB = _iowr(0xB2, C.sizeof(CreateDumb))
DRM_IOCTL_MODE_MAP_DUMB = _iowr(0xB3, C.sizeof(MapDumb))

PATTERN = bytes(range(256)) * 16  # 4 KiB


def ioctl(fd, req, arg):
    """0 or the errno name."""
    if LIBC.ioctl(fd, req, C.byref(arg)) == 0:
        return "0"
    return errno.errorcode.get(C.get_errno(), str(C.get_errno()))


def log(msg):
    print(msg, flush=True)


def probe(mm, name):
    """Reads the first byte of the mapping in a child: 'readable', 'SIGBUS', 'SIGSEGV' or the exit status."""
    if mm is None:
        return "not mapped"
    pid = os.fork()
    if pid == 0:
        try:
            ok = mm[0:len(PATTERN)] == PATTERN
            os._exit(0 if ok else 3)
        except BaseException:
            os._exit(4)
    _, status = os.waitpid(pid, 0)
    if os.WIFSIGNALED(status):
        return signal.Signals(os.WTERMSIG(status)).name
    code = os.WEXITSTATUS(status)
    return {0: "readable (pattern intact)", 3: "readable (pattern changed)"}.get(code, "exit %d" % code)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    card, workdir = sys.argv[1], sys.argv[2]
    fails = []

    fd = os.open(card, os.O_RDWR | os.O_CLOEXEC)
    name = C.create_string_buffer(64)
    ver = DrmVersion(name_len=63, name=C.cast(name, C.c_void_p))
    log("CHECK version: %s name=%s" % (ioctl(fd, DRM_IOCTL_VERSION, ver), name.value.decode(errors="replace")))

    dumb = CreateDumb(height=768, width=1024, bpp=32)
    rc = ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, dumb)
    log("CHECK create_dumb: %s handle=%d pitch=%d size=%d" % (rc, dumb.handle, dumb.pitch, dumb.size))
    if rc != "0":
        log("RESULT FAIL (create_dumb)")
        return 1
    mdumb = MapDumb(handle=dumb.handle)
    rc = ioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, mdumb)
    log("CHECK map_dumb: %s" % rc)
    card_map = None
    if rc == "0":
        card_map = mmap.mmap(fd, dumb.size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=mdumb.offset)
        card_map[0:len(PATTERN)] = PATTERN
        log("CHECK card_map before: %s" % probe(card_map, "card"))
    else:
        fails.append("map_dumb")

    prime = PrimeHandle(handle=dumb.handle, flags=os.O_RDWR | os.O_CLOEXEC, fd=-1)
    rc = ioctl(fd, DRM_IOCTL_PRIME_HANDLE_TO_FD, prime)
    log("CHECK prime_export: %s" % rc)
    dmabuf_map = None
    if rc == "0":
        try:
            dmabuf_map = mmap.mmap(prime.fd, dumb.size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
            log("CHECK dmabuf_map before: %s" % probe(dmabuf_map, "dmabuf"))
        except OSError as e:
            log("CHECK dmabuf_map before: mmap %s" % errno.errorcode.get(e.errno, e.errno))
    else:
        fails.append("prime_export")

    with open(os.path.join(workdir, "ready"), "w") as f:
        f.write("%.3f\n" % time.time())
    log("INFO ready, waiting for the unbind")
    phase_file = os.path.join(workdir, "phase")
    deadline = time.time() + 300
    while not os.path.exists(phase_file) and time.time() < deadline:
        time.sleep(0.2)
    phase = open(phase_file).read().strip() if os.path.exists(phase_file) else "no phase"
    log("CHECK phase: %s" % phase)
    removed = phase == "after-unbind"
    if not removed:
        fails.append("removal waited for the client (%s)" % phase)

    card_after = probe(card_map, "card")
    log("CHECK card_map after: %s" % card_after)
    dmabuf_after = probe(dmabuf_map, "dmabuf")
    log("CHECK dmabuf_map after: %s" % dmabuf_after)
    if removed:
        if card_map is not None and card_after != "SIGBUS":
            fails.append("card mapping after removal: " + card_after)
        if dmabuf_map is not None and dmabuf_after != "SIGBUS":
            fails.append("dmabuf mapping after removal: " + dmabuf_after)

    res = CardRes()
    rc_res = ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, res)
    log("CHECK getresources after: %s" % rc_res)
    dumb2 = CreateDumb(height=64, width=64, bpp=32)
    rc_dumb2 = ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, dumb2)
    log("CHECK create_dumb after: %s" % rc_dumb2)
    if removed and (rc_res != "ENODEV" or rc_dumb2 != "ENODEV"):
        fails.append("ioctls after removal: getresources %s, create_dumb %s" % (rc_res, rc_dumb2))

    t0 = time.time()
    log("CHECK gem_close: %s" % ioctl(fd, DRM_IOCTL_GEM_CLOSE, GemClose(handle=dumb.handle)))
    for mm in (card_map, dmabuf_map):
        if mm is not None:
            mm.close()
    if prime.fd >= 0:
        os.close(prime.fd)
    os.close(fd)
    with open(os.path.join(workdir, "closed"), "w") as f:
        f.write("%.3f\n" % time.time())
    log("CHECK close: %.3f s" % (time.time() - t0))

    for item in fails:
        log("FAIL " + item)
    log("RESULT PASS" if not fails else "RESULT FAIL (%d)" % len(fails))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
