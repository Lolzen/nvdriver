//! Tests of `hmm_faults` (HMM H3b): the deferred pageable pages and the answers to the GPU's faults on them.
use super::hmm_faults::*;
use super::r620_service::Serviced;

const K: PageKey = PageKey {
    gpu: 0xd00,
    va_space: 0x1_2345_6000,
    page: 0x5500_0000_1000,
};

/// Page `i` of a full table, spread over as many VA spaces of K's GPU as their share of the table needs.
fn spread(i: u64) -> PageKey {
    PageKey {
        va_space: K.va_space + (i / DEFERRED_PAGES_PER_VA_SPACE as u64) * 0x1000_0000,
        page: i << 12,
        ..K
    }
}

/// A page in a VA space of K's GPU that no [`spread`] page uses.
fn elsewhere(n: u64, page: u64) -> PageKey {
    PageKey {
        va_space: 0x9_0000_0000 + n * 0x1000_0000,
        page,
        ..K
    }
}

#[test]
fn a_fault_is_deferred_until_the_driver_answers() {
    let mut d = DeferredPages::EMPTY;
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert!(d.has_queued());
    // the GPU faults again before the driver ran: still deferred, queued once
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, false)));
    assert_eq!(d.next_queued(), None);
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    d.resolved(K, false, true);
    assert_eq!(d.state(&K), Some(State::Mapped));
    // the next fault is replayed and the entry goes
    assert_eq!(d.on_fault(K, false), Serviced::Mapped);
    assert_eq!(d.state(&K), None);
}

#[test]
fn a_failed_page_stays_failed_until_the_pass_of_its_cancel_ended() {
    let mut d = DeferredPages::EMPTY;
    assert_eq!(d.on_fault(K, true), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, true)));
    d.resolved(K, true, false);
    assert_eq!(d.on_fault(K, true), Serviced::WritesDenied);
    // the precise cancel refetches the fault: it finds the same answer
    assert_eq!(d.on_fault(K, true), Serviced::WritesDenied);
    // a pass whose cancel failed (no cancel completed) keeps the answer for the next attempt
    d.pass_ended(K.gpu);
    assert_eq!(d.state(&K), Some(State::Failed));
    // a cancel of another page, or of a page not failed, changes nothing
    d.cancelled(PageKey {
        page: K.page + 0x1000,
        ..K
    });
    // (its fault is looked up again in that pass, so it does not age out)
    assert_eq!(d.on_fault(K, true), Serviced::WritesDenied);
    d.pass_ended(K.gpu);
    assert_eq!(d.state(&K), Some(State::Failed));
    d.cancelled(K);
    // another engine's write on the page in the same pass is cancelled too
    assert_eq!(d.on_fault(K, true), Serviced::WritesDenied);
    // another GPU's pass ending leaves it
    d.pass_ended(K.gpu + 1);
    assert_eq!(d.state(&K), Some(State::Failed));
    d.pass_ended(K.gpu);
    assert_eq!(d.state(&K), None);
    // a later fault there is a new attempt
    assert_eq!(d.on_fault(K, true), Serviced::Deferred);
    d.cancelled(K);
    d.pass_ended(K.gpu);
    assert_eq!(d.state(&K), Some(State::Queued));
    // and a cancel left from an earlier failure does not end a new one
    assert_eq!(d.next_queued(), Some((K, true)));
    d.resolved(K, true, false);
    d.pass_ended(K.gpu);
    assert_eq!(d.state(&K), Some(State::Failed));
}

#[test]
fn a_full_table_makes_room_from_a_mapped_page_first() {
    let mut d = DeferredPages::EMPTY;
    for i in 0..DEFERRED_PAGES as u64 {
        assert_eq!(d.on_fault(spread(i), false), Serviced::Deferred);
    }
    while let Some((k, _)) = d.next_queued() {
        // the first page is mapped, every other one failed
        d.resolved(k, false, k == spread(0));
    }
    let late = elsewhere(0, 0x7fff_f000);
    assert_eq!(d.on_fault(late, false), Serviced::Deferred);
    assert_eq!(d.state(&late), Some(State::Queued));
    assert_eq!(d.state(&spread(0)), None, "the mapped page made room");
    // never a failed one: the cancels of its faults depend on it
    let later = elsewhere(1, 0x7ffe_f000);
    assert_eq!(d.on_fault(later, false), Serviced::Deferred);
    assert_eq!(d.state(&later), None);
    let failed = (1..DEFERRED_PAGES as u64)
        .filter(|&i| d.state(&spread(i)) == Some(State::Failed))
        .count();
    assert_eq!(failed, DEFERRED_PAGES - 1);
}

