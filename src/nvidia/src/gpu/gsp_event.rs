//! The GSP-RM RPC interface per release, and the decoding of GSP-RM's events
//! (`_kgspProcessRpcEvent`, `kernel_gsp.c`).
//!
//! Function and event numbers, the set of events stock kernel RM dispatches, and the C layout of every
//! structure a handler reads differ between releases, under the same names: 580.178.04 numbers
//! `NVLINK_ABM_FABRIC_HEALTH_MASK_UPDATE` 0x1023, 615.71.09 and later give 0x1023 to `TRIGGER_BUGCHECK`;
//! `rpc_rc_triggered_v17_02` grew `rcChannelInfoType`/`instblk*` in 615.71.09 and `bHangDebugDumpStaged` in
//! 620.85.02. None of that is written here: [`RpcAbi`] is extracted from the release's sources by
//! `tools/gsp_rpc_profile.py` (580.178.04: [`base::BASE`]; a driver profile: its `rpc`), and [`decode`] reads
//! every field by its name in the release's layout. What stays here is what does not change with a release: the
//! name of each event and what nvidia_rs does on it (the kernel's `Ga10xGsp::event`).
//!
//! A release whose `_kgspProcessRpcEvent` dispatches an event not in [`HANDLED`], or whose structure lost a field
//! [`decode`] reads ([`REQUIRED`]), fails `gsp_event_tests` (and is reported by `tools/driver_profile.py`): it is
//! ported, not guessed (AGENTS.md section 1).

#[path = "gsp_event_base.rs"]
pub mod base;

/// One member of a C structure (`offset`/`size` in bytes; `count` 0 for a flexible array).
pub struct Field {
    pub name: &'static str,
    pub offset: u32,
    pub size: u32,
    pub count: u32,
}

/// A C structure of the release (`sizeof` is `bytes`).
pub struct Struct {
    pub name: &'static str,
    pub bytes: u32,
    pub fields: &'static [Field],
}

/// One `case` of `_kgspProcessRpcEvent`: the event, the handler it calls and the structure the handler reads
/// (`""`: none; `handler` `""`: listed without a handler, e.g. `GSP_INIT_DONE` handled by `_kgspRpcRecvPoll`).
pub struct Dispatch {
    pub event: u32,
    pub name: &'static str,
    pub handler: &'static str,
    pub structure: &'static str,
}

/// The GSP-RM RPC interface of one release (`tools/gsp_rpc_profile.py`).
pub struct RpcAbi {
    pub release: &'static str,
    pub num_functions: u32,
    pub num_events: u32,
    /// `NV_VGPU_MSG_FUNCTION_*` (name without the prefix, number).
    pub functions: &'static [(&'static str, u32)],
    /// `NV_VGPU_MSG_EVENT_*`.
    pub events: &'static [(&'static str, u32)],
    pub dispatch: &'static [Dispatch],
    /// The events `_kgspProcessRpcEvent` processes while polling at boot without the API lock.
    pub bootup_unlocked: &'static [u32],
    /// `OS_BUG_CHECK_BUGCODE_STR`: the text `osBugCheck` panics with, by bug code (`TRIGGER_BUGCHECK`).
    pub bugcodes: &'static [&'static str],
    /// `GPU_RECOVERY_EVENT_TYPE` (name without the prefix, value): numbered per release.
    pub recovery_types: &'static [(&'static str, u32)],
    /// What `kgspInitRm` sends once GSP-RM answers.
    pub boot: Boot,
    pub layouts: &'static [Struct],
}

/// What `kgspInitRm` sends once GSP-RM answers, with its default values (`tools/gsp_rpc_profile.py`).
pub struct Boot {
    /// `NV_RM_RPC_SET_GUEST_SYSTEM_INFO` before `GET_GSP_STATIC_INFO` (580.178.04 on every GSP client; 615.71.09
    /// and later from the vGPU guest paths only).
    pub guest_system_info: bool,
    /// `VGX_MAJOR_VERSION_NUMBER`, `VGX_MINOR_VERSION_NUMBER` (`vgpu_version.h`).
    pub vgx_version: (u32, u32),
    /// `INIT_GSP_TRACE_CRASH_BUFFER`: records per RATS buffer (`RmGspTraceCrashLoggingBufferSize` default); 0 when
    /// the release does not send it.
    pub trace_records: u32,
    /// `sizeof` one RATS record.
    pub trace_record_bytes: u32,
}

