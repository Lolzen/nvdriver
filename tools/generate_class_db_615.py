#!/usr/bin/env python3
"""The CPU-RM class database of the 615.71.09 RM on AD10x, for NV0080_CTRL_CMD_GPU_GET_CLASSLIST_V2 under 615.

    python3 tools/generate_class_db_615.py --extract OPEN_GPU_ROOT_615   # -> analysis/closed-driver-615/class-db-ad10x.json
    python3 tools/generate_class_db_615.py [--check]                     # -> src/nvidia/src/gpu/class_db_615.rs

`gpuInitEngineOrder` (gpu.c) builds `engineOrder.pClassDescriptors` as `gpuGetGenericClassList` (all on ENG_GPU),
then `gpuGetNoEngClassList_<chip>` (ENG_GPU), then `gpuGetEngClassDescriptorList_<chip>` (generated/g_gpu_class_list.c);
`gpuBuildClassDB` keeps that order and drops entries with class ~0 or ENG_INVALID. The extraction compiles those lists
from the tree with its own headers, so every class id and the NV2080 engine type of every engine instance are what
the compiler computes. What the RM later removes from the database is decided at run time
(`nv_rs_core::gpu::class_list_615`).
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "analysis/closed-driver-615/class-db-ad10x.json"
TARGET = ROOT / "src/nvidia/src/gpu/class_db_615.rs"
CHIPS = ("AD102", "AD103", "AD104", "AD106", "AD107")
# engine descriptor kinds -> Rust `Eng` variants (an unknown kind fails the extraction)
KINDS = {
    "ENG_GPU": "Gpu", "ENG_KERNEL_FIFO": "KernelFifo", "ENG_DMA": "Dma", "ENG_BUS": "Bus", "ENG_SW": "Sw",
    "ENG_HDACODEC": "HdaCodec", "ENG_KERNEL_MEMORY_SYSTEM": "KernelMemorySystem",
    "ENG_KERNEL_DISPLAY": "KernelDisplay", "ENG_CONF_COMPUTE": "ConfCompute", "ENG_GR": "Gr", "ENG_CE": "Ce",
    "ENG_NVDEC": "Nvdec", "ENG_NVENC": "Nvenc", "ENG_NVJPEG": "Nvjpeg", "ENG_OFA": "Ofa",
}
# NV2080 engine types of indexed engines (ctrl2080gpu.h / cl2080_notification.h), as the compiler sees them
TYPE_NAMES = {"Gr": "GR", "Ce": "COPY", "Nvdec": "NVDEC", "Nvenc": "NVENC", "Nvjpeg": "NVJPEG", "Ofa": "OFA"}


def extract(tree: Path):
    rm = tree / "src/nvidia"
    text = (rm / "generated/g_gpu_class_list.c").read_text()

    def body(name):
        a = text.index(name)
        return text[a:text.index("};", a)]

    generic = re.findall(r"^\s+([A-Z0-9_]+),\s*$", body("genericClassDescriptorList[]"), re.M)
    chips = {}
    for chip in CHIPS:
        noeng = re.findall(r"^\s+([A-Z0-9_]+),\s*$", body(f"gpuGetNoEngClassList_{chip}("), re.M)
        eng = re.findall(r"\{ ([A-Z0-9_]+), ([A-Z_]+)(?:\((\d+)\))? \}", body(f"gpuGetEngClassDescriptorList_{chip}("))
        rows = [(c, "ENG_GPU", None) for c in generic + noeng] + [(c, k, i) for c, k, i in eng]
        chips[chip] = rows
    names = sorted({c for rows in chips.values() for c, _, _ in rows})
    types = sorted({f"NV2080_ENGINE_TYPE_{t}{n}" for t in TYPE_NAMES.values() for n in range(10)})
    src = ['#include "nvtypes.h"', '#include "g_allclasses.h"', '#include "class/cl2080_notification.h"', "#include <stdio.h>", "int main(void) {"]
    src += [f'printf("C {n} %u\\n", (unsigned)({n}));' for n in names]
    src += [f'#ifdef {t}\nprintf("T {t} %u\\n", (unsigned)({t}));\n#endif' for t in types]
    src.append("return 0; }")
    inc = ["-I", str(rm / "generated"), "-I", str(tree / "src/common/sdk/nvidia/inc"),
           "-I", str(tree / "src/common/sdk/nvidia/inc/class"), "-I", str(rm / "inc"), "-I", str(tree / "src/common/inc")]
    with tempfile.TemporaryDirectory() as d:
        c, exe = Path(d) / "db.c", Path(d) / "db"
        c.write_text("\n".join(src) + "\n")
        r = subprocess.run(["gcc", "-w", "-DNVCPU_X86_64", *inc, str(c), "-o", str(exe)], capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stderr[-3000:])
        out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout
    values = {k: int(v) for t, k, v in (line.split() for line in out.splitlines())}
    db = {}
    for chip, rows in chips.items():
        entries = []
        for cls, kind, index in rows:
            if kind not in KINDS and kind != "ENG_INVALID":
                sys.exit(f"{chip}: unknown engine kind {kind}")
            entries.append([cls, values[cls], kind, int(index) if index else None])
        db[chip] = entries
    engine_types = {k: v for k, v in values.items() if k.startswith("NV2080_ENGINE_TYPE_")}
    version = re.search(r"^NVIDIA_VERSION\s*=\s*(\S+)", (tree / "version.mk").read_text(), re.M).group(1)
    return {"source_version": version, "chips": db, "engine_types": engine_types}


def generate(data) -> str:
    assert data["source_version"] == "615.71.09"
    types = data["engine_types"]
    lines = [
        "//! The CPU-RM class databases of the 615.71.09 RM on AD10x (`gpuInitEngineOrder` + `gpuBuildClassDB`:",
        "//! generic classes, the chip's engine-less classes, the chip's engine classes, entries with class ~0 or",
        "//! ENG_INVALID dropped; order kept), and the NV2080 engine type of each indexed engine instance.",
        "//! Generated by tools/generate_class_db_615.py from analysis/closed-driver-615/class-db-ad10x.json; do not edit.",
        "",
        "use super::class_list_615::Eng::{self, *};",
        "",
    ]
    for chip, entries in data["chips"].items():
        rows = []
        for name, value, kind, index in entries:
            if kind == "ENG_INVALID" or value == 0xFFFF_FFFF:
                continue
            variant = KINDS[kind]
            if variant in TYPE_NAMES:
                t = types.get(f"NV2080_ENGINE_TYPE_{TYPE_NAMES[variant]}{index}")
                if t is None:
                    sys.exit(f"{chip}: no NV2080 engine type for {kind}({index})")
                rows.append(f"    ({value:#x}, {variant}({t:#x})), // {name}, {kind}({index})")
            else:
                rows.append(f"    ({value:#x}, {variant}), // {name}")
        lines.append(f"/// {chip}.")
        lines.append("#[rustfmt::skip]")
        lines.append(f"pub static {chip}: [(u32, Eng); {len(rows)}] = [")
        lines += rows
        lines.append("];")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--extract", metavar="OPEN_GPU_ROOT_615")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.extract:
        data = extract(Path(args.extract))
        DATA.write_text(json.dumps(data, indent=1) + "\n")
        print(f"{DATA}: {', '.join(f'{c} {len(e)}' for c, e in data['chips'].items())} entries")
    text = generate(json.loads(DATA.read_text()))
    if args.check:
        if TARGET.read_text() != text:
            print(f"{TARGET} is stale")
            return 1
        return 0
    TARGET.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