#[test]
fn one_va_space_holds_at_most_its_share_of_the_table() {
    let mut d = DeferredPages::EMPTY;
    for i in 0..DEFERRED_PAGES_PER_VA_SPACE as u64 {
        assert_eq!(
            d.on_fault(PageKey { page: i << 12, ..K }, false),
            Serviced::Deferred
        );
    }
    let over = PageKey {
        page: 0x7fff_f000,
        ..K
    };
    assert_eq!(d.on_fault(over, false), Serviced::Deferred);
    assert_eq!(
        d.state(&over),
        None,
        "not queued: its VA space holds its share"
    );
    // the same VA space on another GPU, and another VA space, still get entries
    let other_gpu = PageKey {
        gpu: K.gpu + 1,
        ..over
    };
    assert_eq!(d.on_fault(other_gpu, false), Serviced::Deferred);
    assert_eq!(d.state(&other_gpu), Some(State::Queued));
    let other = elsewhere(0, over.page);
    assert_eq!(d.on_fault(other, false), Serviced::Deferred);
    assert_eq!(d.state(&other), Some(State::Queued));
    // an entry of its own that goes makes room again
    let first = PageKey { page: 0, ..K };
    assert_eq!(d.next_queued(), Some((first, false)));
    d.resolved(first, false, true);
    assert_eq!(d.on_fault(first, false), Serviced::Mapped);
    assert_eq!(d.on_fault(over, false), Serviced::Deferred);
    assert_eq!(d.state(&over), Some(State::Queued));
}

#[test]
fn a_released_channel_takes_the_failed_pages_of_its_va_space() {
    let mut d = DeferredPages::EMPTY;
    let mapped = PageKey {
        page: K.page + 0x1000,
        ..K
    };
    let other = elsewhere(0, K.page);
    for k in [K, mapped, other] {
        assert_eq!(d.on_fault(k, false), Serviced::Deferred);
    }
    while let Some((k, _)) = d.next_queued() {
        d.resolved(k, false, k == mapped);
    }
    // unfinished work of the VA space: one page being resolved, one queued
    let resolving = PageKey {
        page: K.page + 0x2000,
        ..K
    };
    let queued = PageKey {
        page: K.page + 0x3000,
        ..K
    };
    for k in [resolving, queued] {
        assert_eq!(d.on_fault(k, false), Serviced::Deferred);
    }
    assert_eq!(d.next_queued(), Some((resolving, false)));
    d.channel_released(K.gpu, K.va_space);
    // the released channel's late failure is not recorded for a successor's fault
    d.resolved(resolving, false, false);
    assert_eq!(d.state(&resolving), None);
    assert_eq!(d.state(&queued), None);
    assert_eq!(
        d.state(&K),
        None,
        "no answer left for another channel's fault after the page became pageable"
    );
    assert_eq!(d.state(&mapped), Some(State::Mapped));
    assert_eq!(d.state(&other), Some(State::Failed));
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
}

