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
use nv_rs_core::uvm::r620_faults::{self as rf, GmmuStaticInfo, MAX_BATCH};
use nv_rs_core::uvm::r620_nonreplay as nr;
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

/// The client shadow buffer GSP-RM copies the non-replayable faults it does not service itself into, and announces
/// with `MMU_FAULT_QUEUED` (step 2b, `reports/hmm-rea/README.md` section 13; stock `_kgmmuClientShadowFaultBuffer*`,
/// kern_gmmu.c:1494-1860 of 615.71.09): the queue header in a page of its own and the packet pages, both CPU-cached
/// system memory.
#[derive(Clone, Copy)]
struct Shadow {
    q_cpu: *mut c_void,
    q_dev: *mut c_void,
    q_dma: u64,
    cpu: *mut c_void,
    dev: *mut c_void,
    dma: u64,
    bytes: u32,
    capacity: u32,
    /// GSP-RM may write into it (registered, or the register RPC's answer was lost).
    gsp_holds: bool,
    /// The queue header held what neither side writes (`nr::Popped::Corrupt`): not read again.
    corrupt: bool,
    /// Faults popped and reported so far (diagnostics).
    reported: u64,
    /// The GPU's PCI handle (`Ga10xGpu::pci`), to find the buffer from GSP-RM's event handling.
    pci: *mut c_void,
}

impl Shadow {
    const fn empty() -> Self {
        Self {
            q_cpu: ptr::null_mut(),
            q_dev: ptr::null_mut(),
            q_dma: 0,
            cpu: ptr::null_mut(),
            dev: ptr::null_mut(),
            dma: 0,
            bytes: 0,
            capacity: 0,
            gsp_holds: false,
            corrupt: false,
            reported: 0,
            pci: ptr::null_mut(),
        }
    }

    fn free(&mut self) {
        if !self.q_cpu.is_null() || !self.q_dev.is_null() {
            unsafe { nv_rs_uvm_free_fault_buffer(self.q_dev, self.q_cpu, self.q_dma, rf::RM_PAGE_SIZE) };
        }
        if !self.cpu.is_null() || !self.dev.is_null() {
            unsafe { nv_rs_uvm_free_fault_buffer(self.dev, self.cpu, self.dma, self.bytes) };
        }
        *self = Self::empty();
    }
}

/// The queue as GSP-RM's `queuePushNonManaged` and stock's pop see it: the header at `q_cpu`, packet `i` at byte
/// `32 * i` of the packet pages.
struct ShadowMem<'a>(&'a Shadow);

impl nr::QueueMem for ShadowMem<'_> {
    fn rd64(&mut self, offset: usize) -> u64 {
        unsafe { ptr::read_volatile(self.0.q_cpu.cast::<u8>().add(offset).cast::<u64>()) }
    }

    fn wr64(&mut self, offset: usize, value: u64) {
        unsafe { ptr::write_volatile(self.0.q_cpu.cast::<u8>().add(offset).cast::<u64>(), value) }
    }

    fn packet(&mut self, index: u64) -> [u32; 8] {
        let base = unsafe { self.0.cpu.cast::<u32>().add(8 * index as usize) };
        let mut out = [0u32; 8];
        for (i, w) in out.iter_mut().enumerate() {
            *w = unsafe { ptr::read_volatile(base.add(i)) };
        }
        out
    }

    fn fence_load(&mut self) {
        core::sync::atomic::fence(core::sync::atomic::Ordering::Acquire);
    }
}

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
    /// The non-replayable faults' shadow buffer.
    nr: Shadow,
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
            nr: Shadow::empty(),
        }
    }

    /// The replayable buffer's entries; empty without a buffer. The caller holds the RM API node
    /// lock and does not keep the slice past it.
    fn ring_entries(&self) -> &'static mut [[u32; 8]] {
        crate::rmapi_engine::fault_ring_entries(self.cpu, (self.bytes / rf::ENTRY_BYTES) as usize)
    }
}