/// `a == b` byte by byte. Comparing names with `==` (or matching on string literals) makes LLVM call `memcmp`, and in
/// the kernel object that libcall goes through the GOT (the precompiled `core` asks for it), a relocation the x86
/// module loader does not take (`tools/check_kernel_module.py`: `no_unsupported_GOT_relocations`).
pub fn name_eq(a: &str, b: &str) -> bool {
    let (a, b) = (a.as_bytes(), b.as_bytes());
    if a.len() != b.len() {
        return false;
    }
    let mut i = 0;
    while i < a.len() {
        if a[i] != b[i] {
            return false;
        }
        i += 1;
    }
    true
}

/// `name` is `prefix` followed by `_v` and more ([`RpcAbi::request`]), compared as [`name_eq`] does.
fn versioned_of(name: &str, prefix: &str) -> bool {
    name.len() > prefix.len() + 2
        && name.is_char_boundary(prefix.len())
        && name_eq(&name[..prefix.len()], prefix)
        && name_eq(&name[prefix.len()..prefix.len() + 2], "_v")
}

impl Struct {
    pub fn field(&self, name: &str) -> Option<&'static Field> {
        self.fields.iter().find(|f| name_eq(f.name, name))
    }
}

impl RpcAbi {
    pub fn function(&self, name: &str) -> Option<u32> {
        self.functions
            .iter()
            .find(|f| name_eq(f.0, name))
            .map(|f| f.1)
    }

    pub fn event(&self, name: &str) -> Option<u32> {
        self.events.iter().find(|e| name_eq(e.0, name)).map(|e| e.1)
    }

    /// The event's name (`NV_VGPU_MSG_EVENT_<name>`) in this release.
    pub fn event_name(&self, id: u32) -> Option<&'static str> {
        self.events.iter().find(|e| e.1 == id).map(|e| e.0)
    }

    /// The `_kgspProcessRpcEvent` case of event `id`; `None`: stock logs it as unexpected and ignores it.
    pub fn dispatched(&self, id: u32) -> Option<&'static Dispatch> {
        self.dispatch.iter().find(|d| d.event == id)
    }

    pub fn layout(&self, name: &str) -> Option<&'static Struct> {
        self.layouts.iter().find(|s| name_eq(s.name, name))
    }

    /// The request structure `rpc_<prefix>_v*` of this release.
    pub fn request(&self, prefix: &str) -> Option<&'static Struct> {
        // the extraction keeps one version per request structure (the newest the release defines)
        self.layouts.iter().find(|s| versioned_of(s.name, prefix))
    }

    /// `osBugCheck`: a code past the table is `OS_BUG_CHECK_BUGCODE_UNKNOWN` (0).
    /// The `GPU_RECOVERY_EVENT_TYPE` member `value` names in this release.
    pub fn recovery_type(&self, value: u32) -> Option<&'static str> {
        self.recovery_types
            .iter()
            .find(|r| r.1 == value)
            .map(|r| r.0)
    }

    pub fn bugcode(&self, code: u32) -> &'static str {
        let i = if (code as usize) < self.bugcodes.len() {
            code as usize
        } else {
            0
        };
        self.bugcodes.get(i).copied().unwrap_or("Unknown Error")
    }

    pub fn is_bootup_unlocked(&self, id: u32) -> bool {
        self.bootup_unlocked.contains(&id)
    }
}

/// The RPC interface in effect: the active driver profile's, else 580.178.04's.
pub fn active() -> &'static RpcAbi {
    match crate::profile::active() {
        Some(p) => p.rpc,
        None => &base::BASE,
    }
}

