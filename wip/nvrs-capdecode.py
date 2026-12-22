#!/usr/bin/env python3
"""nvrs-capdecode: decodes the answers of selected RM controls from two raw ioctl captures (tools/ioctl_capture,
nvdiag 37), stock against nvdriver, as a table; only fields that identify nothing (no handles, no UUIDs).

    python3 nvrs-capdecode.py STOCK.jsonl NVDRIVER.jsonl

Decoded: NV2080_CTRL_CMD_GR_GET_CTX_BUFFER_SIZE (0x20801218, 16 B: hChannel [in], totalBufferSize u64 at +8 [out]),
the total size of the context buffers of a channel. Stock computes it in the kernel from the buffers it created
(subdeviceCtrlCmdKGrGetCtxBufferSize_IMPL, kernel_graphics.c); nvidia_rs from its own channel's buffers
(kernel/gsp_route.rs). A different total means different context buffers.
"""
import json, struct, sys

CTX_BUFFER_SIZE = 0x20801218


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


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
