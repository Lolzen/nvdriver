//! HMM H3b: the replayable faults on pageable addresses that the R620 fault servicer deferred
//! ([`super::r620_service::Serviced::Deferred`]) and the driver resolves outside the pass, as pure code. The kernel side
//! keeps one [`DeferredPages`] for all GPUs under the UVM lock, answers [`DeferredPages::on_fault`] from
//! `ServiceIo::service_fault`, takes the queued pages after the pass ([`DeferredPages::next_queued`]) and records each
//! one's outcome ([`DeferredPages::resolved`]).
//!
//! Stock has no such table: it services a pageable fault inside the pass, under the mm's `mmap_lock`
//! (`service_fault_batch_dispatch` -> `uvm_hmm_va_block_find_create`, uvm_gpu_replayable_faults.c:1970-1974 [OGKM
//! 615]). nvidia_rs's pass runs under locks that must not be held across `mmap_lock` or `hmm_range_fault`, so a fault
//! there is replayed unserviced, the page resolved after the pass, and the GPU's next fault on it answered from here.
//!
//! A failure is decided under locks the driver drops before the GPU's next fault comes ([`State::Failed`]). Stock
//! cancels a fault only while it holds the `mmap_lock` and the VA space lock it decided under, across the flush and
//! the refetch (`service_fault_batch_for_cancel`, uvm_gpu_replayable_faults.c:2058-2064 [OGKM 580]): so a failed answer
//! is given to a fault only while the driver holds them again and has checked the page once more under them
//! ([`DeferredPages::recheck`], [`DeferredPages::disarm`]); a fault that finds it unconfirmed is deferred.
#![forbid(unsafe_code)]

use super::r620_service::Serviced;

/// Pages deferred at once, over all GPUs and VA spaces. A fault on a further page is deferred without an entry: the
/// GPU faults on it again after the replay, and it is queued once an entry is free.
pub const DEFERRED_PAGES: usize = 64;

/// Entries of a full table that one GPU VA space keeps against the others. A VA space may hold more while entries are
/// free, up to the whole table, so one that faults alone is not served a quarter at a time; once the table is full, a
/// page of a VA space below its share takes an entry of one above it ([`DeferredPages::slot_for`]). A fault source that
/// keeps faulting on pages HMM cannot resolve (they are admitted before the HMM pass checks them) so never keeps the
/// table from other VA spaces and GPUs. A VA space at its share makes room from its own mapped entries.
pub const DEFERRED_PAGES_PER_VA_SPACE: usize = DEFERRED_PAGES / 4;

/// One page of one GPU VA space: the GPU, the VA space's name in the instance table (`va_space_key` of its tree's
/// root) and the page's address (4 KiB aligned).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PageKey {
    pub gpu: u32,
    pub va_space: u64,
    pub page: u64,
}

impl PageKey {
    /// Whether both pages are of one GPU VA space.
    fn same_space(&self, other: &PageKey) -> bool {
        self.gpu == other.gpu && self.va_space == other.va_space
    }
}

