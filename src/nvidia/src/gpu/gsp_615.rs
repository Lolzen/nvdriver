//! GSP-RM 615.71.09 interface for the GA10x/Ada path (branch `nv615`).
//!
//! 615 belongs to the 620 protocol generation (see `reports/nv615-port-scope.md`): queue elements are
//! MCTP/NVDM framed (the shared constants and encoders are in `gsp_rpc.rs`), the boot handshake is GMCAPI
//! `GSP_INIT` with NVKV-encoded system info in and NVKV-encoded static info out (`GspStaticConfigInfo` is no longer
//! sent as a struct on the native path), and `GSP_ARGUMENTS_CACHED` has a new layout. Every layout constant here is checked by
//! `tools/oracle_gsp_615.py` against NVIDIA's open kernel modules at tag 615.71.09, compiled with that tree's own
//! include paths and defines; the procedures cite the reference function they follow.
use crate::gpu::ga10x_gsp::{wr16, wr32, wr64, Result};

pub const RELEASE: &str = "615.71.09";

/// `RM_PAGE_SIZE` / `RM_PAGE_SHIFT` (`rm_page_size.h`).
pub const RM_PAGE_SIZE: u64 = 4096;
pub const RM_PAGE_SHIFT: u32 = 12;

/// Queue parameters of the RM task queue, `_getMsgQueueParams` (`message_queue_cpu.c:60`), on silicon without
/// Confidential Computing and without the status-queue registry override.
pub mod queue {
    use super::RM_PAGE_SIZE;
    /// `GSP_MSG_QUEUE_ELEMENT_SIZE_NO_ENCRYPTION` (MCTP/NVDM 16 bytes + `nvdmPayloadSize` + `reserved`).
    pub const ELEMENT_HDR_BYTES: u32 = 0x18;
    pub const ELEMENT_SIZE_MIN: u32 = RM_PAGE_SIZE as u32;
    pub const ELEMENT_SIZE_MAX: u32 = RM_PAGE_SIZE as u32 * 16;
    pub const HEADER_ALIGN: u32 = 4;
    /// `queueElementAlign = RM_PAGE_SHIFT` (a shift, not a byte count).
    pub const ELEMENT_ALIGN: u32 = super::RM_PAGE_SHIFT;
    /// `defaultCommandQueueSize` / `defaultStatusQueueSize` (256 KiB each).
    pub const COMMAND_QUEUE_BYTES: u64 = 0x4_0000;
    pub const STATUS_QUEUE_BYTES: u64 = 0x4_0000;
}

/// `numPtes` and `pageTableSize` of `_getMsgQueueParams`: one PTE per queue page plus the pages holding the PTEs,
/// the table rounded up to a page so the command queue that follows it is page aligned.
pub const fn queue_page_table(command_bytes: u64, status_bytes: u64) -> (u32, u64) {
    let pages = (command_bytes + status_bytes) >> RM_PAGE_SHIFT;
    let ptes = pages + (pages * 8).div_ceil(RM_PAGE_SIZE);
    let table = (ptes * 8).div_ceil(RM_PAGE_SIZE) * RM_PAGE_SIZE;
    (ptes as u32, table)
}

/// `GSP_ARGUMENTS_CACHED` (`gsp_init_args.h`), 184 bytes.
pub mod rm_args {
    pub const BYTES: usize = 184;
    pub const MAGIC: usize = 0;
    pub const SIZE: usize = 4;
    pub const FLAGS: usize = 8;
    pub const MQ_FLAGS: usize = 16;
    pub const MQ_SHARED_MEM_PA: usize = 24;
    pub const MQ_CMD_QUEUE_OFFSET: usize = 32;
    pub const MQ_STAT_QUEUE_OFFSET: usize = 40;
    pub const MQ_ELEMENT_HDR_SIZE: usize = 48;
    pub const MQ_ELEMENT_SIZE_MIN: usize = 52;
    pub const MQ_ELEMENT_SIZE_MAX: usize = 56;
    pub const MQ_HEADER_ALIGN: usize = 60;
    pub const MQ_ELEMENT_ALIGN: usize = 64;
    pub const MQ_PTE_COUNT: usize = 68;
    pub const SR_INIT: usize = 80;
    pub const GPU_INSTANCE: usize = 100;
    pub const PROFILER: usize = 104;
    pub const SYSMEM_HEAP: usize = 120;
    pub const RM_STATE_MONITOR: usize = 136;
    pub const BINDATA: usize = 152;
    pub const VBIOS_OVERRIDE: usize = 168;
    /// `GSP_ARGUMENTS_MAGIC_VALUE` = `' ' << 24 | 'P' << 16 | 'S' << 8 | 'G'` ("GSP ").
    pub const MAGIC_VALUE: u32 = 0x2050_5347;
    pub const FLAG_IN_PM_TRANSITION: u64 = 0x01;
    pub const FLAG_STACK_IN_DMEM: u64 = 0x02;
    /// `MESSAGE_QUEUE_INIT_FLAG_ENCRYPTION`
    pub const MQ_FLAG_ENCRYPTION: u64 = 0x01;
}

