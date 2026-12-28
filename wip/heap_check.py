#!/usr/bin/env python3
"""615-2: compares this driver's FB region, heap and FB_STATS_GET (tools/probe_fb_stats.py output) with stock's reference.

Usage: heap_check.py FB_STATS_JSON REFERENCE_JSON [SMI_Q_JSONL]
Prints the region table, the heap CUDA reports (NV2080_CTRL_FB_INFO_INDEX 0x9, KiB, = cuDeviceTotalMem), the
difference to stock and one PASS or FAIL line per check. SMI_Q_JSONL is nvidia-smi -q under nv_ioctl_capture: its
0x90e70113 (InfoROM black box) has to answer NOT_SUPPORTED as stock does on this board. Stock 615.71.09 on the RTX 4090: region 0x65a0000..0x5ec5affff, heap 25333661696 bytes.
"""
import json
import sys


def load(path):
    with open(path) as f:
        return json.load(f)


BBX_GET_LAST_FLUSH_TIME = 0x90E70113
NOT_SUPPORTED = 0x56


def reservations(entry):
    """An FB_STATS entry without what is in use now: the reserved sizes, in total and per owner."""
    owners = entry.get("owners_by_tag_minus_min") or {}
    return {"reserved_heap": entry["reserved_heap"], "reserved": entry["reserved"],
            "owners": {k: v["rsvd"] for k, v in owners.items() if v["rsvd"]}}


def fb_stats_differences(got, ref):
    out = [f"{k}: {got.get(k)} statt {ref[k]}" for k in ("total", "os", "gsp_carveout", "misc_reserved")
           if got.get(k) != ref[k]]
    for side in ("cpu", "gsp"):
        a, b = reservations(got[side]), reservations(ref[side])
        out += [f"{side} {k}: {a[k]} statt {b[k]}" for k in a if a[k] != b[k]]
    return out


def bbx_statuses(path):
    """The status of every 0x90e70113 in a recording: NVOS54_PARAMETERS, cmd at byte 8, status at 28."""
    found = []
    with open(path) as f:
        for line in f:
            try:
                o = json.loads(line)
                if o.get("nr") != "0x2a":
                    continue
                top = bytes.fromhex(o["out"])
            except (ValueError, KeyError):
                continue
            if int.from_bytes(top[8:12], "little") == BBX_GET_LAST_FLUSH_TIME:
                found.append(int.from_bytes(top[28:32], "little"))
    return found


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
    return ok


def main():
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        return 2
    try:
        got = load(sys.argv[1])
    except (OSError, ValueError) as e:
        print(f"FAIL fb-stats nicht lesbar: {e}")
        return 1
    try:
        ref = load(sys.argv[2])
    except (OSError, ValueError):
        ref = None
    print(f"driver: {got.get('driver', '?')}")
    regions = got.get("fb_regions") or []
    for r in regions:
        print(f"region {r['base']}..{r['limit']} reserved {r['reserved']} tag {r['tag']}")
    heap = (got.get("fb_info_kib") or {}).get("0x9")
    if heap is None:
        print(f"FAIL kein Heap (fb_info_status {got.get('fb_info_status')})")
        return 1
    heap *= 1024
    print(f"heap (CUDA total_mem) {heap} = {heap:#x}")
    if not ref:
        print("INFO keine Stock-Referenz")
        return 0
    ref_heap = ref["fb_info_kib"]["0x9"] * 1024
    ref_base = int(ref["fb_regions"][0]["base"], 16)
    base = int(regions[0]["base"], 16) if regions else 0
    d = heap - ref_heap
    print(f"stock heap {ref_heap} = {ref_heap:#x}, region base {ref_base:#x}")
    print(f"Differenz Heap {'+' if d >= 0 else '-'}{abs(d):#x}, Regionsanfang {base - ref_base:+#x}")
    ok = [check("Heap = Stock", d == 0)]
    span = [(r["base"], r["limit"]) for r in regions]
    ref_span = [(r["base"], r["limit"]) for r in ref["fb_regions"]]
    ok.append(check("Region 0x20801320 = Stock", span == ref_span, "" if span == ref_span else f"{span} statt {ref_span}"))
    if ref.get("fb_stats_status") == 0:
        st = got.get("fb_stats_status")
        diff = fb_stats_differences(got["fb_stats"], ref["fb_stats"]) if st == 0 else [f"Status {st}"]
        ok.append(check("FB_STATS_GET 0x2080132f = Stock", not diff, "; ".join(diff)))
    if len(sys.argv) == 4:
        try:
            bbx = bbx_statuses(sys.argv[3])
        except OSError:
            bbx = []
        if bbx:
            ok.append(check("0x90e70113 = 0x56", set(bbx) == {NOT_SUPPORTED}, ", ".join(map(hex, bbx))))
        else:
            print("INFO 0x90e70113 nicht im Mitschnitt von nvidia-smi -q")
    print("RESULT " + ("PASS" if all(ok) else "DIFF"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