/// What became of a deferred page.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    /// Waiting for the driver.
    Queued,
    /// Taken by the driver ([`DeferredPages::next_queued`]) and not answered yet.
    Resolving,
    /// The page is mapped in the VA space's tree: the GPU's next fault on it is replayed.
    Mapped,
    /// The page could not be resolved (no valid VMA, `hmm_range_fault` failed) for the access it was resolved for:
    /// every fault on it that this failure covers (any access after a failed read, a write or atomic after a failed
    /// write) is handled as one outside any VA range (stock's `NV_ERR_INVALID_ADDRESS` from
    /// `uvm_hmm_va_block_find_create`) until the end of the first complete service pass in or after which the
    /// precise cancel of one of them completed ([`DeferredPages::cancelled`], [`DeferredPages::pass_ended`]), so every
    /// such fault on the page, of any engine, is cancelled; or until the last channel of its VA space is released
    /// ([`DeferredPages::channel_released`]) or its VA space goes, or such passes looked it up for no fault over
    /// [`FAILED_AGE_NS`]. A new page takes its slot only in a full table, only while the answer is not confirmed (so no
    /// cancel is under way), and only when its VA space holds more than its share or its GPU's passes keep failing
    /// over [`FAILED_AGE_NS`]; its faults are then resolved again. A read after a failed write is
    /// deferred and decided on its own once the entry went, and the write's cancel names writes and atomics only
    /// ([`Serviced::WritesDenied`]).
    ///
    /// The answer is given only while the driver holds the locks the failure depends on (the mm's `mmap_lock`, the RM
    /// API node lock and `nv_rs_uvm_lock`) and found the page still failing under them ([`DeferredPages::recheck`]); at
    /// any other time a fault the failure covers is deferred, and the driver confirms the failure again
    /// ([`DeferredPages::next_denied`]). A page whose mapping became valid since is resolved again instead.
    Failed,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Entry {
    key: PageKey,
    /// Resolved for a write or atomic access; [`State::Failed`]: it failed for one (a read may still be resolved).
    write: bool,
    state: State,
    /// [`State::Failed`]: the precise cancel of a fault on the page completed in the current pass.
    cancelled: bool,
    /// [`State::Failed`]: a fault found the answer in the current pass.
    looked_up: bool,
    /// [`State::Failed`]: complete service passes of the GPU in which no fault found the answer, since one last did
    /// (or since it was recorded); once they span [`FAILED_AGE_NS`] the entry goes
    /// ([`DeferredPages::pass_ended`]).
    idle: PassRun,
    /// [`State::Failed`]: service passes of the GPU in a row that ended with an error ([`DeferredPages::pass_failed`]);
    /// once they span [`FAILED_AGE_NS`] any new page may take the slot of a full table.
    stuck: PassRun,
    /// [`State::Failed`]: confirmed under the locks the failure depends on, which the driver still holds: the answer
    /// is given ([`DeferredPages::recheck`]); cleared when it drops them ([`DeferredPages::disarm`]).
    armed: bool,
    /// [`State::Failed`]: a fault the failure covers found it unconfirmed (or it was just recorded): the driver is to
    /// confirm it ([`DeferredPages::next_denied`]).
    wanted: bool,
    /// The page was resolved again once because a confirmation found the process able to access it, as when its failure
    /// was resolved: a further failure of such a page is confirmed, so one its DMA mapping or its PTE keeps failing for
    /// is not resolved again for ever. A new entry starts without it, and so does the first resolution under a mapping
    /// the process changed since ([`Entry::by_mapping`], [`Entry::unmapped`]) and an entry that outlives a released
    /// channel ([`DeferredPages::channel_released`]).
    retried: bool,
    /// [`State::Failed`]: the process could not access the page when it was resolved: its mapping did not allow the
    /// access, `hmm_range_fault` failed (a page past the end of its file, say), or the block that reports the mapping's
    /// unmap was missing ([`DeferredPages::failed_by_mapping`]). A confirmation makes the same checks again; when it
    /// finds the page accessible, that changed since, with or without an unmap, and the page is resolved again whatever
    /// [`Entry::retried`] says: a retry spent earlier does not cancel a fault that can be served now. Such rounds are
    /// bounded by the process's own changes (to the mapping or the file) and by the block made once, each followed by a
    /// new resolution; the failure of a page the process can access is bounded by `retried`.
    by_mapping: bool,
    /// The process unmapped the page's address since the driver took the page ([`DeferredPages::mapping_gone`]): a
    /// mapping a confirmation finds there now is not the one the last resolution looked at, even when both allow the
    /// access, so it counts as changed like [`Entry::by_mapping`]. Cleared when the driver takes the page again, which
    /// then starts with a retry of its own.
    unmapped: bool,
}

