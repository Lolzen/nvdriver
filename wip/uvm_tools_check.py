#!/usr/bin/env python3
"""Reads the UVM events of a CUDA program through /dev/nvidia-uvm-tools, as a profiler does (nvidia_rs, HMM loaded).

Usage (as the desktop user, alias nvtpunkte): timeout 120 python3 -I uvm_tools_check.py
One kernel writes 4 MiB of mmap() memory that nobody has touched, then the CPU reads it. Expected: GPU faults and
replays; with uvm_hmm_migration=1 also migrations to video memory (GPU fault: cause 2) and back with the CPU faults for
them. The layouts are UvmEventEntry_V2 and UvmToolsEventControlData of uvm_types.h. Last line: RESULT.
"""
import ctypes as C
import fcntl
import mmap
import os
import struct
import sys

PTX = rb"""
.version 7.0
.target sm_52
.address_size 64
.visible .entry store(.param .u64 p)
{
    .reg .b32 %r<8>;
    .reg .b64 %rd<4>;
    ld.param.u64 %rd1, [p];
    mov.u32 %r2, %ctaid.x;
    mov.u32 %r3, %ntid.x;
    mov.u32 %r4, %tid.x;
    mad.lo.s32 %r5, %r2, %r3, %r4;
    mul.wide.u32 %rd2, %r5, 4;
    add.s64 %rd3, %rd1, %rd2;
    st.global.u32 [%rd3], %r5;
    ret;
}
"""
SIZE = 4 << 20
ENTRIES, ENTRY = 4096, 72
INIT_V2, ENABLE, DISABLE = 0x4C, 0x3A, 0x3B
NAMES = {1: "CPU-Fault", 2: "Migration", 3: "GPU-Fault", 4: "Replay", 6: "fataler Fault"}
CAUSES = {1: "Programm", 2: "Kohärenz", 3: "Prefetch", 4: "Verdrängung", 5: "Zugriffszähler"}
bad = 0


def line(ok, text):
    global bad
    bad += not ok
    print(f"{'OK   ' if ok else 'FAIL '} {text}", flush=True)
    return ok


def finish():
    print("RESULT PASS" if not bad else f"RESULT FAIL ({bad})", flush=True)
    sys.stdout.flush()
    os._exit(1 if bad else 0)


cuda = C.CDLL("libcuda.so.1")


def cu(name, *args):
    status = getattr(cuda, name)(*args)
    if status:
        line(False, f"{name} -> {status}")
        finish()


def memory(size, flags):
    mapped = mmap.mmap(-1, size, flags=flags)
    view = (C.c_char * size).from_buffer(mapped)
    return mapped, view, C.addressof(view)


def ioc(fd, cmd, data):
    block = bytearray(data)
    fcntl.ioctl(fd, cmd, block, True)
    return block


def uvm_files():
    for name in os.listdir("/proc/self/fd"):
        try:
            if os.readlink(f"/proc/self/fd/{name}") == "/dev/nvidia-uvm":
                yield int(name)
        except OSError:
            pass


def tracker(tools, queue, control):
    """Binds the tools file to the VA space of libcuda's UVM file; the statuses of the files that did not do."""
    refused = {}
    for fd in sorted(uvm_files()):
        block = struct.pack("<QQQ16sIII4x", queue, ENTRIES, control, b"\0" * 16, 1, fd, 0xFFFFFFFF)
        status = struct.unpack_from("<I", ioc(tools, INIT_V2, block), 48)[0]
        if status == 0:
            return True, refused
        refused[fd] = hex(status)
    return False, refused


def events(queue, control):
    ahead, behind, put_ahead, _ = struct.unpack_from("<4I", control, 0)
    found = [bytes(queue[ENTRY * (i % ENTRIES):ENTRY * (i % ENTRIES) + ENTRY])
             for i in range(ahead, ahead + (put_ahead - ahead) % ENTRIES)]
    dropped = {i: n for i, n in enumerate(struct.unpack_from("<64Q", control, 16)) if n}
    return found, dropped