/// The events nvidia_rs decodes and acts on, by their stock name. Every event any release dispatches from
/// `_kgspProcessRpcEvent` must be here (`gsp_event_tests`).
pub const HANDLED: &[&str] = &[
    "GSP_INIT_DONE",
    "GSP_RUN_CPU_SEQUENCER",
    "POST_EVENT",
    "RC_TRIGGERED",
    "MMU_FAULT_QUEUED",
    "SIM_READ",
    "SIM_WRITE",
    "OS_ERROR_LOG",
    "GPUACCT_PERFMON_UTIL_SAMPLES",
    "PERF_GPU_BOOST_SYNC_LIMITS_CALLBACK",
    "PERF_BRIDGELESS_INFO_UPDATE",
    "SEMAPHORE_SCHEDULE_CALLBACK",
    "TIMED_SEMAPHORE_RELEASE",
    "NVLINK_FAULT_UP",
    "NVLINK_INBAND_RECEIVED_DATA_256",
    "NVLINK_INBAND_RECEIVED_DATA_512",
    "NVLINK_INBAND_RECEIVED_DATA_1024",
    "NVLINK_INBAND_RECEIVED_DATA_2048",
    "NVLINK_INBAND_RECEIVED_DATA_4096",
    "NVLINK_FATAL_ERROR_RECOVERY",
    "NVLINK_IS_GPU_DEGRADED",
    "NVLINK_TRAFFIC_QUIESCE_NOTIFY",
    "NVLINK_ABM_FABRIC_HEALTH_MASK_UPDATE",
    "GPU_GFM_STATE_CHANGE",
    "UCODE_LIBOS_PRINT",
    "VGPU_GSP_PLUGIN_TRIGGERED",
    "VGPU_CONFIG",
    "EXTDEV_INTR_SERVICE",
    "PFM_REQ_HNDLR_STATE_SYNC_CALLBACK",
    "MIG_CI_CONFIG_UPDATE",
    "GSP_LOCKDOWN_NOTICE",
    "UPDATE_GSP_TRACE",
    "GSP_POST_NOCAT_RECORD",
    "FECS_ERROR",
    "RECOVERY_ACTION",
    "ECC_POSSIBLE_ERR_FAST_PATH",
    "PMU_HALTED",
    "TRIGGER_BUGCHECK",
    "UPDATE_GRID_DISPLAYLESS_PARAMS",
    "FORCED_DRIVER_SHUTDOWN",
];

/// How [`decode`] reads a field: one element ([`Reader::opt`], which reads nothing from an array), or the bytes of
/// an array, fixed or flexible ([`Reader::tail`]). The size is the element's.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Shape {
    One,
    Bytes,
}

/// The structure fields [`decode`] reads, per event, with their element size and [`Shape`] (fields marked optional
/// may be absent in a release).
pub const REQUIRED: &[(&str, &[(&str, u32, Shape, bool)])] = &[
    (
        "POST_EVENT",
        &[
            ("hClient", 4, Shape::One, false),
            ("hEvent", 4, Shape::One, false),
            ("notifyIndex", 4, Shape::One, false),
            ("data", 4, Shape::One, false),
            ("info16", 2, Shape::One, false),
            ("status", 4, Shape::One, false),
            ("eventDataSize", 4, Shape::One, false),
            ("bNotifyList", 1, Shape::One, false),
            ("eventData", 1, Shape::Bytes, false),
        ],
    ),
    (
        "RC_TRIGGERED",
        &[
            ("nv2080EngineType", 4, Shape::One, false),
            ("chid", 4, Shape::One, false),
            ("gfid", 4, Shape::One, false),
            ("exceptLevel", 4, Shape::One, false),
            ("exceptType", 4, Shape::One, false),
            ("scope", 4, Shape::One, false),
            ("partitionAttributionId", 2, Shape::One, false),
            ("mmuFaultAddrLo", 4, Shape::One, false),
            ("mmuFaultAddrHi", 4, Shape::One, false),
            ("rcChannelInfoType", 4, Shape::One, true),
            ("instblkAddrLo", 4, Shape::One, true),
            ("instblkAddrHi", 4, Shape::One, true),
            ("instblkAperture", 4, Shape::One, true),
            ("bHangDebugDumpStaged", 1, Shape::One, true),
            ("rcJournalBufferSize", 4, Shape::One, false),
        ],
    ),
    (
        "OS_ERROR_LOG",
        &[
            ("exceptType", 4, Shape::One, false),
            ("runlistId", 4, Shape::One, false),
            ("chid", 4, Shape::One, false),
            ("errString", 1, Shape::Bytes, false),
        ],
    ),
    (
        "GSP_LOCKDOWN_NOTICE",
        &[("bLockdownEngaging", 1, Shape::One, false)],
    ),
    (
        "RECOVERY_ACTION",
        &[
            ("type", 4, Shape::One, false),
            ("value", 1, Shape::One, false),
        ],
    ),
    ("TRIGGER_BUGCHECK", &[("bugCode", 4, Shape::One, false)]),
    (
        "FECS_ERROR",
        &[
            ("grIdx", 4, Shape::One, false),
            ("error_type", 1, Shape::One, false),
        ],
    ),
    ("UPDATE_GSP_TRACE", &[("records", 4, Shape::One, false)]),
    (
        "UCODE_LIBOS_PRINT",
        &[
            ("ucodeEngDesc", 4, Shape::One, false),
            ("libosPrintBufSize", 4, Shape::One, false),
            ("libosPrintBuf", 1, Shape::Bytes, false),
        ],
    ),
];

