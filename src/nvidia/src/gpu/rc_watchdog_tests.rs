extern crate std;

use super::*;
use std::{vec, vec::Vec};

const VA: u64 = 0x2_0000_0000;

fn words(image: &Image) -> Vec<(u32, u32)> {
    image.words().collect()
}

/// Worked out by hand from `_watchdogInitPushbuffer` and the class headers: `NV_METHOD` is INC_METHOD (1 << 29), the
/// count 1 << 16, the subchannel << 13 and the address >> 2.
#[test]
fn before_hopper_the_2d_object_writes_the_notifier_and_sets_a_reference() {
    let image = Image::new(0x902d, false, VA).unwrap();
    assert_eq!(
        words(&image),
        vec![
            (0x000, 0x2001_6000),
            (0x004, 0x902d),
            (0x200, 0x2001_6041),
            (0x204, 0x2),
            (0x208, 0x2001_6042),
            (0x20c, 0x460),
            (0x210, 0x2001_6043),
            (0x214, 0),
            (0x218, 0x2001_6040),
            (0x21c, 0),
            (0x220, 0x2001_6014),
            (0x224, 0),
        ]
    );
    // GET 31:2, GET_HI 7:0, LENGTH 30:10 in dwords, SYNC 31:31 WAIT
    assert_eq!(image.object_entry, (0x2 | 2 << 10) << 32);
    assert_eq!(image.notify_entry, (0x2 | 10 << 10 | 1 << 31) << 32 | 0x200);
}

#[test]
fn from_hopper_on_a_membar_waits_for_the_notifier() {
    let image = Image::new(0x902d, true, VA).unwrap();
    assert_eq!(
        words(&image)[10..],
        [
            (0x220, 0x2001_601e),
            (0x224, 0),
            (0x228, 0x2001_600a),
            (0x22c, 0),
            (0x230, 0x2001_600b),
            (0x234, 0),
            (0x238, 0x2001_600c),
            (0x23c, 0),
            (0x240, 0x2001_600d),
            (0x244, 5 << 27),
        ]
    );
    assert_eq!(image.notify_entry >> 42 & 0x1f_ffff, 18);
}

#[test]
fn rubin_uses_the_compute_object_on_its_subchannel() {
    // PMC_BOOT_42 with the architecture in 29:24
    let class = |architecture: u32| object_class(BootId::from_pmc_boot(0, architecture << 24));
    assert_eq!(class(0x17), 0x902d);
    assert_eq!(class(0x1b), 0x902d);
    assert_eq!(class(0x1c), 0xcdc0);
    let image = Image::new(0xcdc0, true, VA).unwrap();
    assert_eq!(
        words(&image)[..3],
        [(0, 0x2001_2000), (4, 0xcdc0), (0x200, 0x2001_2041)]
    );
}

#[test]
fn the_page_holds_everything_apart() {
    assert_eq!(
        (slot_offset(0), slot_offset(3), slot_offset(4)),
        (0x400, 0x418, 0x400)
    );
    assert_eq!(STATUS_WORD_OFFSET, 0x46c);
    assert_eq!(Image::new(0x902d, false, 1 << 40), None);
}

const S: u64 = 1_000_000;

#[test]
fn a_gpu_that_answers_is_asked_every_interval() {
    let mut watchdog = RcWatchdog::new(None, None);
    // the clock's start does not matter
    let t = 5_000 * S;
    assert_eq!(watchdog.tick(t, 0), Tick::Submit { late: false });
    for second in 1..7 {
        assert_eq!(watchdog.tick(t + second * S, 0), Tick::Wait);
    }
    assert_eq!(watchdog.tick(t + 7 * S, 0), Tick::Submit { late: false });
}

#[test]
fn a_notifier_that_never_comes_means_a_locked_gpu() {
    let mut watchdog = RcWatchdog::new(None, None);
    let t = S;
    assert_eq!(watchdog.tick(t, 0), Tick::Submit { late: false });
    // stock goes on to the next check after 4 s, which the interval of 7 s still holds back
    for second in 1..7 {
        assert_eq!(watchdog.tick(t + second * S, STATUS_PENDING), Tick::Wait);
    }
    assert_eq!(watchdog.tick(t + 7 * S, STATUS_PENDING), Tick::Locked);
    // the caller has cleared the notifier: the next look submits at once
    assert_eq!(watchdog.tick(t + 8 * S, 0), Tick::Submit { late: false });
}

#[test]
fn with_a_shorter_interval_a_late_notifier_is_submitted_again() {
    let mut watchdog = RcWatchdog::new(Some(20), Some(5));
    assert_eq!(watchdog.tick(S, 0), Tick::Submit { late: false });
    assert_eq!(watchdog.tick(5 * S, STATUS_PENDING), Tick::Wait);
    assert_eq!(
        watchdog.tick(6 * S, STATUS_PENDING),
        Tick::Submit { late: true }
    );
    // which moves the limits too
    assert_eq!(watchdog.tick(9 * S, STATUS_PENDING), Tick::Wait);
}

#[test]
fn the_module_parameters_are_bounded_as_stock_does() {
    assert_eq!(
        RcWatchdog::new(Some(0), Some(0)),
        RcWatchdog::new(None, None)
    );
    assert_eq!(
        RcWatchdog::new(Some(3), Some(30)),
        RcWatchdog::new(Some(3), Some(3))
    );
}