/// How long the service passes of its GPU go on in one way before a failed answer gives its slot up, from the end of
/// the first such pass to the end of a later one, so two passes at least. A time, not a number of passes: the fault
/// worker passes again at once or after some 20 us while faults come in ([`super::r620_poll`]), and two such passes may
/// both end before the GPU's fault on the page is back. It is the time two passes took at the one-jiffy poll (HZ=1000).
///
/// - Complete passes ([`super::r620_service::Pass::complete`]) that no fault looked the answer up in: its faults did
///   not come back (an instance-wide cancel, a refetch that found none of them), so the entry goes. A fault that comes
///   later is deferred and resolved again, one more HMM round. A cancel in progress looks the answer up in the pass
///   that issues it, so it never loses its answer this way.
/// - Passes in a row that ended with an error: the answer gives its slot to any new page of a full table. No pass of
///   that GPU completes a cancel then, nor ages the answer ([`DeferredPages::pass_ended`] runs after a complete pass
///   only), so the answer would keep its slot from the other GPUs for as long as the errors last. One failed pass is
///   not enough: the next one may still cancel another engine's fault with the answer.
pub const FAILED_AGE_NS: u64 = 2_000_000;

/// Service passes in a row that ended the same way.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct PassRun {
    /// When the first of them ended; `None` without one.
    since_ns: Option<u64>,
    /// They span [`FAILED_AGE_NS`].
    aged: bool,
}

impl PassRun {
    const NONE: Self = Self {
        since_ns: None,
        aged: false,
    };

    /// One more of them ended at `now_ns` (a clock that went back counts as no time passed).
    fn ended(&mut self, now_ns: u64) {
        let since = *self.since_ns.get_or_insert(now_ns);
        self.aged |= now_ns.saturating_sub(since) >= FAILED_AGE_NS;
    }
}

/// The deferred pages. Valid all-`None`.
#[derive(Clone, Copy, Debug)]
pub struct DeferredPages {
    entries: [Option<Entry>; DEFERRED_PAGES],
    /// A page was mapped for its fault since [`Self::take_progress`] last asked.
    progress: bool,
}

impl Default for DeferredPages {
    fn default() -> Self {
        Self::EMPTY
    }
}

impl DeferredPages {
    pub const EMPTY: Self = Self {
        entries: [None; DEFERRED_PAGES],
        progress: false,
    };

    fn find(&self, key: &PageKey) -> Option<usize> {
        self.entries
            .iter()
            .position(|e| e.is_some_and(|e| e.key == *key))
    }

    /// A mapped entry of a page `fits` admits, which a new page may take: no later fault may come for it.
    fn mapped_slot(&self, fits: impl Fn(&PageKey) -> bool) -> Option<usize> {
        self.entries
            .iter()
            .position(|e| e.is_some_and(|e| e.state == State::Mapped && fits(&e.key)))
    }

    /// The entries the GPU VA space of `key` holds.
    fn held(&self, key: &PageKey) -> usize {
        self.entries
            .iter()
            .flatten()
            .filter(|e| e.key.same_space(key))
            .count()
    }

    /// The last entry `fits` admits: the one the driver would take last ([`Self::next_queued`] starts at the first).
    fn last_slot(&self, fits: impl Fn(&Entry) -> bool) -> Option<usize> {
        self.entries
            .iter()
            .rposition(|e| e.as_ref().is_some_and(&fits))
    }

    /// The slot the new page `key` takes: a free one; in a full table one of its VA space's own mapped entries when the
    /// VA space holds its share ([`DEFERRED_PAGES_PER_VA_SPACE`]) already. For a VA space below its share, in order:
    /// - any mapped entry;
    /// - a queued entry of a VA space above its share: the driver has not taken the page, and its fault comes back;
    /// - an unconfirmed failed entry of such a VA space: no cancel is under way, and its fault is resolved again;
    /// - an unconfirmed failed entry of a GPU whose passes keep failing ([`FAILED_AGE_NS`]).
    ///
    /// A page being resolved and a confirmed failure are never taken, and a VA space keeps its share, so its own faults
    /// still reach their answers. None: the page is not queued now.
    fn slot_for(&self, key: &PageKey) -> Option<usize> {
        if let Some(free) = self.entries.iter().position(|e| e.is_none()) {
            return Some(free);
        }
        if self.held(key) >= DEFERRED_PAGES_PER_VA_SPACE {
            return self.mapped_slot(|k| k.same_space(key));
        }
        let above_share = |e: &Entry| self.held(&e.key) > DEFERRED_PAGES_PER_VA_SPACE;
        let unconfirmed = |e: &Entry| e.state == State::Failed && !e.armed;
        self.mapped_slot(|_| true)
            .or_else(|| self.last_slot(|e| e.state == State::Queued && above_share(e)))
            .or_else(|| self.last_slot(|e| unconfirmed(e) && above_share(e)))
            .or_else(|| self.last_slot(|e| unconfirmed(e) && e.stuck.aged))
    }

