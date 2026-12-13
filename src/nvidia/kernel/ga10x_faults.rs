//! Replayable GPU faults on a GA10x/AD10x GPU run by GSP-RM (615-H step H0).
//!
//! What stock does, from the 615.71.09 open kernel module (the REA tools were not available for this step; the
//! closed 615 binaries still need the REA pass, reports/hmm-rea/README.md section 8):
//! - CPU-RM sizes the replayable buffer from `NV2080_CTRL_CMD_INTERNAL_GMMU_GET_STATIC_INFO` (`0x20800a59`,
//!   `replayableFaultBufferSize`), allocates it in cached system memory (`kgmmuFaultBufferGetAddressSpace`) and hands
//!   GSP-RM one GPU address per 4 KiB page with `NV2080_CTRL_CMD_INTERNAL_GMMU_REGISTER_FAULT_BUFFER` (`0x20800a9b`,
//!   `kgmmuFaultBufferReplayableAllocate`). GSP-RM describes the pages and loads the hardware buffer
//!   (`kgmmuFaultBufferReplayableSetup` -> `kgmmuFaultBufferLoad_HAL`).
//! - UVM consumes the buffer through its CPU mapping and the VF window's `GET`/`PUT(1)` and replays.
//! - On the way down CPU-RM sends `NV2080_CTRL_CMD_INTERNAL_GMMU_UNREGISTER_FAULT_BUFFER` (`0x20800a9c`, errors only
//!   logged) and frees the buffer (`kgmmuFaultBufferReplayableDestroy`).
//!
//! Where nvdriver differs, on purpose:
//! - Stock registers the buffer when UVM first retains the GPU (the `MMU_FAULT_BUFFER` object's constructor) and passes
//!   that object's handles; nvdriver registers it once GSP-RM is up and passes GSP-RM's internal client and subdevice,
//!   which GSP-RM only stores (`kgmmuFaultBufferReplayableSetup`).
//! - The replay goes through the VF register `PRIV_MMU_INVALIDATE` (`replayable_faults::issue_vf_replay`), not a host
//!   push on a UVM channel.
//! - Faults are polled by the GV100 worker (`nv_rs_uvm_fault_work_fn`), not taken from the replayable-fault interrupt.
//!
//! Off by default (`ga10x_replayable_faults=0`): with a buffer registered, `uvm_node.rs` maps managed memory on fault
//! instead of when it is made, for every GPU. Ampere GA10x and Ada only (`!mem.v3`); Hopper and later are left out
//! until their packet format is checked.
//!
//! Every function here runs under the RM API node lock, which also keeps a GPU from being freed (`ga10x::end`).

use core::ffi::c_void;
use core::ptr;

use crate::ga10x::{self, Ga10xGpu};
use crate::ga10x_gsp::{self, Regs};
use nv_rs_abi::NvStatus;
use nv_rs_core::gpu::ga10x_gsp as fw;
use nv_rs_core::gpu::registers::RegisterIo;
use nv_rs_core::uvm::r620_faults::{self as rf, GmmuStaticInfo};
use nv_rs_core::uvm::replayable_faults::{
    BatchTally, CoalescedFault, CompletedBatches, FaultPageMapper, ReplayType, ReplayableFaultRing,
    RingRegs, ServiceSummary,
};

unsafe extern "C" {
    fn nv_rs_ga10x_replayable_faults_enabled() -> bool;
    fn nv_rs_uvm_alloc_fault_buffer(
        gpu_id: u32,
        bytes: u32,
        dma_out: *mut u64,
        cpu_out: *mut *mut c_void,
        dev_out: *mut *mut c_void,
    ) -> i32;
    fn nv_rs_uvm_free_fault_buffer(dev: *mut c_void, cpu: *mut c_void, dma: u64, bytes: u32);
    fn nv_rs_uvm_fault_poll_start();
}

// The controls, their sizes, the page limit and the VF registers are `nv_rs_core::uvm::r620_faults`'s (#1231); they
// are the same in 580.178.04 and 615.71.09.
/// `NV_ERR_GPU_IS_LOST`: a BAR0 read came back all ones.
const GPU_IS_LOST: NvStatus = NvStatus(0x0f);

const MAX_GPUS: usize = 8;