/// Inputs of `kgspPopulateGspRmInitArgs` for a normal (not PM-transition) boot.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct RmArgs {
    /// Physical address of the queues' shared memory (page table first, then command and status queue).
    pub shared_mem_pa: u64,
    pub pte_count: u32,
    /// Size of the page table, i.e. the command queue's offset in the shared memory.
    pub page_table_bytes: u64,
    pub command_queue_bytes: u64,
    /// `GSP_ARGUMENTS_FLAG_STACK_IN_DMEM`: set by stock 615 when `RmGspStackPlacement` is default/DMEM and
    /// `RmGspPagingConfig` does not enable the RM stack (both unset on a default install).
    pub stack_in_dmem: bool,
    pub gpu_instance: u32,
}

/// `kgspPopulateGspRmInitArgs_IMPL` (`kernel_gsp.c:6138`) for `pGspInitArgs == NULL`, no Confidential Computing,
/// no profiler, sysmem heap, state-monitor buffer or external bindata: `out` must be at least `rm_args::BYTES` and
/// is zeroed first, as `portMemSet` does.
pub fn write_rm_args(out: &mut [u8], a: &RmArgs) -> Result<()> {
    use crate::gpu::ga10x_gsp::{span_mut, zero};
    use rm_args::*;
    zero(span_mut(out, 0, BYTES)?);
    wr32(out, MAGIC, MAGIC_VALUE)?;
    wr16(out, SIZE, BYTES as u16)?;
    wr64(out, MQ_SHARED_MEM_PA, a.shared_mem_pa)?;
    wr32(out, MQ_PTE_COUNT, a.pte_count)?;
    wr64(out, MQ_CMD_QUEUE_OFFSET, a.page_table_bytes)?;
    wr64(
        out,
        MQ_STAT_QUEUE_OFFSET,
        a.page_table_bytes + a.command_queue_bytes,
    )?;
    wr32(out, MQ_ELEMENT_HDR_SIZE, queue::ELEMENT_HDR_BYTES)?;
    wr32(out, MQ_ELEMENT_SIZE_MIN, queue::ELEMENT_SIZE_MIN)?;
    wr32(out, MQ_ELEMENT_SIZE_MAX, queue::ELEMENT_SIZE_MAX)?;
    wr32(out, MQ_HEADER_ALIGN, queue::HEADER_ALIGN)?;
    wr32(out, MQ_ELEMENT_ALIGN, queue::ELEMENT_ALIGN)?;
    // srInitArguments.oldLevel / flags stay 0 on a normal boot
    wr64(
        out,
        FLAGS,
        if a.stack_in_dmem {
            FLAG_STACK_IN_DMEM
        } else {
            0
        },
    )?;
    wr32(out, GPU_INSTANCE, a.gpu_instance)
}

#[cfg(test)]
mod tests {
    extern crate std;
    use super::*;
    use crate::gpu::ga10x_gsp::{rd32, rd64};

    #[test]
    fn default_queue_page_table_matches_get_msg_queue_params() {
        // 2 x 256 KiB = 128 pages -> 128 PTEs + ceil(128 * 8 / 4096) = 1 page of PTEs = 129; table 1032 B -> 4 KiB
        assert_eq!(
            queue_page_table(queue::COMMAND_QUEUE_BYTES, queue::STATUS_QUEUE_BYTES),
            (129, 0x1000)
        );
        // a 1 MiB + 256 KiB layout: 320 pages + 1 PTE page = 321 PTEs, 2568 B -> 4 KiB
        assert_eq!(queue_page_table(0x10_0000, 0x4_0000), (321, 0x1000));
        // 4 MiB + 4 MiB: 2048 pages + 4 PTE pages = 2052 PTEs, 16416 B -> 20 KiB
        assert_eq!(queue_page_table(0x40_0000, 0x40_0000), (2052, 0x5000));
    }