    /// The answer to a replayable fault on pageable page `key` (`write`: a write or atomic access):
    /// - a page the driver mapped: [`Serviced::Mapped`], and the entry goes (a further fault there, after an
    ///   invalidation, is deferred again);
    /// - a page the driver failed on, for an access that failure covers ([`State::Failed`]), while the failure is
    ///   confirmed ([`Self::recheck`]): [`Serviced::NotManaged`], and the entry stays: the pass cancels the fault
    ///   precisely, which flushes, replays and services the refetched
    ///   fault again, and that fault, and any other such fault on the page in the pass, must find the same answer to
    ///   reach its cancel. The entry goes at the end of the pass in which a cancel completed ([`Self::cancelled`],
    ///   [`Self::pass_ended`]). A read on a page that failed for a write is [`Serviced::Deferred`], to be decided on
    ///   its own once the write's cancel released the entry. An unconfirmed failure is [`Serviced::Deferred`] and
    ///   wanted for confirmation ([`Self::next_denied`]), and its entry stays although a cancel of another fault on
    ///   the page completed before;
    /// - otherwise [`Serviced::Deferred`], the page queued (once; a write fault on a page queued for a read makes it a
    ///   write) in a free entry or, with every entry taken, in the place of another ([`Self::slot_for`]). A confirmed
    ///   failure is never taken: the cancels of its faults, which a precise cancel refetches, depend on it. Without an
    ///   entry the page is not queued now and its next fault, after the replay, tries again.
    pub fn on_fault(&mut self, key: PageKey, write: bool) -> Serviced {
        if let Some(i) = self.find(&key) {
            if let Some(e) = self.entries[i].as_mut() {
                return match e.state {
                    State::Mapped if write && !e.write => {
                        // mapped read-only: resolved again for the write
                        e.write = true;
                        e.state = State::Queued;
                        Serviced::Deferred
                    }
                    State::Mapped => {
                        self.entries[i] = None;
                        Serviced::Mapped
                    }
                    // failed for a write only: the read is decided on its own after the write's cancel or the
                    // answer's expiry; deferred, not answered, it does not keep the answer (`looked_up`)
                    State::Failed if e.write && !write => Serviced::Deferred,
                    State::Failed => {
                        e.looked_up = true;
                        if !e.armed {
                            // decided under locks the driver has dropped since: it confirms the failure under them
                            // first, so a mapping or permission change in between does not cancel the fault
                            e.wanted = true;
                            // a completed cancel did not cover this fault (another engine's, left by a pass that
                            // ended early or at its work limit): the answer stays for the cancel that will
                            e.cancelled = false;
                            return Serviced::Deferred;
                        }
                        // a failed write's cancel names writes and atomics only
                        if e.write {
                            Serviced::WritesDenied
                        } else {
                            Serviced::NotManaged
                        }
                    }
                    State::Queued | State::Resolving => {
                        e.write |= write;
                        Serviced::Deferred
                    }
                };
            }
        }
        if let Some(slot) = self.slot_for(&key).map(|i| &mut self.entries[i]) {
            *slot = Some(Entry {
                key,
                write,
                state: State::Queued,
                cancelled: false,
                looked_up: false,
                idle: PassRun::NONE,
                stuck: PassRun::NONE,
                armed: false,
                wanted: false,
                retried: false,
                by_mapping: false,
                unmapped: false,
            });
        }
        Serviced::Deferred
    }

