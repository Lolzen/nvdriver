//! Video memory limits per control group (`src/nvidia/src/kernel/mem_mgr/memacct.c`, new with the 615 interface, the
//! same in 620.85.02 and 621.73.03): `NV0000_CTRL_OS_UNIX_CMD_MEMACCT_SET_LIMITS` puts a soft and a hard limit on a
//! cgroup and a GPU, and each `NV01_MEMORY_LOCAL_USER` allocation is charged to the nearest cgroup with limits, from
//! that of the calling process upwards. An allocation above the hard limit is refused; crossing the soft limit
//! notifies the GPU's subdevices.
//!
//! Only stock's fallback mode (`CGROUP_IMPL_FALLBACK`, the kernel's `misc` cgroups) exists here (stock divergence
//! SD-293). A cgroup is named by its kernfs id, which the kernel does not use again, where stock keeps its address.

use super::memory::OsMemory;
use super::slab::{DynVec, RmAlloc, Slab};
use super::status;
use nv_rs_abi::NvStatus;

/// `NV0000_CTRL_OS_UNIX_CMD_MEMACCT_SET_LIMITS` (24 bytes: `cgroupFd`, `gpuId`, `softLimit`, `hardLimit`).
pub const CMD_SET_LIMITS: u32 = 0x3d0d;
/// `NV0000_CTRL_OS_UNIX_CMD_MEMACCT_GET_LIMITS` (1032 bytes: `cgroupFd`, `count`, 32 `limits` of 32 bytes).
pub const CMD_GET_LIMITS: u32 = 0x3d0e;
/// `NV0000_CTRL_OS_UNIX_CMD_MEMACCT_GET_IMPL` (4 bytes: `impl`).
pub const CMD_GET_IMPL: u32 = 0x3d0f;
pub const SET_LIMITS_PARAMS: usize = 24;
pub const GET_LIMITS_PARAMS: usize = 1032;
/// `NV0000_CTRL_GPU_MAX_ATTACHED_GPUS`.
pub const MAX_LIMITS: usize = 32;
/// `NV0000_CTRL_CMD_OS_UNIX_MEMACCT_CURRENT_PROCESS`.
pub const CURRENT_PROCESS: i32 = -1;

/// `NV0000_CTRL_CMD_OS_UNIX_MEMACCT_IMPL_NONE` and `_FALLBACK`.
pub const IMPL_NONE: u32 = 0;
pub const IMPL_FALLBACK: u32 = 1;

/// `NV2080_NOTIFIERS_MEMACCT_SOFT_LIMIT_EXCEEDED` and `NV2080_NOTIFIERS_MEMACCT_RETURNED_BELOW_SOFT_LIMIT`.
pub const NOTIFIER_SOFT_LIMIT_EXCEEDED: u32 = 200;
pub const NOTIFIER_RETURNED_BELOW_SOFT_LIMIT: u32 = 201;

/// `NV_ERR_RESOURCE_ACCOUNTING_HARD_LIMIT_EXCEEDED`.
pub const HARD_LIMIT_EXCEEDED: NvStatus = NvStatus(0x8d);

/// How far up the hierarchy a group with limits is looked for.
const MAX_DEPTH: u32 = 128;
/// Notifications that wait for the node to post them; one more is dropped.
const MAX_NOTES: usize = 64;

pub const fn is_control(cmd: u32) -> bool {
    matches!(cmd, CMD_SET_LIMITS | CMD_GET_LIMITS | CMD_GET_IMPL)
}

/// The ids of the cgroup that `fd` names and of its ancestors (`osCgroupParent`), up to the root.
pub fn path(os: &dyn OsMemory, fd: i32) -> impl Iterator<Item = u64> + '_ {
    (0..MAX_DEPTH)
        .map(move |up| os.cgroup_id(fd, up))
        .take_while(|&id| id != 0)
}

/// `ClientGroupLimits`, with its key.
#[derive(Clone, Copy)]
struct Group {
    gpu: u32,
    cgroup: u64,
    soft: u64,
    hard: u64,
    available: u64,
}

impl Group {
    /// `HardLimit - Available`.
    fn used(&self) -> u64 {
        self.hard.saturating_sub(self.available)
    }
}

/// `MemoryCharge`: one allocation, shared by its duplicates.
#[derive(Clone, Copy)]
struct Charge {
    gpu: u32,
    cgroup: u64,
    pid: u32,
    size: u64,
    refs: u32,
    /// The allocation went above the soft limit.
    above_soft: bool,
}

/// `gpuNotifySubDeviceEvent(gpu, index, NULL, 0, pid, 0)`, for the node to post.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Note {
    pub gpu: u32,
    pub index: u32,
    pub pid: u32,
}

