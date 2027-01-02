//! The RC watchdog's channel (`nv_rs_core::gpu::rc_watchdog`): a GR channel of the driver's own whose 2D object
//! writes a notifier every few seconds. Stock sets it up at the first open and disables it at once; here a client's
//! `NV2080_CTRL_CMD_RC_ENABLE_WATCHDOG` does, so that a GPU without a client that wants it keeps the channel ID and the
//! context buffers free (stock divergence SD-196).
use core::sync::atomic::{fence, Ordering};

use super::{free_internal_gr_channel, golden, internal_gr_channel, GoldenTemps, GrHandles, GrWork, WORK_VA};
use crate::ga10x::Ga10xGpu;
use crate::ga10x_gsp::{self, EBUSY, EINVAL, EIO, ENODEV};
use crate::ga10x_scrub::{publish_gp_put, VF_DOORBELL};
use nv_rs_core::gpu::chip_arch::ArchFamily;
use nv_rs_core::gpu::gsp_engine_topology::DoorbellPolicy;
use nv_rs_core::gpu::kchan::{kernel_client, GPFIFO_SCHEDULE_CMD};
use nv_rs_core::gpu::rc_watchdog::{self as core_watchdog, Image, RcWatchdog, Tick, STATUS_PENDING};
use nv_rs_core::gpu::registry_options::device_dword;
use nv_rs_core::le::idx::put_u32;

/// The channel's and the object's handles are stock's (`WATCHDOG_PUSHBUFFER_CHANNEL_ID`, `WATCHDOG_GROBJ_ID`).
const WATCHDOG: GrHandles = GrHandles {
    client: kernel_client::WATCHDOG,
    vas: 0x3141_590f,
    chan: 0x3141_5900,
    gr: 0x3141_590c,
};
/// `NV2080_ENGINE_TYPE_GR0`: the 2D class exists on no other engine.
const ENGINE_GR0: u32 = 1;
const PAGE: u64 = 0x1000;
/// Stock does not try a second time. A cause that passes, such as a lack of memory, should not cost the watchdog, and
/// one that stays should not fill the log.
const RETRY_NS: u64 = 60_000_000_000;

const NO_CHANNEL: GoldenTemps = GoldenTemps {
    held: false,
    chid: 0,
    pages: [(0, 0); 4],
    mthd: 0,
    mthd_size: 0,
};

/// Valid all-zero: no channel.
#[derive(Clone, Copy)]
pub(crate) struct Watchdog {
    /// The channel runs, and the notifier is asked for.
    up: bool,
    /// After a failed setup: when to try again, on the clock of [`ga10x_gsp::now_ns`].
    retry_at: u64,
    channel: GoldenTemps,
    /// The channel's page of system memory with the pushbuffers, the GPFIFO and the notifier, 0 for none. As long as it
    /// is set, GSP-RM may have the channel.
    page: u64,
    notify_entry: u64,
    token: u32,
    put: u32,
    timer: RcWatchdog,
}

/// The second's work for a GPU on which the watchdog is to check; whether the channel is up afterwards
/// (`krcWatchdog_IMPL`).
#[inline(never)]
pub(crate) fn tick(g: &mut Ga10xGpu) -> bool {
    let _ = g.drain_gsp_msgq();
    if g.watchdog.up && g.watchdog_rc_pending() {
        // Stock fills the channel's memory again and goes on. GSP-RM has stopped the channel, so it is made anew here,
        // at the next look.
        ga10x_gsp::error(g.pci, b"RC watchdog: error on our channel (reinitializing)\0", 0, 0, 0, 0);
        stop(g);
        return false;
    }
    if g.watchdog.up {
        if let Err(e) = look(g) {
            ga10x_gsp::error(g.pci, b"RC watchdog: channel not usable (errno)\0", e as u64, 0, 0, 0);
            stop(g);
        }
    } else if ga10x_gsp::now_ns() >= g.watchdog.retry_at {
        match start(g) {
            Ok(()) => ga10x_gsp::note(
                g.pci,
                b"RC watchdog: channel up (chid, doorbell token)\0",
                u64::from(g.watchdog.channel.chid),
                u64::from(g.watchdog.token),
                0,
                0,
            ),
            Err(e) => {
                let what = b"RC watchdog: channel not set up, tried again in a minute (errno)\0";
                ga10x_gsp::error(g.pci, what, e as u64, 0, 0, 0);
                stop(g);
                g.watchdog.retry_at = ga10x_gsp::now_ns().saturating_add(RETRY_NS);
            }
        }
    }
    g.watchdog.up
}

/// Frees the channel. When GSP-RM does not confirm that, its memory stays, and the next [`start`] tries again.
#[inline(never)]
pub(crate) fn stop(g: &mut Ga10xGpu) {
    g.watchdog.up = false;
    if g.watchdog.page == 0 {
        return;
    }
    if let Some(kept) = free_internal_gr_channel(g, WATCHDOG, g.watchdog.channel) {
        g.watchdog.channel = kept;
        return;
    }
    // freed: a later setup that fails before it has a channel must not free it again
    g.watchdog.channel = NO_CHANNEL;
    g.watch_watchdog(0);
    g.sys.free(g.watchdog.page, PAGE);
    g.watchdog.page = 0;
}

