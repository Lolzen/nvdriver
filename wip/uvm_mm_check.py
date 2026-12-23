#!/usr/bin/env python3
# HMM H2 check (nvdiag 12): UVM_INITIALIZE, UVM_MM_INITIALIZE and UVM_PAGEABLE_MEM_ACCESS on /dev/nvidia-uvm.
import fcntl, os, struct, sys

DEV = "/dev/nvidia-uvm"
INIT, MM, PMA = 0x30000001, 0x4B, 0x27
fails = 0


def ioc(fd, cmd, buf):
    b = bytearray(buf)
    fcntl.ioctl(fd, cmd, b, True)
    return b


def init(fd):
    return struct.unpack_from("<I", ioc(fd, INIT, struct.pack("<QI4x", 0, 0xDEADBEEF)), 8)[0]


def mm(fd, target):
    return struct.unpack_from("<I", ioc(fd, MM, struct.pack("<iI", target, 0xDEADBEEF)), 4)[0]


def pma(fd):
    b = ioc(fd, PMA, struct.pack("<B3xI", 0xFF, 0xDEADBEEF))
    return b[0], struct.unpack_from("<I", b, 4)[0]


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {name}: 0x{got:x} (want 0x{want:x})", flush=True)


def uvm():
    return os.open(DEV, os.O_RDWR)


a = uvm()
check("UVM_INITIALIZE", init(a), 0)
val, st = pma(a)
check("UVM_PAGEABLE_MEM_ACCESS status", st, 0)
print(f"INFO pageableMemAccess = {val} (0 until H3; stock 615 says 1)", flush=True)
b = uvm()
check("UVM_MM_INITIALIZE binds (was 0x10006)", mm(b, a), 0)
c = uvm()
check("second mm file: INVALID_STATE", mm(c, a), 0x40)
check("mm init on the VA space fd itself: IN_USE", mm(a, a), 0x17)
os.close(b)
d = uvm()
check("after the mm file closed: PAGE_TABLE_NOT_AVAIL", mm(d, a), 0x5D)
for fd in (c, d, a):
    os.close(fd)

# a VA space whose mm was never bound
a = uvm()
check("UVM_INITIALIZE (unbound)", init(a), 0)
os.close(a)

# process exit with the mm file still open: the kernel closes it in exit_files
pid = os.fork()
if pid == 0:
    a = uvm()
    b = uvm()
    os._exit(0 if init(a) == 0 and mm(b, a) == 0 else 1)
_, status = os.waitpid(pid, 0)
check("child bound its mm and exited without closing", os.waitstatus_to_exitcode(status), 0)

# 200 cycles: open, init, bind, close mm file, close VA space
bad = 0
for i in range(200):
    a = uvm()
    b = uvm()
    if init(a) != 0 or mm(b, a) != 0:
        bad += 1
    os.close(b)
    os.close(a)
check("200 bind/close cycles with a non-zero status", bad, 0)
print("RESULT", "PASS" if fails == 0 else f"FAIL ({fails})", flush=True)
sys.exit(1 if fails else 0)
