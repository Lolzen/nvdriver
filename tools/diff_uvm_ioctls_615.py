#!/usr/bin/env python3
"""Compare the UVM ioctl interface (`/dev/nvidia-uvm`) of two open-gpu-kernel-modules trees: every ioctl number in
`uvm_ioctl.h` / `uvm_linux_ioctl.h` and the exact layout (gdb `ptype /o`) of every `UVM_*_PARAMS` struct, compiled
from each tree's own headers.

    OPEN_GPU_ROOT_580=... OPEN_GPU_ROOT_615=... python3 tools/diff_uvm_ioctls_615.py [--show NAME ...]

Output: one line per ioctl (`same`, `DIFF`, `only580`, `only615`) with its number and 615 size, and a unified diff
of each changed layout.
"""
import argparse
import difflib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HEADERS = ["uvm_linux_ioctl.h", "uvm_ioctl.h"]
DEF = re.compile(r"^#define\s+(UVM_\w+)\s+(UVM_IOCTL_BASE\(\s*\d+\s*\)|0x[0-9a-fA-F]+)", re.M)
TYPEDEF = re.compile(r"\}\s*(UVM_\w+_PARAMS)\s*;")


def collect(root: Path, tmp: Path, tag: str):
    uvm = root / "kernel-open/nvidia-uvm"
    flags = ["-std=gnu11", "-w", "-D__linux__", "-DNV_64_BITS", "-I", str(uvm), "-I", str(root / "kernel-open/common/inc")]
    head = ["#include <stdio.h>", "#include <stddef.h>", '#include "nvtypes.h"', '#include "nvstatus.h"',
            '#include "nv_uvm_types.h"', '#include "uvm_linux_ioctl.h"']
    hdr = tmp / f"uvm-{tag}-h.c"
    hdr.write_text("\n".join(head) + "\n")
    # what the Linux build sees: macros (-dM) and typedefs after preprocessing (WIN32-only ones drop out)
    macros = subprocess.run(["gcc", *flags, "-E", "-dM", str(hdr)], capture_output=True, text=True, check=True).stdout
    pre = subprocess.run(["gcc", *flags, "-E", "-P", str(hdr)], capture_output=True, text=True, check=True).stdout
    declared = {m.group(1) for m in re.finditer(r"^#define\s+(UVM_\w+)\s", macros, re.M)}
    text = "\n".join((uvm / h).read_text() for h in HEADERS)
    ioctls = {n: v for n, v in DEF.findall(text) if n in declared}
    types = sorted(set(TYPEDEF.findall(pre)))
    src, exe = tmp / f"uvm-{tag}.c", tmp / f"uvm-{tag}"
    lines = list(head)
    lines += [f"{t} *probe_{i};" for i, t in enumerate(types)]
    lines.append("int main(void) {")
    for name in ioctls:
        lines.append(f'    printf("{name} %llu\\n", (unsigned long long)({name}));')
    lines.append("    return 0; }")
    src.write_text("\n".join(lines) + "\n")
    r = subprocess.run(["gcc", *flags, "-g", "-O0", str(src), "-o", str(exe)], capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-4000:])
        raise SystemExit(f"probe build failed for {tag}")
    numbers = dict(line.split(" ", 1) for line in
                   subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.splitlines())
    cmd = ["gdb", "-batch", "-nx"]
    for t in types:
        cmd += ["-ex", f"echo @@{t}\\n", "-ex", f"ptype /o {t}"]
    out = subprocess.run(cmd + [str(exe)], capture_output=True, text=True).stdout
    layouts = {}
    for chunk in out.split("@@")[1:]:
        name, _, body = chunk.partition("\n")
        layouts[name.strip()] = "\n".join(" ".join(line.split()) for line in body.splitlines() if line.strip())
    return numbers, layouts


def params_of(name):
    return f"{name}_PARAMS"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root580", default=os.environ.get("OPEN_GPU_ROOT_580", ""))
    ap.add_argument("--root615", default=os.environ.get("OPEN_GPU_ROOT_615", ""))
    ap.add_argument("--show", nargs="*", default=[], help="print these ioctls' 615 layouts")
    args = ap.parse_args()
    if not args.root580 or not args.root615:
        print("need OPEN_GPU_ROOT_580 and OPEN_GPU_ROOT_615")
        return 2
    with tempfile.TemporaryDirectory() as d:
        n5, l5 = collect(Path(args.root580), Path(d), "580")
        n6, l6 = collect(Path(args.root615), Path(d), "615")
    diffs = 0
    names = sorted(set(n5) | set(n6), key=lambda n: int(n6.get(n, n5.get(n))))
    for name in names:
        t = params_of(name)
        if name not in n6 or name not in n5:
            diffs += 1
            where = "only580" if name not in n6 else "only615"
            print(f"{where:7s} {int(n5.get(name, n6.get(name))):#010x} {name}")
            continue
        a, b = l5.get(t), l6.get(t)
        size = re.search(r"total size \(bytes\):\s*(\d+)", b or "")
        same = n5[name] == n6[name] and a == b
        diffs += not same
        print(f"{'same' if same else 'DIFF':7s} {int(n6[name]):#010x} {name} "
              f"({size.group(1) if size else 'no params struct'} bytes)")
        if not same:
            if n5[name] != n6[name]:
                print(f"        number {int(n5[name]):#x} -> {int(n6[name]):#x}")
            for line in difflib.unified_diff((a or "").splitlines(), (b or "").splitlines(), "580", "615",
                                             lineterm="", n=1):
                print("        " + line)
        if name in args.show:
            print("        " + (b or "").replace("\n", "\n        "))
    print(f"{diffs} difference(s)")
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