/// A VA space at its share makes room from its own mapped pages, so answers no fault came back for do not keep its
/// new pages from HMM; its failed pages stay for their cancels, and another VA space's mapped page does not make room
/// for it.
#[test]
fn a_va_space_at_its_share_replaces_its_own_mapped_pages() {
    let mut d = DeferredPages::EMPTY;
    let page = |i: u64| PageKey { page: i << 12, ..K };
    let share = DEFERRED_PAGES_PER_VA_SPACE as u64;
    let other = elsewhere(0, K.page);
    assert_eq!(d.on_fault(other, false), Serviced::Deferred);
    for i in 0..share {
        assert_eq!(d.on_fault(page(i), false), Serviced::Deferred);
    }
    // page 0 and the other VA space's page mapped, the rest failed
    while let Some((k, _)) = d.next_queued() {
        d.resolved(k, false, k == page(0) || k == other);
    }
    let failed = |d: &DeferredPages| {
        (1..share)
            .filter(|&i| d.state(&page(i)) == Some(State::Failed))
            .count()
    };
    assert_eq!(d.on_fault(page(100), false), Serviced::Deferred);
    assert_eq!(d.state(&page(100)), Some(State::Queued));
    assert_eq!(d.state(&page(0)), None, "its mapped page made room");
    assert_eq!(d.state(&other), Some(State::Mapped));
    assert_eq!(failed(&d), DEFERRED_PAGES_PER_VA_SPACE - 1);
    assert_eq!(d.on_fault(page(101), false), Serviced::Deferred);
    assert_eq!(d.state(&page(101)), None, "not in place of a failed one");
    assert_eq!(failed(&d), DEFERRED_PAGES_PER_VA_SPACE - 1);
    // once a cancel's pass released a failed page, the share has room again
    d.cancelled(page(1));
    d.pass_ended(K.gpu);
    assert_eq!(d.on_fault(page(101), false), Serviced::Deferred);
    assert_eq!(d.state(&page(101)), Some(State::Queued));
    assert_eq!(d.state(&other), Some(State::Mapped));
}

/// A failure covers the access it was resolved for: a failed read every access, a failed write (a read-only VMA,
/// say) only writes and atomics, so another engine's read of the page is not cancelled with the write.
#[test]
fn a_failed_write_does_not_cancel_a_read_of_the_page() {
    let mut d = DeferredPages::EMPTY;
    // a write and a read together: the entry is resolved for the write, which fails
    assert_eq!(d.on_fault(K, true), Serviced::Deferred);
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, true)));
    d.resolved(K, true, false);
    assert_eq!(d.on_fault(K, true), Serviced::WritesDenied);
    assert_eq!(d.on_fault(K, false), Serviced::Deferred, "the read waits");
    assert_eq!(d.state(&K), Some(State::Failed));
    // the write's cancel released the entry: the read is resolved on its own
    d.cancelled(K);
    d.pass_ended(K.gpu);
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, false)));
    d.resolved(K, false, true);
    assert_eq!(d.on_fault(K, false), Serviced::Mapped);
    // a failed read covers a write too
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, false)));
    d.resolved(K, false, false);
    assert_eq!(d.on_fault(K, true), Serviced::NotManaged);
}

/// A failed answer no fault looks up (its faults were cancelled instance-wide, or a refetch found none) goes after
/// [`FAILED_IDLE_PASSES`] error-free passes of its GPU, so it does not keep its slot from the table for good; one that
/// a fault looks up stays for its cancel.
#[test]
fn a_failed_page_no_fault_looks_up_goes_after_idle_passes() {
    let mut d = DeferredPages::EMPTY;
    assert_eq!(d.on_fault(K, true), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, true)));
    d.resolved(K, true, false);
    // another GPU's passes do not age it
    for _ in 0..FAILED_IDLE_PASSES {
        d.pass_ended(K.gpu + 1);
    }
    assert_eq!(d.state(&K), Some(State::Failed));
    // a pass whose fault looked it up keeps it
    for _ in 0..FAILED_IDLE_PASSES {
        assert_eq!(d.on_fault(K, true), Serviced::WritesDenied);
        d.pass_ended(K.gpu);
    }
    assert_eq!(d.state(&K), Some(State::Failed));
    for _ in 1..FAILED_IDLE_PASSES {
        d.pass_ended(K.gpu);
    }
    assert_eq!(d.state(&K), Some(State::Failed));
    d.pass_ended(K.gpu);
    assert_eq!(d.state(&K), None, "idle for FAILED_IDLE_PASSES passes");
    // a later fault there is a new attempt
    assert_eq!(d.on_fault(K, true), Serviced::Deferred);
}

/// A GPU whose pass no longer runs gives back every slot it held, and the driver's late answer is not recorded;
/// other GPUs' pages stay.
#[test]
fn a_skipped_gpu_gives_back_its_slots() {
    let mut d = DeferredPages::EMPTY;
    let other = PageKey {
        gpu: K.gpu + 1,
        ..K
    };
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert_eq!(d.on_fault(other, false), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, false)));
    d.forget_gpu(K.gpu);
    assert_eq!(d.state(&K), None);
    d.resolved(K, false, false);
    assert_eq!(d.state(&K), None, "a late failure is not recorded");
    assert_eq!(d.state(&other), Some(State::Queued));
}