/// The first event `abi`'s `_kgspProcessRpcEvent` dispatches that nvidia_rs has no handling for (a release that
/// added one is not ported yet).
pub fn unported(abi: &RpcAbi) -> Option<&'static str> {
    abi.dispatch
        .iter()
        .map(|d| d.name)
        .find(|n| !HANDLED.contains(n))
        .or_else(|| {
            abi.recovery_types
                .iter()
                .map(|r| r.0)
                .find(|n| !RECOVERY_TYPES.contains(n))
        })
}

/// The `GPU_RECOVERY_EVENT_TYPE` members the kernel's `RECOVERY_ACTION` handler acts on, by name (every name any
/// supported release uses). A release with another member is reported by [`unported`].
pub const RECOVERY_TYPES: &[&str] = &[
    "REFRESH",
    "GPU_DRAIN_P2P",
    "GPU_REBOOT",
    "GPU_BUS_RESET",
    "SYS_REBOOT",
    "SYS_OS_REBOOT",
    "SYS_SYSTEM_REBOOT",
];

/// The first field [`decode`] reads that `abi`'s structure lacks, sizes differently or gives another [`Shape`]:
/// `(event, field)`.
pub fn missing_field(abi: &RpcAbi) -> Option<(&'static str, &'static str)> {
    for (event, fields) in REQUIRED {
        let Some(d) = abi.dispatch.iter().find(|d| name_eq(d.name, event)) else {
            continue;
        };
        let st = abi.layout(d.structure);
        for (name, size, shape, optional) in fields.iter() {
            let ok = match st.and_then(|s| s.field(name)) {
                // an element read alone must not be an array (Reader::opt would read 0); a byte array may have any
                // count, 0 for a flexible member
                Some(f) => f.size == *size && (*shape == Shape::Bytes || f.count == 1),
                None => *optional,
            };
            if !ok {
                return Some((event, name));
            }
        }
    }
    None
}

/// `RC_CHANNEL_INFO_TYPE_CHANNEL_INFO` (`rc_channel_info.h`, 615.71.09+): `chid` names the channel; otherwise its instance block.
pub const RC_CHANNEL_INFO_TYPE_CHANNEL_INFO: u32 = 0;
/// `ROBUST_CHANNEL_FAST_PATH_ERROR` (`nverror.h`): 580.178.04's RC_TRIGGERED that asks for `ECC_NOTIFIER_WRITE_ACK`.
pub const ROBUST_CHANNEL_FAST_PATH_ERROR: u32 = 141;

/// The `rpc_rc_triggered_v17_02` of the release, the fields 615.71.09 added `None` before it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RcTriggered {
    pub nv2080_engine: u32,
    pub chid: u32,
    pub gfid: u32,
    pub except_level: u32,
    pub except_type: u32,
    pub scope: u32,
    pub partition_attribution_id: u16,
    pub mmu_fault_addr: u64,
    pub channel_info_type: Option<u32>,
    pub instblk_addr: Option<u64>,
    pub instblk_aperture: Option<u32>,
    pub hang_debug_dump_staged: Option<bool>,
    pub journal_bytes: u32,
}

/// `rpc_post_event_v17_00`; `event_data` is what the record holds of `eventData[eventDataSize]`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PostEvent<'a> {
    pub client: u32,
    pub event: u32,
    pub notify_index: u32,
    pub data: u32,
    pub info16: u16,
    pub status: u32,
    pub event_data_size: u32,
    pub notify_list: bool,
    pub event_data: &'a [u8],
}

