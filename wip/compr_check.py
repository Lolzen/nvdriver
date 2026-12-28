#!/usr/bin/env python3
"""Reads what the memory compression of this GPU needs (SD-109, sleep with compressed memory), stock driver or nvidia_rs.

Usage: timeout -k 10 60 python3 compr_check.py [GPU_INDEX]     (alias nvkompr)

Two non-privileged queries through one RM client; nothing is written to the GPU:
* NV0080_CTRL_CMD_FB_GET_COMPBIT_STORE_INFO (0x801306), answered by GSP-RM: how comptags are allocated
  (comptaglineAllocationPolicy, 3 = raw mode) and how large the compression backing store is. 615.71.09 and later: 88
  bytes with cbcRegionSize at 80, which stock adds to the memory GSP-RM saves itself into (mem_mgr_pwr_mgmt.c:369-385);
  580: 80 bytes, stock adds Size.
* NV2080_CTRL_CMD_FB_GET_INFO_V2 (0x20801303), answered by the CPU-RM: 1TO1_COMPTAG_ENABLED (0x28) as a cross-check,
  COMPRESSION_SIZE (0x1) and SUSPEND_RESUME_RSVD_SIZE (0x29).
The RM calls are those of tools/probe_fb_stats.py. Exit status: 0 answered, 1 not, 3 deadline expired.
"""
import os
import signal
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import probe_fb_stats as rm

POLICY = {0: "Legacy", 1: "1:1", 2: "1:4", 3: "Raw"}
MIB = 1 << 20
# GSP-RM's own video memory saved for S3 on the RTX 4090 with 615.71.09, without the backing store (nvts3, 27.12.)
GSP_SAVE = 0x32D0000
# most that nvidia_rs can name to GSP-RM today: a list of 4 KiB pages, 8 bytes each, in 4 RPC records of 64 KiB (rounded
# down for their headers)
SAVE_LIMIT = 127 * MIB


def decode_store(raw):
    """NV0080_CTRL_FB_GET_COMPBIT_STORE_INFO_PARAMS, 80 (580) or 88 bytes."""
    size, address, space, lines = struct.unpack_from("<QQII", raw, 0)
    return {"size": size, "address": address, "space": space, "max_line": lines,
            "policy": struct.unpack_from("<I", raw, 56)[0],
            "region": struct.unpack_from("<Q", raw, 80)[0] if len(raw) >= 88 else size}


def gpu_and_minor(ctl, client, index):
    """The id of probed GPU `index` and its /dev/nvidiaN minor."""
    st, probed = rm.control(ctl, client, client, 0x214, 384)
    ids = [i for i in struct.unpack_from("<32I", probed) if i != 0xFFFFFFFF]
    if st or index >= len(ids):
        raise OSError(f"keine GPU {index} (Status {st:#x})")
    st, raw = rm.control(ctl, client, client, 0x21B, 12, struct.pack("<I", ids[index]))
    if st:
        raise OSError(f"PCI info {st:#x}")
    bdf = "{:04x}:{:02x}:{:02x}.0".format(*struct.unpack_from("<IHH", raw, 4))
    minor = rm.device_minor(bdf)
    if minor is None:
        raise OSError(f"kein Device Minor für {bdf}")
    return ids[index], minor


