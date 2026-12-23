#!/usr/bin/env python3
"""nvrs-capdecode: decodes the answers of selected RM controls from two raw ioctl captures (tools/ioctl_capture,
nvdiag 37), stock against nvdriver, as a table; only fields that identify nothing (no handles, no UUIDs).

    python3 nvrs-capdecode.py STOCK.jsonl NVDRIVER.jsonl

Decoded: NV2080_CTRL_CMD_GR_GET_CTX_BUFFER_SIZE (0x20801218, 16 B: hChannel [in], totalBufferSize u64 at +8 [out]),
the total size of the context buffers of a channel. Stock computes it in the kernel from the buffers it created
(subdeviceCtrlCmdKGrGetCtxBufferSize_IMPL, kernel_graphics.c); nvidia_rs from its own channel's buffers
(kernel/gsp_route.rs). A different total means different context buffers.

Then, for a short list of controls whose answers differ and hold no identifiers, every 32-bit word that differs
(offset, stock, nvdriver), per call: RC_GET_WATCHDOG_INFO (0x20802209, watchdogStatusFlags), SYSTEM_GET_BUILD_VERSION
(0x101, only the two changelist numbers at +32/+36; +8..+31 are pointers), SYSTEM_GET_P2P_CAPS_MATRIX (0x13a),
CLIENT_SET_INHERITED_SHARE_POLICY (0xd04), OS_UNIX MEMACCT_GET_IMPL (0x3d0f), FB_GET_INFO_V2 (0x20801303) and
BUS_GET_INFO_V2 (0x20801823).
"""
import json, struct, sys

CTX_BUFFER_SIZE = 0x20801218
# command -> (name, byte ranges compared; None = the whole buffer)
WORDS = {
    0x20802209: ("RC_GET_WATCHDOG_INFO", None),
    0x101: ("SYSTEM_GET_BUILD_VERSION", [(32, 40)]),
    0x13A: ("SYSTEM_GET_P2P_CAPS_MATRIX", None),
    0xD04: ("CLIENT_SET_INHERITED_SHARE_POLICY", None),
    0x3D0F: ("OS_UNIX_MEMACCT_GET_IMPL", None),
    0x20801303: ("FB_GET_INFO_V2", None),
    0x20801823: ("BUS_GET_INFO_V2", None),
}


def controls(path, cmds):
    """(cmd, status, pout bytes) of every RM control in `cmds`, in order."""
    out = []
    with open(path) as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if int(r.get("nr", "0x0"), 16) != 0x2A or r.get("rc", -1) < 0:
                continue
            top = bytes.fromhex(r["out"])
            if len(top) < 32:
                continue
            cmd = struct.unpack_from("<I", top, 8)[0]
            if cmd in cmds:
                out.append((cmd, struct.unpack_from("<I", top, 28)[0], bytes.fromhex(r.get("pout", ""))))
    return out


def word_diffs(a, b, ranges):
    spans = ranges or [(0, min(len(a), len(b)))]
    for lo, hi in spans:
        for off in range(lo, min(hi, len(a), len(b)) - 3, 4):
            x, y = struct.unpack_from("<I", a, off)[0], struct.unpack_from("<I", b, off)[0]
            if x != y:
                yield off, x, y


def ctx_sizes(path):
    out = []
    with open(path) as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if int(r.get("nr", "0x0"), 16) != 0x2A or r.get("rc", -1) < 0:
                continue
            top = bytes.fromhex(r["out"])
            if len(top) < 32 or struct.unpack_from("<I", top, 8)[0] != CTX_BUFFER_SIZE:
                continue
            st = struct.unpack_from("<I", top, 28)[0]
            p = bytes.fromhex(r.get("pout", ""))
            total = struct.unpack_from("<Q", p, 8)[0] if len(p) >= 16 else None
            out.append((st, total))
    return out


def main(a, b):
    s, n = ctx_sizes(a), ctx_sizes(b)
    print("## GR_GET_CTX_BUFFER_SIZE (Summe der Kontextpuffer je Kanal), in Aufrufreihenfolge")
    print("| Aufruf | Stock Status | Stock Bytes | nvdriver Status | nvdriver Bytes | nvdriver - Stock |")
    print("|---|---|---|---|---|---|")
    for i in range(max(len(s), len(n))):
        ss, sb = s[i] if i < len(s) else (None, None)
        ns, nb = n[i] if i < len(n) else (None, None)
        d = f"{nb - sb:+d}" if sb is not None and nb is not None else "-"
        fmt = lambda v: f"{v} ({v / 2**20:.2f} MiB)" if isinstance(v, int) else "-"
        print(f"| {i + 1} | {ss} | {fmt(sb)} | {ns} | {fmt(nb)} | {d} |")
    sc, nc = controls(a, WORDS), controls(b, WORDS)
    for cmd, (name, ranges) in WORDS.items():
        s1 = [x for x in sc if x[0] == cmd]
        n1 = [x for x in nc if x[0] == cmd]
        print(f"\n## {name} ({cmd:#x}): {len(s1)} Aufrufe Stock, {len(n1)} nvdriver; abweichende 32-Bit-Wörter")
        print("| Aufruf | Offset | Stock | nvdriver |\n|---|---|---|---|")
        for i, (x, y) in enumerate(zip(s1, n1)):
            if x[1] != y[1]:
                print(f"| {i + 1} | Status | {x[1]:#x} | {y[1]:#x} |")
            for off, u, v in word_diffs(x[2], y[2], ranges):
                print(f"| {i + 1} | +{off:#x} | {u:#010x} | {v:#010x} |")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