#[test]
fn a_write_after_a_read_is_resolved_again_for_the_write() {
    let mut d = DeferredPages::EMPTY;
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, false)));
    // a write arrives while the read resolves: the read's result does not stand for it
    assert_eq!(d.on_fault(K, true), Serviced::Deferred);
    d.resolved(K, false, true);
    assert_eq!(d.state(&K), Some(State::Queued));
    assert_eq!(d.next_queued(), Some((K, true)));
    d.resolved(K, true, true);
    // and a write fault on a page mapped for a read only
    let r = PageKey {
        page: K.page + 0x1000,
        ..K
    };
    assert_eq!(d.on_fault(r, false), Serviced::Deferred);
    let _ = d.next_queued();
    d.resolved(r, false, true);
    assert_eq!(d.on_fault(r, true), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((r, true)));
    assert_eq!(d.on_fault(K, true), Serviced::Mapped);
}

#[test]
fn pages_of_a_gone_va_space_and_invalidated_pages_go() {
    let mut d = DeferredPages::EMPTY;
    let other = PageKey {
        va_space: 0x9_0000_0000,
        ..K
    };
    for k in [K, other] {
        assert_eq!(d.on_fault(k, false), Serviced::Deferred);
    }
    let (a, _) = d.next_queued().unwrap();
    d.forget_va_space(K.gpu, K.va_space);
    // its answer comes too late and is dropped
    d.resolved(a, false, true);
    assert_eq!(d.state(&K), None);
    assert_eq!(d.state(&other), Some(State::Queued));
    let _ = d.next_queued();
    d.resolved(other, false, true);
    d.invalidated(other);
    assert_eq!(d.on_fault(other, false), Serviced::Deferred);
}

#[test]
fn a_full_table_still_defers() {
    let mut d = DeferredPages::EMPTY;
    for i in 0..DEFERRED_PAGES as u64 {
        assert_eq!(d.on_fault(spread(i), false), Serviced::Deferred);
    }
    let late = elsewhere(0, 0x7fff_f000);
    assert_eq!(d.on_fault(late, false), Serviced::Deferred);
    assert_eq!(d.state(&late), None);
}

#[test]
fn a_page_the_driver_could_not_finish_is_queued_again() {
    let mut d = DeferredPages::EMPTY;
    assert_eq!(d.on_fault(K, false), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((K, false)));
    d.requeue(K);
    assert_eq!(d.state(&K), Some(State::Queued));
    assert_eq!(d.next_queued(), Some((K, false)));
    // only a page being resolved goes back to the queue
    d.resolved(K, false, true);
    d.requeue(K);
    assert_eq!(d.state(&K), Some(State::Mapped));
    // a pass that ended without answering: all its pages are queued again
    let other = PageKey {
        page: K.page + 0x2000,
        ..K
    };
    assert_eq!(d.on_fault(other, true), Serviced::Deferred);
    assert_eq!(d.next_queued(), Some((other, true)));
    d.requeue_resolving();
    assert_eq!(d.state(&other), Some(State::Queued));
    assert_eq!(d.state(&K), Some(State::Mapped));
}

/// Every entry answered (mapped): a new page takes an answered entry's place instead of going unqueued.
#[test]
fn a_full_table_of_answered_pages_makes_room_for_a_new_one() {
    let mut pages = DeferredPages::EMPTY;
    let key = |page: u64| PageKey {
        gpu: 1,
        va_space: 2 + (page / DEFERRED_PAGES_PER_VA_SPACE as u64) * 0x1000,
        page: page << 12,
    };
    for page in 0..DEFERRED_PAGES as u64 {
        assert_eq!(pages.on_fault(key(page), false), Serviced::Deferred);
        let (taken, _) = pages.next_queued().unwrap();
        pages.resolved(taken, false, true);
    }
    assert_eq!(pages.on_fault(key(1000), false), Serviced::Deferred);
    assert_eq!(pages.next_queued(), Some((key(1000), false)));
    // with every entry still queued, a new page is not queued
    let mut busy = DeferredPages::EMPTY;
    for page in 0..DEFERRED_PAGES as u64 {
        busy.on_fault(key(page), false);
    }
    assert_eq!(busy.on_fault(key(1000), false), Serviced::Deferred);
    assert_eq!(busy.state(&key(1000)), None);
}
