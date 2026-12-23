#!/usr/bin/env python3
"""nvrs-ce-probe: read-only copy-engine map of GPU 0 under whichever driver is loaded, one JSON object on stdout.

For each copy engine COPY0..COPY19 (NV2080_ENGINE_TYPE_COPY0 = 9) it asks NV2080_CTRL_CMD_CE_GET_CE_PCE_MASK
(0x20802a02, 8 B: ceEngineType, pceMask) and NV2080_CTRL_CMD_CE_GET_CAPS_V2 (0x20802a03, 8 B: ceEngineType,
capsTbl[2] + padding); then NV2080_CTRL_CMD_CE_GET_ALL_CAPS (0x20802a0a, 136 B) once. Also the graphics engine's
info list, NV2080_CTRL_CMD_GR_GET_INFO_V2 (0x20801228, 528 B: grInfoListSize, grInfoList[0x3f] {index, data},
grRouteInfo), every index 0..0x3e, and NV2080_CTRL_CMD_GR_GET_CAPS_V2 (0x20801227, 48 B: capsTbl[23], grRouteInfo,
bCapsPopulated). And on the device, NV0080_CTRL_CMD_FIFO_GET_ENGINE_CONTEXT_PROPERTIES (0x801707, 12 B: engineId,
alignment, size; NON_PRIVILEGED) for every context buffer id 0..0x19: the sizes and alignments the GR context
buffers are created from (ctrl0080fifo.h). Only controls that read state, on a client of its own that it frees again: what nvidia-smi does
too. Layouts: OGKM 615.71.09 ctrl2080ce.h, ctrl0080gr.h.

    python3 nvrs-ce-probe.py > ~/ce-$(lsmod | grep -q '^nvidia_rs' && echo nvdriver || echo stock).json
    python3 nvrs-ce-probe.py --compare STOCK.json NVDRIVER.json     (the fields that differ, as a table)
"""
import fcntl, json, os, struct, sys

def iowr(nr, size):
    return (3 << 30) | (size << 16) | (ord('F') << 8) | nr

ESC_FREE, ESC_CONTROL, ESC_ALLOC = 0x29, 0x2a, 0x2b
ESC_ATTACH_GPUS_TO_FD = 200 + 12  # NV_IOCTL_BASE + 12; without it the device alloc is refused (0x1b), nv.c:2780
NVOS64, NVOS54, NVOS00 = "<IIIIQQIIII", "<IIIIQII", "<IIII"

def ioctl(fd, nr, fmt, *vals):
    buf = bytearray(struct.pack(fmt, *vals))
    fcntl.ioctl(fd, iowr(nr, len(buf)), buf, True)
    return struct.unpack(fmt, buf)

def alloc(fd, root, parent, new, cls, params=b""):
    p = bytearray(params) if params else None
    addr = 0
    if p is not None:
        import ctypes
        cbuf = (ctypes.c_char * len(p)).from_buffer(p)
        addr = ctypes.addressof(cbuf)
    r = ioctl(fd, ESC_ALLOC, NVOS64, root, parent, new, cls, addr, 0, len(p) if p else 0, 0, 0, 0)
    return r[8], r[2]

def control(fd, client, obj, cmd, params):
    import ctypes
    p = bytearray(params)
    cbuf = (ctypes.c_char * len(p)).from_buffer(p)
    r = ioctl(fd, ESC_CONTROL, NVOS54, client, obj, cmd, 0, ctypes.addressof(cbuf), len(p), 0)
    del cbuf
    return r[6], bytes(p)

def main():
    mods = {l.split()[0] for l in open("/proc/modules")}
    out = {"driver": "nvidia_rs" if "nvidia_rs" in mods else "stock" if "nvidia" in mods else "unknown"}
    fd = os.open("/dev/nvidiactl", os.O_RDWR)
    # deviceConstruct refuses (0x1b) unless this process holds an open fd on the GPU's node:
    # osIsGpuAccessible -> nv_is_gpu_accessible (iterate_fd over current->files), nv.c:6086, device.c:143
    gfd = os.open("/dev/nvidia0", os.O_RDWR)
    st, client = alloc(fd, 0, 0, 0, 0)
    if st:
        sys.exit(f"client alloc status {st:#x}")
    try:
        st, ids = control(fd, client, client, 0x214, b"\xff" * 384)
        gpu = struct.unpack_from("<I", ids)[0]
        out["gpu_ids_status"] = st
        att = bytearray(b"\xff" * 132); struct.pack_into("<I", att, 0, gpu); struct.pack_into("<I", att, 128, 0)
        st, _ = control(fd, client, client, 0x215, bytes(att))
        out["attach_status"] = st
        a = bytearray(struct.pack("<I", gpu))
        fcntl.ioctl(fd, iowr(ESC_ATTACH_GPUS_TO_FD, len(a)), a, True)
        dev, sub = 0x10001, 0x20001
        st, _ = alloc(fd, client, client, dev, 0x80, bytes(56))
        out["device_status"] = st
        st, _ = alloc(fd, client, dev, sub, 0x2080, bytes(4))
        out["subdevice_status"] = st
        if st:
            print(json.dumps(out, indent=1)); return
        ces = {}
        for i in range(20):
            e = {}
            st, p = control(fd, client, sub, 0x20802a02, struct.pack("<II", 9 + i, 0))
            e["pce_mask_status"] = st
            if st == 0:
                e["pce_mask"] = hex(struct.unpack_from("<I", p, 4)[0])
            st, p = control(fd, client, sub, 0x20802a03, struct.pack("<I", 9 + i) + bytes(4))
            e["caps_status"] = st
            if st == 0:
                e["caps"] = p[4:6].hex()
            ces[f"COPY{i}"] = e
        out["ce"] = ces
        st, p = control(fd, client, sub, 0x20802a0a, bytes(136))
        out["all_caps_status"] = st
        if st == 0:
            out["all_caps"] = p.hex()
        gi = bytearray(528)
        struct.pack_into("<I", gi, 0, 0x3f)
        for i in range(0x3f):
            struct.pack_into("<II", gi, 4 + 8 * i, i, 0)
        st, p = control(fd, client, sub, 0x20801228, bytes(gi))
        out["gr_info_status"] = st
        if st == 0:
            out["gr_info"] = {f"{i:#04x}": struct.unpack_from("<I", p, 8 + 8 * i)[0] for i in range(0x3f)}
        props = {}
        for e in range(0x1a):
            st, p = control(fd, client, dev, 0x801707, struct.pack("<III", e, 0, 0))
            props[f"{e:#04x}"] = [st] + (list(struct.unpack_from("<II", p, 4)) if st == 0 else [])
        out["ctx_props"] = props
        st, p = control(fd, client, sub, 0x20801227, bytes(48))
        out["gr_caps_status"] = st
        if st == 0:
            out["gr_caps"] = p[:23].hex()
            out["gr_caps_populated"] = p[40]
    finally:
        ioctl(fd, ESC_FREE, NVOS00, client, 0, client, 0)
        os.close(fd)
        os.close(gfd)
    print(json.dumps(out, indent=1))