/// One GPU's buffer. `gpu_id` 0: a free entry.
#[derive(Clone, Copy)]
struct Entry {
    gpu_id: u32,
    ring: ReplayableFaultRing,
    cpu: *mut c_void,
    dev: *mut c_void,
    dma: u64,
    bytes: u32,
    /// GSP-RM may hold the buffer (registered, or the register RPC's answer was lost): it is freed only once GSP-RM is
    /// confirmed stopped.
    gsp_holds: bool,
}

impl Entry {
    const fn empty() -> Self {
        Self {
            gpu_id: 0,
            ring: ReplayableFaultRing::new(),
            cpu: ptr::null_mut(),
            dev: ptr::null_mut(),
            dma: 0,
            bytes: 0,
            gsp_holds: false,
        }
    }
}

static mut TABLE: [Entry; MAX_GPUS] = [Entry::empty(); MAX_GPUS];
static mut SCRATCH: [CoalescedFault; 32] = [CoalescedFault::empty(); 32];

/// The table; the caller holds the RM API node lock.
fn table() -> &'static mut [Entry; MAX_GPUS] {
    unsafe { &mut *ptr::addr_of_mut!(TABLE) }
}

/// BAR0 of the GPU for the core ring; an all-ones read is a lost GPU.
struct Bar0(Regs);

impl RegisterIo for Bar0 {
    fn read32(&mut self, offset: u32) -> Result<u32, NvStatus> {
        match self.0.rd(offset) {
            u32::MAX => Err(GPU_IS_LOST),
            v => Ok(v),
        }
    }

    fn write32(&mut self, offset: u32, value: u32) -> Result<(), NvStatus> {
        self.0.wr(offset, value);
        Ok(())
    }

    fn begin_mmu_invalidate(&mut self) -> usize {
        crate::ga10x_mem::mmu_invalidate_lock()
    }

    fn end_mmu_invalidate(&mut self, token: usize) {
        crate::ga10x_mem::mmu_invalidate_unlock(token);
    }
}

fn free_buffer(e: &mut Entry) {
    if !e.cpu.is_null() || !e.dev.is_null() {
        unsafe { nv_rs_uvm_free_fault_buffer(e.dev, e.cpu, e.dma, e.bytes) };
    }
    *e = Entry::empty();
}

/// Whether a GPU run by GSP-RM has its replayable fault buffer registered (`ga10x_replayable_faults=1`):
/// only there is a GPU fault on a pageable address serviced (`uvm_node.rs`, `defer_pageable`).
pub(crate) fn any_registered() -> bool {
    table().iter().any(|e| e.gpu_id != 0 && e.ring.enabled)
}

