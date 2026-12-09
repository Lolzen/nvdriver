//! CPU-RM's copy of one subdevice notification action (`pSubdevice->notifyActions[idx]`, set by
//! `NV2080_CTRL_CMD_EVENT_SET_NOTIFICATION`) for a GPU run by GSP-RM, where RC notifications wait in a queue before
//! nvdriver delivers them while stock handled each one as it arrived.
//!
//! A queued notification carries the GPU's RC sequence number from when it was queued. The action it meets is the
//! one in force at that point: the current action if it was armed before the notification was queued, or else the
//! action of the held window the number falls in. A held window keeps a replaced action for the notifications
//! queued under it. A single-shot action (`NV2080_CTRL_EVENT_SET_NOTIFICATION_ACTION_SINGLE`) is consumed by the first
//! delivery that meets it, and that delivery consumes only its own arm, whether the arm is held or current.
//!
//! `pending(from, to)` answers whether a notification numbered in (`from`, `to`] is still to be delivered.

/// `NV2080_CTRL_EVENT_SET_NOTIFICATION_ACTION_DISABLE`.
pub const DISABLE: u32 = 0;
/// `NV2080_CTRL_EVENT_SET_NOTIFICATION_ACTION_SINGLE`.
pub const SINGLE: u32 = 1;
/// `NV2080_CTRL_EVENT_SET_NOTIFICATION_ACTION_REPEAT`.
pub const REPEAT: u32 = 2;

/// Windows one action keeps while their notifications are queued.
pub const HELD_WINDOWS: usize = 4;

/// RC sequence window (`from`, `to`] and the action that was in force over it; action [`DISABLE`]: an empty entry.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct HeldWindow {
    pub action: u32,
    pub from: u64,
    pub to: u64,
}

pub const EMPTY_HELD_WINDOW: HeldWindow = HeldWindow {
    action: DISABLE,
    from: 0,
    to: 0,
};

/// One subdevice event's action. Plain fields: it lives in zero-initialised tables.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct NotifyAction {
    pub action: u32,
    /// The RC sequence when the action was last armed or changed. A notification queued at or before it was handled
    /// by stock before this arm existed, so it neither reaches the arm nor consumes it.
    pub armed_seq: u64,
    /// Disjoint windows of replaced actions whose notifications are still queued.
    pub held: [HeldWindow; HELD_WINDOWS],
}

/// Where [`NotifyAction::set`] keeps the window of the action it replaces.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Hold {
    /// No notification of the window is queued: nothing to keep.
    NotNeeded,
    /// The latest kept window, a REPEAT one, extends over it.
    Merge(usize),
    /// An empty entry, or one whose notifications were all delivered.
    Free(usize),
}

impl NotifyAction {
    /// A new action armed at sequence `seq`.
    pub const fn new(action: u32, seq: u64) -> Self {
        Self {
            action,
            armed_seq: seq,
            held: [EMPTY_HELD_WINDOW; HELD_WINDOWS],
        }
    }

    /// The window the current action holds when it is replaced at sequence `seq`, if replacing it needs one.
    fn replaced(&self, action: u32, seq: u64) -> Option<HeldWindow> {
        (self.action != DISABLE && action != self.action).then_some(HeldWindow {
            action: self.action,
            from: self.armed_seq,
            to: seq,
        })
    }

    /// Where window `w` goes, or `None` when every entry holds a window that is still owed. Only REPEAT windows
    /// merge, and only when no queued notification lies between them, because such a notification met the action
    /// that came in between. Each SINGLE arm keeps an entry of its own, since its first delivery consumes it.
    fn plan(&self, w: HeldWindow, pending: &dyn Fn(u64, u64) -> bool) -> Option<Hold> {
        if !pending(w.from, w.to) {
            return Some(Hold::NotNeeded);
        }
        Self::place(&self.held, w, pending)
    }

    /// The entry of `held` that window `w` takes, whether or not `w` itself is owed.
    fn place(
        held: &[HeldWindow; HELD_WINDOWS],
        w: HeldWindow,
        pending: &dyn Fn(u64, u64) -> bool,
    ) -> Option<Hold> {
        let live = |h: &HeldWindow| h.action != DISABLE && pending(h.from, h.to);
        let last = (0..HELD_WINDOWS)
            .filter(|&i| live(&held[i]))
            .max_by_key(|&i| held[i].to);
        if let Some(i) = last {
            if w.action == REPEAT && held[i].action == REPEAT && !pending(held[i].to, w.from) {
                return Some(Hold::Merge(i));
            }
        }
        (0..HELD_WINDOWS).find(|&i| !live(&held[i])).map(Hold::Free)
    }

    /// Whether changing the action to `action` can keep the window it replaces, however many notifications are
    /// queued from now on. It is meant for the check made before GSP-RM is told: notifications that arrive while the
    /// request waits for its reply land in that window. Entries only free up and merges stay possible meanwhile, so
    /// a true answer means the [`Self::set`] that follows succeeds.
    pub fn change_fits(&self, action: u32, pending: &dyn Fn(u64, u64) -> bool) -> bool {
        match self.replaced(action, u64::MAX) {
            Some(w) => Self::place(&self.held, w, pending).is_some(),
            None => true,
        }
    }

    /// Changes the action to `action` at sequence `seq`. The replaced action is kept for the notifications queued
    /// under it, and any change re-arms at `seq`, so a REPEAT to SINGLE change is a new arm that the earlier
    /// notifications cannot consume. Returns false, changing nothing, when no entry is left for that window.
    pub fn set(&mut self, action: u32, seq: u64, pending: &dyn Fn(u64, u64) -> bool) -> bool {
        if self.action == DISABLE {
            self.armed_seq = seq;
        } else if action != self.action {
            if let Some(w) = self.replaced(action, seq) {
                match self.plan(w, pending) {
                    None => return false,
                    Some(Hold::NotNeeded) => {}
                    Some(hold) => {
                        // windows none of whose notifications is still queued go first (entries keep their place)
                        for h in self.held.iter_mut() {
                            if h.action != DISABLE && !pending(h.from, h.to) {
                                *h = EMPTY_HELD_WINDOW;
                            }
                        }
                        match hold {
                            Hold::Merge(i) => self.held[i].to = w.to,
                            Hold::Free(i) => self.held[i] = w,
                            Hold::NotNeeded => {}
                        }
                    }
                }
            }
            self.armed_seq = seq;
        }
        self.action = action;
        true
    }

    /// The entry of [`Self::held`] whose window `seq` lies in.
    pub fn held_index(&self, seq: u64) -> Option<usize> {
        self.held
            .iter()
            .position(|h| seq != 0 && h.action != DISABLE && h.from < seq && seq <= h.to)
    }

    /// The action a notification numbered `seq` meets (0: a notification without a number, which meets the current
    /// action). This is its held window's action, or DISABLE if it was queued before the current arm, or else the
    /// current action.
    pub fn action_for(&self, seq: u64) -> u32 {
        if let Some(i) = self.held_index(seq) {
            self.held[i].action
        } else if seq == 0 || self.armed_seq < seq {
            self.action
        } else {
            DISABLE
        }
    }

    /// `gpuNotifySubDeviceEvent`'s "reset if single shot notify action" for a delivery of notification `seq`. It
    /// consumes the SINGLE arm that the notification met.
    pub fn single_shot_done(&mut self, seq: u64) {
        if self.action_for(seq) != SINGLE {
            return;
        }
        match self.held_index(seq) {
            Some(i) => self.held[i].action = DISABLE,
            None => self.action = DISABLE,
        }
    }
}
