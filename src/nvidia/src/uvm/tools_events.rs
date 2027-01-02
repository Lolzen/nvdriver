//! The event trackers of `/dev/nvidia-uvm-tools`, as nvidia-uvm implements them in `uvm_tools.c` (580.178.04 and
//! 615.71.09, the same up to names): a queue of events or a page of counters in the memory of the program that opened
//! the node, about the VA space of the UVM file it names. The C adapter (`uvm_tools_adapter.c`) pins and maps the
//! memory, holds the UVM file and wakes the poller; what goes into the memory is decided here.
//!
//! The control data is mapped into user space with write permission, so nothing read from it is trusted: every index
//! is masked with the queue size, which the tracker keeps itself.
use super::ioctl::{self, get32, get64};
use super::r620_faults::{Access, ClientType, Fault, FaultType};
use super::status;
use super::tools::SUB_PROCESSORS;
use crate::le::idx::{put_u16, put_u32, put_u64};
use nv_rs_abi::NvStatus;

/// `sizeof(UvmEventEntry)` and `sizeof(UvmEventEntry_V2)` (`uvm_types.h`): the migration record is the largest.
pub const ENTRY_V1: usize = 64;
pub const ENTRY_V2: usize = 72;
/// `sizeof(UvmToolsEventControlData)`: four indices and `dropped[UvmEventNumTypesAll]`.
pub const CONTROL_BYTES: usize = 16 + 8 * EVENT_TYPES;
/// `UvmEventNumTypesAll`.
pub const EVENT_TYPES: usize = 64;
/// `UVM_TOTAL_COUNTERS`.
pub const COUNTERS: usize = 10;

/// `UvmEventType` of the events nvdriver records.
pub const EVENT_CPU_FAULT: u8 = 1;
pub const EVENT_MIGRATION: u8 = 2;
pub const EVENT_GPU_FAULT: u8 = 3;
pub const EVENT_GPU_FAULT_REPLAY: u8 = 4;
pub const EVENT_FATAL_FAULT: u8 = 6;
/// `mask_contains_invalid_events` without `uvm_enable_builtin_tests`: bits 1 to `UvmEventNumTypes` - 1.
const VALID_EVENTS: u64 = ((1 << 15) - 1) & !1;

/// `UvmCounterName` of the counters nvdriver adds to.
const COUNTER_BYTES_HTD: usize = 0;
const COUNTER_BYTES_DTH: usize = 1;
const COUNTER_CPU_FAULTS: usize = 2;
const COUNTER_GPU_FAULTS: usize = 9;

/// `UvmEventMigrationCause`.
pub const CAUSE_USER: u8 = 1;
pub const CAUSE_COHERENCE: u8 = 2;

/// `UvmEventFatalReason`.
pub const FATAL_INVALID_ADDRESS: u8 = 1;
pub const FATAL_INVALID_FAULT_TYPE: u8 = 3;

/// The route of a command the tools node serves.
pub fn route(command: u32) -> Option<&'static ioctl::Route> {
    if !ioctl::TOOLS_NODE_COMMANDS.contains(&command) {
        return None;
    }
    ioctl::route_of(command)
}

/// The GPU of an event: its parent slot (`uvm_parent_id_value` is the slot + 1) and UUID.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct EventGpu {
    pub slot: u16,
    pub uuid: [u8; 16],
}

impl EventGpu {
    /// `uvm_parent_id_value_from_processor_id`: the index of a version 1 entry.
    fn index_v1(&self) -> u8 {
        self.slot as u8 + 1
    }

    /// `uvm_id_value`: the index of a version 2 entry.
    fn index_v2(&self) -> u16 {
        self.slot * SUB_PROCESSORS as u16 + 1
    }
}

/// The fields of a GPU fault its events carry, in the tools' numbers.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct FaultInfo {
    pub fault_type: u8,
    pub access: u8,
    pub client_type: u8,
    pub gpc: u16,
    pub client: u16,
    pub address: u64,
    /// The GPU's time stamp of the fault packet.
    pub gpu_time: u64,
}