    /// The next queued page for the driver, now [`State::Resolving`], with whether it is resolved for a write.
    pub fn next_queued(&mut self) -> Option<(PageKey, bool)> {
        let e = self
            .entries
            .iter_mut()
            .flatten()
            .find(|e| e.state == State::Queued)?;
        e.state = State::Resolving;
        // unmapped while an earlier round resolved it, which ended without an answer ([`Self::requeue`]): the retry was
        // spent under the mapping that went
        if e.unmapped {
            e.retried = false;
        }
        // an unmap from here on is one the resolution may not have seen
        e.unmapped = false;
        Some((e.key, e.write))
    }

    /// The driver's outcome for a page it took: mapped (`true`) or failed although the process could access it (the DMA
    /// mapping or the PTE failed; [`Self::failed_by_mapping`] for a page the process could not access). A page that
    /// went meanwhile ([`Self::forget_va_space`]) is not recorded again. A write fault that arrived while a read was
    /// resolving queues the page again instead of marking it mapped (`write` is what was resolved).
    pub fn resolved(&mut self, key: PageKey, write: bool, mapped: bool) {
        self.record(key, write, mapped, false);
    }

    /// [`Self::resolved`] for a page that failed because the process could not access it when the driver resolved it:
    /// no VMA there, or one that does not allow the access, or `hmm_range_fault` failed (a page past the end of its
    /// file), or a VA range or no pageable access for the address ([`Entry::by_mapping`]). Also for one whose block
    /// could not be made: nothing would report the mapping's unmap ([`Self::mapping_gone`]), so the failure is not held
    /// against the mapping a confirmation finds. The confirmation makes the block first: the page is then resolved
    /// again, or is confirmed for want of it.
    pub fn failed_by_mapping(&mut self, key: PageKey, write: bool) {
        self.record(key, write, false, true);
    }

    fn record(&mut self, key: PageKey, write: bool, mapped: bool, by_mapping: bool) {
        let Some(i) = self.find(&key) else {
            return;
        };
        let Some(e) = self.entries[i].as_mut() else {
            return;
        };
        if e.state != State::Resolving {
            return;
        }
        e.cancelled = false;
        e.looked_up = false;
        e.idle = PassRun::NONE;
        e.stuck = PassRun::NONE;
        e.armed = false;
        e.by_mapping = by_mapping;
        self.progress |= mapped;
        // a new failure is confirmed right away: the GPU's fault on it comes back after the replay
        e.wanted = !mapped;
        e.state = if !mapped {
            // the failure covers the access it was resolved for: a read's every access, a write's writes
            e.write = write;
            State::Failed
        } else if e.write && !write {
            State::Queued
        } else {
            State::Mapped
        };
    }

    /// A page the driver took but could not finish now (its locks were busy, or the page changed while it was
    /// resolved): queued again, for the next pass.
    pub fn requeue(&mut self, key: PageKey) {
        if let Some(i) = self.find(&key)
            && let Some(e) = self.entries[i].as_mut()
            && e.state == State::Resolving
        {
            e.state = State::Queued;
        }
    }

    /// Every page still being resolved goes back to the queue: the driver's pass that took them ended without
    /// answering them (its locks were busy). The driver calls it before it takes pages again.
    pub fn requeue_resolving(&mut self) {
        for e in self.entries.iter_mut().flatten() {
            if e.state == State::Resolving {
                e.state = State::Queued;
            }
        }
    }

    /// The next failed page whose failure is to be confirmed (a fault it covers found it unconfirmed, or it was just
    /// recorded), with whether it failed for a write; it is not given again until a fault wants it once more. The
    /// driver checks it again under the locks the failure depends on ([`Self::recheck`]); when it cannot take them now,
    /// the page stays failed and unconfirmed, and its next fault asks again.
    pub fn next_denied(&mut self) -> Option<(PageKey, bool)> {
        let e = self
            .entries
            .iter_mut()
            .flatten()
            .find(|e| e.state == State::Failed && e.wanted && !e.armed)?;
        e.wanted = false;
        Some((e.key, e.write))
    }