/// `krcWatchdogInit_IMPL`.
#[inline(never)]
fn start(g: &mut Ga10xGpu) -> Result<(), i32> {
    stop(g);
    if g.watchdog.page != 0 {
        return Err(EBUSY);
    }
    // GSP-RM initializes a GR context from the golden image
    golden(g)?;
    g.ensure_device_info()?;
    let boot = g.boot_id();
    let class = core_watchdog::object_class(boot);
    let hopper = boot.arch_family().is_some_and(ArchFamily::hopper_plus);
    let image = Image::new(class, hopper, WORK_VA).ok_or(EINVAL)?;
    let page = g.sys.alloc(PAGE)?;
    g.watchdog.page = page;
    for (at, word) in image.words() {
        write(g, at, word)?;
    }
    let (made, channel) = internal_gr_channel(g, WATCHDOG, Some(GrWork { page, class }));
    g.watchdog.channel = channel;
    made?;
    g.watch_watchdog(channel.chid);
    let mut schedule = [1, 0, 0];
    let status = g.rm_control(WATCHDOG.client, WATCHDOG.chan, GPFIFO_SCHEDULE_CMD, &mut schedule)?;
    if status != 0 {
        ga10x_gsp::error(g.pci, b"RC watchdog: channel not scheduled (status)\0", u64::from(status), 0, 0, 0);
        return Err(EIO);
    }
    let token = g
        .engine_topology()
        .work_submit_token(DoorbellPolicy::for_existing_boot(boot), ENGINE_GR0, channel.chid);
    g.watchdog.token = token.ok_or(ENODEV)?;
    g.watchdog.put = 0;
    g.watchdog.notify_entry = image.notify_entry;
    g.watchdog.timer = timer(g)?;
    submit(g, image.object_entry)?;
    submit(g, image.notify_entry)?;
    g.watchdog.up = true;
    Ok(())
}

/// The timer with the user's `RmWatchDogTimeOut` and `RmWatchDogInterval`. `RmRcWatchdog` has no effect in stock
/// either: it disables the watchdog, which `RmInitAdapter` does anyway, and a client's enable request counts all the
/// same.
#[inline(never)]
fn timer(g: &Ga10xGpu) -> Result<RcWatchdog, i32> {
    let device = ga10x_gsp::pci_address(g.pci)?;
    let (_, global, per_device) = crate::irq::module_registry_options();
    let seconds = |key: &[u8]| device_dword(global, per_device, device, key);
    Ok(RcWatchdog::new(
        seconds(core_watchdog::TIMEOUT_REGKEY),
        seconds(core_watchdog::INTERVAL_REGKEY),
    ))
}

/// Reads the notifier and does what follows from it.
#[inline(never)]
fn look(g: &mut Ga10xGpu) -> Result<(), i32> {
    let at = g.watchdog.page + u64::from(core_watchdog::STATUS_WORD_OFFSET);
    let status = (g.sys.read_u32(at).ok_or(EINVAL)? >> 16) as u16;
    match g.watchdog.timer.tick(ga10x_gsp::now_ns() / 1000, status) {
        Tick::Wait => Ok(()),
        Tick::Submit { late } => {
            if late {
                let what = b"RC watchdog: GPU is possibly locked, attempting to restart the watchdog\0";
                ga10x_gsp::note(g.pci, what, 0, 0, 0, 0);
            }
            set_status(g, STATUS_PENDING)?;
            submit(g, g.watchdog.notify_entry)
        }
        Tick::Locked => {
            ga10x_gsp::error(g.pci, b"RC watchdog: GPU is probably locked! GSP-RM recovers it\0", 0, 0, 0, 0);
            // a failure is in the log; the next look asks for the notifier again either way
            let _ = g.internal_control(core_watchdog::CMD_INTERNAL_RC_WATCHDOG_TIMEOUT, &mut []);
            set_status(g, 0)
        }
    }
}

/// The notifier's status, with an `info16` of 0 in the same word.
fn set_status(g: &mut Ga10xGpu, status: u16) -> Result<(), i32> {
    write(g, core_watchdog::STATUS_WORD_OFFSET, u32::from(status) << 16)
}

/// Writes a word of the channel's page.
fn write(g: &mut Ga10xGpu, at: u32, word: u32) -> Result<(), i32> {
    let mut bytes = [0; 4];
    put_u32(&mut bytes, 0, word);
    g.sys.write(g.watchdog.page + u64::from(at), &bytes)
}