/// A GSP-RM event as this release's `_kgspProcessRpcEvent` sees it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Event<'a> {
    /// Not a case of this release's switch: stock logs "Unexpected RPC event" and drops it.
    Unexpected {
        name: Option<&'static str>,
    },
    /// Shorter than the structure its handler reads (stock does not check; nvidia_rs drops it).
    Truncated {
        name: &'static str,
        need: u32,
        have: u32,
    },
    InitDone,
    RunCpuSequencer,
    PostEvent(PostEvent<'a>),
    RcTriggered(RcTriggered),
    MmuFaultQueued,
    OsErrorLog {
        except_type: u32,
        runlist: u32,
        chid: u32,
        text: &'a [u8],
    },
    LockdownNotice {
        engaging: bool,
    },
    LibosPrint {
        engine: u32,
        text: &'a [u8],
    },
    NocatRecord,
    EccPossibleErrFastPath,
    PmuHalted,
    ForcedDriverShutdown,
    TriggerBugcheck {
        code: u32,
    },
    RecoveryAction {
        kind: u32,
        value: bool,
    },
    FecsError {
        gr_idx: u32,
        error_type: u8,
    },
    UpdateGspTrace {
        records: u32,
    },
    /// An event whose stock handler acts on a subsystem nvidia_rs does not construct (`Absent::subsystem`).
    Absent(Absent),
}

/// What stock does with an event whose subsystem nvidia_rs does not have, and why that is nothing here.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Absent {
    pub name: &'static str,
    pub handler: &'static str,
    pub subsystem: &'static str,
}

/// The subsystem each remaining stock handler acts on; nvidia_rs constructs none of them (see
/// `docs/GSP_EVENTS.md` for the stock condition under which GSP-RM sends each event).
pub const ABSENT: &[(&str, &str)] = &[
    ("SIM_READ", "simulation (IS_SIMULATION)"),
    ("SIM_WRITE", "simulation (IS_SIMULATION)"),
    (
        "GPUACCT_PERFMON_UTIL_SAMPLES",
        "GPU accounting samples (pSamplesParams)",
    ),
    (
        "PERF_GPU_BOOST_SYNC_LIMITS_CALLBACK",
        "SLI GPU boost sync groups (OBJGPUBOOSTMGR)",
    ),
    (
        "PERF_BRIDGELESS_INFO_UPDATE",
        "SLI GPU boost sync groups (OBJGPUBOOSTMGR)",
    ),
    ("VGPU_CONFIG", "vGPU host configuration (NVA081 objects)"),
    (
        "SEMAPHORE_SCHEDULE_CALLBACK",
        "GF100_DISP_SW semaphores (DispSwObject)",
    ),
    (
        "TIMED_SEMAPHORE_RELEASE",
        "GF100_TIMED_SEMAPHORE_SW (TimedSemaSwObject)",
    ),
    ("NVLINK_FAULT_UP", "NVLink (KernelNvlink)"),
    ("NVLINK_INBAND_RECEIVED_DATA_256", "NVLink (KernelNvlink)"),
    ("NVLINK_INBAND_RECEIVED_DATA_512", "NVLink (KernelNvlink)"),
    ("NVLINK_INBAND_RECEIVED_DATA_1024", "NVLink (KernelNvlink)"),
    ("NVLINK_INBAND_RECEIVED_DATA_2048", "NVLink (KernelNvlink)"),
    ("NVLINK_INBAND_RECEIVED_DATA_4096", "NVLink (KernelNvlink)"),
    ("NVLINK_FATAL_ERROR_RECOVERY", "NVLink (KernelNvlink)"),
    ("NVLINK_IS_GPU_DEGRADED", "NVLink (KernelNvlink)"),
    ("NVLINK_TRAFFIC_QUIESCE_NOTIFY", "NVLink (KernelNvlink)"),
    (
        "NVLINK_ABM_FABRIC_HEALTH_MASK_UPDATE",
        "NVLink fabric (KernelNvlink)",
    ),
    (
        "GPU_GFM_STATE_CHANGE",
        "NVLink fabric manager (KernelNvlink)",
    ),
    ("VGPU_GSP_PLUGIN_TRIGGERED", "vGPU GSP plugin offload"),
    ("EXTDEV_INTR_SERVICE", "external device / G-Sync (OBJGSYNC)"),
    (
        "PFM_REQ_HNDLR_STATE_SYNC_CALLBACK",
        "platform request handler (PlatformRequestHandler)",
    ),
    (
        "MIG_CI_CONFIG_UPDATE",
        "MIG compute instances (KernelMIGManager)",
    ),
    (
        "UPDATE_GRID_DISPLAYLESS_PARAMS",
        "GRID displayless (OBJGRIDDISPLAYLESS)",
    ),
];