    /// The driver checked the failed page `key` again under the locks its failure depends on, which it holds until
    /// [`Self::disarm`]: `serviceable` when the process can access it now as it failed to (the checks of the
    /// resolution, `hmm_range_fault` included). Such a page is queued and resolved again: always when it could not when
    /// the failure was resolved ([`Entry::by_mapping`]) or the mapping was unmapped since ([`Entry::unmapped`]); once
    /// ([`Entry::retried`]) when nothing changed. Any other is confirmed, and its faults are answered failed while the
    /// locks are held. Returns whether the failure is confirmed.
    pub fn recheck(&mut self, key: PageKey, serviceable: bool) -> bool {
        let Some(i) = self.find(&key) else {
            return false;
        };
        let Some(e) = self.entries[i].as_mut() else {
            return false;
        };
        if e.state != State::Failed {
            return false;
        }
        let changed = e.by_mapping || e.unmapped;
        if serviceable && (changed || !e.retried) {
            // the retry is the mapping's: a changed one starts with its own, whatever an earlier one spent. Rounds
            // under one mapping stay bounded, and only the process's own mapping changes give new ones
            e.retried = !changed;
            e.wanted = false;
            e.state = State::Queued;
            return false;
        }
        e.armed = true;
        true
    }

    /// The driver dropped the locks it confirmed failures under: none is answered until confirmed again.
    pub fn disarm(&mut self) {
        for e in self.entries.iter_mut().flatten() {
            e.armed = false;
        }
    }

    /// The process unmapped `[start, end)` in the GPU VA space `va_space` on `gpu` (`munmap`, `mremap`, a `MAP_FIXED`
    /// mapping over it): a page there that is being resolved or failed no longer has the mapping it was looked at
    /// under ([`Entry::unmapped`]), and one queued again starts over with its retry. The driver reports it before the
    /// process can map the address again.
    pub fn mapping_gone(&mut self, gpu: u32, va_space: u64, start: u64, end: u64) {
        for e in self.entries.iter_mut().flatten() {
            if e.key.gpu == gpu && e.key.va_space == va_space && (start..end).contains(&e.key.page)
            {
                match e.state {
                    State::Resolving | State::Failed => e.unmapped = true,
                    // not looked at yet: resolved under what is there next, with that mapping's own retry
                    State::Queued => e.retried = false,
                    State::Mapped => {}
                }
            }
        }
    }

    /// The page's mapping went (an invalidation): a later fault there is deferred and resolved again.
    pub fn invalidated(&mut self, key: PageKey) {
        if let Some(i) = self.find(&key)
            && self.entries[i].is_some_and(|e| e.state == State::Mapped)
        {
            self.entries[i] = None;
        }
    }

    /// The precise cancel of a fault on `key` completed: a failed page's entry goes at the end of this pass
    /// ([`Self::pass_ended`]), so the page's other faults in the pass (another engine's, which that cancel does not
    /// cover) are cancelled too, and a later fault there (after a VMA made it pageable, say) is deferred and decided
    /// again.
    pub fn cancelled(&mut self, key: PageKey) {
        if let Some(i) = self.find(&key)
            && let Some(e) = self.entries[i].as_mut()
            && e.state == State::Failed
        {
            e.cancelled = true;
        }
    }

    /// Whether a page was mapped for its fault since the last call: the GPU's next fault on it, which the replay
    /// already sent back, goes on at the next service pass. The fault worker takes that pass at once then; a page that
    /// was only queued again (its locks were busy) or that failed is no reason to.
    pub fn take_progress(&mut self) -> bool {
        core::mem::take(&mut self.progress)
    }

    /// The service pass `pass` of `gpu` ended at `now_ns`: [`Self::pass_ended`] after a complete one,
    /// [`Self::pass_failed`] after an error. One that stopped at its work limit only ends a run of failed passes: it
    /// may not have looked at every fault its failed answers are for, so they neither go nor age.
    pub fn after_pass(&mut self, gpu: u32, now_ns: u64, pass: &super::r620_service::Pass) {
        if pass.result.is_err() {
            self.pass_failed(gpu, now_ns);
        } else if pass.complete() {
            self.pass_ended(gpu, now_ns);
        } else {
            for e in self.entries.iter_mut().flatten() {
                if e.key.gpu == gpu {
                    e.stuck = PassRun::NONE;
                }
            }
        }
    }

