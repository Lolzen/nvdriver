extern crate std;
use std::{vec, vec::Vec};

use super::notify_action::{NotifyAction, DISABLE, HELD_WINDOWS, REPEAT, SINGLE};

/// The RC sequence numbers of the notifications still queued.
struct Queue(Vec<u64>);

impl Queue {
    fn pending(&self) -> impl Fn(u64, u64) -> bool + '_ {
        |from, to| self.0.iter().any(|&q| from < q && q <= to)
    }

    /// Delivers notification `seq` the way `gpuNotifySubDeviceEvent` does: if it reaches the event, a single shot
    /// is consumed. Returns the action it met.
    fn deliver(&mut self, a: &mut NotifyAction, seq: u64) -> u32 {
        self.0.retain(|&q| q != seq);
        let met = a.action_for(seq);
        a.single_shot_done(seq);
        met
    }
}

#[test]
fn single_shot_arms_held_apart_are_each_consumed_by_their_own_record() {
    let mut q = Queue(Vec::new());
    let mut a = NotifyAction::new(SINGLE, 0);
    q.0.push(1); // RC1 under the first arm
    assert!(a.set(DISABLE, 1, &q.pending()));
    assert!(a.set(SINGLE, 1, &q.pending()));
    q.0.push(2); // RC2 under the second arm
    assert!(a.set(DISABLE, 2, &q.pending()));
    assert_eq!((a.action_for(1), a.action_for(2)), (SINGLE, SINGLE));
    // RC1 consumes its own arm only; RC2 keeps the eligibility the second arm gave it
    assert_eq!(q.deliver(&mut a, 1), SINGLE);
    assert_eq!(a.action_for(2), SINGLE);
    assert_eq!(q.deliver(&mut a, 2), SINGLE);
    assert_eq!(a.action_for(2), DISABLE);
}

#[test]
fn repeat_windows_merge_only_without_a_record_in_between() {
    let mut q = Queue(Vec::new());
    let mut a = NotifyAction::new(REPEAT, 0);
    q.0.push(1);
    assert!(a.set(DISABLE, 1, &q.pending()));
    assert!(a.set(REPEAT, 1, &q.pending()));
    q.0.push(2);
    assert!(a.set(DISABLE, 2, &q.pending()));
    // nothing was queued between the windows: one entry covers both
    assert_eq!(a.held.iter().filter(|h| h.action != DISABLE).count(), 1);
    assert_eq!((a.action_for(1), a.action_for(2)), (REPEAT, REPEAT));

    // a record queued while DISABLE was in force keeps the windows apart and meets DISABLE
    let mut q = Queue(Vec::new());
    let mut a = NotifyAction::new(REPEAT, 0);
    q.0.push(1);
    assert!(a.set(DISABLE, 1, &q.pending()));
    q.0.push(2);
    assert!(a.set(REPEAT, 2, &q.pending()));
    q.0.push(3);
    assert!(a.set(DISABLE, 3, &q.pending()));
    assert_eq!(a.held.iter().filter(|h| h.action != DISABLE).count(), 2);
    assert_eq!(
        (a.action_for(1), a.action_for(2), a.action_for(3)),
        (REPEAT, DISABLE, REPEAT)
    );
}

#[test]
fn a_change_without_room_for_its_window_is_refused_and_changes_nothing() {
    let mut q = Queue(Vec::new());
    let mut a = NotifyAction::new(SINGLE, 0);
    // four SINGLE arms, each with a record still queued, fill the held windows
    for seq in 1..=HELD_WINDOWS as u64 {
        q.0.push(seq);
        assert!(a.set(DISABLE, seq, &q.pending()));
        assert!(a.set(SINGLE, seq, &q.pending()));
    }
    q.0.push(5);
    let before = a;
    assert!(!a.change_fits(DISABLE, &q.pending()));
    assert!(!a.set(DISABLE, 5, &q.pending()));
    assert_eq!(a, before);
    // the fifth record keeps the eligibility of the arm in force when it was queued
    assert_eq!(a.action_for(5), SINGLE);

    // once one window's record is delivered, its entry is free again
    assert_eq!(q.deliver(&mut a, 1), SINGLE);
    assert!(a.change_fits(DISABLE, &q.pending()));
    assert!(a.set(DISABLE, 5, &q.pending()));
    for seq in 2..=5 {
        assert_eq!(a.action_for(seq), SINGLE);
    }
}

#[test]
fn the_admission_check_allows_for_records_queued_while_the_request_waits() {
    let mut q = Queue(Vec::new());
    let mut a = NotifyAction::new(SINGLE, 0);
    for seq in 1..=HELD_WINDOWS as u64 {
        q.0.push(seq);
        assert!(a.set(DISABLE, seq, &q.pending()));
        assert!(a.set(SINGLE, seq, &q.pending()));
    }
    // nothing is queued under the current arm yet, but a record may arrive during the forwarded request
    assert!(!a.change_fits(REPEAT, &q.pending()));
    // a change that replaces no action, or keeps it, needs no window
    assert!(a.change_fits(SINGLE, &q.pending()));
    let idle = NotifyAction::new(DISABLE, 0);
    assert!(idle.change_fits(REPEAT, &q.pending()));
}

#[test]
fn a_new_arm_is_not_consumed_by_records_queued_before_it() {
    let mut q = Queue(Vec::new());
    let mut a = NotifyAction::new(REPEAT, 0);
    q.0.push(1);
    assert!(a.set(SINGLE, 1, &q.pending()));
    assert_eq!(q.deliver(&mut a, 1), REPEAT);
    assert_eq!(a.action, SINGLE);
    q.0.push(2);
    assert_eq!(q.deliver(&mut a, 2), SINGLE);
    assert_eq!(a.action, DISABLE);
}

#[test]
fn records_queued_before_an_arm_from_disable_meet_disable() {
    let q = Queue(vec![1]);
    let mut a = NotifyAction::new(DISABLE, 0);
    assert!(a.set(REPEAT, 1, &q.pending()));
    assert_eq!((a.action_for(1), a.action_for(2)), (DISABLE, REPEAT));
}

#[test]
fn an_index_without_numbered_notifications_keeps_no_window() {
    // only the subdevice-wide RC post carries a number; for every other index nothing is ever pending in a window
    let never = |_: u64, _: u64| false;
    let mut a = NotifyAction::new(SINGLE, 0);
    for seq in 1..=2 * HELD_WINDOWS as u64 {
        assert!(a.change_fits(DISABLE, &never));
        assert!(a.set(DISABLE, seq, &never));
        assert!(a.set(SINGLE, seq, &never));
    }
    assert!(a.held.iter().all(|h| h.action == DISABLE));
    assert!(a.change_fits(REPEAT, &never));
}