def compare(a, b):
    """Prints every field of two probe results (stock, nvdriver) that differs, GR info indices by name."""
    names = {0x0c: "SM_VERSION", 0x0d: "MAX_WARPS_PER_SM", 0x13: "MAX_SP_PER_SM", 0x14: "LITTER_NUM_GPCS",
             0x17: "LITTER_NUM_TPC_PER_GPC", 0x1a: "TIMESLICE_ENABLED", 0x1d: "GPU_CORE_COUNT",
             0x20: "LITTER_NUM_SM_PER_TPC", 0x22: "RT_CORE_COUNT", 0x23: "TENSOR_CORE_COUNT",
             0x2c: "MAX_SUBCONTEXT_COUNT", 0x34: "GFX_CAPABILITIES"}
    s, n = (json.load(open(x)) for x in (a, b))
    print("| Feld | Stock | nvdriver |\n|---|---|---|")
    for k in sorted(set(s) | set(n)):
        if k in ("driver", "ce", "gr_info", "ctx_props"):
            continue
        if s.get(k) != n.get(k):
            print(f"| {k} | {s.get(k)} | {n.get(k)} |")
    for c in sorted(set(s.get("ce", {})) | set(n.get("ce", {})), key=lambda x: int(x[4:])):
        if s.get("ce", {}).get(c) != n.get("ce", {}).get(c):
            print(f"| ce.{c} | {s.get('ce', {}).get(c)} | {n.get('ce', {}).get(c)} |")
    pnames = {0x00: "GRAPHICS (main)", 0x08: "ZCULL", 0x09: "PM", 0x0a: "COMPUTE_PREEMPT", 0x0b: "GRAPHICS_PREEMPT",
              0x0c: "SPILL", 0x0d: "PAGEPOOL", 0x0e: "BETACB", 0x0f: "RTV", 0x10: "PATCH", 0x11: "BUNDLE_CB",
              0x12: "PAGEPOOL_GLOBAL", 0x13: "ATTRIBUTE_CB", 0x14: "RTV_CB_GLOBAL", 0x15: "GFXP_POOL",
              0x16: "GFXP_CTRL_BLK", 0x17: "FECS_EVENT", 0x18: "PRIV_ACCESS_MAP", 0x19: "SETUP"}
    ps, pn = s.get("ctx_props", {}), n.get("ctx_props", {})
    if ps or pn:
        print("\n## FIFO_GET_ENGINE_CONTEXT_PROPERTIES: [Status, Ausrichtung, Größe]\n| ID | Puffer | Stock | nvdriver | |\n|---|---|---|---|---|")
        for k in sorted(set(ps) | set(pn), key=lambda x: int(x, 16)):
            a, b = ps.get(k), pn.get(k)
            fmt = lambda v: "-" if v is None else (f"{v[0]:#x}" if len(v) == 1 else f"{v[0]}, {v[1]:#x}, {v[2]:#x}")
            print(f"| {k} | {pnames.get(int(k, 16), '')} | {fmt(a)} | {fmt(b)} | {'' if a == b else 'ABWEICHEND'} |")
    gs, gn = s.get("gr_info", {}), n.get("gr_info", {})
    for k in sorted(set(gs) | set(gn), key=lambda x: int(x, 16)):
        if gs.get(k) != gn.get(k):
            print(f"| gr_info {k} {names.get(int(k, 16), '')} | {gs.get(k)} | {gn.get(k)} |")


if len(sys.argv) == 4 and sys.argv[1] == "--compare":
    compare(sys.argv[2], sys.argv[3])
else:
    main()