/// `kgmmuFaultBufferReplayableAllocate` for a GPU whose GSP-RM has just booted (`ga10x::publish_facts`). Failures are
/// logged and leave the GPU without replayable faults: managed memory then stays mapped when it is made.
#[inline(never)]
pub(crate) fn link(g: &mut Ga10xGpu) {
    if !unsafe { nv_rs_ga10x_replayable_faults_enabled() } || g.mem.v3 {
        return;
    }
    let gpu = g.gpu_id;
    let t = table();
    // one buffer per GPU; an entry left from a GSP-RM not confirmed stopped is never reused
    if gpu == 0 || t.iter().any(|e| e.gpu_id == gpu) {
        return;
    }
    let Some(slot) = t.iter().position(|e| e.gpu_id == 0) else {
        ga10x_gsp::error(
            g.pci,
            b"replayable faults: no free fault-buffer entry\0",
            0,
            0,
            0,
            0,
        );
        return;
    };

    let mut info = [0u8; rf::GMMU_GET_STATIC_INFO_PARAMS];
    if g.internal_control(rf::GMMU_GET_STATIC_INFO_CMD, &mut info)
        .is_err()
    {
        return;
    }
    // `kgmmuFaultBufferReplayableAllocate`: more than 256 pages is NV_ERR_BUFFER_TOO_SMALL
    let Some(Ok(geo)) = GmmuStaticInfo::decode(&info).map(|i| i.replayable()) else {
        ga10x_gsp::error(
            g.pci,
            b"replayable faults: fault buffer size not usable (bytes)\0",
            u64::from(fw::rd32(&info, 0).unwrap_or(0)),
            0,
            0,
            0,
        );
        return;
    };
    let (bytes, page) = (geo.size, u64::from(rf::RM_PAGE_SIZE));

    let e = &mut t[slot];
    let (mut dma, mut cpu, mut dev) = (0u64, ptr::null_mut(), ptr::null_mut());
    let rc = unsafe { nv_rs_uvm_alloc_fault_buffer(gpu, bytes, &mut dma, &mut cpu, &mut dev) };
    if rc != 0 || cpu.is_null() || dma == 0 || dma % page != 0 {
        if rc == 0 {
            unsafe { nv_rs_uvm_free_fault_buffer(dev, cpu, dma, bytes) };
        }
        ga10x_gsp::error(
            g.pci,
            b"replayable faults: fault buffer not allocated (error, bytes)\0",
            rc as u64,
            u64::from(bytes),
            0,
            0,
        );
        return;
    }
    *e = Entry {
        gpu_id: gpu,
        ring: ReplayableFaultRing::new(),
        cpu,
        dev,
        dma,
        bytes,
        gsp_holds: false,
    };

    // contiguous: page i is at dma + i * 4 KiB (`memdescGetPtePhysAddrs(..., AT_GPU, 0, RM_PAGE_SIZE, ...)`)
    let (c, s) = (g.mem.info.client, g.mem.info.subdevice);
    let r = g.rm_control_in_scratch(
        c,
        s,
        rf::GMMU_REGISTER_FAULT_BUFFER_CMD,
        rf::GMMU_REGISTER_FAULT_BUFFER_PARAMS,
        |p| {
            let ok = fw::wr32(p, 0, c).is_ok()
                && fw::wr32(p, 4, s).is_ok()
                && fw::wr32(p, 8, bytes).is_ok()
                && (0..geo.pages as usize)
                    .all(|i| fw::wr64(p, 16 + 8 * i, dma + (i as u64) * page).is_ok());
            if ok {
                Ok(())
            } else {
                Err(0x1f)
            } // NV_ERR_INVALID_ARGUMENT
        },
    );
    let st = match r {
        Ok((st, _)) => st,
        Err(_) => {
            // the transport failed: GSP-RM may have taken the buffer without our seeing its answer
            e.gsp_holds = true;
            ga10x_gsp::error(
                g.pci,
                b"replayable faults: REGISTER_FAULT_BUFFER unconfirmed\0",
                0,
                0,
                0,
                0,
            );
            return;
        }
    };
    ga10x_gsp::note(
        g.pci,
        b"replayable faults: fault buffer registered (DMA address, bytes, status)\0",
        dma,
        u64::from(bytes),
        u64::from(st),
        0,
    );
    if st != 0 {
        // GSP-RM refused it and kept nothing (`kgmmuFaultBufferReplayableSetup` unregisters on its own failure)
        free_buffer(e);
        return;
    }
    e.gsp_holds = true;
    let mut io = Bar0(g.mem.regs);
    if let Err(st) = e
        .ring
        .attach_gsp_owned(&mut io, RingRegs::Vf, geo.max_faults)
    {
        ga10x_gsp::error(
            g.pci,
            b"replayable faults: ring not attached (status)\0",
            u64::from(st.0),
            0,
            0,
            0,
        );
        return;
    }
    unsafe { nv_rs_uvm_fault_poll_start() };
}

/// `kgmmuFaultBufferReplayableDestroy` before GSP-RM unloads (`Ga10xGpu::teardown`): stop consuming, tell GSP-RM to
/// let go (errors only logged, as stock). The memory goes in [`release`], once GSP-RM's DMA is known to be stopped.
#[inline(never)]
pub(crate) fn unlink(g: &mut Ga10xGpu) {
    let gpu = g.gpu_id;
    let Some(e) = table().iter_mut().find(|e| gpu != 0 && e.gpu_id == gpu) else {
        return;
    };
    e.ring.enabled = false;
    if e.gsp_holds {
        let _ = g.internal_control(rf::GMMU_UNREGISTER_FAULT_BUFFER_CMD, &mut []);
    }
}

/// After `teardown`'s `gsp.fini`: frees the buffer when GSP-RM's DMA is stopped (`dma_stopped`); otherwise the
/// memory is left to GSP-RM and the entry kept, so the GPU gets no second buffer.
#[inline(never)]
pub(crate) fn release(gpu_id: u32, dma_stopped: bool) {
    let Some(e) = table()
        .iter_mut()
        .find(|e| gpu_id != 0 && e.gpu_id == gpu_id)
    else {
        return;
    };
    e.ring.enabled = false;
    if dma_stopped || !e.gsp_holds {
        free_buffer(e);
    }
}

