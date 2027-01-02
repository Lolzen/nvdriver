//! The Rust half of `/dev/nvidia-uvm-tools` (`uvm_tools_adapter.c`): the commands and the events of
//! [`nv_rs_core::uvm::tools_events`] on the program's mapped buffers, and what records the events.
//!
//! The adapter calls [`nv_rs_uvm_tools_command`], [`nv_rs_uvm_tools_poll`] and [`nv_rs_uvm_tools_deliver`] under its
//! one spinlock. An event is recorded only while [`active`]: that costs one atomic read otherwise.
use core::ffi::c_void;
use core::ptr;
use core::sync::atomic::{AtomicU32, AtomicU64, Ordering};
use nv_rs_core::le;
use nv_rs_core::uvm::gpu_slots::PARENT_SLOTS;
use nv_rs_core::uvm::ioctl;
use nv_rs_core::uvm::tools_events::{self as te, Event, EventGpu, FaultInfo, Index, SharedMemory, Tracker};

unsafe extern "C" {
    fn nv_rs_uvm_tools_active() -> bool;
    fn nv_rs_uvm_tools_record(event: *const c_void, va_space: *const c_void, mm: *const c_void);
    fn nv_rs_os_cpu_clock(which: u32) -> u64;
}

/// `NV_RS_UVM_TOOLS_STATE_BYTES`, u64 aligned.
const STATE_BYTES: usize = 64;
const _: () = assert!(size_of::<Tracker>() <= STATE_BYTES && align_of::<Tracker>() <= 8);
/// `NV_RS_UVM_TOOLS_PARAMS`: every command's block fits, and only INIT_EVENT_TRACKER(_V2) fills it.
const PARAMS: usize = 0x38;

/// Whether a tracker exists.
pub(crate) fn active() -> bool {
    // SAFETY: no arguments; reads an atomic.
    unsafe { nv_rs_uvm_tools_active() }
}

/// `NV_GETTIME`.
fn cpu_time() -> u64 {
    // SAFETY: a plain value; 3 is the raw monotonic clock.
    unsafe { nv_rs_os_cpu_clock(3) }
}

/// The GPU of each parent slot ([`GpuSlots`](nv_rs_core::uvm::gpu_slots::GpuSlots)), kept for the events: a CPU fault
/// records one without `nv_rs_uvm_lock`, which guards the slots. The GPU of an event is registered with the VA space
/// the event is about, so its slot does not change meanwhile.
struct SlotGpu {
    used: AtomicU32,
    gpu_id: AtomicU32,
    uuid: [AtomicU64; 2],
}

static SLOT_GPUS: [SlotGpu; PARENT_SLOTS] = [const {
    SlotGpu {
        used: AtomicU32::new(0),
        gpu_id: AtomicU32::new(0),
        uuid: [const { AtomicU64::new(0) }; 2],
    }
}; PARENT_SLOTS];

/// The parent slot `slot` is `gpu_id`'s.
pub(crate) fn slot_retained(slot: usize, gpu_id: u32, uuid: &[u8; 16]) {
    if let Some(s) = SLOT_GPUS.get(slot) {
        s.gpu_id.store(gpu_id, Ordering::Relaxed);
        s.uuid[0].store(le::idx::u64(uuid, 0), Ordering::Relaxed);
        s.uuid[1].store(le::idx::u64(uuid, 8), Ordering::Relaxed);
        s.used.store(1, Ordering::Release);
    }
}

pub(crate) fn slot_released(slot: usize) {
    if let Some(s) = SLOT_GPUS.get(slot) {
        s.used.store(0, Ordering::Release);
    }
}

fn event_gpu(gpu_id: u32) -> Option<EventGpu> {
    let (slot, s) = SLOT_GPUS
        .iter()
        .enumerate()
        .find(|(_, s)| s.used.load(Ordering::Acquire) != 0 && s.gpu_id.load(Ordering::Relaxed) == gpu_id)?;
    let mut uuid = [0; 16];
    le::idx::put_u64(&mut uuid, 0, s.uuid[0].load(Ordering::Relaxed));
    le::idx::put_u64(&mut uuid, 8, s.uuid[1].load(Ordering::Relaxed));
    Some(EventGpu { slot: slot as u16, uuid })
}