fn read(p: &[u8], f: &Field) -> u64 {
    let o = f.offset as usize;
    let mut v = 0u64;
    let n = (f.size as usize).min(8);
    let mut i = 0;
    while i < n {
        v |= u64::from(p[o + i]) << (8 * i);
        i += 1;
    }
    v
}

/// Reads fields of one structure from a payload already checked to hold `sizeof` of it.
#[derive(Clone, Copy)]
struct Reader<'p> {
    p: &'p [u8],
    s: &'static Struct,
}

impl<'p> Reader<'p> {
    fn opt(&self, name: &str) -> Option<u64> {
        self.s
            .field(name)
            .filter(|f| f.count == 1)
            .map(|f| read(self.p, f))
    }

    /// A field [`REQUIRED`] lists as always present (a release without it fails `gsp_event_tests`; read as 0).
    fn u(&self, name: &str) -> u64 {
        self.opt(name).unwrap_or(0)
    }

    /// The bytes of array member `name` the payload holds (at most `max`).
    fn tail(&self, name: &str, max: usize) -> &'p [u8] {
        match self.s.field(name) {
            Some(f) if (f.offset as usize) <= self.p.len() => {
                let start = f.offset as usize;
                let len = if f.count == 0 {
                    self.p.len() - start
                } else {
                    (f.size as usize * f.count as usize).min(self.p.len() - start)
                };
                &self.p[start..start + len.min(max)]
            }
            _ => &[],
        }
    }
}

/// Up to the first NUL.
fn cstr(b: &[u8]) -> &[u8] {
    let n = b.iter().position(|&c| c == 0).unwrap_or(b.len());
    &b[..n]
}

/// Decodes event `function` with payload `p` (the bytes after the RPC message header) as `abi`'s release
/// dispatches it.
pub fn decode<'a>(abi: &RpcAbi, function: u32, p: &'a [u8]) -> Event<'a> {
    let Some(d) = abi.dispatched(function) else {
        return Event::Unexpected {
            name: abi.event_name(function),
        };
    };
    let name = d.name;
    let st = if d.structure.is_empty() {
        None
    } else {
        abi.layout(d.structure)
    };
    let r = match st {
        Some(s) => {
            // a flexible array member counts with its offset only (`sizeof` stops before it)
            if (p.len() as u64) < u64::from(s.bytes) {
                return Event::Truncated {
                    name,
                    need: s.bytes,
                    have: p.len() as u32,
                };
            }
            Some(Reader { p, s })
        }
        None => None,
    };
    let u = |f: &str| r.map_or(0, |r| r.u(f));
    let is = |s: &str| name_eq(name, s);
    if is("GSP_INIT_DONE") {
        Event::InitDone
    } else if is("GSP_RUN_CPU_SEQUENCER") {
        Event::RunCpuSequencer
    } else if is("MMU_FAULT_QUEUED") {
        Event::MmuFaultQueued
    } else if is("ECC_POSSIBLE_ERR_FAST_PATH") {
        Event::EccPossibleErrFastPath
    } else if is("PMU_HALTED") {
        Event::PmuHalted
    } else if is("FORCED_DRIVER_SHUTDOWN") {
        Event::ForcedDriverShutdown
    } else if is("GSP_POST_NOCAT_RECORD") {
        Event::NocatRecord
    } else if is("POST_EVENT") {
        let Some(r) = r else {
            return Event::Unexpected { name: Some(name) };
        };
        let size = u("eventDataSize") as u32;
        Event::PostEvent(PostEvent {
            client: u("hClient") as u32,
            event: u("hEvent") as u32,
            notify_index: u("notifyIndex") as u32,
            data: u("data") as u32,
            info16: u("info16") as u16,
            status: u("status") as u32,
            event_data_size: size,
            notify_list: u("bNotifyList") != 0,
            event_data: r.tail("eventData", size as usize),
        })
    } else if is("RC_TRIGGERED") {
        let Some(r) = r else {
            return Event::Unexpected { name: Some(name) };
        };
        let instblk = match (r.opt("instblkAddrLo"), r.opt("instblkAddrHi")) {
            (Some(lo), Some(hi)) => Some(hi << 32 | lo),
            _ => None,
        };
        Event::RcTriggered(RcTriggered {
            nv2080_engine: u("nv2080EngineType") as u32,
            chid: u("chid") as u32,
            gfid: u("gfid") as u32,
            except_level: u("exceptLevel") as u32,
            except_type: u("exceptType") as u32,
            scope: u("scope") as u32,
            partition_attribution_id: u("partitionAttributionId") as u16,
            mmu_fault_addr: u("mmuFaultAddrHi") << 32 | u("mmuFaultAddrLo"),
            channel_info_type: r.opt("rcChannelInfoType").map(|v| v as u32),
            instblk_addr: instblk,
            instblk_aperture: r.opt("instblkAperture").map(|v| v as u32),
            hang_debug_dump_staged: r.opt("bHangDebugDumpStaged").map(|v| v != 0),
            journal_bytes: u("rcJournalBufferSize") as u32,
        })
    } else if is("OS_ERROR_LOG") {
        Event::OsErrorLog {
            except_type: u("exceptType") as u32,
            runlist: u("runlistId") as u32,
            chid: u("chid") as u32,
            text: r.map_or(&[][..], |r| cstr(r.tail("errString", 256))),
        }
    } else if is("UCODE_LIBOS_PRINT") {
        let size = u("libosPrintBufSize") as usize;
        Event::LibosPrint {
            engine: u("ucodeEngDesc") as u32,
            text: r.map_or(&[][..], |r| r.tail("libosPrintBuf", size)),
        }
    } else if is("GSP_LOCKDOWN_NOTICE") {
        Event::LockdownNotice {
            engaging: u("bLockdownEngaging") != 0,
        }
    } else if is("TRIGGER_BUGCHECK") {
        Event::TriggerBugcheck {
            code: u("bugCode") as u32,
        }
    } else if is("RECOVERY_ACTION") {
        Event::RecoveryAction {
            kind: u("type") as u32,
            value: u("value") != 0,
        }
    } else if is("FECS_ERROR") {
        Event::FecsError {
            gr_idx: u("grIdx") as u32,
            error_type: u("error_type") as u8,
        }
    } else if is("UPDATE_GSP_TRACE") {
        Event::UpdateGspTrace {
            records: u("records") as u32,
        }
    } else {
        match ABSENT.iter().find(|a| name_eq(a.0, name)) {
            Some(a) => Event::Absent(Absent {
                name,
                handler: d.handler,
                subsystem: a.1,
            }),
            // not reached while gsp_event_tests pass (every dispatched name is in HANDLED, every HANDLED name is
            // decoded above or in ABSENT)
            None => Event::Unexpected { name: Some(name) },
        }
    }
}