def query(index):
    """(RM version, store or its error status, {FB info index: value} or its error status)."""
    ctl, dev, client = os.open("/dev/nvidiactl", os.O_RDWR), None, 0
    try:
        q = rm.ioctl(ctl, rm.ESC_CHECK_VERSION, struct.pack("<II64s", ord("2"), 0, b""))
        version = bytes(q[8:72]).split(b"\0", 1)[0]
        rm.ioctl(ctl, rm.ESC_CHECK_VERSION, struct.pack("<II64s", 0, 0, version))
        client, st = rm.alloc(ctl, 0, 0, 0, 0)
        if st:
            raise OSError(f"RM-Client {st:#x}")
        gpu, minor = gpu_and_minor(ctl, client, index)
        dev = os.open(f"/dev/nvidia{minor}", os.O_RDWR)  # the open initializes the GPU
        st, _ = rm.control(ctl, client, client, 0x215, 132, struct.pack("<32I", gpu, *([0xFFFFFFFF] * 31)))
        if st:
            raise OSError(f"attach {st:#x}")
        st, raw = rm.control(ctl, client, client, 0x205, 32, struct.pack("<I", gpu))
        if st:
            raise OSError(f"id info {st:#x}")
        dev_inst, sub_inst = struct.unpack_from("<II", raw, 8)
        rm.ioctl(dev, rm.ESC_REGISTER_FD, struct.pack("<i", ctl))
        device, st = rm.alloc(ctl, client, client, 0x5AA50020, 0x80, struct.pack("<I", dev_inst).ljust(128, b"\0"))
        if st:
            raise OSError(f"device {st:#x}")
        sub, st = rm.alloc(ctl, client, device, 0x5AA50030, 0x2080, struct.pack("<I", sub_inst).ljust(64, b"\0"))
        if st:
            raise OSError(f"subdevice {st:#x}")
        version = version.decode(errors="replace")
        st, raw = rm.control(ctl, client, device, 0x801306, 80 if version.startswith("580.") else 88)
        store = st or decode_store(raw)
        indices = (0x28, 0x1, 0x29)
        st, raw = rm.control(ctl, client, sub, 0x20801303, 4 + 8 * 128,
                             struct.pack("<I", len(indices)) + b"".join(struct.pack("<II", i, 0) for i in indices))
        info = st or {i: struct.unpack_from("<I", raw, 8 + 8 * n)[0] for n, i in enumerate(indices)}
        return version, store, info
    finally:
        if client:
            try:
                rm.ioctl(ctl, rm.ESC_FREE, struct.pack("<IIII", client, client, client, 0))
            except OSError:
                pass
        if dev is not None:
            os.close(dev)
        os.close(ctl)


def verdict(store, info):
    """The lines after the raw values."""
    out = []
    if isinstance(store, dict):
        policy = store["policy"]
        if policy == 3:
            out.append("OK    Raw-Modus wie auf der RTX 3090 (die Seitengröße zeigt erst der Kernel-Log mit ga10x_raw_compr=1)")
        else:
            out.append(f"OFFEN Modus {POLICY.get(policy, policy)}: ga10x_raw_compr greift hier nicht")
        if isinstance(info, dict) and (info[0x28] == 1) != (policy == 1):
            out.append(f"OFFEN widerspricht 1TO1_COMPTAG_ENABLED={info[0x28]}")
        need = GSP_SAVE + (store["region"] + 0xFFF & ~0xFFF)
        fits = need <= SAVE_LIMIT
        out.append(f"{'OK   ' if fits else 'OFFEN'} S3: GSP-RM sichert {need / MIB:.1f} MiB, Grenze {SAVE_LIMIT // MIB} MiB"
                   + ("" if fits else ": Grenze anheben"))
    return out


def main():
    try:
        version, store, info = query(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    except OSError as e:
        print(f"FAIL  Abfrage gescheitert: {e}")
        return 1
    print(f"RM {version}, {'nvdriver' if os.path.isdir('/sys/module/nvidia_rs') else 'Stock'}")
    if isinstance(store, dict):
        print(f"comptaglineAllocationPolicy {store['policy']} ({POLICY.get(store['policy'], '?')})")
        print(f"cbcRegionSize {store['region']:#x} ({store['region'] / MIB:.1f} MiB), Size {store['size']:#x}, "
              f"AddressSpace {store['space']}, MaxCompbitLine {store['max_line']:#x}")
    else:
        print(f"FAIL  0x801306 Status {store:#x}")
    if isinstance(info, dict):
        print(f"1TO1_COMPTAG_ENABLED {info[0x28]}, COMPRESSION_SIZE {info[0x1]:#x}, "
              f"SUSPEND_RESUME_RSVD_SIZE {info[0x29]:#x}")
    else:
        print(f"FAIL  0x20801303 Status {info:#x}")
    print("\n".join(verdict(store, info)))
    return 0 if isinstance(store, dict) and isinstance(info, dict) else 1


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, rm._expired)
    signal.alarm(rm.DEADLINE_S)
    try:
        rc = main()
    except rm.DeadlineExpired:
        print(f"FAIL  keine Antwort in {rm.DEADLINE_S} s")
        rc = 3
    raise SystemExit(rc)