/// `event` for the trackers of the VA space of the UVM file state `va_space`, else of the VA space of `mm`, else (both
/// null) of every VA space.
fn record(event: &Event, va_space: *const c_void, mm: *const c_void) {
    // SAFETY: the adapter hands `event` back to `nv_rs_uvm_tools_deliver` before it returns, and only compares the
    // other two pointers.
    unsafe { nv_rs_uvm_tools_record(ptr::from_ref(event).cast(), va_space, mm) }
}

/// A GPU fault of the VA space of `va_space` was read from the fault buffer ([`Event::GpuFault`]).
#[inline(never)]
pub(crate) fn gpu_fault(gpu_id: u32, va_space: *const c_void, fault: FaultInfo, batch: u32, counted: bool) {
    if let Some(gpu) = event_gpu(gpu_id) {
        let cpu_time = cpu_time();
        record(&Event::GpuFault { gpu, fault, batch, cpu_time, counted }, va_space, ptr::null());
    }
}

/// A GPU fault of the VA space of `va_space` was cancelled ([`Event::FatalFault`]).
#[inline(never)]
pub(crate) fn fatal_fault(gpu_id: u32, va_space: *const c_void, fault: FaultInfo, reason: u8) {
    if let Some(gpu) = event_gpu(gpu_id) {
        let cpu_time = cpu_time();
        record(&Event::FatalFault { gpu, fault, reason, cpu_time }, va_space, ptr::null());
    }
}

/// The faults of `batch` were replayed ([`Event::Replay`]).
#[inline(never)]
pub(crate) fn replay(gpu_id: u32, batch: u32, gpu_time: u64) {
    if let Some(gpu) = event_gpu(gpu_id) {
        let cpu_time = cpu_time();
        record(&Event::Replay { gpu, batch, cpu_time, gpu_time }, ptr::null(), ptr::null());
    }
}

/// A page moved between system memory (NUMA node `node`) and the video memory of `gpu_id`. `cpu_times` and `gpu_times`:
/// begin and end of the copy.
///
/// # Safety
/// `cpu_times` and `gpu_times` each point to two readable `u64`; `mm` is only compared.
#[allow(clippy::too_many_arguments)]
#[unsafe(no_mangle)]
pub unsafe extern "C" fn nv_rs_uvm_tools_migration(
    mm: *const c_void,
    gpu_id: u32,
    to_gpu: bool,
    node: i32,
    cause: u8,
    address: u64,
    bytes: u64,
    cpu_times: *const u64,
    gpu_times: *const u64,
) {
    let Some(gpu) = event_gpu(gpu_id) else {
        return;
    };
    let (cpu_times, gpu_times) =
        // SAFETY: both point to two readable values, as the caller promises.
        unsafe { ([*cpu_times, *cpu_times.add(1)], [*gpu_times, *gpu_times.add(1)]) };
    let event = Event::Migration { gpu, to_gpu, node, cause, address, bytes, cpu_times, gpu_times };
    record(&event, ptr::null(), mm);
}

/// A thread of the program with `mm` touched the page at `address`, which is in video memory. `mm` is only compared.
#[unsafe(no_mangle)]
pub extern "C" fn nv_rs_uvm_tools_cpu_fault_event(
    mm: *const c_void,
    write: bool,
    cpu: u32,
    pid: u32,
    thread: u32,
    address: u64,
    pc: u64,
) {
    let cpu_time = cpu_time();
    record(&Event::CpuFault { write, cpu, pid, thread, address, cpu_time, pc }, ptr::null(), mm);
}

/// The time of `gpu_id` (PTIMER, ns); 0 when it is gone.
///
/// # Safety
/// The caller holds the RM API node lock.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn nv_rs_uvm_tools_gpu_time(gpu_id: u32) -> u64 {
    #[cfg(not(nv_rs_edu_guest))]
    {
        crate::ga10x::get(gpu_id).map_or(0, |g| crate::ga10x_objects::ptimer(g))
    }
    #[cfg(nv_rs_edu_guest)]
    {
        let _ = gpu_id;
        0
    }
}

/// The size of `command`'s parameter block and the offset of its `rmStatus`; false for a command the tools node does
/// not serve.
///
/// # Safety
/// `size` and `status` are writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn nv_rs_uvm_tools_route(command: u32, size: *mut u32, status: *mut u32) -> bool {
    let Some(route) = te::route(command) else {
        return false;
    };
    // SAFETY: both are writable, as the caller promises.
    unsafe {
        *size = route.size as u32;
        *status = route.status as u32;
    }
    true
}

