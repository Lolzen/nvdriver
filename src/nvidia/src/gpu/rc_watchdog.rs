//! The kernel side's RC watchdog (580.178.04 `kernel_rc_watchdog.c`, `kernel_rc_watchdog_callback.c`): a GR channel of
//! the driver's own whose pushbuffer makes the graphics engine write a notifier. A notifier that stays unwritten means
//! that the engine no longer gets to the channel, and GSP-RM is told to recover the GPU.
//!
//! Here is what does not touch the GPU: the layout and the contents of the channel's page, and what each second's look
//! at the notifier leads to. Which requests let the watchdog run is `rmapi::providers::kernel_rc`.
use crate::gpu::chip_arch::{ArchFamily, BootId};
use crate::gpu::uvm_push::{gpfifo_entry, host, method_inc, GpfifoSync};

/// `WATCHDOG_GPFIFO_ENTRIES`.
pub const GPFIFO_ENTRIES: u32 = 4;
/// `WATCHDOG_PUSHBUF_SIZE * 4`: one of the two pushbuffers.
const PB_BYTES: u32 = 128 * 4;
const GPFIFO_OFFSET: u32 = PB_BYTES * 2;
/// `WATCHDOG_NOTIFIER_OFFSET`: behind the GPFIFO and the four notifiers of the channel itself
/// (`NV_CHANNELGPFIFO_NOTIFICATION_TYPE__SIZE_1`), which nvdriver leaves unused: GSP-RM reports an error of the channel
/// with an event.
const NOTIFIER_OFFSET: u32 = GPFIFO_OFFSET + GPFIFO_ENTRIES * 8 + 4 * 16;
/// `NvNotification::status` in the notifier, the upper half of the word that [`STATUS_WORD_OFFSET`] names.
pub const STATUS_WORD_OFFSET: u32 = NOTIFIER_OFFSET + 12;
/// The status before the GPU has written the notifier.
pub const STATUS_PENDING: u16 = 0xffff;

/// `NV2080_CTRL_CMD_INTERNAL_RC_WATCHDOG_TIMEOUT`, without parameters: GSP-RM recovers the GPU
/// (`krcWatchdogRecovery_KERNEL`).
pub const CMD_INTERNAL_RC_WATCHDOG_TIMEOUT: u32 = 0x2080_0a6a;

/// `FERMI_TWOD_A` (cl902d.h) and `BLACKWELL_COMPUTE_A` (clcdc0.h): SET_OBJECT, NO_OPERATION, SET_NOTIFY_A/B and NOTIFY
/// have the same addresses in both.
const CLASS_TWOD: u32 = 0x902d;
const CLASS_COMPUTE: u32 = 0xcdc0;
const NO_OPERATION: u32 = 0x100;
const SET_NOTIFY_A: u32 = 0x104;
const SET_NOTIFY_B: u32 = 0x108;
const NOTIFY: u32 = 0x10c;
const NOTIFY_TYPE_WRITE_ONLY: u32 = 0;
/// `SET_NOTIFY_A_ADDRESS_UPPER`, 24:0.
const NOTIFY_ADDRESS_UPPER_MAX: u32 = (1 << 25) - 1;
/// `NV906F_SET_REFERENCE`, gone with Hopper's channel class.
const SET_REFERENCE: u32 = 0x50;

/// The class and subchannel of the channel's object (`krcWatchdogInit_IMPL`: 2D where the chip has it, compute
/// otherwise, which is Rubin).
pub fn object_class(boot: BootId) -> u32 {
    match boot.arch_family() {
        Some(ArchFamily::Rubin) => CLASS_COMPUTE,
        _ => CLASS_TWOD,
    }
}

/// `NVA06F_SUBCHANNEL_2D`, `NVA06F_SUBCHANNEL_COMPUTE`.
const fn subchannel(class: u32) -> u32 {
    if class == CLASS_TWOD {
        3
    } else {
        1
    }
}

/// The two pushbuffers of the channel, and the GPFIFO entry of each.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Image {
    object: [u32; 2],
    notify: [u32; Self::NOTIFY_WORDS],
    notify_words: usize,
    /// Selects the object: the first entry the channel gets.
    pub object_entry: u64,
    /// Has the notifier written: every other entry.
    pub notify_entry: u64,
}

impl Image {
    /// Four methods for the notifier, and at most five that wait for it.
    const NOTIFY_WORDS: usize = 18;