/// What `memacctGetLimits` reports of a group.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Limits {
    pub soft: u64,
    pub hard: u64,
    pub current: u64,
}

/// `g_memacct`: the limits of every GPU, the charges, and which memory object holds which.
pub struct Table<A: RmAlloc> {
    groups: DynVec<Group, A>,
    charges: Slab<Charge, 0, A>,
    /// One past the charge of the memory object in each slot; zero for none.
    by_object: DynVec<u32, A>,
    notes: DynVec<Note, A>,
}

impl<A: RmAlloc> Default for Table<A> {
    fn default() -> Self {
        Self::new()
    }
}

impl<A: RmAlloc> Table<A> {
    pub const fn new() -> Self {
        Self {
            groups: DynVec::new(),
            charges: Slab::new(),
            by_object: DynVec::new(),
            notes: DynVec::new(),
        }
    }

    fn group(&self, gpu: u32, cgroup: u64) -> Option<usize> {
        self.groups
            .iter()
            .position(|g| g.gpu == gpu && g.cgroup == cgroup)
    }

    /// `memacctLimitsForGroupLocked`: the first cgroup of `path` with limits on `gpu`.
    fn nearest(&self, gpu: u32, mut path: impl Iterator<Item = u64>) -> Option<usize> {
        if !self.groups.iter().any(|g| g.gpu == gpu) {
            return None;
        }
        path.find_map(|cgroup| self.group(gpu, cgroup))
    }

    /// `memacctSetLimits` for a cgroup that is not the root. Below what the group uses there is no hard limit.
    pub fn set(&mut self, gpu: u32, cgroup: u64, soft: u64, hard: u64) -> NvStatus {
        let Some(index) = self.group(gpu, cgroup) else {
            let group = Group {
                gpu,
                cgroup,
                soft,
                hard,
                available: hard,
            };
            return if self.groups.try_push(group) {
                status::OK
            } else {
                status::NO_MEMORY
            };
        };
        let group = &mut self.groups[index];
        let Some(available) = hard.checked_sub(group.used()) else {
            return status::INVALID_LIMIT;
        };
        group.soft = soft;
        group.hard = hard;
        group.available = available;
        status::OK
    }

    /// `memacctGetLimits`: the limits that hold for the cgroup whose `path` this is.
    pub fn get(&self, gpu: u32, path: impl Iterator<Item = u64>) -> Option<Limits> {
        let group = &self.groups[self.nearest(gpu, path)?];
        Some(Limits {
            soft: group.soft,
            hard: group.hard,
            current: group.used(),
        })
    }

    /// `memacctTryCharge` for an allocation of `size` bytes by process `pid`: `None` when no cgroup of `path` has
    /// limits. The caller ends the charge with [`Self::attach`] or [`Self::abandon`]. `slots` is how many slots the
    /// memory objects can take, so that attaching needs no memory.
    pub fn charge(
        &mut self,
        gpu: u32,
        pid: u32,
        size: u64,
        slots: usize,
        path: impl Iterator<Item = u64>,
    ) -> Result<Option<usize>, NvStatus> {
        let Some(index) = self.nearest(gpu, path) else {
            return Ok(None);
        };
        let group = self.groups[index];
        let Some(available) = group.available.checked_sub(size) else {
            return Err(HARD_LIMIT_EXCEEDED);
        };
        while self.by_object.len() < slots {
            if !self.by_object.try_push(0) {
                return Err(status::NO_MEMORY);
            }
        }
        let charge = Charge {
            gpu,
            cgroup: group.cgroup,
            pid,
            size,
            refs: 0,
            above_soft: group.hard.saturating_sub(available) > group.soft,
        };
        let Some(id) = self.charges.insert(charge) else {
            return Err(status::NO_MEMORY);
        };
        self.groups[index].available = available;
        Ok(Some(id))
    }

    /// The charge belongs to the memory object in `slot` now.
    pub fn attach(&mut self, id: usize, slot: usize) {
        self.share(id, slot);
        if let Some(charge) = self.charges[id].filter(|charge| charge.above_soft) {
            self.note(charge.gpu, NOTIFIER_SOFT_LIMIT_EXCEEDED, charge.pid);
        }
    }

    /// The allocation failed: its charge goes without a notification (stock posts one for each limit crossed on the
    /// way up and back, SD-293).
    pub fn abandon(&mut self, id: usize) {
        if let Some(charge) = self.charges.clear_slot(id) {
            let _ = self.give_back(&charge);
        }
    }

    /// `memacctIncrementChargeRefCount` for a duplicate, in `slot`, of the object in slot `of`.
    pub fn duplicate(&mut self, of: usize, slot: usize) {
        if let Some(id) = self.id_of(of) {
            self.share(id, slot);
        }
    }

