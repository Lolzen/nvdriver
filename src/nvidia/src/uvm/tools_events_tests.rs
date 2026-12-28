use super::*;
extern crate std;
use std::{vec, vec::Vec};

struct Memory {
    index: [u32; 4],
    dropped: [u64; EVENT_TYPES],
    entries: Vec<Vec<u8>>,
    counters: [u64; COUNTERS],
}

impl Memory {
    fn new(count: usize) -> Self {
        Self {
            index: [0; 4],
            dropped: [0; EVENT_TYPES],
            entries: vec![Vec::new(); count],
            counters: [0; COUNTERS],
        }
    }
}

impl SharedMemory for Memory {
    fn index(&self, index: Index) -> u32 {
        self.index[index as usize]
    }
    fn set_index(&mut self, index: Index, value: u32) {
        self.index[index as usize] = value;
    }
    fn count_dropped(&mut self, event: u8) {
        self.dropped[usize::from(event)] += 1;
    }
    fn write_entry(&mut self, slot: u32, entry: &[u8]) {
        self.entries[slot as usize] = entry.to_vec();
    }
    fn add(&mut self, counter: usize, amount: u64) {
        self.counters[counter] += amount;
    }
}

const GPU: EventGpu = EventGpu {
    slot: 2,
    uuid: [7; 16],
};

fn init(size: u64, processor: [u8; 16], all: u32) -> [u8; 0x38] {
    let mut block = [0; 0x38];
    ioctl::put64(&mut block, 8, size);
    block[24..40].copy_from_slice(&processor);
    ioctl::put32(&mut block, 40, all);
    block
}

fn queue(command: u32, count: u64, events: u64) -> Tracker {
    let mut t = Tracker::new(command, &init(count, [0; 16], 0)).unwrap();
    let memory = Memory::new(0);
    let on = t.command(
        ioctl::UVM_TOOLS_EVENT_QUEUE_ENABLE_EVENTS,
        &events.to_le_bytes(),
        &memory,
    );
    assert_eq!(on, (status::OK, false));
    t
}

fn migration(to_gpu: bool) -> Event {
    Event::Migration {
        gpu: GPU,
        to_gpu,
        node: 1,
        cause: CAUSE_COHERENCE,
        address: 0x7000_1000,
        bytes: 0x1000,
        cpu_times: [10, 11],
        gpu_times: [20, 21],
    }
}