static mut TABLE: [Entry; MAX_GPUS] = [Entry::empty(); MAX_GPUS];
/// One batch, coalesced: stock's `uvm_perf_fault_batch_count` ([`ReplayableFaultRing::batch_flush`]).
static mut SCRATCH: [CoalescedFault; MAX_BATCH] = [CoalescedFault::empty(); MAX_BATCH];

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
    e.nr.free();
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
    let static_info = GmmuStaticInfo::decode(&info).unwrap_or_default();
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
        nr: Shadow::empty(),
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
    // stock's batch size and BATCH_FLUSH replay policy (uvm_gpu_replayable_faults.c:72-83)
    e.ring.batch_flush = true;
    link_shadow(g, e, &static_info);
    unsafe { nv_rs_uvm_fault_poll_start() };
}

/// `kgmmuClientShadowFaultBufferAlloc` + `..._Register` for the non-replayable faults (kern_gmmu.c:1494-1856):
/// the queue and the packet pages, `queueInitNonManaged`, then `REGISTER_CLIENT_SHADOW_FAULT_BUFFER` on GSP-RM's
/// internal client and subdevice. Stock does it when UVM registers its non-replayable buffer; nvdriver next to the
/// replayable one. Failures are logged and leave GSP-RM servicing those faults itself (RC), as before.
#[inline(never)]
fn link_shadow(g: &mut Ga10xGpu, e: &mut Entry, info: &GmmuStaticInfo) {
    let geo = match nr::ShadowGeometry::new(info.non_replayable_size, info.non_replayable_shadow_metadata_size) {
        Ok(geo) => geo,
        Err(_) => {
            ga10x_gsp::error(
                g.pci,
                b"non-replayable faults: shadow buffer size not usable (bytes, metadata bytes)\0",
                u64::from(info.non_replayable_size),
                u64::from(info.non_replayable_shadow_metadata_size),
                0,
                0,
            );
            return;
        }
    };
    let page = rf::RM_PAGE_SIZE;
    let bytes = geo.pages * page;
    let gpu = e.gpu_id;
    let sh = &mut e.nr;
    let (rq, rb) = unsafe {
        (
            nv_rs_uvm_alloc_fault_buffer(gpu, page, &mut sh.q_dma, &mut sh.q_cpu, &mut sh.q_dev),
            nv_rs_uvm_alloc_fault_buffer(gpu, bytes, &mut sh.dma, &mut sh.cpu, &mut sh.dev),
        )
    };
    sh.bytes = bytes;
    sh.capacity = geo.capacity;
    sh.pci = g.pci;
    if rq != 0 || rb != 0 || sh.q_cpu.is_null() || sh.cpu.is_null() || sh.dma % u64::from(page) != 0 {
        ga10x_gsp::error(
            g.pci,
            b"non-replayable faults: shadow buffer not allocated (queue error, buffer error, bytes)\0",
            rq as u64,
            rb as u64,
            u64::from(bytes),
            0,
        );
        sh.free();
        return;
    }
    nr::queue_init(&mut ShadowMem(sh), geo.capacity);
    let (c, s) = (g.mem.info.client, g.mem.info.subdevice);
    let (q_dma, dma) = (sh.q_dma, sh.dma);
    let r = g.rm_control_in_scratch(c, s, nr::REGISTER_SHADOW_CMD, nr::REGISTER_SHADOW_PARAMS, |p| {
        let ok = nr::register_header(p, q_dma, &geo).is_some()
            && (0..geo.pages).all(|i| nr::register_pte(p, i, dma + u64::from(i) * u64::from(page)));
        if ok {
            Ok(())
        } else {
            Err(0x1f) // NV_ERR_INVALID_ARGUMENT
        }
    });
    let sh = &mut e.nr;
    match r {
        Ok((0, _)) => {
            sh.gsp_holds = true;
            ga10x_gsp::note(
                g.pci,
                b"non-replayable faults: shadow buffer registered (DMA address, bytes, capacity)\0",
                dma,
                u64::from(bytes),
                u64::from(geo.capacity),
                0,
            );
        }
        Ok((st, _)) => {
            ga10x_gsp::error(
                g.pci,
                b"non-replayable faults: shadow buffer refused (status)\0",
                u64::from(st),
                0,
                0,
                0,
            );
            sh.free();
        }
        Err(_) => {
            // the transport failed: GSP-RM may have taken it without our seeing the answer
            sh.gsp_holds = true;
            ga10x_gsp::error(
                g.pci,
                b"non-replayable faults: shadow buffer registration unconfirmed\0",
                0,
                0,
                0,
                0,
            );
        }
    }
}