impl FaultInfo {
    pub fn of(f: &Fault) -> Self {
        Self {
            fault_type: fault_type(f.fault_type),
            access: access_type(f.access),
            client_type: match f.client_type {
                ClientType::Gpc => 1,
                ClientType::Hub => 2,
            },
            gpc: u16::from(f.gpc_id),
            client: f.client_id,
            address: f.fault_address,
            gpu_time: f.timestamp,
        }
    }
}

/// `g_hal_to_tools_fault_type_table`; a type it does not list (a read fault, an unknown one) is 0,
/// `UvmFaultTypeInvalid`.
fn fault_type(t: FaultType) -> u8 {
    match t {
        FaultType::InvalidPde => 1,
        FaultType::InvalidPte => 2,
        FaultType::Write => 3,
        FaultType::Atomic => 4,
        FaultType::PdeSize => 5,
        FaultType::VaLimitViolation => 6,
        FaultType::UnboundInstBlock => 7,
        FaultType::PrivViolation => 8,
        FaultType::PitchMaskViolation => 9,
        FaultType::WorkCreation => 10,
        FaultType::UnsupportedAperture => 11,
        FaultType::CompressionFailure => 12,
        FaultType::UnsupportedKind => 13,
        FaultType::RegionViolation => 14,
        FaultType::Poisoned => 15,
        FaultType::CcViolation => 16,
        FaultType::Read | FaultType::Count => 0,
    }
}

/// `g_hal_to_tools_fault_access_type_table`.
fn access_type(a: Access) -> u8 {
    match a {
        Access::Read => ACCESS_READ,
        Access::Write => ACCESS_WRITE,
        Access::AtomicWeak | Access::AtomicStrong => 3,
        Access::Prefetch => 4,
        Access::Count => 0,
    }
}

const ACCESS_READ: u8 = 1;
const ACCESS_WRITE: u8 = 2;

/// One event, encoded for each queue in the version it asked for. Times named `cpu` are `NV_GETTIME`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Event {
    /// `UvmEventCpuFaultInfo`.
    CpuFault {
        write: bool,
        cpu: u32,
        pid: u32,
        thread: u32,
        address: u64,
        cpu_time: u64,
        pc: u64,
    },
    /// `UvmEventGpuFaultInfo`. `counted`: the fault stands for itself; the other entries the GPU sent for the same
    /// fault (`merged_instances_list`) have their own events and are not counted again.
    GpuFault {
        gpu: EventGpu,
        fault: FaultInfo,
        batch: u32,
        cpu_time: u64,
        counted: bool,
    },
    /// `UvmEventGpuFaultReplayInfo`, told to every VA space.
    Replay {
        gpu: EventGpu,
        batch: u32,
        cpu_time: u64,
        gpu_time: u64,
    },
    /// `UvmEventFatalFaultInfo`.
    FatalFault {
        gpu: EventGpu,
        fault: FaultInfo,
        reason: u8,
        cpu_time: u64,
    },
    /// `UvmEventMigrationInfo` between system memory (on NUMA node `node`) and `gpu`.
    Migration {
        gpu: EventGpu,
        to_gpu: bool,
        node: i32,
        cause: u8,
        address: u64,
        bytes: u64,
        cpu_times: [u64; 2],
        gpu_times: [u64; 2],
    },
}

/// `NUMA_NO_NODE`: video memory that is no NUMA node.
const NO_NODE: u32 = u32::MAX;

impl Event {
    /// `UvmEventType`.
    pub fn kind(&self) -> u8 {
        match self {
            Self::CpuFault { .. } => EVENT_CPU_FAULT,
            Self::GpuFault { .. } => EVENT_GPU_FAULT,
            Self::Replay { .. } => EVENT_GPU_FAULT_REPLAY,
            Self::FatalFault { .. } => EVENT_FATAL_FAULT,
            Self::Migration { .. } => EVENT_MIGRATION,
        }
    }