/// `offsetof` of `UvmEventMigrationInfo(_V2)`, `UvmEventGpuFaultInfo(_V2)`, `UvmEventGpuFaultReplayInfo(_V2)`,
/// `UvmEventFatalFaultInfo(_V2)` and `UvmEventCpuFaultInfo` in 615.71.09's uvm_types.h, the same in 580.178.04.
#[test]
fn entries_have_the_layouts_of_uvm_types_h() {
    let encode = |event: &Event, v2| {
        let mut e = [0; ENTRY_V2];
        event.encode(v2, &mut e);
        e
    };
    let words = |e: &[u8], at: usize, n: usize| -> Vec<u64> {
        (0..n).map(|i| get64(e, at + 8 * i)).collect()
    };

    let e = encode(&migration(true), false);
    assert_eq!(e[..4], [2, 2, 0, 3]);
    assert_eq!(words(&e, 8, 7), [0x7000_1000, 0x1000, 10, 11, 0, 20, 21]);
    assert_eq!(e[ENTRY_V1..], [0; ENTRY_V2 - ENTRY_V1]);
    assert_eq!(encode(&migration(false), false)[..4], [2, 2, 3, 0]);
    let e = encode(&migration(true), true);
    assert_eq!(e[..8], [2, 2, 0, 0, 0, 0, 17, 0]);
    assert_eq!((get32(&e, 8), get32(&e, 12)), (1, NO_NODE));
    assert_eq!(words(&e, 16, 7), [0x7000_1000, 0x1000, 10, 11, 0, 20, 21]);
    let e = encode(&migration(false), true);
    assert_eq!(e[..8], [2, 2, 0, 0, 17, 0, 0, 0]);
    assert_eq!((get32(&e, 8), get32(&e, 12)), (NO_NODE, 1));

    let fault = FaultInfo::of(&Fault {
        fault_address: 0x5000,
        timestamp: 77,
        fault_type: FaultType::InvalidPte,
        access: Access::AtomicStrong,
        client_type: ClientType::Hub,
        client_id: 0x123,
        gpc_id: 4,
        ..Fault::default()
    });
    let event = Event::GpuFault {
        gpu: GPU,
        fault,
        batch: 9,
        cpu_time: 66,
        counted: true,
    };
    let e = encode(&event, false);
    assert_eq!(e[..8], [3, 2, 3, 3, 4, 0, 0x23, 1]);
    assert_eq!(words(&e, 8, 3), [0x5000, 66, 77]);
    assert_eq!(e[32..38], [9, 0, 0, 0, 2, 0]);
    let e = encode(&event, true);
    assert_eq!(e[..8], [3, 2, 17, 0, 4, 0, 0x23, 1]);
    assert_eq!(e[32..38], [9, 0, 0, 0, 2, 3]);

    let replay = Event::Replay {
        gpu: GPU,
        batch: 9,
        cpu_time: 1,
        gpu_time: 2,
    };
    assert_eq!(encode(&replay, false)[..8], [4, 3, 1, 0, 9, 0, 0, 0]);
    assert_eq!(encode(&replay, true)[..8], [4, 1, 17, 0, 9, 0, 0, 0]);
    assert_eq!(words(&encode(&replay, true), 8, 2), [1, 2]);

    let fatal = Event::FatalFault {
        gpu: GPU,
        fault,
        reason: FATAL_INVALID_ADDRESS,
        cpu_time: 5,
    };
    assert_eq!(encode(&fatal, false)[..8], [6, 2, 3, 3, 1, 0, 0, 0]);
    assert_eq!(encode(&fatal, true)[..8], [6, 2, 3, 1, 17, 0, 0, 0]);
    assert_eq!(words(&encode(&fatal, true), 8, 2), [0x5000, 5]);

    let cpu = Event::CpuFault {
        write: true,
        cpu: 3,
        pid: 100,
        thread: 101,
        address: 0x6000,
        cpu_time: 8,
        pc: 0x40_0000,
    };
    let e = encode(&cpu, false);
    assert_eq!((e[0], e[1], get32(&e, 4)), (1, 2, 3));
    assert_eq!(words(&e, 8, 2), [0x6000, 8]);
    assert_eq!(
        (get32(&e, 24), get32(&e, 28), get64(&e, 32)),
        (100, 101, 0x40_0000)
    );
    assert_eq!(e, encode(&cpu, true));
}

/// The checks and sizes of `create_event_tracker`.
#[test]
fn a_tracker_is_a_queue_of_a_power_of_two_or_a_set_of_counters() {
    const V1: u32 = ioctl::UVM_TOOLS_INIT_EVENT_TRACKER;
    const V2: u32 = ioctl::UVM_TOOLS_INIT_EVENT_TRACKER_V2;
    for size in [1, 3, 6, 1 << 32, u64::MAX] {
        assert_eq!(
            Tracker::new(V1, &init(size, [0; 16], 0)),
            Err(status::INVALID_ARGUMENT),
            "{size:#x}"
        );
    }
    let buffers = |command, size| {
        Tracker::new(command, &init(size, [0; 16], 0))
            .unwrap()
            .buffers()
    };
    assert_eq!(buffers(V1, 2), (128, 528));
    assert_eq!(buffers(V2, 1024), (1024 * 72, 528));
    assert_eq!(buffers(V2, 1 << 31), ((1 << 31) * 72, 528));
    assert_eq!(buffers(V1, 0), (0, 80));
    for command in ioctl::TOOLS_NODE_COMMANDS {
        assert!(route(command).is_some());
    }
    assert!(route(ioctl::UVM_TOOLS_FLUSH_EVENTS).is_none());
}

#[test]
fn a_command_must_fit_the_kind_of_tracker_and_the_known_events() {
    let memory = Memory::new(0);
    let refused = (status::INVALID_ARGUMENT, false);
    let mut q = queue(ioctl::UVM_TOOLS_INIT_EVENT_TRACKER, 4, 0x7ffe);
    for mask in [1u64, 1 << 15, 1 << 62] {
        assert_eq!(
            q.command(
                ioctl::UVM_TOOLS_EVENT_QUEUE_ENABLE_EVENTS,
                &mask.to_le_bytes(),
                &memory
            ),
            refused
        );
    }
    let arg = 1u64.to_le_bytes();
    let mut c = Tracker::new(ioctl::UVM_TOOLS_INIT_EVENT_TRACKER, &init(0, [0; 16], 1)).unwrap();
    for command in ioctl::TOOLS_NODE_COMMANDS {
        let counters = matches!(
            command,
            ioctl::UVM_TOOLS_ENABLE_COUNTERS | ioctl::UVM_TOOLS_DISABLE_COUNTERS
        );
        assert_eq!(
            c.command(command, &arg, &memory) == refused,
            !counters,
            "{command:#x}"
        );
        if counters {
            assert_eq!(q.command(command, &arg, &memory), refused, "{command:#x}");
        }
    }
    assert_eq!(c.poll(&memory), None);
}