def main():
    cu("cuInit", 0)
    device, context, module, store = C.c_int(), C.c_void_p(), C.c_void_p(), C.c_void_p()
    cu("cuDeviceGet", C.byref(device), 0)
    cu("cuCtxCreate_v2", C.byref(context), 0, device)
    cu("cuModuleLoadData", C.byref(module), C.c_char_p(PTX))
    cu("cuModuleGetFunction", C.byref(store), module, b"store")
    try:
        tools = os.open("/dev/nvidia-uvm-tools", os.O_RDWR | os.O_CLOEXEC)
    except OSError as error:
        line(False, f"/dev/nvidia-uvm-tools: {error}")
        finish()
    line(True, "/dev/nvidia-uvm-tools geöffnet")
    queue_map, queue, queue_at = memory(ENTRIES * ENTRY, mmap.MAP_PRIVATE)
    control_map, control, control_at = memory(mmap.PAGESIZE, mmap.MAP_PRIVATE)
    bound, refused = tracker(tools, queue_at, control_at)
    if not line(bound, f"Ereignis-Warteschlange angelegt (abgelehnte UVM-Dateien: {refused or 'keine'})"):
        finish()
    mask = sum(1 << kind for kind in NAMES)
    status = struct.unpack_from("<I", ioc(tools, ENABLE, struct.pack("<QI4x", mask, 0xFFFFFFFF)), 8)[0]
    line(status == 0, f"Ereignisse einschalten: Status {status:#x}")

    data_map, data, data_at = memory(SIZE, mmap.MAP_PRIVATE)
    pointer = C.c_uint64(data_at)
    params = (C.c_void_p * 1)(C.addressof(pointer))
    cu("cuLaunchKernel", store, SIZE // 4 // 256, 1, 1, 256, 1, 1, 0, None, params, None)
    cu("cuCtxSynchronize")
    words = (C.c_uint32 * (SIZE // 4)).from_address(data_at)
    line(all(words[i] == i for i in range(0, SIZE // 4, 1021)), "Daten des Kernels stimmen")
    status = struct.unpack_from("<I", ioc(tools, DISABLE, struct.pack("<QI4x", mask, 0xFFFFFFFF)), 8)[0]
    line(status == 0, f"Ereignisse ausschalten: Status {status:#x}")

    found, dropped = events(queue, control)
    counts = {}
    for entry in found:
        counts[entry[0]] = counts.get(entry[0], 0) + 1
    print("INFO  Ereignisse: " + (", ".join(f"{NAMES.get(k, k)} {n}" for k, n in sorted(counts.items())) or "keine"))
    print(f"INFO  verworfen: {dropped or 'keine'}")
    inside = [e for e in found if e[0] == 3 and data_at <= struct.unpack_from("<Q", e, 8)[0] < data_at + SIZE]
    line(bool(inside), f"GPU-Faults im Speicher des Kernels: {len(inside)}")
    line(counts.get(4, 0) > 0, f"Replays: {counts.get(4, 0)}")
    line(counts.get(6, 0) == 0, f"keine fatalen Faults: {counts.get(6, 0)}")
    try:
        with open("/sys/module/nvidia_rs/parameters/uvm_hmm_migration") as value:
            migration = value.read().strip() == "Y"
    except OSError:
        migration = False
    if migration:
        moved, causes, backwards = [0, 0], {}, 0
        for entry in (e for e in found if e[0] == 2):
            address, size, begin, end = struct.unpack_from("<QQQQ", entry, 16)
            if data_at <= address < data_at + SIZE:
                moved[0 if struct.unpack_from("<H", entry, 6)[0] else 1] += size
                causes[CAUSES.get(entry[1], entry[1])] = causes.get(CAUSES.get(entry[1], entry[1]), 0) + 1
                backwards += end < begin
        print(f"INFO  Gründe der Migrationen: {causes}")
        line(moved[0] > 0, f"in den Grafikspeicher verschoben: {moved[0] >> 10} KiB")
        line(moved[1] > 0, f"zurück verschoben: {moved[1] >> 10} KiB")
        line(backwards == 0, f"Zeiten der Migrationen in Ordnung: {backwards} verkehrt")
        line(counts.get(1, 0) > 0, f"CPU-Faults: {counts.get(1, 0)}")
    os.close(tools)
    line(True, "Warteschlange geschlossen")
    finish()


main()
