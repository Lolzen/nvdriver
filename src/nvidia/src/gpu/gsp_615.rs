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
}