    #[test]
    fn rm_args_layout_follows_populate_gsp_rm_init_args() {
        let mut page = [0xa5u8; 0x1000];
        let (ptes, table) = queue_page_table(queue::COMMAND_QUEUE_BYTES, queue::STATUS_QUEUE_BYTES);
        let a = RmArgs {
            shared_mem_pa: 0x1_2345_6000,
            pte_count: ptes,
            page_table_bytes: table,
            command_queue_bytes: queue::COMMAND_QUEUE_BYTES,
            stack_in_dmem: true,
            gpu_instance: 0,
        };
        write_rm_args(&mut page, &a).unwrap();
        assert_eq!(&page[0..4], b"GSP ");
        assert_eq!(rd32(&page, rm_args::SIZE).unwrap() & 0xffff, 184);
        assert_eq!(
            rd64(&page, rm_args::FLAGS).unwrap(),
            rm_args::FLAG_STACK_IN_DMEM
        );
        assert_eq!(rd64(&page, rm_args::MQ_FLAGS).unwrap(), 0);
        assert_eq!(
            rd64(&page, rm_args::MQ_SHARED_MEM_PA).unwrap(),
            0x1_2345_6000
        );
        assert_eq!(rd64(&page, rm_args::MQ_CMD_QUEUE_OFFSET).unwrap(), 0x1000);
        assert_eq!(rd64(&page, rm_args::MQ_STAT_QUEUE_OFFSET).unwrap(), 0x41000);
        assert_eq!(rd32(&page, rm_args::MQ_ELEMENT_HDR_SIZE).unwrap(), 0x18);
        assert_eq!(rd32(&page, rm_args::MQ_ELEMENT_SIZE_MIN).unwrap(), 0x1000);
        assert_eq!(rd32(&page, rm_args::MQ_ELEMENT_SIZE_MAX).unwrap(), 0x10000);
        assert_eq!(rd32(&page, rm_args::MQ_HEADER_ALIGN).unwrap(), 4);
        assert_eq!(rd32(&page, rm_args::MQ_ELEMENT_ALIGN).unwrap(), 12);
        assert_eq!(rd32(&page, rm_args::MQ_PTE_COUNT).unwrap(), 129);
        // srInitArguments and the optional buffer arguments are zero; bytes past the struct are untouched
        assert!(page[rm_args::SR_INIT..rm_args::GPU_INSTANCE]
            .iter()
            .all(|&b| b == 0));
        assert!(page[rm_args::PROFILER..rm_args::BYTES]
            .iter()
            .all(|&b| b == 0));
        assert_eq!(page[rm_args::BYTES], 0xa5);
        assert!(write_rm_args(&mut page[..rm_args::BYTES - 1], &a).is_err());
    }

    mod sysinfo_vectors {
        include!("gsp_615_sysinfo_vectors.rs");
    }

    /// (opcode, key, count) of every instruction in an NVKV buffer, payload words skipped.
    fn instructions(kv: &[u8], words: u64) -> std::vec::Vec<(u64, u64, u64)> {
        let mut out = std::vec::Vec::new();
        let mut i = 0u64;
        while i < words {
            let w = rd64(kv, (i * 8) as usize).unwrap();
            let (key, op, count) = (w & 0xffff, (w >> 28) & 0xf, w >> 32);
            out.push((op, key, if op == 0 { 1 } else { count }));
            i += 1 + match op {
                0 => 0,
                1 => (count * 4).div_ceil(8),
                2 | 5 => count,
                3 => count.div_ceil(8),
                4 => (count * 4).div_ceil(8),
                _ => panic!("bad opcode"),
            };
        }
        out
    }