/// Whom CPU-RM's `_kgspRpcPostEvent` notifies for one `EVENT_POST_EVENT`, once `CliGetEventInfo(hClient, hEvent)`
/// has found the event and with it the notifier whose list holds it (`pEvent->pNotifierShare`). With no such event
/// the handler returns `NV_ERR_OBJECT_NOT_FOUND` and nobody is notified.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PostEventTarget {
    /// `bNotifyList == 0`: `osNotifyEvent` on the one `hEvent` of the notifier's list, with the record's `data` and
    /// `status` and no event data.
    Event,
    /// `gpuNotifySubDeviceEvent`: the events of the record's notify index on every subdevice of the GPU whose
    /// notify action for that index is not DISABLE, then single-shot actions are reset.
    Subdevices,
    /// `osEventNotificationWithInfo` on the notifier's own list: every event on it with the record's notify index.
    NotifierList,
}

/// `_kgspRpcPostEvent`'s choice for a record with `bNotifyList` = `notify_list`, whose event sits on a `Subdevice`
/// (`notifier_is_subdevice`).
///
/// 580.178.04 sends every list notification to the subdevices, whatever the notifier. 615.71.09 and later
/// (`by_notifier_class`) do that only for a `Subdevice` notifier and notify the notifier's own list otherwise
/// (`kernel_gsp.c` of both releases' open CPU-RM; 620.70.06 is the same as 615.71.09).
pub fn post_event_target(
    notify_list: bool,
    notifier_is_subdevice: bool,
    by_notifier_class: bool,
) -> PostEventTarget {
    if !notify_list {
        PostEventTarget::Event
    } else if notifier_is_subdevice || !by_notifier_class {
        PostEventTarget::Subdevices
    } else {
        PostEventTarget::NotifierList
    }
}

#[cfg(test)]
#[path = "gsp_event_tests.rs"]
mod tests;
