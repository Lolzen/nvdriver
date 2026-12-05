#!/usr/bin/env python3
"""Generate src/nvidia/src/gpu/nvgmc_keys.rs from NVIDIA's 615.71.09 GMCAPI key headers.

Reads `src/nvidia/interface/gmcapi/gmcapi_system_info{,_unstable}.h` (NVGMC_SI_*, the system info and registry
keys the kernel side sends with GMCAPI GSP_INIT) and `gmcapi_gsp_config{,_unstable}.h` (NVGMC_SC_*, the static
config keys GSP-RM answers with) of NVIDIA's open kernel modules at tag 615.71.09. Plain values become `u64`
constants; `hi:lo` bit ranges become `Field`s. `engine::GMC_TO_RM` is `_NV_ENGINE_MAPPINGS` of
`src/kernel/gpu/gpu_engine_type.c` evaluated by the compiler: (NVGMC engine ID, RM_ENGINE_TYPE) for every
1:1 mapping, which is what `gpuGetRmEngineTypeFromGMCEngineId` switches over. `gmcapi::TABLE` is
`interface/gmcapi/gmcapi_table.h` expanded by the compiler the way `gmcapiDispatch` (`src/kernel/core/gmcapi_impl.c`)
expands it: per command its ID, whether the kernel side handles it (`GMCAPI_KERNEL`) or forwards it to GSP-RM
(`GMCAPI_PHYSICAL`), the request and response sizes (0 for `GMCAPI_NONE`, `DYNAMIC` for `GMCAPI_DYNAMIC`) and flags.

    OPEN_GPU_ROOT_615=/path/to/open-gpu-kernel-modules@615.71.09 python3 tools/generate_nvgmc_615.py [--check]
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from oracle_gsp_615 import DEFINES, EXPECTED_SOURCE_VERSION, makefile_flags, tree_version  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "src/nvidia/src/gpu/nvgmc_keys.rs"
HEADERS = {
    "si": ("gmcapi_system_info.h", "gmcapi_system_info_unstable.h"),
    "sc": ("gmcapi_gsp_config.h", "gmcapi_gsp_config_unstable.h"),
}
DEFINE = re.compile(r"^#define\s+NVGMC_(SI|SC)_(\w+)\s+(\S+)")


def collect(root: Path, group: str):
    out = []
    for name in HEADERS[group]:
        path = root / "src/nvidia/interface/gmcapi" / name
        for line in path.read_text().splitlines():
            m = DEFINE.match(line)
            if not m or m.group(1).lower() != group:
                continue
            key, value = m.group(2), m.group(3)
            r = re.fullmatch(r"(\d+):(\d+)", value)
            if r:
                out.append((key, "field", int(r.group(1)), int(r.group(2)), name))
            elif re.fullmatch(r"0x[0-9a-fA-F]+|\d+", value):
                out.append((key, "value", int(value, 0), None, name))
            else:
                raise SystemExit(f"{name}: unhandled value for NVGMC_{group.upper()}_{key}: {value}")
    return out


def engine_map(root: Path):
    rm = root / "src/nvidia"
    text = (rm / "src/kernel/gpu/gpu_engine_type.c").read_text()
    m = re.search(r"^#define _NV_ENGINE_MAPPINGS[\s\S]*?(?=^/\*!)", text, re.MULTILINE)
    probe = "\n".join([
        "#include <stdatomic.h>", "#include <stdio.h>", '#include "nvtypes.h"', '#include "nvport/nvport.h"',
        '#include "ctrl/ctrl2080/ctrl2080gpu.h"', '#include "kernel/gpu/gpu_engine_type.h"',
        '#include "gmcapi/gmcapi_engine_types.h"', m.group(0),
        '#define PRINT(_nv2080, _rm, _gmc) printf("%u %u\\n", (unsigned)(_gmc), (unsigned)(_rm));',
        "int main(void) { _NV_ENGINE_MAPPINGS(PRINT, PRINT) return 0; }", ""])
    with tempfile.TemporaryDirectory() as tmp:
        src, exe = Path(tmp) / "eng.c", Path(tmp) / "eng"
        src.write_text(probe)
        r = subprocess.run(["gcc", "-std=gnu11", "-w", *DEFINES, *makefile_flags(rm), str(src), "-o", str(exe)],
                           cwd=rm, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-4000:])
            raise SystemExit("engine map probe failed")
        out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout
    return [tuple(int(x) for x in line.split()) for line in out.splitlines()]


def gmcapi_table(root: Path):
    rm = root / "src/nvidia"
    probe = "\n".join([
        "#include <stdatomic.h>", "#include <stdio.h>", '#include "nvtypes.h"', '#include "nvstatus.h"', '#include "core/gmcapi_impl.h"',
        '#include "rmgspseq.h"', '#include "gmcapi/gmcapi_vgpu.h"', '#include "gmcapi/gmcapi_gsp.h"',
        "#define SZ(t) (sizeof(t) == sizeof(GMCAPI_NONE) ? 0ull : sizeof(t) == sizeof(GMCAPI_DYNAMIC) ? "
        "0xffffffffull : (unsigned long long)sizeof(t))",
        "#define ROW(local, id, sym, fn, in, out, flags, ...) "
        'printf("%u %d %s %llu %llu %u\\n", (unsigned)(id), local, #sym, SZ(in), SZ(out), (unsigned)(flags));',
        "#define GMCAPI_KERNEL(...) ROW(1, __VA_ARGS__)",
        "#define GMCAPI_PHYSICAL(...) ROW(0, __VA_ARGS__)",
        "int main(void) {", '#include "gmcapi/gmcapi_table.h"', "return 0; }", ""])
    with tempfile.TemporaryDirectory() as tmp:
        src, exe = Path(tmp) / "tab.c", Path(tmp) / "tab"
        src.write_text(probe)
        inc = ["-I", str(rm / "arch/nvalloc/common/inc")]
        r = subprocess.run(["gcc", "-std=gnu11", "-w", *DEFINES, *makefile_flags(rm), *inc, str(src), "-o", str(exe)],
                           cwd=rm, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-4000:])
            raise SystemExit("gmcapi table probe failed")
        out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout
    rows = []
    for line in out.splitlines():
        cid, local, sym, req, resp, flags = line.split()
        rows.append((int(cid), local == "1", sym, int(req), int(resp), int(flags)))
    return rows


def render(root: Path) -> str:
    lines = [
        f"// Generated by tools/generate_nvgmc_615.py from NVIDIA open-gpu-kernel-modules {EXPECTED_SOURCE_VERSION} "
        "(interface/gmcapi); do not edit.",
        "//! GMCAPI NVKV keys: `si` = `NVGMC_SI_*` (system info and registry, sent with `GSP_INIT`),",
        "//! `sc` = `NVGMC_SC_*` (static config, returned by `GSP_INIT`).",
        "",
        "/// A `hi:lo` bit range of a flags word (`DRF` style).",
        "#[derive(Clone, Copy, Debug, PartialEq, Eq)]",
        "pub struct Field {",
        "    pub hi: u32,",
        "    pub lo: u32,",
        "}",
        "",
        "impl Field {",
        "    /// `NVKV_NUM64(field, value)`: `value` masked to the field width and shifted into place.",
        "    pub const fn num64(self, value: u64) -> u64 {",
        "        let width = self.hi - self.lo + 1;",
        "        let mask = if width >= 64 {",
        "            u64::MAX",
        "        } else {",
        "            (1u64 << width) - 1",
        "        };",
        "        (value & mask) << self.lo",
        "    }",
        "    /// `NVKV_VAL64(field, word)`",
        "    pub const fn val64(self, word: u64) -> u64 {",
        "        let width = self.hi - self.lo + 1;",
        "        let mask = if width >= 64 {",
        "            u64::MAX",
        "        } else {",
        "            (1u64 << width) - 1",
        "        };",
        "        (word >> self.lo) & mask",
        "    }",
        "}",
    ]
    for group in ("si", "sc"):
        lines += ["", "#[rustfmt::skip]", f"pub mod {group} {{", "    use super::Field;"]
        current = None
        for key, kind, a, b, header in collect(root, group):
            if header != current:
                lines.append(f"    // {header}")
                current = header
            if kind == "field":
                lines.append(f"    pub const {key}: Field = Field {{ hi: {a}, lo: {b} }};")
            else:
                lines.append(f"    pub const {key}: u64 = {a:#x};")
        lines.append("}")
    pairs = engine_map(root)
    lines += ["", "/// `_NV_ENGINE_MAPPINGS` (`gpu_engine_type.c`): (NVGMC engine ID, RM_ENGINE_TYPE).",
              "#[rustfmt::skip]", "pub mod engine {",
              "    pub const GMC_TO_RM: &[(u32, u32)] = &["]
    lines += [f"        ({g:#x}, {r}),"  for g, r in pairs]
    lines += ["    ];", "}"]
    lines += ["", "/// `gmcapi_table.h` as `gmcapiDispatch` sees it.", "#[rustfmt::skip]", "pub mod gmcapi {",
              "    /// Size marker for `GMCAPI_DYNAMIC` payloads.", "    pub const DYNAMIC: u32 = 0xffff_ffff;",
              "    /// `GMCAPI_FLAGS_FIRE_AND_FORGET`", "    pub const FLAGS_FIRE_AND_FORGET: u32 = 0x1;",
              "    #[derive(Clone, Copy, Debug, PartialEq, Eq)]", "    pub struct Entry {",
              "        pub id: u32,", "        /// `GMCAPI_KERNEL`: handled on the CPU; otherwise forwarded to GSP-RM.",
              "        pub kernel: bool,", "        pub name: &'static str,", "        pub request_size: u32,",
              "        pub response_size: u32,", "        pub flags: u32,", "    }",
              "    pub const TABLE: &[Entry] = &["]
    for cid, local, sym, req, resp, flags in gmcapi_table(root):
        lines.append(f'        Entry {{ id: {cid:#x}, kernel: {str(local).lower()}, name: "{sym}", '
                     f"request_size: {'DYNAMIC' if req == 0xFFFFFFFF else req}, "
                     f"response_size: {'DYNAMIC' if resp == 0xFFFFFFFF else resp}, flags: {flags:#x} }},")
    lines += ["    ];", "}"]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.environ.get("OPEN_GPU_ROOT_615", ""))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    root = Path(args.root) if args.root else None
    if root is None or not (root / "version.mk").is_file() or tree_version(root) != EXPECTED_SOURCE_VERSION:
        print(f"need --root or OPEN_GPU_ROOT_615 pointing at open-gpu-kernel-modules {EXPECTED_SOURCE_VERSION}")
        return 2
    text = render(root)
    if args.check:
        same = OUT.is_file() and OUT.read_text() == text
        print("nvgmc keys: " + ("up to date" if same else "DIFFER"))
        return 0 if same else 1
    OUT.write_text(text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