    /// The counter the event adds to, by how much, and the processor it is counted for.
    fn counts(&self) -> Option<(usize, u64, &[u8; 16])> {
        match self {
            Self::CpuFault { .. } => Some((COUNTER_CPU_FAULTS, 1, &super::va_space::CPU_UUID)),
            Self::GpuFault {
                gpu, counted: true, ..
            } => Some((COUNTER_GPU_FAULTS, 1, &gpu.uuid)),
            Self::Migration {
                gpu, to_gpu, bytes, ..
            } => Some((
                if *to_gpu {
                    COUNTER_BYTES_HTD
                } else {
                    COUNTER_BYTES_DTH
                },
                *bytes,
                &gpu.uuid,
            )),
            _ => None,
        }
    }

    /// The entry as `UvmEventEntry_V2` (`v2`) or `UvmEventEntry`. `e` is zeroed.
    fn encode(&self, v2: bool, e: &mut [u8; ENTRY_V2]) {
        e[0] = self.kind();
        match self {
            Self::CpuFault {
                write,
                cpu,
                pid,
                thread,
                address,
                cpu_time,
                pc,
            } => {
                e[1] = if *write { ACCESS_WRITE } else { ACCESS_READ };
                put_u32(e, 4, *cpu);
                put_u64(e, 8, *address);
                put_u64(e, 16, *cpu_time);
                put_u32(e, 24, *pid);
                put_u32(e, 28, *thread);
                put_u64(e, 32, *pc);
            }
            Self::GpuFault {
                gpu,
                fault,
                batch,
                cpu_time,
                ..
            } => {
                e[1] = fault.fault_type;
                if v2 {
                    put_u16(e, 2, gpu.index_v2());
                } else {
                    e[2] = fault.access;
                    e[3] = gpu.index_v1();
                }
                put_u16(e, 4, fault.gpc);
                put_u16(e, 6, fault.client);
                put_u64(e, 8, fault.address);
                put_u64(e, 16, *cpu_time);
                put_u64(e, 24, fault.gpu_time);
                put_u32(e, 32, *batch);
                e[36] = fault.client_type;
                if v2 {
                    e[37] = fault.access;
                }
            }
            Self::Replay {
                gpu,
                batch,
                cpu_time,
                gpu_time,
            } => {
                // UVM_FAULT_CLIENT_TYPE_GPC: only the replayable faults have a replay
                if v2 {
                    e[1] = 1;
                    put_u16(e, 2, gpu.index_v2());
                } else {
                    e[1] = gpu.index_v1();
                    e[2] = 1;
                }
                put_u32(e, 4, *batch);
                put_u64(e, 8, *cpu_time);
                put_u64(e, 16, *gpu_time);
            }
            Self::FatalFault {
                gpu,
                fault,
                reason,
                cpu_time,
            } => {
                e[1] = fault.fault_type;
                e[2] = fault.access;
                if v2 {
                    e[3] = *reason;
                    put_u16(e, 4, gpu.index_v2());
                } else {
                    e[3] = gpu.index_v1();
                    e[4] = *reason;
                }
                put_u64(e, 8, fault.address);
                put_u64(e, 16, *cpu_time);
            }
            Self::Migration {
                gpu,
                to_gpu,
                node,
                cause,
                address,
                bytes,
                cpu_times,
                gpu_times,
            } => {
                e[1] = *cause;
                // the CPU's index is 0
                let mut at = 8;
                if v2 {
                    put_u16(e, if *to_gpu { 6 } else { 4 }, gpu.index_v2());
                    let (src, dst) = if *to_gpu {
                        (*node as u32, NO_NODE)
                    } else {
                        (NO_NODE, *node as u32)
                    };
                    put_u32(e, 8, src);
                    put_u32(e, 12, dst);
                    at = 16;
                } else {
                    e[if *to_gpu { 3 } else { 2 }] = gpu.index_v1();
                }
                put_u64(e, at, *address);
                put_u64(e, at + 8, *bytes);
                put_u64(e, at + 16, cpu_times[0]);
                put_u64(e, at + 24, cpu_times[1]);
                // rangeGroupId stays 0, UVM_RANGE_GROUP_ID_NONE, as `record_migration_events` leaves it
                put_u64(e, at + 40, gpu_times[0]);
                put_u64(e, at + 48, gpu_times[1]);
            }
        }
    }
}