    fn full_system_info<'a>(
        dod: &'a [u32],
        mux: &'a [(AcpiMuxEntry, AcpiMuxEntry, AcpiMuxEntry)],
        registry: &'a [RegEntry<'a>],
    ) -> SystemInfo<'a> {
        SystemInfo {
            pci_device_id: 0x2684_10de,
            pci_sub_device_id: 0x8890_1043,
            pci_revision_id: 0xa1,
            gpu_phys_addr: 0xfb00_0000,
            gpu_phys_fb_addr: 0x78_0000_0000,
            gpu_phys_inst_addr: 0x7f_f000_0000,
            nv_domain_bus_device_func: 0x0d00,
            host_arch: 1,
            host_os_type: 1,
            bif: Some(Bif {
                link_cap: 0x0047_0d04,
                flr_supported: true,
                ..Bif::default()
            }),
            sim_access_buf_phys_addr: Some(0x1000),
            notify_op_shared_surf_phys_addr: Some(0x2000),
            max_user_va: 0x7fff_ffff_f000,
            core_logic: Some(CoreLogic {
                flags: 1,
                ..CoreLogic::default()
            }),
            host_page_size: 4096,
            acpi: Some(Acpi {
                dod_status: 0xffff,
                dod_acpi_ids: dod,
                mux,
                ..Acpi::default()
            }),
            is_primary: true,
            display: Some((false, false)),
            fsp_clock_boost: Some(false),
            driver_version: DRIVER_VERSION,
            driver_changelist: DRIVER_CHANGELIST,
            registry,
            ..SystemInfo::default()
        }
    }

    #[test]
    fn system_info_follows_reference_call_sequence() {
        let dod = [0x8000_0100u32, 0x8000_0200];
        let mux = [(
            AcpiMuxEntry::default(),
            AcpiMuxEntry::default(),
            AcpiMuxEntry::default(),
        )];
        let reg = [
            RegEntry {
                name: b"RMSecBusResetEnable\0",
                value: RegValue::Dword(1),
            },
            RegEntry {
                name: b"RmBinary\0",
                value: RegValue::Binary(&[1, 2, 3]),
            },
            RegEntry {
                name: b"RmString\0",
                value: RegValue::String(b"on\0"),
            },
        ];
        let s = full_system_info(&dod, &mux, &reg);
        let mut buf = [0u8; 4096];
        let n = encode_system_info(&mut buf, &s).unwrap();
        let got = instructions(&buf, n);
        let want = sysinfo_vectors::SYSINFO_CALLS;
        assert_eq!(got.len(), want.len());
        for (g, w) in got.iter().zip(want.iter()) {
            assert_eq!(
                (g.0, g.1),
                (w.0, w.1),
                "instruction {g:?} vs reference {w:?}"
            );
            if let Some(count) = w.2 {
                assert_eq!(g.2, count, "count of key {:#x}", w.1);
            }
        }
        // the whole payload decodes cleanly with the reference decoder's rules
        assert_eq!(crate::gpu::nvkv::decode(&buf, n, |_| true), Ok(()));
        // spot values: version string with its NUL, unstable support RPC|EVENTS, IS_PRIMARY in platform flags
        let mut version = None;
        let mut flags = [0u64; 4];
        crate::gpu::nvkv::decode(&buf, n, |it| {
            use crate::gpu::nvgmc_keys::si;
            use crate::gpu::nvkv::Value;
            match (it.key, it.value) {
                (k, Value::Array8(b)) if k == si::KERNEL_DRIVER_VERSION_STRING => {
                    version = Some(b.to_vec())
                }
                (k, Value::U64(v)) if (si::PCIE_FLAGS..=si::VF_FLAGS).contains(&k) => {
                    flags[(k - si::PCIE_FLAGS) as usize] = v
                }
                (k, Value::U32(v)) if k == si::UNSTABLE_INTERFACE_SUPPORT => assert_eq!(v, 3),
                _ => {}
            }
            true
        })
        .unwrap();
        assert_eq!(version.as_deref(), Some(&b"615.71.09\0"[..]));
        assert_eq!(flags[1], 1 << 2, "PLATFORM_FLAGS: only IS_PRIMARY");
        assert_eq!(flags[0], 1 << 1, "PCIE_FLAGS: only FLR_SUPPORTED");
    }

    #[test]
    fn system_info_registry_and_bounds_rules() {
        let long = [b'a'; 300];
        let empty: [RegEntry<'_>; 0] = [];
        let big = [0u8; 4097];
        let mut buf = [0u8; 4096];
        let base = encode_system_info(&mut buf, &full_system_info(&[], &[], &empty)).unwrap();
        // zero-length and >4096-byte values add nothing
        let skipped = [
            RegEntry {
                name: b"Empty\0",
                value: RegValue::Binary(&[]),
            },
            RegEntry {
                name: b"Big\0",
                value: RegValue::Binary(&big),
            },
            RegEntry {
                name: b"EmptyStr\0",
                value: RegValue::String(&[]),
            },
        ];
        assert_eq!(
            encode_system_info(&mut buf, &full_system_info(&[], &[], &skipped)),
            Ok(base)
        );
        // a name of 256 bytes with its NUL is accepted, 257 is not
        let ok = [RegEntry {
            name: &long[..255],
            value: RegValue::Dword(0),
        }];
        assert!(encode_system_info(&mut buf, &full_system_info(&[], &[], &ok)).is_ok());
        let too_long = [RegEntry {
            name: &long[..256],
            value: RegValue::Dword(0),
        }];
        assert_eq!(
            encode_system_info(&mut buf, &full_system_info(&[], &[], &too_long)),
            Err(SystemInfoError::RegistryNameTooLong)
        );
        // a too small buffer reports the size it needs
        let mut small = [0u8; 64];
        assert_eq!(
            encode_system_info(&mut small, &full_system_info(&[], &[], &empty)),
            Err(SystemInfoError::BufferTooSmall { needed_words: base })
        );
    }
}