/// GET and PUT of the shadow queue of the GPU behind `pci`, and the free running count of faults reported from it, for
/// the note `MMU_FAULT_QUEUED` leaves (`ga10x_gsp`): whether GSP-RM queued anything is otherwise invisible. `None`
/// without a registered buffer. The caller holds the RM API node lock.
pub(crate) fn shadow_indices(pci: *mut c_void) -> Option<(u64, u64, u64)> {
    // by the GPU's PCI handle recorded at registration: the caller is inside that GPU's GSP-RM, so its `Ga10xGpu`
    // is not borrowed again here
    let e = table().iter().find(|e| {
        e.gpu_id != 0 && !pci.is_null() && e.nr.pci == pci && e.nr.gsp_holds && !e.nr.q_cpu.is_null()
    })?;
    let mut m = ShadowMem(&e.nr);
    Some((
        nr::QueueMem::rd64(&mut m, nr::QUEUE_GET),
        nr::QueueMem::rd64(&mut m, nr::QUEUE_PUT),
        e.nr.reported,
    ))
}

/// UVM's non-replayable pass for one GPU (`uvm_parent_gpu_service_non_replayable_fault_buffer`, uvm_gpu_non_replayable_faults.c:835):
/// every fault GSP-RM queued is popped and reported back with `REPORT_NON_REPLAYABLE_FAULT`
/// (`schedule_kill_channel`, :548-575 -> `kill_channel_delayed`, :526-540), on which GSP-RM RCs the channel and logs
/// the Xid. Stock first services one in an HMM or managed block (`service_fault_once`, :683); nvdriver does not yet
/// (step 2b-3), so it reports every fault, which is what GSP-RM did with them before the buffer was registered.
#[inline(never)]
fn drain_shadow(g: &mut Ga10xGpu, e: &mut Entry) {
    if !e.nr.gsp_holds || e.nr.corrupt || e.nr.q_cpu.is_null() {
        return;
    }
    for _ in 0..e.nr.capacity {
        match nr::pop(&mut ShadowMem(&e.nr), e.nr.capacity) {
            nr::Popped::Empty => return,
            nr::Popped::Corrupt => {
                e.nr.corrupt = true;
                ga10x_gsp::error(
                    g.pci,
                    b"non-replayable faults: shadow queue header corrupt, no longer read\0",
                    0,
                    0,
                    0,
                    0,
                );
                return;
            }
            nr::Popped::Packet(packet) => {
                let mut params = [0u8; nr::REPORT_NON_REPLAYABLE_PARAMS];
                for (i, w) in packet.iter().enumerate() {
                    let _ = fw::wr32(&mut params, 4 * i, *w);
                }
                let st = g.internal_control_status(nr::REPORT_NON_REPLAYABLE_CMD, &mut params);
                e.nr.reported = e.nr.reported.wrapping_add(1);
                ga10x_gsp::note(
                    g.pci,
                    b"non-replayable fault reported (status, w0, w1, w2)\0",
                    st.map_or(u64::MAX, u64::from),
                    u64::from(packet[0]),
                    u64::from(packet[1]),
                    u64::from(packet[2]),
                );
            }
        }
    }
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
    if e.nr.gsp_holds {
        // `kgmmuClientShadowFaultBufferUnregister_IMPL` (kern_gmmu.c:1860): errors only logged
        let mut p = nr::unregister_params();
        let _ = g.internal_control(nr::UNREGISTER_SHADOW_CMD, &mut p);
    }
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
    if dma_stopped || (!e.gsp_holds && !e.nr.gsp_holds) {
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
        let ring = e.ring_entries();
        match e.ring.complete_deferred(&mut io, ring, &resolved(e.gpu_id)) {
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
        drain_shadow(g, e);
        let mut io = Bar0(g.mem.regs);
        let ring = e.ring_entries();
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