    /// Whether any allocation is charged.
    pub fn in_use(&self) -> bool {
        self.charges.count() != 0
    }

    /// Whether the memory object in `slot` holds a charge.
    pub fn charged(&self, slot: usize) -> bool {
        self.id_of(slot).is_some()
    }

    fn id_of(&self, slot: usize) -> Option<usize> {
        let id = *self.by_object.as_slice().get(slot)?;
        (id as usize).checked_sub(1)
    }

    fn share(&mut self, id: usize, slot: usize) {
        while self.by_object.len() <= slot {
            if !self.by_object.try_push(0) {
                // a duplicate without its share: the charge ends with the other handles
                return;
            }
        }
        if let Some(charge) = self.charges[id].as_mut() {
            charge.refs = charge.refs.saturating_add(1);
            self.by_object[slot] = id as u32 + 1;
        }
    }

    /// `memacctReleaseCharge` of the memory object that leaves `slot`.
    pub fn release(&mut self, slot: usize) {
        let Some(id) = self.id_of(slot) else {
            return;
        };
        self.by_object[slot] = 0;
        let Some(charge) = self.charges[id].as_mut() else {
            return;
        };
        charge.refs = charge.refs.saturating_sub(1);
        if charge.refs != 0 {
            return;
        }
        let charge = *charge;
        self.charges.clear_slot(id);
        if self.give_back(&charge) {
            self.note(charge.gpu, NOTIFIER_RETURNED_BELOW_SOFT_LIMIT, charge.pid);
        }
    }

    /// `memacctReleaseChargeInternal`: whether the group is back below its soft limit.
    fn give_back(&mut self, charge: &Charge) -> bool {
        let Some(index) = self.group(charge.gpu, charge.cgroup) else {
            return false;
        };
        let group = &mut self.groups[index];
        let before = group.used();
        group.available = group.available.saturating_add(charge.size).min(group.hard);
        before > group.soft && group.used() <= group.soft
    }

    fn note(&mut self, gpu: u32, index: u32, pid: u32) {
        if self.notes.len() < MAX_NOTES {
            let _ = self.notes.try_push(Note { gpu, index, pid });
        }
    }

    /// The oldest notification that was not posted yet.
    pub fn take_note(&mut self) -> Option<Note> {
        let first = *self.notes.as_slice().first()?;
        for at in 1..self.notes.len() {
            self.notes[at - 1] = self.notes[at];
        }
        self.notes.pop();
        Some(first)
    }