/// `enqueue_event`: one entry stays free, what does not fit is counted as dropped, and the poller is woken once for
/// each value of `get_ahead`.
#[test]
fn a_queue_fills_wakes_once_and_counts_what_it_drops() {
    let mut memory = Memory::new(4);
    let mut q = queue(
        ioctl::UVM_TOOLS_INIT_EVENT_TRACKER_V2,
        4,
        1 << EVENT_MIGRATION,
    );
    assert_eq!(q.poll(&memory), Some(false));
    assert!(!q.deliver(&migration(true), &mut memory));
    assert!(q.deliver(&migration(false), &mut memory)); // threshold 2
    assert!(!q.deliver(&migration(true), &mut memory)); // told for this get_ahead
    assert_eq!(q.poll(&memory), Some(true));
    assert!(!q.deliver(&migration(true), &mut memory));
    assert_eq!(memory.dropped[usize::from(EVENT_MIGRATION)], 1);
    assert_eq!(memory.index, [0, 0, 3, 3]);
    assert_eq!(memory.entries[1].len(), ENTRY_V2);
    assert_eq!(memory.entries[1][4], 17);
    assert!(memory.entries[3].is_empty());
    // the reader took two
    memory.index[0] = 2;
    memory.index[1] = 2;
    assert!(q.deliver(&migration(true), &mut memory));
    assert_eq!(memory.index[3], 0);
    // an event nobody asked for
    let replay = Event::Replay {
        gpu: GPU,
        batch: 1,
        cpu_time: 0,
        gpu_time: 0,
    };
    assert!(!q.deliver(&replay, &mut memory));
    assert_eq!(memory.index[3], 0);
    // garbage in the shared indices stays inside the queue
    memory.index = [u32::MAX; 4];
    memory.index[1] = 0xffff_fffd;
    q.deliver(&migration(true), &mut memory);
    assert!(!memory.entries[3].is_empty());
}

#[test]
fn a_lower_threshold_wakes_the_poller() {
    let mut memory = Memory::new(8);
    let mut q = queue(ioctl::UVM_TOOLS_INIT_EVENT_TRACKER, 8, 1 << EVENT_MIGRATION);
    assert!(!q.deliver(&migration(true), &mut memory));
    let set = ioctl::UVM_TOOLS_SET_NOTIFICATION_THRESHOLD;
    assert_eq!(
        q.command(set, &2u32.to_le_bytes(), &memory),
        (status::OK, false)
    );
    assert_eq!(
        q.command(set, &1u32.to_le_bytes(), &memory),
        (status::OK, true)
    );
    assert_eq!(q.poll(&memory), Some(true));
}

/// `uvm_tools_inc_counter`: a counter of one processor or of all of them.
#[test]
fn counters_add_up_for_their_processor() {
    let fault = |counted| Event::GpuFault {
        gpu: GPU,
        fault: FaultInfo::default(),
        batch: 0,
        cpu_time: 0,
        counted,
    };
    for (processor, all, expected) in [
        (GPU.uuid, 0, [0x1000, 0x2000, 0, 0, 0, 0, 0, 0, 0, 1]),
        ([1; 16], 1, [0x1000, 0x2000, 0, 0, 0, 0, 0, 0, 0, 1]),
        ([1; 16], 0, [0; COUNTERS]),
    ] {
        let mut memory = Memory::new(0);
        let mut c = Tracker::new(
            ioctl::UVM_TOOLS_INIT_EVENT_TRACKER,
            &init(0, processor, all),
        )
        .unwrap();
        c.deliver(&migration(true), &mut memory);
        assert_eq!(memory.counters, [0; COUNTERS]);
        let on = c.command(
            ioctl::UVM_TOOLS_ENABLE_COUNTERS,
            &u64::MAX.to_le_bytes(),
            &memory,
        );
        assert_eq!(on, (status::OK, false));
        for event in [
            migration(true),
            migration(false),
            migration(false),
            fault(true),
            fault(false),
        ] {
            assert!(!c.deliver(&event, &mut memory));
        }
        assert_eq!(memory.counters, expected);
    }
}