    /// The service pass of `gpu` that ended at `now_ns` was complete ([`super::r620_service::Pass::complete`]): the
    /// failed pages whose precise cancel completed since the last such pass go, and so do those no fault looked up in
    /// such passes over [`FAILED_AGE_NS`]. A pass that ended early (a cancel that failed) or at its work limit keeps
    /// them, so another engine's fault on the page that this pass did not cancel still finds the failed answer in the
    /// next one.
    pub fn pass_ended(&mut self, gpu: u32, now_ns: u64) {
        for slot in self.entries.iter_mut() {
            let Some(e) = slot.as_mut() else {
                continue;
            };
            if e.key.gpu != gpu || e.state != State::Failed {
                continue;
            }
            e.stuck = PassRun::NONE;
            if e.looked_up {
                e.looked_up = false;
                e.idle = PassRun::NONE;
            } else {
                e.idle.ended(now_ns);
            }
            if e.cancelled || e.idle.aged {
                *slot = None;
            }
        }
    }

    /// The service pass of `gpu` ended at `now_ns` with an error: its failed answers neither go nor age, but once such
    /// passes in a row span [`FAILED_AGE_NS`] they no longer keep their slots from the new pages of a full table
    /// ([`Self::slot_for`]).
    pub fn pass_failed(&mut self, gpu: u32, now_ns: u64) {
        for e in self.entries.iter_mut().flatten() {
            if e.key.gpu == gpu && e.state == State::Failed {
                e.stuck.ended(now_ns);
            }
        }
    }

    /// A channel of the GPU VA space `va_space` on `gpu` was released; `last`: no other channel of the VA space is
    /// registered. An entry does not say which channel faulted on its page.
    ///
    /// With another channel left, the pages stay, since they may be that channel's: work queued or being resolved is
    /// finished for it. A failure that was the released channel's cancels no fault of another one unchecked: it is
    /// answered only once confirmed under the locks it depends on ([`Self::recheck`]), and the page's retry starts over
    /// ([`Entry::retried`]), so a page that became serviceable since is resolved again whatever the released channel's
    /// faults had spent. A failure no fault comes back for ages out ([`Self::pass_ended`]).
    ///
    /// With the last one gone no fault comes for the VA space's pages (the channel's packets are flushed): they go, but
    /// the mapped ones, and the driver's late answer for one of them is not recorded ([`Self::resolved`]). A mapped
    /// answer stays: the page is mapped in the VA space's tree, whichever channel faulted on it.
    pub fn channel_released(&mut self, gpu: u32, va_space: u64, last: bool) {
        for slot in self.entries.iter_mut() {
            let Some(e) = slot.as_mut() else {
                continue;
            };
            if e.key.gpu != gpu || e.key.va_space != va_space || e.state == State::Mapped {
                continue;
            }
            if last {
                *slot = None;
            } else {
                e.retried = false;
                e.armed = false;
            }
        }
    }

    /// Every page of `gpu` goes: its pass no longer runs (its UVM kernel channel cannot push), so no fault of it is
    /// answered or cancelled again, and its entries must not keep their slots from the other GPUs. A late answer of
    /// the driver for one of them is not recorded ([`Self::resolved`]).
    pub fn forget_gpu(&mut self, gpu: u32) {
        for e in self.entries.iter_mut() {
            if e.is_some_and(|e| e.key.gpu == gpu) {
                *e = None;
            }
        }
    }

    /// Every page of the GPU VA space `va_space` on `gpu` goes: its tree is gone.
    pub fn forget_va_space(&mut self, gpu: u32, va_space: u64) {
        for e in self.entries.iter_mut() {
            if e.is_some_and(|e| e.key.gpu == gpu && e.key.va_space == va_space) {
                *e = None;
            }
        }
    }

    /// Whether any page waits for the driver.
    pub fn has_queued(&self) -> bool {
        self.entries
            .iter()
            .flatten()
            .any(|e| e.state == State::Queued)
    }

    /// The state of `key`, if it has an entry.
    pub fn state(&self, key: &PageKey) -> Option<State> {
        self.find(key)
            .and_then(|i| self.entries[i])
            .map(|e| e.state)
    }
}