    /// `memacctRemoveGpu`: the limits of a GPU go with its state.
    pub fn forget_gpu(&mut self, gpu: u32) {
        let mut at = 0;
        while at < self.groups.len() {
            if self.groups[at].gpu != gpu {
                at += 1;
                continue;
            }
            if let Some(last) = self.groups.pop()
                && at < self.groups.len()
            {
                self.groups[at] = last;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::rmapi::slab::HostAlloc;

    const GPU: u32 = 0xd00;
    /// A process in cgroup 30, below 20, below the root 1.
    const PATH: [u64; 3] = [30, 20, 1];

    fn charge(t: &mut Table<HostAlloc>, size: u64, slot: usize) -> Result<bool, NvStatus> {
        let id = t.charge(GPU, 77, size, slot + 1, PATH.into_iter())?;
        if let Some(id) = id {
            t.attach(id, slot);
        }
        Ok(id.is_some())
    }

    fn current(t: &Table<HostAlloc>) -> u64 {
        t.get(GPU, PATH.into_iter()).unwrap().current
    }

    #[test]
    fn without_limits_nothing_is_charged() {
        let mut t = Table::new();
        assert_eq!(t.get(GPU, PATH.into_iter()), None);
        assert_eq!(charge(&mut t, 4096, 0), Ok(false));
        // the limits of a sibling and of another GPU do not count
        assert_eq!(t.set(GPU, 31, 1, 1), status::OK);
        assert_eq!(t.set(GPU + 1, 30, 1, 1), status::OK);
        assert_eq!(charge(&mut t, 4096, 0), Ok(false));
        assert!(!t.in_use());
    }

    #[test]
    fn the_nearest_group_with_limits_is_charged_and_no_other() {
        let mut t = Table::new();
        assert_eq!(t.set(GPU, 20, 100, 200), status::OK);
        assert_eq!(charge(&mut t, 50, 0), Ok(true));
        assert_eq!(current(&t), 50);
        // from now on the process' own group is the nearest, and the parent keeps what it was charged
        assert_eq!(t.set(GPU, 30, 5, 10), status::OK);
        assert_eq!(current(&t), 0);
        assert_eq!(charge(&mut t, 11, 1), Err(HARD_LIMIT_EXCEEDED));
        assert_eq!(charge(&mut t, 10, 1), Ok(true));
        assert_eq!(current(&t), 10);
        assert_eq!(t.get(GPU, [20, 1].into_iter()).unwrap().current, 50);
        t.release(0);
        assert_eq!(t.get(GPU, [20, 1].into_iter()).unwrap().current, 0);
    }

    #[test]
    fn a_hard_limit_below_the_use_is_refused_and_others_keep_the_use() {
        let mut t = Table::new();
        assert_eq!(t.set(GPU, 30, 100, 200), status::OK);
        assert_eq!(charge(&mut t, 150, 0), Ok(true));
        assert_eq!(t.set(GPU, 30, 1, 149), status::INVALID_LIMIT);
        let same = Limits {
            soft: 100,
            hard: 200,
            current: 150,
        };
        assert_eq!(t.get(GPU, PATH.into_iter()), Some(same));
        assert_eq!(t.set(GPU, 30, u64::MAX, u64::MAX), status::OK);
        assert_eq!(current(&t), 150);
        assert_eq!(charge(&mut t, u64::MAX - 150, 1), Ok(true));
        assert_eq!(charge(&mut t, 1, 2), Err(HARD_LIMIT_EXCEEDED));
        t.release(1);
        t.release(0);
        assert_eq!(current(&t), 0);
    }

    #[test]
    fn a_charge_ends_with_the_last_handle() {
        let mut t = Table::new();
        assert_eq!(t.set(GPU, 30, 100, 200), status::OK);
        assert_eq!(charge(&mut t, 60, 0), Ok(true));
        t.duplicate(0, 5);
        t.duplicate(5, 6);
        t.duplicate(3, 7);
        assert!(t.charged(6) && !t.charged(7));
        t.release(0);
        t.release(6);
        assert_eq!(current(&t), 60);
        t.release(5);
        assert_eq!(current(&t), 0);
        assert!(!t.in_use());
        // the slot of a freed object is free of it
        t.release(5);
        assert_eq!(current(&t), 0);
    }

    #[test]
    fn crossing_the_soft_limit_is_notified_in_both_directions() {
        let mut t = Table::new();
        assert_eq!(t.set(GPU, 30, 100, 200), status::OK);
        let note = |index| Note {
            gpu: GPU,
            index,
            pid: 77,
        };
        assert_eq!(charge(&mut t, 100, 0), Ok(true));
        assert_eq!(t.take_note(), None);
        // each allocation above the limit says so, the way back only the one that crosses it
        assert_eq!(charge(&mut t, 1, 1), Ok(true));
        assert_eq!(charge(&mut t, 1, 2), Ok(true));
        t.release(1);
        t.release(2);
        assert_eq!(t.take_note(), Some(note(NOTIFIER_SOFT_LIMIT_EXCEEDED)));
        assert_eq!(t.take_note(), Some(note(NOTIFIER_SOFT_LIMIT_EXCEEDED)));
        assert_eq!(
            t.take_note(),
            Some(note(NOTIFIER_RETURNED_BELOW_SOFT_LIMIT))
        );
        assert_eq!(t.take_note(), None);
        // an allocation that failed after its charge leaves neither use nor notifications
        let id = t.charge(GPU, 77, 50, 4, PATH.into_iter()).unwrap().unwrap();
        assert_eq!(current(&t), 150);
        t.abandon(id);
        assert_eq!((current(&t), t.take_note()), (100, None));
    }

    #[test]
    fn notifications_nobody_takes_are_bounded() {
        let mut t = Table::new();
        assert_eq!(t.set(GPU, 30, 0, 200), status::OK);
        for _ in 0..MAX_NOTES {
            assert_eq!(charge(&mut t, 1, 0), Ok(true));
            t.release(0);
        }
        assert_eq!(core::iter::from_fn(|| t.take_note()).count(), MAX_NOTES);
    }

    #[test]
    fn limits_go_with_the_gpu_and_charges_outlive_them() {
        let mut t = Table::new();
        for (gpu, cgroup) in [(GPU, 30), (GPU + 1, 30), (GPU, 20), (GPU + 1, 20), (GPU, 1)] {
            assert_eq!(t.set(gpu, cgroup, 100, 200), status::OK);
        }
        assert_eq!(charge(&mut t, 60, 0), Ok(true));
        t.forget_gpu(GPU);
        assert_eq!(t.get(GPU, PATH.into_iter()), None);
        assert!(t.get(GPU + 1, PATH.into_iter()).is_some());
        assert_eq!(t.groups.len(), 2);
        // new limits on the same GPU do not get what the old ones were charged
        assert_eq!(t.set(GPU, 30, 100, 200), status::OK);
        t.release(0);
        assert_eq!(current(&t), 0);
    }
}