/// [`Tracker::new`] into `state`, with the bytes to map at the queue and the control buffer. The status.
///
/// # Safety
/// `state` has [`STATE_BYTES`] writable, 8-aligned bytes, `block` [`PARAMS`] readable ones, and the two sizes are
/// writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn nv_rs_uvm_tools_init(
    state: *mut Tracker,
    command: u32,
    block: *const u8,
    queue_bytes: *mut u64,
    control_bytes: *mut u64,
) -> u32 {
    // SAFETY: `block` has PARAMS readable bytes, as the caller promises.
    let block = unsafe { core::slice::from_raw_parts(block, PARAMS) };
    match Tracker::new(command, block) {
        Ok(tracker) => {
            let (queue, control) = tracker.buffers();
            // SAFETY: `state` is large enough and aligned for a Tracker (checked above), and all three are writable.
            unsafe {
                state.write(tracker);
                *queue_bytes = queue;
                *control_bytes = control;
            }
            0
        }
        Err(st) => st.0,
    }
}

/// [`Tracker::command`]. The status.
///
/// # Safety
/// `state` was filled by [`nv_rs_uvm_tools_init`] and the adapter's spinlock is held; `block` has [`PARAMS`] readable
/// bytes, `control` is the mapping of the tracker's control buffer, and `wake` is writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn nv_rs_uvm_tools_command(
    state: *mut Tracker,
    command: u32,
    block: *const u8,
    control: *mut u8,
    wake: *mut bool,
) -> u32 {
    let memory = Mapped { queue: ptr::null_mut(), control };
    // SAFETY: `block` has PARAMS readable bytes and `state` is a Tracker only this call uses, as the caller promises.
    let (block, tracker) = unsafe { (core::slice::from_raw_parts(block, PARAMS), &mut *state) };
    let (st, wakes) = tracker.command(command, block, &memory);
    // SAFETY: `wake` is writable, as the caller promises.
    unsafe { *wake = wakes };
    st.0
}

/// [`Tracker::poll`] of a queue: whether it has events to read.
///
/// # Safety
/// As [`nv_rs_uvm_tools_command`].
#[unsafe(no_mangle)]
pub unsafe extern "C" fn nv_rs_uvm_tools_poll(state: *mut Tracker, control: *mut u8) -> bool {
    let memory = Mapped { queue: ptr::null_mut(), control };
    // SAFETY: `state` is a Tracker only this call uses, as the caller promises.
    unsafe { &mut *state }.poll(&memory).unwrap_or(false)
}

/// [`Tracker::deliver`]. True: wake the poller.
///
/// # Safety
/// As [`nv_rs_uvm_tools_command`]; `queue` is the mapping of the tracker's queue buffer (null for a counter tracker)
/// and `event` the one [`record`] was called with.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn nv_rs_uvm_tools_deliver(
    state: *mut Tracker,
    queue: *mut u8,
    control: *mut u8,
    event: *const Event,
) -> bool {
    let mut memory = Mapped { queue, control };
    // SAFETY: `state` is a Tracker only this call uses, and `event` is alive in `record`'s caller.
    unsafe { (*state).deliver(&*event, &mut memory) }
}

/// A tracker's buffers as the adapter mapped them ([`Tracker::buffers`] gives their sizes): the queue's entries (null
/// without a queue), and its control data or the counters. Both page aligned; the program writes them at any time, so
/// they are only read and written through atomics and volatile writes.
struct Mapped {
    queue: *mut u8,
    control: *mut u8,
}

impl Mapped {
    fn word(&self, index: Index) -> &AtomicU32 {
        // SAFETY: the four indices are the first 16 bytes of the mapped, aligned control data.
        unsafe { AtomicU32::from_ptr(self.control.cast::<u32>().add(index as usize)) }
    }

    /// The 64-bit counter at `offset` of the control buffer.
    fn count(&self, offset: usize) -> &AtomicU64 {
        // SAFETY: `count_dropped` and `add` pass 8-aligned offsets inside the mapped buffer.
        unsafe { AtomicU64::from_ptr(self.control.add(offset).cast()) }
    }
}

impl SharedMemory for Mapped {
    fn index(&self, index: Index) -> u32 {
        self.word(index).load(Ordering::Acquire)
    }

    fn set_index(&mut self, index: Index, value: u32) {
        self.word(index).store(value, Ordering::Release);
    }