/// Whether any GA10x GPU has a buffer being consumed (`uvm_node.rs` then maps managed memory on fault).
pub(crate) fn any_enabled() -> bool {
    table().iter().any(|e| e.gpu_id != 0 && e.ring.enabled)
}

/// One service pass over every GA10x GPU with a buffer (`uvm_node.rs::nv_rs_uvm_service_replayable_faults`, under
/// `nv_rs_uvm_lock` too). `(summary, gpu of the first cancelled fault)`.
#[inline(never)]
/// Completes the held batch of every ring ([`ReplayableFaultRing::complete_deferred`]) with the
/// results `resolved` gives for its GPU. The caller holds the RM API node lock.
pub(crate) fn complete_all(
    resolved: &mut impl FnMut(u32) -> BatchTally,
    done: &mut CompletedBatches,
) {
    for e in table().iter_mut() {
        if e.gpu_id == 0 || e.ring.held_batch.is_none() {
            continue;
        }
        // a GPU on its way down takes its ring with it
        let Some(g) = ga10x::get(e.gpu_id) else {
            e.ring.held_batch = None;
            continue;
        };
        let mut io = Bar0(g.mem.regs);
        match e.ring.complete_deferred(&mut io, &resolved(e.gpu_id)) {
            Ok(result) => done.add(e.gpu_id, result),
            Err(st) => ga10x_gsp::error(
                g.pci,
                b"replayable faults: deferred batch completion failed (status)\0",
                u64::from(st.0),
                0,
                0,
                0,
            ),
        }
    }
}

pub(crate) fn service_all(mapper: &mut impl FaultPageMapper) -> Option<(ServiceSummary, u32)> {
    let mut total: Option<(ServiceSummary, u32)> = None;
    for e in table().iter_mut() {
        if e.gpu_id == 0 || !e.ring.enabled || e.cpu.is_null() {
            continue;
        }
        // a GPU on its way down is no longer published (`ga10x::end` marks it ENDING first)
        let Some(g) = ga10x::get(e.gpu_id) else {
            continue;
        };
        let mut io = Bar0(g.mem.regs);
        let ring = unsafe {
            core::slice::from_raw_parts_mut(
                e.cpu.cast::<[u32; 8]>(),
                (e.bytes / rf::ENTRY_BYTES) as usize,
            )
        };
        if !matches!(e.ring.has_pending_faults(&mut io, ring), Ok(true)) {
            continue;
        }
        let scratch = unsafe { &mut *ptr::addr_of_mut!(SCRATCH) };
        mapper.set_faulting_gpu(e.gpu_id);
        let s = match e.ring.service_batch(&mut io, ring, scratch, mapper) {
            Ok(s) => s,
            Err(st) => {
                ga10x_gsp::error(
                    g.pci,
                    b"replayable faults: service pass failed (status)\0",
                    u64::from(st.0),
                    0,
                    0,
                    0,
                );
                continue;
            }
        };
        let (t, cancelled_gpu) = total.get_or_insert((
            ServiceSummary {
                raw_fetched: 0,
                coalesced_count: 0,
                pages_mapped: 0,
                already_mapped: 0,
                cancelled: 0,
                deferred: 0,
                replay_issued: ReplayType::None,
                first_cancelled: None,
            },
            0,
        ));
        t.raw_fetched = t.raw_fetched.saturating_add(s.raw_fetched);
        t.coalesced_count = t.coalesced_count.saturating_add(s.coalesced_count);
        t.pages_mapped = t.pages_mapped.saturating_add(s.pages_mapped);
        t.already_mapped = t.already_mapped.saturating_add(s.already_mapped);
        t.cancelled = t.cancelled.saturating_add(s.cancelled);
        t.deferred = t.deferred.saturating_add(s.deferred);
        if s.replay_issued != ReplayType::None {
            t.replay_issued = s.replay_issued;
        }
        if t.first_cancelled.is_none() && s.first_cancelled.is_some() {
            t.first_cancelled = s.first_cancelled;
            *cancelled_gpu = e.gpu_id;
        }
    }
    total
}