    /// `_watchdogInitPushbuffer` for a page at the GPU address `va`; `hopper`: the chip has Hopper's channel class or a
    /// later one. `None`: the address does not fit the methods.
    pub fn new(class: u32, hopper: bool, va: u64) -> Option<Self> {
        let sub = subchannel(class);
        let notifier = va.checked_add(u64::from(NOTIFIER_OFFSET))?;
        let upper = (notifier >> 32) as u32;
        if upper > NOTIFY_ADDRESS_UPPER_MAX {
            return None;
        }
        let mut notify = [0; Self::NOTIFY_WORDS];
        let mut words = 0;
        let mut push = |method: u32, data: u32| {
            notify[words] = method_inc(sub, method, 1);
            notify[words + 1] = data;
            words += 2;
        };
        push(SET_NOTIFY_A, upper);
        push(SET_NOTIFY_B, notifier as u32);
        push(NOTIFY, NOTIFY_TYPE_WRITE_ONLY);
        push(NO_OPERATION, 0);
        if hopper {
            push(host::WFI, 0);
            push(host::MEM_OP_A, 0);
            push(host::MEM_OP_B, 0);
            push(host::MEM_OP_C, 0);
            push(host::MEM_OP_D, host::MEM_OP_D_OPERATION_MEMBAR);
        } else {
            push(SET_REFERENCE, 0);
        }
        Some(Self {
            object: [method_inc(sub, host::SET_OBJECT, 1), class],
            notify,
            notify_words: words,
            object_entry: gpfifo_entry(va, 8, GpfifoSync::Proceed)?,
            notify_entry: gpfifo_entry(
                va + u64::from(PB_BYTES),
                words as u32 * 4,
                GpfifoSync::Wait,
            )?,
        })
    }

    /// The words of both pushbuffers, each with its offset in the page.
    pub fn words(&self) -> impl Iterator<Item = (u32, u32)> + '_ {
        let at = |base: u32| move |(i, &word): (usize, &u32)| (base + 4 * i as u32, word);
        let notify = self.notify.iter().take(self.notify_words);
        self.object
            .iter()
            .enumerate()
            .map(at(0))
            .chain(notify.enumerate().map(at(PB_BYTES)))
    }
}

/// The offset of GPFIFO slot `put` in the page.
pub const fn slot_offset(put: u32) -> u32 {
    GPFIFO_OFFSET + put % GPFIFO_ENTRIES * 8
}

/// `NVreg_RegistryDwords` keys for the seconds until the GPU counts as locked and between two checks.
pub const TIMEOUT_REGKEY: &[u8] = b"RmWatchDogTimeOut";
pub const INTERVAL_REGKEY: &[u8] = b"RmWatchDogInterval";
/// `NV_REG_STR_RM_WATCHDOG_TIMEOUT_DEFAULT`, `NV_REG_STR_RM_WATCHDOG_INTERVAL_DEFAULT`.
const DEFAULT_SECS: u32 = 7;
/// `WATCHDOG_RESET_SECONDS`.
const RESET_US: u64 = 4_000_000;

/// What a look at the notifier leads to.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tick {
    /// Nothing until the next look.
    Wait,
    /// Mark the notifier [`STATUS_PENDING`] and submit it. `late`: the last one is still not written, which a busy GPU
    /// may cause.
    Submit { late: bool },
    /// The GPU did not write the notifier in time: GSP-RM recovers it, and the notifier counts as written.
    Locked,
}

/// When the next look does what: `KernelWatchdogPersistent`'s `nextRunTime`, `notifyLimitTime` and `resetLimitTime`, in
/// microseconds of a clock that never goes back.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct RcWatchdog {
    timeout: u64,
    interval: u64,
    next_run: u64,
    notify_limit: u64,
    reset_limit: u64,
}

impl RcWatchdog {
    /// The state of a new channel, whose first look submits, with the values of [`TIMEOUT_REGKEY`] and
    /// [`INTERVAL_REGKEY`] (`krcInitRegistryOverrides`: 0 is the default, and the interval is no longer than the
    /// timeout).
    pub fn new(timeout: Option<u32>, interval: Option<u32>) -> Self {
        let us = |secs: Option<u32>| {
            u64::from(secs.filter(|&s| s != 0).unwrap_or(DEFAULT_SECS)) * 1_000_000
        };
        let timeout = us(timeout);
        Self {
            timeout,
            interval: us(interval).min(timeout),
            ..Self::default()
        }
    }

    /// `krcWatchdog_IMPL` from the point where the notifiers are read, once a second.
    pub fn tick(&mut self, now_us: u64, status: u16) -> Tick {
        let late = status != 0;
        if late {
            if now_us >= self.notify_limit {
                self.next_run = 0;
                return Tick::Locked;
            }
            if now_us < self.reset_limit {
                return Tick::Wait;
            }
        }
        if now_us < self.next_run {
            return Tick::Wait;
        }
        self.next_run = now_us.saturating_add(self.interval);
        self.notify_limit = now_us.saturating_add(self.timeout);
        self.reset_limit = now_us.saturating_add(RESET_US);
        Tick::Submit { late }
    }
}

#[cfg(test)]
#[path = "rc_watchdog_tests.rs"]
mod tests;
