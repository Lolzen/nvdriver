//! The per-GPU GMCAPI boot attempt ([`super::GMC_TRIED_ID`]): a boot is tried once per card until a stop is confirmed
//! clean and re-arms it ([`super::gmc_rearm`]); a card whose stop could not be confirmed stays refused. These tests use
//! PCI addresses no other test uses and give their entries back, so the shared table stays as they found it.

use super::{gmc_entry, gmc_rearm, gmc_tried_before};

const GPU: u32 = 0x00fe_0100;
const OTHER_GPU: u32 = 0x00fe_0200;
const CARD: u64 = 0x1111_2222_3333_4444;
const OTHER_CARD: u64 = 0x5555_6666_7777_8888;

/// Frees whatever entry `gpu_id` holds, whichever card's.
fn forget(gpu_id: u32) {
    if let Some(i) = gmc_entry(gpu_id) {
        super::GMC_TRIED_ID[i].store(0, core::sync::atomic::Ordering::Release);
    }
}

#[test]
fn a_card_is_booted_once_until_a_clean_stop_rearms_it() {
    forget(GPU);
    assert!(!gmc_tried_before(GPU, CARD), "the first open boots");
    assert!(gmc_tried_before(GPU, CARD), "a second boot is refused");
    // a clean stop (falcons and DMA confirmed stopped): the next open boots again
    gmc_rearm(GPU, CARD);
    assert_eq!(gmc_entry(GPU), None);
    assert!(
        !gmc_tried_before(GPU, CARD),
        "the open after a clean stop boots again"
    );
    assert!(gmc_tried_before(GPU, CARD));
    forget(GPU);
}

#[test]
fn a_stop_that_is_not_confirmed_keeps_the_card_refused() {
    forget(GPU);
    assert!(!gmc_tried_before(GPU, CARD));
    // no re-arm: the stop could not be confirmed (DMA quarantine), so every later open is refused
    for _ in 0..3 {
        assert!(gmc_tried_before(GPU, CARD));
    }
    assert!(gmc_entry(GPU).is_some());
    forget(GPU);
}

#[test]
fn a_rearm_for_another_card_leaves_this_cards_refusal() {
    forget(GPU);
    assert!(!gmc_tried_before(GPU, CARD));
    gmc_rearm(GPU, OTHER_CARD);
    assert!(
        gmc_tried_before(GPU, CARD),
        "only the card's own clean stop re-arms it"
    );
    forget(GPU);
}

#[test]
fn another_card_at_the_same_address_is_a_gpu_of_its_own() {
    forget(GPU);
    assert!(!gmc_tried_before(GPU, CARD));
    // the first card was removed and another one found at its address: that card boots, then is refused in turn
    assert!(!gmc_tried_before(GPU, OTHER_CARD));
    assert!(gmc_tried_before(GPU, OTHER_CARD));
    // the address holds one entry: the first card's refusal went with it
    assert!(!gmc_tried_before(GPU, CARD));
    forget(GPU);
}

#[test]
fn each_address_keeps_its_own_attempt() {
    forget(GPU);
    forget(OTHER_GPU);
    assert!(!gmc_tried_before(GPU, CARD));
    assert!(!gmc_tried_before(OTHER_GPU, CARD));
    gmc_rearm(GPU, CARD);
    assert!(!gmc_tried_before(GPU, CARD));
    assert!(
        gmc_tried_before(OTHER_GPU, CARD),
        "a clean stop of one GPU re-arms no other"
    );
    forget(GPU);
    forget(OTHER_GPU);
}