/// The four indices of `UvmToolsEventControlData`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Index {
    GetAhead = 0,
    GetBehind = 1,
    PutAhead = 2,
    PutBehind = 3,
}

/// The tracker's memory, shared with the program: only atomic accesses reach the indices, the drop counts and the
/// counters.
pub trait SharedMemory {
    fn index(&self, index: Index) -> u32;
    fn set_index(&mut self, index: Index, value: u32);
    /// `atomic64_inc(&ctrl->dropped[event])`.
    fn count_dropped(&mut self, event: u8);
    /// `entry` written at slot `slot` of the queue.
    fn write_entry(&mut self, slot: u32, entry: &[u8]);
    /// `atomic64_add(amount, &counters[counter])`.
    fn add(&mut self, counter: usize, amount: u64);
}

/// `uvm_tools_event_tracker_t` without its OS objects. The adapter keeps it in its tracker and calls in under one
/// lock.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Tracker {
    v2: bool,
    is_queue: bool,
    all_processors: bool,
    is_wakeup_get_valid: bool,
    wakeup_get: u32,
    /// `queue_buffer_count`: a power of two of at least 2 for a queue.
    count: u32,
    notification_threshold: u32,
    processor: [u8; 16],
    /// `subscribed_queues` / `subscribed_counters`.
    subscribed: u64,
}

impl Tracker {
    /// `create_event_tracker` for the parameters `block` (`UVM_TOOLS_INIT_EVENT_TRACKER_PARAMS`, one layout for both
    /// versions), after the checks of its UVM file.
    pub fn new(command: u32, block: &[u8]) -> Result<Self, NvStatus> {
        let size = get64(block, 8);
        let is_queue = size != 0;
        if is_queue && (size > u64::from(u32::MAX) || !size.is_power_of_two() || size < 2) {
            return Err(status::INVALID_ARGUMENT);
        }
        let mut processor = [0; 16];
        crate::le::idx::copy(&mut processor, &block[24..40]);
        let count = size as u32;
        Ok(Self {
            v2: command == ioctl::UVM_TOOLS_INIT_EVENT_TRACKER_V2,
            is_queue,
            all_processors: get32(block, 40) != 0,
            is_wakeup_get_valid: false,
            wakeup_get: 0,
            count,
            notification_threshold: count / 2,
            processor,
            subscribed: 0,
        })
    }

    fn entry_bytes(&self) -> usize {
        if self.v2 {
            ENTRY_V2
        } else {
            ENTRY_V1
        }
    }

    /// The bytes to map at `queueBuffer` (0 for a counter tracker) and at `controlBuffer`.
    pub fn buffers(&self) -> (u64, u64) {
        if self.is_queue {
            (
                u64::from(self.count) * self.entry_bytes() as u64,
                CONTROL_BYTES as u64,
            )
        } else {
            (0, 8 * COUNTERS as u64)
        }
    }

    /// `queue_needs_wakeup`.
    fn needs_wakeup(&self, get_ahead: u32, put_behind: u32) -> bool {
        self.count.wrapping_add(put_behind).wrapping_sub(get_ahead) & (self.count - 1)
            >= self.notification_threshold
    }

