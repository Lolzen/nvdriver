#!/usr/bin/env python3
"""615-2 heap gap: compares this driver's FB region and heap (tools/probe_fb_stats.py output) with stock's reference.

Usage: heap_check.py FB_STATS_JSON REFERENCE_JSON
Prints the region table, the heap CUDA reports (NV2080_CTRL_FB_INFO_INDEX 0x9, KiB, = cuDeviceTotalMem) and the
difference to stock. Stock 615.71.09 on the RTX 4090: region 0x65a0000..0x5ec5affff, heap 25333661696 bytes.
"""
import json
import sys


def load(path):
    with open(path) as f:
        return json.load(f)


def main():
    if len(sys.argv) != 3:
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
    print("RESULT " + ("PASS Heap = Stock" if d == 0 else "DIFF"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