/// `krcWatchdogWriteNotifierToGpfifo_IMPL`: one more entry, `GP_PUT` and the doorbell. As in stock, `GP_PUT` goes round
/// the ring's four entries whether the GPU has read them or not: all but the first are the same.
fn submit(g: &mut Ga10xGpu, entry: u64) -> Result<(), i32> {
    let slot = core_watchdog::slot_offset(g.watchdog.put);
    write(g, slot, entry as u32)?;
    write(g, slot + 4, (entry >> 32) as u32)?;
    fence(Ordering::SeqCst);
    let put = (g.watchdog.put + 1) % core_watchdog::GPFIFO_ENTRIES;
    publish_gp_put(g, g.watchdog.channel.userd(), put)?;
    fence(Ordering::SeqCst);
    g.mem.regs.try_wr(VF_DOORBELL, g.watchdog.token)?;
    g.watchdog.put = put;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ga10x_mem::fixture_log::accesses;
    use crate::ga10x_scrub::tests::{with_test_ring, RING_TEST_AREA};
    use crate::ga10x_scrub::USERD_GPPUT_OFF;

    const TOKEN: u32 = 0x0001_0003;

    /// A channel that is up, with its page and its USERD, the scrubber's in the fixture. Without a client in GSP-RM.
    fn with_channel(gpu: u32, test: impl FnOnce(&mut Ga10xGpu)) {
        with_test_ring(gpu, |g| {
            let page = g.sys.alloc(PAGE).expect("page");
            g.watchdog.page = page;
            g.watchdog.channel.pages[3] = (RING_TEST_AREA + 0x3000, PAGE);
            (g.watchdog.up, g.watchdog.token, g.watchdog.notify_entry) = (true, TOKEN, 0x1122_3344_5566_7788);
            g.watchdog.timer = RcWatchdog::new(None, None);
            test(g);
            // the fixture's own page, not the watchdog's to free
            g.watchdog.channel.pages[3] = (0, 0);
            stop(g);
            assert_eq!((g.watchdog.page, g.watchdog.up), (0, false));
        });
    }

    fn word(g: &Ga10xGpu, at: u32) -> u32 {
        g.sys.read_u32(g.watchdog.page + u64::from(at)).expect("word of the page")
    }

    #[test]
    fn a_look_marks_the_notifier_and_submits_it_once() {
        with_channel(0x7777_0101, |g| {
            g.watchdog.put = 3;
            look(g).expect("first look");
            assert_eq!(word(g, core_watchdog::STATUS_WORD_OFFSET), 0xffff_0000);
            let slot = core_watchdog::slot_offset(3);
            assert_eq!((word(g, slot), word(g, slot + 4)), (0x5566_7788, 0x1122_3344));
            assert_eq!(g.watchdog.put, 0);
            // GP_PUT through the BAR1 window, then the doorbell
            let submitted = [
                (b'W', 0x3000 + USERD_GPPUT_OFF, 0),
                (b'w', u64::from(VF_DOORBELL), TOKEN),
            ];
            assert_eq!(accesses(), submitted);
            // the GPU has not answered yet, and the limits are seconds away
            look(g).expect("second look");
            assert_eq!(accesses(), submitted);
            assert_eq!(word(g, core_watchdog::STATUS_WORD_OFFSET), 0xffff_0000);
        });
    }

    #[test]
    fn an_error_on_the_channel_takes_it_down() {
        with_channel(0x7777_0102, |g| {
            g.watch_watchdog(3);
            assert!(!g.watchdog_rc_pending());
            g.set_watchdog_rc_for_test();
            // a ChID that is taken, as the channel's would be, and is free again after it
            g.objs.chid_set(3, true);
            g.watchdog.channel.chid = 3;
            g.watchdog.channel.pages[3] = (0, 0);
            assert!(!tick(g));
            assert!(!g.objs.chid_used(3));
            assert_eq!((g.watchdog.up, g.watchdog.page), (false, 0));
            assert!(!g.watchdog_rc_pending());
            assert_eq!(g.watchdog.channel.chid, 0);
        });
    }

    /// GSP-RM may still use the memory of a channel whose free it did not confirm.
    #[test]
    fn an_unconfirmed_free_keeps_the_page() {
        crate::ga10x_gsp::with_test_enodev_transport(false, |gsp| {
            crate::ga10x::with_test_control_gpu(0x7777_0103, gsp, || {
                let g = crate::ga10x::get(0x7777_0103).expect("test gpu");
                g.watchdog.up = true;
                g.watchdog.page = 0x1000;
                g.watchdog.channel.held = true;
                stop(g);
                assert_eq!((g.watchdog.up, g.watchdog.page), (false, 0x1000));
                assert!(g.watchdog.channel.held);
                assert_eq!(start(g), Err(EBUSY));
                // tried once, and then not again for a while
                assert!(!tick(g));
                let retry_at = g.watchdog.retry_at;
                assert!(retry_at >= RETRY_NS);
                assert!(!tick(g));
                assert_eq!(g.watchdog.retry_at, retry_at);
            });
        });
    }
}