    /// `uvm_tools_poll`: whether the queue has reached its threshold; `None` for a counter tracker (POLLERR).
    pub fn poll(&mut self, memory: &impl SharedMemory) -> Option<bool> {
        if !self.is_queue {
            return None;
        }
        self.is_wakeup_get_valid = false;
        Some(self.needs_wakeup(
            memory.index(Index::GetAhead),
            memory.index(Index::PutBehind),
        ))
    }

    /// The commands on an initialized tracker, with their one argument at offset 0 of `block`. The bool: wake the
    /// poller.
    pub fn command(
        &mut self,
        command: u32,
        block: &[u8],
        memory: &impl SharedMemory,
    ) -> (NvStatus, bool) {
        let for_queue = !matches!(
            command,
            ioctl::UVM_TOOLS_ENABLE_COUNTERS | ioctl::UVM_TOOLS_DISABLE_COUNTERS
        );
        if self.is_queue != for_queue {
            return (status::INVALID_ARGUMENT, false);
        }
        match command {
            ioctl::UVM_TOOLS_SET_NOTIFICATION_THRESHOLD => {
                self.notification_threshold = get32(block, 0);
                let wake = self.needs_wakeup(
                    memory.index(Index::GetAhead),
                    memory.index(Index::PutBehind),
                );
                return (status::OK, wake);
            }
            ioctl::UVM_TOOLS_EVENT_QUEUE_ENABLE_EVENTS => {
                let mask = get64(block, 0);
                if mask & !VALID_EVENTS != 0 {
                    return (status::INVALID_ARGUMENT, false);
                }
                self.subscribed |= mask;
            }
            ioctl::UVM_TOOLS_ENABLE_COUNTERS => self.subscribed |= get64(block, 0),
            ioctl::UVM_TOOLS_EVENT_QUEUE_DISABLE_EVENTS | ioctl::UVM_TOOLS_DISABLE_COUNTERS => {
                self.subscribed &= !get64(block, 0)
            }
            // a second INIT_EVENT_TRACKER on the file
            _ => return (status::INVALID_ARGUMENT, false),
        }
        (status::OK, false)
    }

    /// `enqueue_event` or `uvm_tools_inc_counter` for a tracker that asked for `event`; true: wake the poller.
    pub fn deliver(&mut self, event: &Event, memory: &mut impl SharedMemory) -> bool {
        if self.is_queue {
            return self.subscribed & 1 << event.kind() != 0 && self.enqueue(event, memory);
        }
        if let Some((counter, amount, processor)) = event.counts()
            && self.subscribed & 1 << counter != 0
            && amount != 0
            && (self.all_processors || self.processor == *processor)
        {
            memory.add(counter, amount);
        }
        false
    }

    fn enqueue(&mut self, event: &Event, memory: &mut impl SharedMemory) -> bool {
        let mask = self.count - 1;
        let get_behind = memory.index(Index::GetBehind) & mask;
        let put_behind = memory.index(Index::PutBehind) & mask;
        let next = (put_behind + 1) & mask;
        // one free entry means that the queue is full
        if next == get_behind {
            memory.count_dropped(event.kind());
            return false;
        }
        let mut entry = [0u8; ENTRY_V2];
        event.encode(self.v2, &mut entry);
        memory.write_entry(put_behind, &entry[..self.entry_bytes()]);
        // put_ahead and put_behind are the same outside of this call, so the reader may use either
        memory.set_index(Index::PutAhead, next);
        memory.set_index(Index::PutBehind, next);
        // only one wakeup for each value of get_ahead
        let get_ahead = memory.index(Index::GetAhead);
        if !self.needs_wakeup(get_ahead, next)
            || self.is_wakeup_get_valid && self.wakeup_get == get_ahead
        {
            return false;
        }
        self.is_wakeup_get_valid = true;
        self.wakeup_get = get_ahead;
        true
    }
}

#[cfg(test)]
#[path = "tools_events_tests.rs"]
mod tests;