    fn count_dropped(&mut self, event: u8) {
        // dropped[] follows the four indices
        let event = usize::from(event) % te::EVENT_TYPES;
        self.count(16 + 8 * event).fetch_add(1, Ordering::Relaxed);
    }

    fn write_entry(&mut self, slot: u32, entry: &[u8]) {
        let at = slot as usize * entry.len();
        for word in 0..entry.len() / 8 {
            // SAFETY: `slot` is below the queue's entry count and `entry` has the tracker's entry size, a multiple of
            // 8, so the write is aligned and inside the mapped queue.
            unsafe {
                self.queue
                    .add(at + 8 * word)
                    .cast::<u64>()
                    .write_volatile(le::idx::u64(entry, 8 * word))
            };
        }
    }

    fn add(&mut self, counter: usize, amount: u64) {
        if counter < te::COUNTERS {
            self.count(8 * counter).fetch_add(amount, Ordering::Relaxed);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A queue and a set of counters through the entry points, on memory laid out as the program's.
    #[test]
    fn events_reach_the_mapped_buffers() {
        let mut state = [0u64; STATE_BYTES / 8];
        let mut control = [0u64; te::CONTROL_BYTES / 8];
        let mut queue = [0u64; 4 * te::ENTRY_V2 / 8];
        let mut block = [0u8; PARAMS];
        let (state, control) = (state.as_mut_ptr().cast::<Tracker>(), control.as_mut_ptr().cast::<u8>());
        let queue = queue.as_mut_ptr().cast::<u8>();
        let (mut size, mut status, mut wake) = (0, 0, false);
        let (mut queue_bytes, mut control_bytes) = (0, 0);
        slot_retained(PARENT_SLOTS - 1, 0xffff_0007, &[9; 16]);
        let gpu = event_gpu(0xffff_0007).unwrap();
        slot_released(PARENT_SLOTS - 1);
        assert!(event_gpu(0xffff_0007).is_none());
        assert_eq!(gpu.uuid, [9; 16]);
        let event = Event::Migration {
            gpu,
            to_gpu: true,
            node: 0,
            cause: te::CAUSE_COHERENCE,
            address: 0x1000,
            bytes: 0x1000,
            cpu_times: [1, 2],
            gpu_times: [3, 4],
        };
        // SAFETY: every pointer names a buffer of this test of the size the entry points ask for.
        unsafe {
            assert!(!nv_rs_uvm_tools_route(0x3e, &mut size, &mut status));
            assert!(nv_rs_uvm_tools_route(0x4c, &mut size, &mut status));
            assert_eq!((size as usize, status), (PARAMS, 0x30));
            ioctl::put64(&mut block, 8, 4);
            assert_eq!(
                nv_rs_uvm_tools_init(state, 0x4c, block.as_ptr(), &mut queue_bytes, &mut control_bytes),
                0
            );
            assert_eq!((queue_bytes, control_bytes), (4 * 72, te::CONTROL_BYTES as u64));
            ioctl::put64(&mut block, 0, 1 << te::EVENT_MIGRATION);
            assert_eq!(nv_rs_uvm_tools_command(state, 0x3a, block.as_ptr(), control, &mut wake), 0);
            for wakes in [false, true, false, false] {
                assert_eq!(nv_rs_uvm_tools_deliver(state, queue, control, &event), wakes);
            }
            assert!(nv_rs_uvm_tools_poll(state, control));
            assert_eq!(*control.cast::<u32>().add(3), 3);
            assert_eq!(*control.cast::<u64>().add(2 + usize::from(te::EVENT_MIGRATION)), 1);
            assert_eq!(*queue.cast::<u64>().add(2 * 9 + 2), 0x1000);

            // as counters of every GPU
            ioctl::put64(&mut block, 8, 0);
            ioctl::put32(&mut block, 40, 1);
            assert_eq!(
                nv_rs_uvm_tools_init(state, 0x38, block.as_ptr(), &mut queue_bytes, &mut control_bytes),
                0
            );
            assert_eq!((queue_bytes, control_bytes), (0, 80));
            ioctl::put64(&mut block, 0, 1);
            assert_eq!(nv_rs_uvm_tools_command(state, 0x3c, block.as_ptr(), control, &mut wake), 0);
            let before = *control.cast::<u64>();
            assert!(!nv_rs_uvm_tools_deliver(state, ptr::null_mut(), control, &event));
            assert_eq!(*control.cast::<u64>(), before + 0x1000);
        }
    }
}