/// `BUSINFO` of the first host bridge / the chipset (`clSyncWithGsp`).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BusInfo {
    pub device_id: u16,
    pub vendor_id: u16,
    pub subdevice_id: u16,
    pub subvendor_id: u16,
    pub revision_id: u8,
}

impl BusInfo {
    /// `NVKV_NUM64(BUSINFO_DEVICE_ID, ...) | VENDOR_ID | SUBDEVICE_ID | SUBVENDOR_ID`
    pub const fn packed(&self) -> u64 {
        use crate::gpu::nvgmc_keys::si;
        si::BUSINFO_DEVICE_ID.num64(self.device_id as u64)
            | si::BUSINFO_VENDOR_ID.num64(self.vendor_id as u64)
            | si::BUSINFO_SUBDEVICE_ID.num64(self.subdevice_id as u64)
            | si::BUSINFO_SUBVENDOR_ID.num64(self.subvendor_id as u64)
    }
}

/// `OBJCL` state sent when the core logic object exists (always on a PCIe host).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct CoreLogic {
    /// `clPdbProperties` (`NVGMC_SI_CL_FLAGS_*`)
    pub flags: u64,
    pub chipset_id: u32,
    pub fhb: BusInfo,
    pub chipset: BusInfo,
}

/// `KernelBif` state (present on every discrete GPU).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Bif {
    pub pci_config_mirror_base: u32,
    pub pci_config_mirror_size: u32,
    pub mnoc_available: bool,
    pub flr_supported: bool,
    pub pcie_power_control_present: bool,
    pub bar0_64b_supported: bool,
    pub chipset_l1ss_enable: u32,
    pub pcie_power_control_value: u32,
    pub pf0_device_control2: u32,
    pub link_cap: u32,
    pub pcie_atomics_op_mask: u64,
    pub pcie_atomics_cpl_dev_cap_mask: u32,
}

/// One `acpiIdMux*Table` row.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct AcpiMuxEntry {
    pub acpi_id: u32,
    pub mode: u32,
    pub status: u32,
}

/// `ACPI_METHOD_DATA` when `bValid` (any ACPI key tells GSP-RM the data is valid).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Acpi<'a> {
    pub dod_status: u32,
    /// `acpiIdList[acpiIdListLen / 4]`
    pub dod_acpi_ids: &'a [u32],
    pub jt_status: u32,
    pub jt_caps: u32,
    pub jt_rev_id: u32,
    pub jt_sbios_caps: u32,
    /// (mode, part, state) per mux table row; `ACPI_MUX_TABLE_LEN` is its length.
    pub mux: &'a [(AcpiMuxEntry, AcpiMuxEntry, AcpiMuxEntry)],
    pub caps_status: u32,
    pub optimus_caps: u32,
}

/// One `PACKED_REGISTRY_ENTRY` (`_kgspEncodePackedRegistryKeys`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RegValue<'a> {
    Dword(u32),
    /// Entries longer than 4096 bytes are skipped, as stock does.
    Binary(&'a [u8]),
    /// The string's bytes as stored (`length` includes its NUL in a packed table).
    String(&'a [u8]),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct RegEntry<'a> {
    /// NUL-terminated name.
    pub name: &'a [u8],
    pub value: RegValue<'a>,
}

/// Everything `_kgspEncodeSystemInfo` (`kernel_gsp.c:4975`) reads from GPU and RM state, in its terms.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct SystemInfo<'a> {
    /// `idInfo.PCIDeviceID` = `device << 16 | vendor`
    pub pci_device_id: u32,
    /// `idInfo.PCISubDeviceID` = `subdevice << 16 | subvendor`
    pub pci_sub_device_id: u32,
    pub pci_revision_id: u32,
    pub gpu_phys_addr: u64,
    pub gpu_phys_fb_addr: u64,
    pub gpu_phys_inst_addr: u64,
    pub gpu_phys_io_addr: u64,
    /// `gpuEncodeDomainBusDevice`: `(domain << 32) | (bus << 8) | slot`
    pub nv_domain_bus_device_func: u64,
    /// `NVGMC_SI_HOST_ARCH_*`
    pub host_arch: u32,
    /// `NVGMC_SI_HOST_OS_TYPE_*`
    pub host_os_type: u32,
    pub bif: Option<Bif>,
    pub sim_access_buf_phys_addr: Option<u64>,
    pub notify_op_shared_surf_phys_addr: Option<u64>,
    pub console_mem_size: u64,
    pub max_user_va: u64,
    pub core_logic: Option<CoreLogic>,
    pub host_page_size: u32,
    pub acpi: Option<Acpi<'a>>,
    pub hypervisor_type: u32,
    pub virtual_config_bits: u32,
    pub vf_total_vfs: u32,
    pub vf_first_vf_offset: u32,
    pub vf_first_bar_address: [u64; 3],
    pub sys_timer_offset_ns: u64,
    pub grid_build_csp: u32,
    pub gpu_behind_bridge: bool,
    pub upstream_l0s_unsupported: bool,
    pub upstream_l1_unsupported: bool,
    pub upstream_l1_por_supported: bool,
    pub upstream_l1_por_mobile_only: bool,
    pub is_cxl_device: bool,
    pub upstream_address_valid: bool,
    pub system_has_mux: bool,
    pub is_passthru: bool,
    pub is_primary: bool,
    pub s0ix_support: bool,
    pub gsp_nocat_enabled: bool,
    pub enable_dyn_gran_page_arrays: bool,
    pub is_grid_build: bool,
    pub reserve_zero_fb_addr_as_region: bool,
    pub unix_hdmi_frl_compliance: bool,
    pub preserve_video_mem_allocs: bool,
    pub tdr_event_supported: bool,
    /// `KernelDisplay` present: its two properties.
    pub display: Option<(bool, bool)>,
    /// `KernelFsp` present: `bClockBoostSupported`.
    pub fsp_clock_boost: Option<bool>,
    pub vf_64bit_bar: [bool; 3],
    /// `NV_VERSION_STRING` (and its `sizeof`, including the NUL, as the length bound).
    pub driver_version: &'a [u8],
    /// `NV_BUILD_CHANGELIST_NUM`
    pub driver_changelist: u32,
    pub registry: &'a [RegEntry<'a>],
}

