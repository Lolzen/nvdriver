#!/usr/bin/env python3
"""GSP-RM RPC interface of one open-gpu-kernel-modules release: what kernel RM sends and receives.

Extracted from the release's own sources, never typed in by hand:

- ``functions`` / ``events``: ``NV_VGPU_MSG_FUNCTION_*`` / ``NV_VGPU_MSG_EVENT_*`` from
  ``inc/kernel/vgpu/rpc_global_enums.h``. The numbering is per release (580.178.04 has
  ``NVLINK_ABM_FABRIC_HEALTH_MASK_UPDATE`` at 0x1023, 615.71.09 and later put ``TRIGGER_BUGCHECK`` there).
- ``dispatch``: every ``case NV_VGPU_MSG_EVENT_*`` of ``_kgspProcessRpcEvent`` (``kernel_gsp.c``) with the
  handler it calls, the RPC structure the handler reads (``rpc_<name>_v<major>_<minor>``) and the digest of the
  handler's body (comments and blank space dropped), so a release whose handler changed is seen.
- ``bootup_unlocked``: the events ``_kgspProcessRpcEvent`` processes while polling at boot without the API lock.
- ``layouts``: the C layout (natural alignment, as the x86-64 and aarch64 ABIs lay them out) of every structure
  a dispatched handler reads, and of the request structures nvidia_rs sends (``SENT``).

Used by ``tools/driver_profile.py add`` (``rpc.json`` of a profile) and for the 580.178.04 base the module
``src/nvidia/src/gpu/gsp_event_base.rs`` reads (``--base``). AGENTS.md section 1: the layouts and the dispatch
come from the release, so a new release is ported by extracting it, and what changed is reported, not guessed.

    python3 tools/gsp_rpc_profile.py --root <ogkm tree> --out <json>
    python3 tools/gsp_rpc_profile.py --base [--check]     # analysis/gsp-rpc/580.178.04.json -> gsp_event_base.rs
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_JSON = ROOT / "analysis/gsp-rpc/580.178.04.json"
BASE_RS = ROOT / "src/nvidia/src/gpu/gsp_event_base.rs"

# request structures nvidia_rs fills (the senders in rpc.c name them; looked up by prefix, newest version)
SENT = ("rpc_ecc_notifier_write_ack", "rpc_set_guest_system_info", "rpc_idle_channels", "rpc_update_bar_pde",
        "rpc_switch_to_vga", "rpc_log", "rpc_init_gsp_trace_crash_buffer", "rpc_gpu_exec_reg_ops",
        "rpc_dump_protobuf_component",
        # the element of rpc_idle_channels' channel_list
        "idle_channel_list",
        # what rpc_gpu_exec_reg_ops carries: its params (the control's fields in the RPC's own order), their route
        # info, and the operations array after them
        "gpu_exec_reg_ops", "NV2080_CTRL_GPU_EXEC_REG_OPS_PARAMS", "NV2080_CTRL_GR_ROUTE_INFO", "NV2080_CTRL_GPU_REG_OP")

SCALARS = {"NvU8": 1, "NvS8": 1, "NvBool": 1, "char": 1, "NvU16": 2, "NvS16": 2, "NvU32": 4, "NvS32": 4,
           "NvV32": 4, "NvHandle": 4, "NV_STATUS": 4, "NvU64": 8, "NvS64": 8, "NvP64": 8, "RmPhysAddr": 8}


def die(msg):
    print(f"gsp_rpc_profile: {msg}", file=sys.stderr)
    sys.exit(1)


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def function_body(name: str, text: str):
    """The definition of C function `name` (signature through closing brace), or None."""
    for m in re.finditer(r"(?m)^(?:[A-Za-z_][\w \t\*]*?\b)?" + re.escape(name) + r"\s*(?:\n\s*)?\(", text):
        i = m.end()
        depth = 1
        while depth and i < len(text):
            depth += {"(": 1, ")": -1}.get(text[i], 0)
            i += 1
        j = i
        while j < len(text) and text[j] in " \t\r\n":
            j += 1
        if j >= len(text) or text[j] != "{":
            continue
        depth = 0
        for k in range(j, len(text)):
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            if depth == 0:
                return text[m.start():k + 1]
    return None


def digest(body: str) -> str:
    norm = re.sub(r"\s+", " ", strip_comments(body)).strip()
    return hashlib.sha256(norm.encode()).hexdigest()


def enums(tree: Path) -> "tuple[dict, dict]":
    text = (tree / "src/nvidia/inc/kernel/vgpu/rpc_global_enums.h").read_text(errors="replace")
    fns = {m.group(1): int(m.group(2), 0) for m in re.finditer(r"X\(RM,\s*(\w+),\s*(\w+)\)", text)}
    evs = {m.group(1): int(m.group(2), 0) for m in re.finditer(r"\bE\((\w+),\s*(0x[0-9a-fA-F]+|\d+)\)", text)}
    if "NUM_FUNCTIONS" not in fns or "NUM_EVENTS" not in evs:
        die("rpc_global_enums.h: no NUM_FUNCTIONS / NUM_EVENTS")
    return fns, evs


class Layouts:
    """C structure layouts from the generated RPC and SDK structure headers."""

    def __init__(self, tree: Path):
        gen = tree / "src/nvidia/generated"
        self.text = strip_comments((gen / "g_rpc-structures.h").read_text(errors="replace")
                                   + (gen / "g_sdk-structures.h").read_text(errors="replace")
                                   + (tree / "src/nvidia/inc/kernel/vgpu/rpc_headers.h").read_text(errors="replace"))
        self.enums = set(re.findall(r"typedef enum\b[^{;]*\{[^}]*\}\s*(\w+)\s*;", self.text))
        self.tree = tree
        self.defs = None
        self.cache = {}

    def define(self, name: str) -> int:
        if self.defs is None:
            self.defs = {}
            for d in ("src/common/sdk/nvidia/inc", "src/nvidia/inc", "src/nvidia/generated", "src/common/inc"):
                for h in sorted((self.tree / d).rglob("*.h")):
                    for m in re.finditer(r"(?m)^\s*#\s*define\s+(\w+)\s+\(?\s*(0x[0-9a-fA-F]+|\d+)[uU]?[lL]*\s*\)?[ \t]*$",
                                         strip_comments(h.read_text(errors="replace"))):
                        v = m.group(2)
                        self.defs.setdefault(m.group(1), int(v, 16) if v.lower().startswith("0x") else int(v, 10))
        if name not in self.defs:
            raise KeyError(f"array size {name}")
        return self.defs[name]

    def names(self, prefix: str) -> list:
        return sorted(set(re.findall(r"typedef struct (" + re.escape(prefix) + r"_v[0-9A-Fa-f]+_[0-9A-Fa-f]+)\b",
                                     self.text)))

    def layout(self, name: str) -> dict:
        if name in self.cache:
            return self.cache[name]
        m = re.search(r"typedef (struct|union) " + re.escape(name) + r"\s*\{(.*?)\}\s*" + re.escape(name)
                      + r"\s*;", self.text, re.S)
        if not m:
            raise KeyError(f"structure {name}")
        union = m.group(1) == "union"
        off, align, fields, end = 0, 1, [], 0
        for decl in m.group(2).split(";"):
            decl = re.sub(r"NV_ALIGN_BYTES\(\d+\)", "", decl).strip()
            if not decl:
                continue
            d = re.fullmatch(r"(?:struct\s+)?(\w+)\s+(\w+)\s*((?:\[[^\]]*\])*)", decl)
            if not d:
                raise KeyError(f"{name}: declaration {decl!r}")
            ty, field, dims = d.groups()
            if ty in SCALARS:
                size = a = SCALARS[ty]
            elif ty in self.enums:
                size = a = 4
            else:
                sub = self.layout(ty)
                size, a = sub["bytes"], sub["align"]
            count, flexible = 1, False
            for dim in re.findall(r"\[([^\]]*)\]", dims):
                dim = dim.strip()
                if dim == "":
                    flexible = True
                    count = 0
                else:
                    count *= (int(dim, 16) if dim.lower().startswith("0x") else int(dim, 10)) \
                        if re.fullmatch(r"0x[0-9a-fA-F]+|\d+", dim) else self.define(dim)
            off = 0 if union else (off + a - 1) // a * a
            align = max(align, a)
            fields.append({"name": field, "offset": off, "size": size, "count": count, "type": ty,
                           **({"flexible": True} if flexible else {})})
            off += size * count
            end = max(end, off)
        out = {"bytes": (end + align - 1) // align * align, "align": align, "fields": fields}
        self.cache[name] = out
        return out


def dispatch(tree: Path) -> "tuple[list, list]":
    src = (tree / "src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c").read_text(errors="replace")
    sw = function_body("_kgspProcessRpcEvent", src)
    if sw is None:
        die("kernel_gsp.c: no _kgspProcessRpcEvent")
    code = strip_comments(sw)
    split = code.find("switch(event)")
    if split < 0:
        split = code.find("switch (event)")
    if split < 0:
        die("_kgspProcessRpcEvent: no switch over the event")
    unlocked = re.findall(r"case\s+NV_VGPU_MSG_EVENT_(\w+)\s*:", code[:split])
    out = []
    for m in re.finditer(r"case\s+NV_VGPU_MSG_EVENT_(\w+)\s*:\s*(?:nvStatus\s*=\s*)?(\w+)\s*\(", code[split:]):
        event, handler = m.groups()
        body = function_body(handler, src)
        if body is None:
            die(f"_kgspProcessRpcEvent: handler {handler} of {event} not found")
        st = re.search(r"\b(rpc_\w+_v[0-9A-Fa-f]+_[0-9A-Fa-f]+)\s*\*\s*rpc_params", body)
        if not st:
            pm = re.search(r"RPC_PARAMS\(\s*(\w+)\s*,\s*(_v[0-9A-Fa-f]+_[0-9A-Fa-f]+)\s*\)", body)
            st = pm and (f"rpc_{pm.group(1)}{pm.group(2)}",)
        out.append({"event": event, "handler": handler, "body_sha256": digest(body),
                    "structure": (st.group(1) if hasattr(st, "group") else st[0]) if st else None})
    # events handled elsewhere: listed in the switch without a handler call (GSP_INIT_DONE: _kgspRpcRecvPoll)
    for m in re.finditer(r"case\s+NV_VGPU_MSG_EVENT_(\w+)\s*:\s*//", sw[sw.find("switch(event)"):]):
        if not any(d["event"] == m.group(1) for d in out):
            out.append({"event": m.group(1), "handler": None, "body_sha256": None, "structure": None})
    return out, unlocked


def bugcodes(tree: Path) -> list:
    """`OS_BUG_CHECK_BUGCODE_STR` (`g_os_nvoc.h`): the text `osBugCheck` panics with, by bug code."""
    text = (tree / "src/nvidia/generated/g_os_nvoc.h").read_text(errors="replace")
    m = re.search(r"#define OS_BUG_CHECK_BUGCODE_STR\s*\\\s*\{(.*?)\}", text, re.S)
    if not m:
        die("g_os_nvoc.h: no OS_BUG_CHECK_BUGCODE_STR")
    return re.findall(r'"([^"]*)"', m.group(1))


# Enumerations an event's handler switches on, by the name the RpcAbi carries them under. The members are numbered
# per release (GPU_RECOVERY_EVENT_TYPE: 580.178.04 has SYS_REBOOT = 2, GPU_REBOOT = 3; 615.71.09 has SYS_OS_REBOOT = 2,
# SYS_SYSTEM_REBOOT = 3, GPU_BUS_RESET = 4), so the kernel looks a value up by name.
ENUM_VALUES = {"recovery_types": "GPU_RECOVERY_EVENT_TYPE"}


def enum_values(tree: Path, typedef: str) -> list:
    """The members of ``typedef enum { ... } <typedef>;`` in rpc_headers.h, prefix stripped, as ``[name, value]``."""
    text = strip_comments((tree / "src/nvidia/inc/kernel/vgpu/rpc_headers.h").read_text(errors="replace"))
    m = re.search(r"typedef enum\b[^{;]*\{([^}]*)\}\s*" + typedef + r"\s*;", text)
    if not m:
        die(f"rpc_headers.h: no enum {typedef}")
    out, nxt = [], 0
    for item in (i.strip() for i in m.group(1).split(",")):
        if not item:
            continue
        name, _, val = (x.strip() for x in item.partition("="))
        if val:
            nxt = int(val.rstrip("uUlL"), 16 if val.lower().startswith("0x") else 10)
        out.append([name.removeprefix(typedef + "_"), nxt])
        nxt += 1
    return out


def _define(text: str, name: str):
    m = re.search(r"(?m)^\s*#\s*define\s+" + re.escape(name) + r"\s+(\S+)", text)
    return m.group(1) if m else None


def _int(v: str) -> int:
    v = v.strip("()").rstrip("uUlL")
    return int(v, 16) if v.lower().startswith("0x") else int(v, 10)


def rats_record_bytes(tree: Path, name: str) -> int:
    """`sizeof(name)` for the RATS record types of cl90cdtrace.h: a `#define`/`typedef` alias chain ending in
    `NV_RATS_RECORD_SIZE_<suffix>` (a record with a union states its size there) or in a structure of scalars."""
    text = strip_comments((tree / "src/common/sdk/nvidia/inc/class/cl90cdtrace.h").read_text(errors="replace"))
    for _ in range(8):
        alias = _define(text, name)
        td = re.search(r"typedef\s+(\w+)\s+" + re.escape(name) + r"\s*;", text)
        if alias:
            name = alias
        elif td:
            name = td.group(1)
        else:
            break
    suffix = re.search(r"_(V\d+)$", name)
    stated = suffix and _define(text, "NV_RATS_RECORD_SIZE_" + suffix.group(1))
    if stated:
        return _int(stated)
    m = re.search(r"typedef struct " + re.escape(name) + r"\s*\{([^{}]*)\}\s*" + re.escape(name) + r"\s*;", text)
    if not m:
        die(f"cl90cdtrace.h: no size for {name}")
    off = 0
    for t, _n in re.findall(r"(\w+)\s+(\w+)\s*;", m.group(1)):
        sz = SCALARS.get(t) or die(f"cl90cdtrace.h: {name}: type {t}")
        off = (off + sz - 1) // sz * sz + sz
    return (off + 7) // 8 * 8


def boot(tree: Path) -> dict:
    """What kgspInitRm (kernel_gsp.c) sends once GSP-RM answers, with the values it sends by default.

    - ``guest_system_info``: NV_RM_RPC_SET_GUEST_SYSTEM_INFO, with the release's VGX version (vgpu_version.h).
      580.178.04 sends it on every GSP client; 615.71.09 and later only from the vGPU guest paths of rpc.c.
    - ``vgx_min_supported``: NV_VGPU_GRIDSW_VERSION_MIN_SUPPORTED_INTERNAL_MAJOR/MINOR (g_rpc-structures.h), the
      oldest VGX version RmRpcSetGuestSystemInfo retries with when the other side asks for an older one.
    - ``trace_crash``: the RATS crash buffer (kgspInitGspTraceCrashBuffer / kgspInitRatsCrashBuffer) and
      INIT_GSP_TRACE_CRASH_BUFFER: on by default (RmGspTraceCrashLogging), the default number of records and the
      size of one; 0 records when the release does not send it.
    """
    src = (tree / "src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c").read_text(errors="replace")
    init = function_body("kgspInitRm_IMPL", src)
    if init is None:
        die("kernel_gsp.c: no kgspInitRm_IMPL")
    init = strip_comments(init)
    vgx = (tree / "src/nvidia/inc/kernel/vgpu/vgpu_version.h").read_text(errors="replace")
    major, minor = _define(vgx, "VGX_MAJOR_VERSION_NUMBER"), _define(vgx, "VGX_MINOR_VERSION_NUMBER")
    if major is None or minor is None:
        die("vgpu_version.h: no VGX_MAJOR/MINOR_VERSION_NUMBER")
    st = (tree / "src/nvidia/generated/g_rpc-structures.h").read_text(errors="replace")
    min_major = _define(st, "NV_VGPU_GRIDSW_VERSION_MIN_SUPPORTED_INTERNAL_MAJOR")
    min_minor = _define(st, "NV_VGPU_GRIDSW_VERSION_MIN_SUPPORTED_INTERNAL_MINOR")
    if min_major is None or min_minor is None:
        die("g_rpc-structures.h: no NV_VGPU_GRIDSW_VERSION_MIN_SUPPORTED_INTERNAL_MAJOR/MINOR")
    out = {"guest_system_info": "NV_RM_RPC_SET_GUEST_SYSTEM_INFO(" in init,
           "vgx_version": [_int(major), _int(minor)],
           "vgx_min_supported": [_int(min_major), _int(min_minor)], "trace_records": 0, "trace_record_bytes": 0}
    call = re.search(r"\b(kgspInit\w*CrashBuffer)\s*\(\s*pGpu", init)
    if call:
        fn = strip_comments(function_body(call.group(1), src) or die(f"kernel_gsp.c: no {call.group(1)}"))
        macro = (tree / "src/nvidia/inc/kernel/gpu/gsp/gsp_trace_rats_macro.h").read_text(errors="replace")
        reg = strip_comments((tree / "src/nvidia/interface/nvrm_registry.h").read_text(errors="replace"))
        on = (_define(macro, "KERNEL_GSP_TRACING_RATS_ENABLED") == "1"
              and _define(reg, "NV_REG_STR_RM_GSP_TRACE_CRASH_LOGGING_DEFAULT")
              == "NV_REG_STR_RM_GSP_TRACE_CRASH_LOGGING_ENABLE"
              and "NV_RM_RPC_INIT_GSP_TRACE_CRASH_BUFFER" in fn)
        rec = re.search(r"bufferSizeBytes\s*=\s*sizeof\((\w+)\)\s*\*\s*bufferSize", strip_comments(src))
        if on:
            if not rec:
                die("kernel_gsp.c: no RATS record size")
            out["trace_records"] = _int(_define(reg, "NV_REG_STR_RM_GSP_TRACE_CRASH_LOGGING_BUFFER_SIZE_DEFAULT"))
            out["trace_record_bytes"] = rats_record_bytes(tree, rec.group(1))
    return out


def reg_ops(tree: Path) -> dict:
    """The limits of NV2080_CTRL_CMD_GPU_EXEC_REG_OPS on a GSP client.

    - ``max_per_rpc``: VGPU_MAX_REGOPS_PER_RPC (rpc_headers.h), the operations rpcGpuExecRegOps_v12_01 sends in one
      RPC.
    - ``access_map_compressed_max``, ``access_map_ranges_max``:
      NV2080_CTRL_INTERNAL_GPU_USER_REGISTER_ACCESS_MAP_MAX_COMPRESSED_SIZE / _MAX_PROFILING_RANGES
      (ctrl2080internal.h), the arrays of NV2080_CTRL_INTERNAL_GPU_GET_USER_REGISTER_ACCESS_MAP_PARAMS that
      gpuConstructUserRegisterAccessMap reads.
    """
    hdr = strip_comments((tree / "src/nvidia/inc/kernel/vgpu/rpc_headers.h").read_text(errors="replace"))
    ctrl = strip_comments((tree / "src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080internal.h")
                          .read_text(errors="replace"))
    out = {}
    for key, text, name in (
            ("max_per_rpc", hdr, "VGPU_MAX_REGOPS_PER_RPC"),
            ("access_map_compressed_max", ctrl, "NV2080_CTRL_INTERNAL_GPU_USER_REGISTER_ACCESS_MAP_MAX_COMPRESSED_SIZE"),
            ("access_map_ranges_max", ctrl, "NV2080_CTRL_INTERNAL_GPU_USER_REGISTER_ACCESS_MAP_MAX_PROFILING_RANGES")):
        v = _define(text, name)
        if v is None:
            die(f"no {name}")
        out[key] = _int(v)
    # the parameter block the limits shape: userRegisterAccessMapSize, compressedSize, compressedData[],
    # profilingRangesSize, profilingRanges[]
    body = re.search(r"typedef struct NV2080_CTRL_INTERNAL_GPU_GET_USER_REGISTER_ACCESS_MAP_PARAMS\s*\{([^}]*)\}", ctrl)
    fields = re.findall(r"(\w+)\s+(\w+)\s*(?:\[[^\]]*\])?\s*;", body.group(1)) if body else []
    if [f[1] for f in fields] != ["userRegisterAccessMapSize", "compressedSize", "compressedData",
                                   "profilingRangesSize", "profilingRanges"]:
        die("NV2080_CTRL_INTERNAL_GPU_GET_USER_REGISTER_ACCESS_MAP_PARAMS changed shape: port gpu::regops")
    return out


def extract(tree: Path) -> dict:
    fns, evs = enums(tree)
    disp, unlocked = dispatch(tree)
    lay = Layouts(tree)
    layouts = {}
    for d in disp:
        if d["structure"]:
            layouts[d["structure"]] = lay.layout(d["structure"])
    sent = {}
    for prefix in SENT:
        names = lay.names(prefix)
        if names:
            sent[prefix] = names[-1]
            layouts[names[-1]] = lay.layout(names[-1])
    return {"functions": fns, "events": evs, "dispatch": disp, "bootup_unlocked": unlocked,
            "sent": sent, "layouts": layouts, "bugcodes": bugcodes(tree), "boot": boot(tree),
            "reg_ops": reg_ops(tree),
            **{k: enum_values(tree, t) for k, t in ENUM_VALUES.items()}}


# ---- Rust rendering (shared with tools/driver_profile.py) ----

def rust_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_abi(name: str, release: str, data: dict) -> str:
    """`pub static <name>: RpcAbi` for crate::gpu::gsp_event (one release)."""
    ev, fn = data["events"], data["functions"]
    lines = [f"#[rustfmt::skip]", f"pub static {name}: RpcAbi = RpcAbi {{",
             f"    release: {rust_str(release)},",
             f"    num_functions: {fn['NUM_FUNCTIONS']},",
             f"    num_events: {ev['NUM_EVENTS']:#x},",
             "    functions: &["]
    lines += [f"        ({rust_str(k)}, {v}),"
              for k, v in sorted(fn.items(), key=lambda kv: kv[1]) if k != "NUM_FUNCTIONS"]
    lines += ["    ],", "    events: &["]
    lines += [f"        ({rust_str(k)}, {v:#x}),"
              for k, v in sorted(ev.items(), key=lambda kv: kv[1]) if k not in ("FIRST_EVENT", "NUM_EVENTS")]
    lines += ["    ],", "    dispatch: &["]
    for d in data["dispatch"]:
        st = rust_str(d["structure"]) if d["structure"] else '""'
        h = rust_str(d["handler"]) if d["handler"] else '""'
        lines.append(f"        Dispatch {{ event: {ev[d['event']]:#x}, name: {rust_str(d['event'])}, handler: {h}, "
                     f"structure: {st} }},")
    lines += ["    ],", "    bootup_unlocked: &["]
    lines += [f"        {ev[e]:#x}," for e in data["bootup_unlocked"]]
    lines += ["    ],", "    bugcodes: &["]
    lines += [f"        {rust_str(b)}," for b in data["bugcodes"]]
    for key in ENUM_VALUES:
        lines += ["    ],", f"    {key}: &["]
        lines += [f"        ({rust_str(n)}, {v})," for n, v in data[key]]
    b = data["boot"]
    lines += ["    ],",
              f"    boot: Boot {{ guest_system_info: {str(b['guest_system_info']).lower()}, "
              f"vgx_version: ({b['vgx_version'][0]:#x}, {b['vgx_version'][1]:#x}), "
              f"vgx_min_supported: ({b['vgx_min_supported'][0]:#x}, {b['vgx_min_supported'][1]:#x}), "
              f"trace_records: {b['trace_records']}, trace_record_bytes: {b['trace_record_bytes']} }},",
              f"    reg_ops: RegOps {{ max_per_rpc: {data['reg_ops']['max_per_rpc']}, "
              f"access_map_compressed_max: {data['reg_ops']['access_map_compressed_max']}, "
              f"access_map_ranges_max: {data['reg_ops']['access_map_ranges_max']} }},",
              "    layouts: &["]
    for sname, l in sorted(data["layouts"].items()):
        lines.append(f"        Struct {{ name: {rust_str(sname)}, bytes: {l['bytes']}, fields: &[")
        for f in l["fields"]:
            lines.append(f"            Field {{ name: {rust_str(f['name'])}, offset: {f['offset']}, "
                         f"size: {f['size']}, count: {f['count']} }},")
        lines.append("        ] },")
    lines += ["    ],", "};"]
    return "\n".join(lines) + "\n"


def render_base(data: dict) -> str:
    head = ("// Generated by tools/gsp_rpc_profile.py --base from analysis/gsp-rpc/580.178.04.json; do not edit.\n"
            "//! The GSP-RM RPC interface of 580.178.04, the release nvidia_rs runs without a driver profile\n"
            "//! (`crate::gpu::gsp_event`).\n\n"
            "use crate::gpu::gsp_event::{Boot, Dispatch, Field, RegOps, RpcAbi, Struct};\n\n")
    return head + render_abi("BASE", "580.178.04", data)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", help="open-gpu-kernel-modules checkout")
    ap.add_argument("--out", help="write the extraction here (JSON)")
    ap.add_argument("--base", action="store_true", help="render gsp_event_base.rs from the 580.178.04 JSON")
    ap.add_argument("--check", action="store_true", help="with --base: fail if the file is not current")
    a = ap.parse_args()
    if a.root:
        data = extract(Path(a.root))
        text = json.dumps(data, indent=1, sort_keys=True) + "\n"
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(text)
        else:
            sys.stdout.write(text)
    if a.base:
        want = render_base(json.loads(BASE_JSON.read_text()))
        import subprocess
        r = subprocess.run(["rustfmt", "--edition", "2021"], input=want, capture_output=True, text=True)
        if r.returncode != 0:
            die("rustfmt: " + r.stderr)
        want = r.stdout
        have = BASE_RS.read_text() if BASE_RS.is_file() else ""
        if a.check:
            if have != want:
                die(f"{BASE_RS.relative_to(ROOT)} is not current; run tools/gsp_rpc_profile.py --base")
            print(f"ok {BASE_RS.relative_to(ROOT)}")
        elif have != want:
            BASE_RS.write_text(want)
            print(f"wrote {BASE_RS.relative_to(ROOT)}")
    if not a.root and not a.base:
        ap.error("--root or --base")
    return 0


if __name__ == "__main__":
    sys.exit(main())