/// `NV_VERSION_STRING` and `NV_BUILD_CHANGELIST_NUM` of 615.71.09 (`nvUnixVersion.h`, `nvBldVer.h`).
pub const DRIVER_VERSION: &[u8] = b"615.71.09\0";
pub const DRIVER_CHANGELIST: u32 = 38_888_698;
/// `NVGMC_SI_REGKEY_NAME_MAX_LEN`
pub const REGKEY_NAME_MAX_LEN: usize = 256;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SystemInfoError {
    /// `NV_ERR_INVALID_ARGUMENT`: a registry name (with its NUL) longer than `REGKEY_NAME_MAX_LEN`.
    RegistryNameTooLong,
    /// `NV_ERR_BUFFER_TOO_SMALL`: the encoding needs `needed_words`.
    BufferTooSmall { needed_words: u64 },
}

fn flag(field: crate::gpu::nvgmc_keys::Field, on: bool) -> u64 {
    field.num64(u64::from(on))
}

/// `_kgspEncodeSystemInfo` with `_kgspEncodePackedRegistryKeys`: the NVKV payload of `GMCAPI_CMD_GSP_INIT`.
/// Returns the number of NVKV words. Key order, opcodes and grouping follow the reference call by call
/// (checked by `tools/oracle_sysinfo_615.py`).
pub fn encode_system_info(
    out: &mut [u8],
    s: &SystemInfo<'_>,
) -> core::result::Result<u64, SystemInfoError> {
    use crate::gpu::nvgmc_keys::si;
    use crate::gpu::nvkv::Encoder;
    let mut e = Encoder::new(out, 0);

    e.seq32(
        0,
        si::PCI_DEVICE_ID,
        &[s.pci_device_id, s.pci_sub_device_id, s.pci_revision_id],
    );
    e.seq64(
        0,
        si::GPU_PHYS_ADDR,
        &[
            s.gpu_phys_addr,
            s.gpu_phys_fb_addr,
            s.gpu_phys_inst_addr,
            s.gpu_phys_io_addr,
        ],
    );
    e.seq64(
        0,
        si::NV_DOMAIN_BUS_DEVICE_FUNC,
        &[s.nv_domain_bus_device_func],
    );
    e.imm32(0, si::HOST_ARCH, s.host_arch);
    e.imm32(0, si::HOST_OS_TYPE, s.host_os_type);

    let mut pcie_flags = 0u64;
    if let Some(b) = &s.bif {
        e.seq32(
            0,
            si::PCI_CONFIG_MIRROR_BASE,
            &[b.pci_config_mirror_base, b.pci_config_mirror_size],
        );
        pcie_flags |= flag(si::PCIE_FLAGS_MNOC_AVAILABLE, b.mnoc_available)
            | flag(si::PCIE_FLAGS_FLR_SUPPORTED, b.flr_supported)
            | flag(
                si::PCIE_FLAGS_PCIE_POWER_CONTROL_PRESENT,
                b.pcie_power_control_present,
            )
            | flag(si::PCIE_FLAGS_64B_BAR0_SUPPORTED, b.bar0_64b_supported);
        e.imm32(0, si::CHIPSET_L1SS_ENABLE, b.chipset_l1ss_enable);
        e.seq32(
            0,
            si::PCIE_POWER_CONTROL_VALUE,
            &[
                b.pcie_power_control_value,
                b.pf0_device_control2,
                b.link_cap,
            ],
        );
        e.seq64(0, si::PCIE_ATOMICS_OP_MASK, &[b.pcie_atomics_op_mask]);
        e.imm32(
            0,
            si::PCIE_ATOMICS_CPL_DEV_CAP_MASK,
            b.pcie_atomics_cpl_dev_cap_mask,
        );
    }
    if let Some(pa) = s.sim_access_buf_phys_addr {
        e.seq64(0, si::SIM_ACCESS_BUF_PHYS_ADDR, &[pa]);
    }
    if let Some(pa) = s.notify_op_shared_surf_phys_addr {
        e.seq64(0, si::NOTIFY_OP_SHARED_SURF_PHYS_ADDR, &[pa]);
    }
    e.seq64(
        0,
        si::CONSOLE_MEM_SIZE,
        &[s.console_mem_size, s.max_user_va],
    );
    if let Some(cl) = &s.core_logic {
        e.seq64(0, si::CL_FLAGS, &[cl.flags]);
        e.seq64(0, si::FHB_BUSINFO, &[cl.fhb.packed(), cl.chipset.packed()]);
        e.seq32(
            0,
            si::FHB_BUSINFO_REVISION_ID,
            &[
                u32::from(cl.fhb.revision_id),
                u32::from(cl.chipset.revision_id),
            ],
        );
        e.imm32(0, si::CHIPSET, cl.chipset_id);
    }
    e.imm32(0, si::HOST_PAGE_SIZE, s.host_page_size);
    if let Some(a) = &s.acpi {
        e.imm32(0, si::ACPI_DOD_STATUS, a.dod_status);
        e.array32(0, si::ACPI_DOD_ACPI_IDS, a.dod_acpi_ids);
        e.seq32(
            0,
            si::ACPI_JT_STATUS,
            &[a.jt_status, a.jt_caps, a.jt_rev_id, a.jt_sbios_caps],
        );
        e.imm32(0, si::ACPI_MUX_TABLE_LEN, a.mux.len() as u32);
        for (i, (mode, part, state)) in a.mux.iter().enumerate() {
            let i = i as u64;
            e.seq32(
                i,
                si::ACPI_MUX_MODE_ACPI_ID,
                &[mode.acpi_id, mode.mode, mode.status],
            );
            e.seq32(
                i,
                si::ACPI_MUX_PART_ACPI_ID,
                &[part.acpi_id, part.mode, part.status],
            );
            e.seq32(
                i,
                si::ACPI_MUX_STATE_ACPI_ID,
                &[state.acpi_id, state.mode, state.status],
            );
        }
        e.seq32(0, si::ACPI_CAPS_STATUS, &[a.caps_status, a.optimus_caps]);
    }
    e.seq32(
        0,
        si::HYPERVISOR_TYPE,
        &[s.hypervisor_type, s.virtual_config_bits],
    );
    e.seq32(0, si::VF_TOTAL_VFS, &[s.vf_total_vfs, s.vf_first_vf_offset]);
    e.seq64(0, si::VF_FIRST_BAR0_ADDRESS, &s.vf_first_bar_address);
    e.seq64(0, si::SYS_TIMER_OFFSET_NS, &[s.sys_timer_offset_ns]);
    e.imm32(0, si::GRID_BUILD_CSP, s.grid_build_csp);

    pcie_flags |= flag(si::PCIE_FLAGS_GPU_BEHIND_BRIDGE, s.gpu_behind_bridge)
        | flag(
            si::PCIE_FLAGS_UPSTREAM_L0S_UNSUPPORTED,
            s.upstream_l0s_unsupported,
        )
        | flag(
            si::PCIE_FLAGS_UPSTREAM_L1_UNSUPPORTED,
            s.upstream_l1_unsupported,
        )
        | flag(
            si::PCIE_FLAGS_UPSTREAM_L1_POR_SUPPORTED,
            s.upstream_l1_por_supported,
        )
        | flag(
            si::PCIE_FLAGS_UPSTREAM_L1_POR_MOBILE_ONLY,
            s.upstream_l1_por_mobile_only,
        )
        | flag(si::PCIE_FLAGS_IS_CXL_DEVICE, s.is_cxl_device)
        | flag(
            si::PCIE_FLAGS_UPSTREAM_ADDRESS_VALID,
            s.upstream_address_valid,
        );
    let platform_flags = flag(si::PLATFORM_FLAGS_SYSTEM_HAS_MUX, s.system_has_mux)
        | flag(si::PLATFORM_FLAGS_IS_PASSTHRU, s.is_passthru)
        | flag(si::PLATFORM_FLAGS_IS_PRIMARY, s.is_primary)
        | flag(si::PLATFORM_FLAGS_S0IX_SUPPORT, s.s0ix_support)
        | flag(si::PLATFORM_FLAGS_GSP_NOCAT_ENABLED, s.gsp_nocat_enabled)
        | flag(
            si::PLATFORM_FLAGS_ENABLE_DYN_GRAN_PAGE_ARRAYS,
            s.enable_dyn_gran_page_arrays,
        )
        | flag(si::PLATFORM_FLAGS_IS_GRID_BUILD, s.is_grid_build)
        | flag(
            si::PLATFORM_FLAGS_RESERVE_ZERO_FB_ADDR_AS_REGION,
            s.reserve_zero_fb_addr_as_region,
        );
    let mut feature_flags = flag(
        si::FEATURE_FLAGS_UNIX_HDMI_FRL_COMPLIANCE,
        s.unix_hdmi_frl_compliance,
    ) | flag(
        si::FEATURE_FLAGS_PRESERVE_VIDEO_MEM_ALLOCS,
        s.preserve_video_mem_allocs,
    ) | flag(si::FEATURE_FLAGS_TDR_EVENT_SUPPORTED, s.tdr_event_supported);
    if let Some((stretch_vblank, window_channel_always_mapped)) = s.display {
        feature_flags |= flag(si::FEATURE_FLAGS_STRETCH_VBLANK_CAPABLE, stretch_vblank)
            | flag(
                si::FEATURE_FLAGS_WINDOW_CHANNEL_ALWAYS_MAPPED,
                window_channel_always_mapped,
            );
    }
    if let Some(clock_boost) = s.fsp_clock_boost {
        feature_flags |= flag(si::FEATURE_FLAGS_CLOCK_BOOST_SUPPORTED, clock_boost);
    }
    let vf_flags = flag(si::VF_FLAGS_64BIT_BAR0, s.vf_64bit_bar[0])
        | flag(si::VF_FLAGS_64BIT_BAR1, s.vf_64bit_bar[1])
        | flag(si::VF_FLAGS_64BIT_BAR2, s.vf_64bit_bar[2]);
    e.seq64(
        0,
        si::PCIE_FLAGS,
        &[pcie_flags, platform_flags, feature_flags, vf_flags],
    );

    // NVKV_SET_STRING8 bounds by sizeof(the literal), i.e. the string plus its NUL
    e.string8(0, si::KERNEL_DRIVER_NAME, b"NVRM\0", 5);
    e.string8(
        0,
        si::KERNEL_DRIVER_VERSION_STRING,
        s.driver_version,
        s.driver_version.len(),
    );
    e.imm32(0, si::KERNEL_DRIVER_CHANGELIST, s.driver_changelist);
    let unstable = si::UNSTABLE_INTERFACE_SUPPORT_RPC.num64(1)
        | si::UNSTABLE_INTERFACE_SUPPORT_EVENTS.num64(1);
    e.imm32(0, si::UNSTABLE_INTERFACE_SUPPORT, unstable as u32);

    for r in s.registry {
        // `pEntry->length == 0` entries are skipped before anything else (a DWORD's length is 4)
        if matches!(r.value, RegValue::Binary(b) | RegValue::String(b) if b.is_empty()) {
            continue;
        }
        let name_len = r.name.iter().position(|&b| b == 0).unwrap_or(r.name.len()) + 1;
        if name_len > REGKEY_NAME_MAX_LEN {
            return Err(SystemInfoError::RegistryNameTooLong);
        }
        match r.value {
            RegValue::Dword(v) => {
                e.string8(0, si::REGKEY_NAME, r.name, name_len);
                e.imm32(0, si::REGKEY_VALUE_U32, v);
            }
            RegValue::Binary(b) => {
                if b.len() <= 4096 {
                    e.string8(0, si::REGKEY_NAME, r.name, name_len);
                    e.array8(0, si::REGKEY_VALUE_BINARY, b);
                }
            }
            RegValue::String(v) => {
                e.string8(0, si::REGKEY_NAME, r.name, name_len);
                e.string8(0, si::REGKEY_VALUE_STRING, v, v.len());
            }
        }
    }
    if !e.fits() {
        return Err(SystemInfoError::BufferTooSmall {
            needed_words: e.index(),
        });
    }
    Ok(e.index())
}
