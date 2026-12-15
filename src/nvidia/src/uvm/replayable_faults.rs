//! GV100 replayable MMU fault buffer ring parser, coalescer, hardware register
//! controller, and fault-service replay state machine.
//!
//! Matches NVIDIA 580.178.04:
//! - `hwref/volta/gv100/dev_fb.h`: `NV_PFB_PRI_MMU_FAULT_BUFFER_*(1)` (`0x100e38..0x100e48`)
//! - `hwref/volta/gv100/dev_fault.h`: `NV_PFAULT_FAULT_TYPE_*`
//! - `hwref/pascal/gp100/dev_fb.h`: `NV_PFB_PRI_MMU_INVALIDATE_*` (`0x100cbc`)
//! - `clc369.h` & `uvm_volta_fault_buffer.c`: 32-byte `NVC369_BUF_ENTRY`, two-step `GET` write
//! - `uvm_gpu_replayable_faults.c`: pending check, batch fetch, duplicate coalescing, replay.
use crate::gpu::registers::RegisterIo;
use crate::uvm::fault_packet::{AccessType, FaultPacket, InstAperture};
use nv_rs_abi::NvStatus;

/// Hardware queue index for the GV100 replayable fault buffer (`0` = non-replayable, `1` = replayable).
pub const FAULT_BUFFER_REPLAYABLE_INDEX: u32 = 1;
/// Stride in bytes between fault buffer 0 and fault buffer 1 registers (`20 = 0x14`).
pub const FAULT_BUFFER_STRIDE: u32 = 20;

/// `NV_PFB_PRI_MMU_FAULT_BUFFER_LO(1)` (`0x100e24 + 20`).
pub const FAULT_BUFFER_LO: u32 = 0x0010_0e38;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_HI(1)` (`0x100e28 + 20`).
pub const FAULT_BUFFER_HI: u32 = 0x0010_0e3c;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_GET(1)` (`0x100e2c + 20`).
pub const FAULT_BUFFER_GET: u32 = 0x0010_0e40;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_PUT(1)` (`0x100e30 + 20`).
pub const FAULT_BUFFER_PUT: u32 = 0x0010_0e44;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_SIZE(1)` (`0x100e34 + 20`).
pub const FAULT_BUFFER_SIZE: u32 = 0x0010_0e48;

/// `NV_PFB_PRI_MMU_FAULT_BUFFER_LO` bitfields (`hwref/volta/gv100/dev_fb.h:31-39`).
pub const LO_ADDR_MODE_VIRTUAL: u32 = 0;
pub const LO_ADDR_MODE_PHYSICAL: u32 = 1 << 0;
pub const LO_PHYS_APERTURE_LOCAL: u32 = 0 << 1;
pub const LO_PHYS_APERTURE_SYS_COH: u32 = 2 << 1;
pub const LO_PHYS_APERTURE_SYS_NCOH: u32 = 3 << 1;
pub const LO_PHYS_VOL: u32 = 1 << 3;

/// `GET`/`PUT`/`SIZE` pointer/count field mask (`bits 19:0`).
pub const PTR_MASK: u32 = 0x000f_ffff;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_GET_GETPTR_CORRUPTED_CLEAR` (`bit 30`).
pub const GET_GETPTR_CORRUPTED_CLEAR: u32 = 1 << 30;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_GET_OVERFLOW_CLEAR` (`bit 31`).
pub const GET_OVERFLOW_CLEAR: u32 = 1 << 31;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_PUT_GETPTR_CORRUPTED` (`bit 30`).
pub const PUT_GETPTR_CORRUPTED: u32 = 1 << 30;
/// `NV_PFB_PRI_MMU_FAULT_BUFFER_PUT_OVERFLOW` (`bit 31`).
pub const PUT_OVERFLOW: u32 = 1 << 31;

/// `NV_PFB_PRI_MMU_FAULT_BUFFER_SIZE` control bits (`hwref/volta/gv100/dev_fb.h:69-77`).
pub const SIZE_OVERFLOW_INTR_ENABLE: u32 = 1 << 29;
pub const SIZE_SET_DEFAULT: u32 = 1 << 30;
pub const SIZE_ENABLE: u32 = 1 << 31;

/// HUB MMU interrupt status / enable set / enable clear registers (`_nv040801rm`).
pub const HUB_INTR_STATUS: u32 = 0x0010_0a20;
pub const HUB_INTR_EN_SET: u32 = 0x0010_0a2c;
pub const HUB_INTR_EN_CLEAR: u32 = 0x0010_0a34;
/// Replayable fault interrupt bit in HUB MMU interrupt enable (`1 << 27` = `0x0800_0000`,
/// verified bit-for-bit against `_nv040801rm` `kmmufaultbufferGetRegisterMappings_GV100`).
pub const HUB_INTR_REPLAYABLE: u32 = 1 << 27;
/// `NV_PFB_PRI_MMU_FAULT_STATUS` (`0x100cf8`, `_nv040800rm` / `_nv040801rm`).
pub const MMU_FAULT_STATUS: u32 = 0x0010_0cf8;
/// `NV_PMC_INTR_0` HUB/MMU fault bit (`bit 9`).
pub const PMC_BIT_HUB: u32 = 1 << 9;

/// Architecture-parameterized MMU fault buffer BAR0 register mapping matching
/// `_nv040800rm` (Pascal), `_nv040801rm` (Volta/Turing/Ampere GA100), and
/// `_nv040802rm` (Ampere GA102+/Ada/Hopper/Blackwell).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FaultBufferRegMap {
    pub get: u32,
    pub put: u32,
    pub get_hi: u32,
    pub intr_status: u32,
    pub intr_en_set: u32,
    pub intr_en_clear: u32,
    pub replayable_mask: u32,
    pub fault_status: u32,
}

impl FaultBufferRegMap {
    /// Pascal GP100 register mapping (`_nv040800rm`).
    pub const fn gp100() -> Self {
        Self {
            get: 0x0000_2a7c,
            put: 0x0000_2a80,
            get_hi: 0x0000_2a84,
            intr_status: 0x0000_0100,
            intr_en_set: 0x0000_0160,
            intr_en_clear: 0x0000_0180,
            replayable_mask: 0x0000_0200,
            fault_status: MMU_FAULT_STATUS,
        }
    }

    /// Volta GV100 / Turing / Ampere GA100 register mapping (`_nv040801rm`).
    pub const fn gv100(buffer_index: u32, gmmu_base: u32) -> Result<Self, NvStatus> {
        if buffer_index > 1 {
            return Err(NvStatus::INVALID_ARGUMENT);
        }
        let stride = buffer_index * FAULT_BUFFER_STRIDE;
        Ok(Self {
            get: gmmu_base.wrapping_add(0x0010_0e2c + stride),
            put: gmmu_base.wrapping_add(0x0010_0e30 + stride),
            get_hi: 0,
            intr_status: gmmu_base.wrapping_add(HUB_INTR_STATUS),
            intr_en_set: gmmu_base.wrapping_add(HUB_INTR_EN_SET),
            intr_en_clear: gmmu_base.wrapping_add(HUB_INTR_EN_CLEAR),
            replayable_mask: if buffer_index == 1 {
                HUB_INTR_REPLAYABLE
            } else {
                0
            },
            fault_status: if buffer_index == 1 {
                MMU_FAULT_STATUS
            } else {
                0
            },
        })
    }

    /// Ampere GA102+ / Ada / Hopper / Blackwell VF-window register mapping (`_nv040802rm`).
    pub const fn gh100(
        buffer_index: u32,
        vf_base: u32,
        intr_vector: u32,
    ) -> Result<Self, NvStatus> {
        if buffer_index > 1 {
            return Err(NvStatus::INVALID_ARGUMENT);
        }
        let word_off = (intr_vector >> 5) * 4;
        Ok(Self {
            get: vf_base.wrapping_add(0x0000_3008 + buffer_index * 0x20),
            put: vf_base.wrapping_add(0x0000_300c + buffer_index * 0x20),
            get_hi: 0,
            intr_status: vf_base.wrapping_add(0x0000_1000 + word_off),
            intr_en_set: vf_base.wrapping_add(0x0000_1200 + word_off),
            intr_en_clear: vf_base.wrapping_add(0x0000_1400 + word_off),
            replayable_mask: if buffer_index == 1 {
                1u32 << (intr_vector & 0x1f)
            } else {
                0
            },
            fault_status: if buffer_index == 1 {
                vf_base.wrapping_add(0x0000_3070)
            } else {
                0
            },
        })
    }
}

/// GV100 MMU TLB invalidate & replay registers (`hwref/pascal/gp100/dev_fb.h`).
pub const MMU_INVALIDATE_STATUS: u32 = 0x0010_0c80;
pub const MMU_INVALIDATE_PDB: u32 = 0x0010_0cb8;
pub const MMU_INVALIDATE: u32 = 0x0010_0cbc;
pub const MMU_INVALIDATE_UPPER: u32 = 0x0010_0cec;
pub const FB_FLUSH_REG: u32 = 0x0007_0000;

/// Exact `NV_PFB_PRI_MMU_INVALIDATE_REPLAY_*` values (bits `5:3` of `0x100cbc`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(u32)]
pub enum ReplayType {
    None = 0,
    Start = 1,
    StartAckAll = 2,
    CancelTargeted = 3,
    CancelGlobal = 4,
}

/// Encodes `NV_PFB_PRI_MMU_INVALIDATE` (`0x100cbc`) per `hwref/pascal/gp100/dev_fb.h:29-65`.
#[inline]
pub const fn encode_mmu_invalidate(
    all_va: bool,
    all_pdb: bool,
    replay: ReplayType,
    sys_membar: bool,
    ack_globally: bool,
) -> u32 {
    (1u32 << 31)
        | (if all_va { 1 } else { 0 })
        | (if all_pdb { 1 << 1 } else { 0 })
        | ((replay as u32) << 3)
        | (if sys_membar { 1 << 6 } else { 0 })
        | (if ack_globally { 1 << 7 } else { 0 })
}

/// Decoded `NV_PFB_PRI_MMU_FAULT_BUFFER_PUT(1)` register snapshot.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PutStatus {
    pub index: u32,
    pub getptr_corrupted: bool,
    pub overflow: bool,
}

/// Returns `true` if `fault_type` (`NV_PFAULT_FAULT_TYPE_*`, `hwref/volta/gv100/dev_fault.h:68-83`)
/// is a fatal MMU fault that cannot be resolved by mapping a page.
///
/// Serviceable types: `0` (PDE), `2` (PTE), `6` (RO_VIOLATION), `7` (WO_VIOLATION),
/// `15` (ATOMIC_VIOLATION). All others are fatal.
#[inline]
pub const fn is_fatal_fault_type(fault_type: u8) -> bool {
    !matches!(fault_type, 0 | 2 | 6 | 7 | 15)
}

/// Returns the UVM access-type intrusiveness rank (`uvm_gpu_replayable_faults.c:831`):
/// `AtomicStrong > AtomicWeak > Write > Read > Prefetch`.
#[inline]
pub const fn access_intrusiveness(access: AccessType) -> u8 {
    match access {
        AccessType::Prefetch => 0,
        AccessType::Read => 1,
        AccessType::Write => 2,
        AccessType::AtomicWeak => 3,
        AccessType::AtomicStrong => 4,
        AccessType::Unknown(_) => 0,
    }
}

/// Bitmask bit for `AccessType` inside `CoalescedFault::access_type_mask`.
#[inline]
pub const fn access_type_mask_bit(access: AccessType) -> u8 {
    match access {
        AccessType::Prefetch => 1 << 0,
        AccessType::Read => 1 << 1,
        AccessType::Write => 1 << 2,
        AccessType::AtomicWeak => 1 << 3,
        AccessType::AtomicStrong => 1 << 4,
        AccessType::Unknown(_) => 1 << 5,
    }
}

/// Enables the GV100 hardware replayable fault buffer (`queue 1`, `0x100e38..0x100e48`)
/// pointing directly at a 4 KiB-aligned coherent physical sysmem ring of `max_entries`
/// 32-byte `NVC369_BUF_ENTRY` packets.
///
/// Sequence:
/// 1. Disable `FAULT_BUFFER_SIZE(1)` first so address/size changes happen quiescently.
/// 2. Program `LO(1)` with `ADDR_MODE_PHYSICAL | PHYS_APERTURE_SYS_COH | PHYS_VOL` (`0x0d`)
///    and `HI(1)` with upper 32 bits.
/// 3. Reset `GET(1)` to `0` using the two-step write (index first, then clear `OVERFLOW` +
///    `GETPTR_CORRUPTED`).
/// 4. Write `SIZE(1)` with `max_entries | OVERFLOW_INTR_ENABLE | ENABLE` (`SET_DEFAULT = 0`).
/// 5. Read back `SIZE(1)` to flush, and optionally enable `HUB_INTR_REPLAYABLE` in `0x100a2c`.
pub fn enable_replayable_fault_buffer(
    io: &mut impl RegisterIo,
    phys_addr: u64,
    max_entries: u32,
    enable_hub_intr: bool,
) -> Result<u32, NvStatus> {
    if (phys_addr & 0xfff) != 0 || max_entries == 0 || max_entries > PTR_MASK {
        return Err(NvStatus::INVALID_ARGUMENT);
    }
    // 1. Ensure disabled before reprogramming base address and size.
    io.write32(FAULT_BUFFER_SIZE, 0)?;
    let _ = io.read32(FAULT_BUFFER_SIZE)?;

    // 2. Physical coherent volatile sysmem ring base.
    let lo = ((phys_addr as u32) & 0xffff_f000)
        | LO_ADDR_MODE_PHYSICAL
        | LO_PHYS_APERTURE_SYS_COH
        | LO_PHYS_VOL;
    let hi = (phys_addr >> 32) as u32;
    io.write32(FAULT_BUFFER_LO, lo)?;
    io.write32(FAULT_BUFFER_HI, hi)?;

    // 3. Reset GET pointer and clear any latched overflow/corrupt flags.
    write_get(io, 0, true)?;

    // 4. Enable with explicit entry count (SET_DEFAULT = 0).
    let size_val = (max_entries & PTR_MASK) | SIZE_OVERFLOW_INTR_ENABLE | SIZE_ENABLE;
    io.write32(FAULT_BUFFER_SIZE, size_val)?;
    let readback = io.read32(FAULT_BUFFER_SIZE)?;

    // 5. Optionally enable HUB replayable fault interrupt routing to NV_PMC_INTR_0 bit 9.
    if enable_hub_intr {
        io.write32(HUB_INTR_EN_SET, HUB_INTR_REPLAYABLE)?;
    }

    Ok(readback)
}

/// Disables the GV100 hardware replayable fault buffer (`queue 1`) and masks its HUB interrupt.
pub fn disable_replayable_fault_buffer(io: &mut impl RegisterIo) -> Result<(), NvStatus> {
    io.write32(HUB_INTR_EN_CLEAR, HUB_INTR_REPLAYABLE)?;
    io.write32(FAULT_BUFFER_SIZE, 0)?;
    let _ = io.read32(FAULT_BUFFER_SIZE)?;
    Ok(())
}

/// Reads `NV_PFB_PRI_MMU_FAULT_BUFFER_PUT(1)` (`0x100e44`).
pub fn read_put(io: &mut impl RegisterIo) -> Result<PutStatus, NvStatus> {
    read_put_at(io, FAULT_BUFFER_PUT)
}

/// Reads a `PUT` register with the GV100 field layout (`PTR` 19:0, `GETPTR_CORRUPTED` 30, `OVERFLOW` 31), which the
/// Turing+ `NV_VIRTUAL_FUNCTION_PRIV_MMU_FAULT_BUFFER_PUT` shares (`turing/tu102/dev_vm.h`).
pub fn read_put_at(io: &mut impl RegisterIo, reg: u32) -> Result<PutStatus, NvStatus> {
    let raw = io.read32(reg)?;
    Ok(PutStatus {
        index: raw & PTR_MASK,
        getptr_corrupted: (raw & PUT_GETPTR_CORRUPTED) != 0,
        overflow: (raw & PUT_OVERFLOW) != 0,
    })
}

/// Reads `NV_PFB_PRI_MMU_FAULT_BUFFER_GET(1)` (`0x100e40`).
pub fn read_get(io: &mut impl RegisterIo) -> Result<u32, NvStatus> {
    read_get_at(io, FAULT_BUFFER_GET)
}

/// Reads a `GET` register's `PTR` field (19:0).
pub fn read_get_at(io: &mut impl RegisterIo, reg: u32) -> Result<u32, NvStatus> {
    Ok(io.read32(reg)? & PTR_MASK)
}

/// Writes `NV_PFB_PRI_MMU_FAULT_BUFFER_GET(1)` (`0x100e40`) using the exact two-step
/// sequence from `uvm_volta_fault_buffer.c:57-86`:
/// 1. Write `index` alone so HW observes free space in the ring first.
/// 2. If `clear_flags` is true, write `index | GETPTR_CORRUPTED_CLEAR | OVERFLOW_CLEAR`
///    so clearing overflow cannot race with an arriving fault on the same cycle.
pub fn write_get(io: &mut impl RegisterIo, index: u32, clear_flags: bool) -> Result<(), NvStatus> {
    write_get_at(io, FAULT_BUFFER_GET, index, clear_flags)
}

/// [`write_get`] on the `GET` register at `reg` (the VF window's has the same fields and write-1-to-clear flags).
pub fn write_get_at(
    io: &mut impl RegisterIo,
    reg: u32,
    index: u32,
    clear_flags: bool,
) -> Result<(), NvStatus> {
    let ptr = index & PTR_MASK;
    io.write32(reg, ptr)?;
    if clear_flags {
        io.write32(reg, ptr | GET_GETPTR_CORRUPTED_CLEAR | GET_OVERFLOW_CLEAR)?;
    }
    Ok(())
}

/// Issues a GV100 MMU TLB invalidate and/or fault replay (`0x100c80` -> `0x100cb8`/`0x100cec`
/// -> `0x100cbc` -> ACK poll -> `0x70000` FB flush).
///
/// - When `pdb_phys` is `Some(pdb)`: invalidates that sysmem PDB (`APERTURE = SYS_MEM = 1`,
///   `ALL_VA = true`, `ALL_PDB = false`) and issues `replay`.
/// - When `pdb_phys` is `None`: sets `ALL_VA = true, ALL_PDB = true` (global invalidate + replay).
pub fn issue_mmu_replay(
    io: &mut impl RegisterIo,
    pdb_phys: Option<u64>,
    replay: ReplayType,
) -> Result<(), NvStatus> {
    // 1. Wait for MMU invalidate FIFO space (`0x100c80 & 0x00ff_0000 != 0`).
    let mut fifo_ready = false;
    for _ in 0..10_000 {
        if (io.read32(MMU_INVALIDATE_STATUS)? & 0x00ff_0000) != 0 {
            fifo_ready = true;
            break;
        }
    }
    if !fifo_ready {
        return Err(NvStatus(0x65)); // NV_ERR_TIMEOUT
    }

    // 2. Program PDB address (or 0 for ALL_PDB).
    let all_pdb = match pdb_phys {
        Some(pdb) => {
            let lo = (((pdb >> 12) as u32) << 4) | 0x2;
            let hi = ((pdb >> 40) & 0x000f_ffff) as u32;
            io.write32(MMU_INVALIDATE_PDB, lo)?;
            io.write32(MMU_INVALIDATE_UPPER, hi)?;
            false
        }
        None => {
            io.write32(MMU_INVALIDATE_PDB, 0)?;
            io.write32(MMU_INVALIDATE_UPPER, 0)?;
            true
        }
    };

    // 3. Trigger invalidate + replay with SYS_MEMBAR and global ACK.
    let trigger = encode_mmu_invalidate(true, all_pdb, replay, true, true);
    io.write32(MMU_INVALIDATE, trigger)?;

    // 4. Wait for global ACK (`0x100c80 & 0x8000 != 0`).
    let mut acked = false;
    for _ in 0..10_000 {
        if (io.read32(MMU_INVALIDATE_STATUS)? & 0x8000) != 0 {
            acked = true;
            break;
        }
    }
    if !acked {
        return Err(NvStatus(0x65)); // NV_ERR_TIMEOUT
    }

    // 5. FB flush (`0x70000 = 1`, poll `& 3 == 0`).
    io.write32(FB_FLUSH_REG, 1)?;
    let mut flushed = false;
    for _ in 0..10_000 {
        if (io.read32(FB_FLUSH_REG)? & 3) == 0 {
            flushed = true;
            break;
        }
    }
    if !flushed {
        return Err(NvStatus(0x65)); // NV_ERR_TIMEOUT
    }

    Ok(())
}

/// `NV_VIRTUAL_FUNCTION_PRIV_MMU_INVALIDATE_TRIGGER`: set by the write, clear once the invalidate has completed (the
/// completion poll of `ga10x_mem.rs::invalidate_wait`).
pub const VF_MMU_INVALIDATE_TRIGGER: u32 = 1 << 31;

/// Where a ring's `GET`/`PUT` and replay registers are.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RingRegs {
    /// GV100 `NV_PFB_PRI_MMU_FAULT_BUFFER_*(1)` and `NV_PFB_PRI_MMU_INVALIDATE`: nvdriver programs the buffer itself.
    Gv100,
    /// A GPU run by GSP-RM: the VF register window of a PF (`r620_faults::VF_BASE`,
    /// `gpuGetVirtRegPhysOffset_TU102`). GSP-RM programs `LO`/`HI`/`SIZE` itself (`kgmmuFaultBufferReplayableSetup`
    /// -> `kgmmuFaultBufferLoad_HAL` after `NV2080_CTRL_CMD_INTERNAL_GMMU_REGISTER_FAULT_BUFFER`); the client only
    /// reads `PUT` and moves `GET`, as stock UVM does through its BAR0 mapping of the two registers.
    Vf,
}

impl RingRegs {
    pub const fn get(self) -> u32 {
        match self {
            Self::Gv100 => FAULT_BUFFER_GET,
            Self::Vf => super::r620_faults::VF_FAULT_BUFFER_GET,
        }
    }

    pub const fn put(self) -> u32 {
        match self {
            Self::Gv100 => FAULT_BUFFER_PUT,
            Self::Vf => super::r620_faults::VF_FAULT_BUFFER_PUT,
        }
    }
}

/// A replay or cancel through `NV_VIRTUAL_FUNCTION_PRIV_MMU_INVALIDATE` (`ga10x_gsp::VF_MMU_INVALIDATE`; `ALL_VA` 0,
/// `ALL_PDB` 1, `REPLAY` 5:3, `SYS_MEMBAR` 6, `ACK` 8:7, `TRIGGER` 31 in `turing/tu102/dev_vm.h`, the low nine bits
/// as `NV_PFB_PRI_MMU_INVALIDATE`, so [`encode_mmu_invalidate`] builds the command): wait for a previous command,
/// then one command that invalidates every PDB's TLB entries (`ALL_VA`, `ALL_PDB`) with `replay`, `SYS_MEMBAR` and a
/// global ack, as [`issue_mmu_replay`] does on GV100 without a PDB, then wait for it to complete.
///
/// Stock UVM sends the replay as a host `MEM_OP` push on one of its own channels, targeted at a dummy PDB so that no
/// VA is invalidated (`uvm_hal_turing_replay_faults`, 615.71.09 open UVM). nvdriver has no kernel channel on a GPU
/// run by GSP-RM, so this register path is a deviation (reports/hmm-rea/README.md section 8): the replay reaches the
/// same MMU, the extra invalidate covers the PTEs the fault service just wrote.
pub fn issue_vf_replay(io: &mut impl RegisterIo, replay: ReplayType) -> Result<(), NvStatus> {
    let token = io.begin_mmu_invalidate();
    let result = vf_replay_sequence(io, replay);
    io.end_mmu_invalidate(token);
    result
}

fn vf_replay_sequence(io: &mut impl RegisterIo, replay: ReplayType) -> Result<(), NvStatus> {
    let reg = crate::gpu::ga10x_gsp::VF_MMU_INVALIDATE;
    let mut idle = || -> Result<bool, NvStatus> {
        for _ in 0..10_000 {
            if (io.read32(reg)? & VF_MMU_INVALIDATE_TRIGGER) == 0 {
                return Ok(true);
            }
        }
        Ok(false)
    };
    if !idle()? {
        return Err(NvStatus(0x65)); // NV_ERR_TIMEOUT
    }
    let command = encode_mmu_invalidate(true, true, replay, true, true);
    io.write32(reg, command)?;
    let mut done = false;
    for _ in 0..10_000 {
        if (io.read32(reg)? & VF_MMU_INVALIDATE_TRIGGER) == 0 {
            done = true;
            break;
        }
    }
    if !done {
        return Err(NvStatus(0x65)); // NV_ERR_TIMEOUT
    }
    Ok(())
}

/// [`issue_mmu_replay`] or [`issue_vf_replay`], by where the ring's registers are. The VF path ignores `pdb_phys`
/// (it invalidates every PDB).
pub fn issue_replay(
    io: &mut impl RegisterIo,
    regs: RingRegs,
    pdb_phys: Option<u64>,
    replay: ReplayType,
) -> Result<(), NvStatus> {
    match regs {
        RingRegs::Gv100 => issue_mmu_replay(io, pdb_phys, replay),
        RingRegs::Vf => issue_vf_replay(io, replay),
    }
}

/// One coalesced replayable fault entry representing one or more hardware faults on
/// the same `(inst_ptr, page_va)`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CoalescedFault {
    pub inst_aperture: InstAperture,
    pub inst_ptr: u64,
    pub page_va: u64,
    pub fault_type: u8,
    pub access_type: AccessType,
    pub access_type_mask: u8,
    pub engine_id: u16,
    pub client_id: u8,
    pub gpc_id: u8,
    pub is_fatal: bool,
    pub num_instances: u32,
}

impl CoalescedFault {
    pub const fn empty() -> Self {
        Self {
            inst_aperture: InstAperture::Video,
            inst_ptr: 0,
            page_va: 0,
            fault_type: 0,
            access_type: AccessType::Read,
            access_type_mask: 0,
            engine_id: 0,
            client_id: 0,
            gpc_id: 0,
            is_fatal: false,
            num_instances: 0,
        }
    }

    const fn from_packet(pkt: &FaultPacket) -> Self {
        Self {
            inst_aperture: pkt.inst_aperture,
            inst_ptr: pkt.inst_ptr,
            page_va: pkt.fault_addr & !0xfff,
            fault_type: pkt.fault_type,
            access_type: pkt.access_type,
            access_type_mask: access_type_mask_bit(pkt.access_type),
            engine_id: pkt.engine_id,
            client_id: pkt.client_id,
            gpc_id: pkt.gpc_id,
            is_fatal: is_fatal_fault_type(pkt.fault_type),
            num_instances: 1,
        }
    }
}

/// Summary of one `fetch_and_coalesce` pass.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FetchSummary {
    pub raw_fetched: u32,
    pub coalesced_count: usize,
    pub overflow_seen: bool,
    pub getptr_corrupted_seen: bool,
}

/// Action returned by the page mapper for a single coalesced fault.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FaultMapResult {
    /// Page was newly mapped into the GPU page table for `pdb_phys`.
    Mapped { pdb_phys: u64 },
    /// Page was already mapped (e.g. duplicate fault before previous replay landed).
    AlreadyMapped { pdb_phys: u64 },
    /// Fault cannot be serviced (unmapped address or fatal fault) and must be cancelled.
    Cancel,
    /// The fault needs work the mapper cannot do under the locks it is called with (a pageable
    /// address: `hmm_range_fault` takes `mmap_lock`, which ranks before the VA space lock). The
    /// mapper keeps the fault; the batch's replay and cancel wait until
    /// [`ReplayableFaultRing::complete_deferred`] reports the outcome, so the batch ends as one
    /// in the module does (`service_fault_batch` services every fault before `push_replay_on_gpu`).
    Defer,
}

/// What the mapper made of one batch: the replay/cancel decision and the summary counts.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct BatchTally {
    pub pages_mapped: u32,
    pub already_mapped: u32,
    pub cancelled: u32,
    pub deferred: u32,
    /// More than [`REPLAY_UPDATE_PUT_RATIO`] percent of the batch's entries merged into another
    /// (`num_duplicate_faults` against `num_cached_faults`): the [`ReplayableFaultRing::batch_flush`]
    /// flush reads PUT again (`UVM_GPU_BUFFER_FLUSH_MODE_UPDATE_PUT`, uvm_gpu_replayable_faults.c:2985-2990).
    /// A `bool`, so the ring keeps its size and its copies stay plain moves.
    ///
    /// [`REPLAY_UPDATE_PUT_RATIO`]: super::r620_service::REPLAY_UPDATE_PUT_RATIO
    pub flush_update_put: bool,
    pub first_cancelled: Option<CoalescedFault>,
    single_pdb: Option<u64>,
    multi_pdb: bool,
}

impl BatchTally {
    fn note_pdb(&mut self, pdb_phys: u64) {
        if pdb_phys == 0 {
            self.multi_pdb = true;
            return;
        }
        match self.single_pdb {
            None => self.single_pdb = Some(pdb_phys),
            Some(prev) if prev != pdb_phys => self.multi_pdb = true,
            _ => {}
        }
    }

    fn note_cancel(&mut self, fault: &CoalescedFault) {
        self.cancelled += 1;
        if self.first_cancelled.is_none() {
            self.first_cancelled = Some(*fault);
        }
    }

    /// Counts the mapper's `result` for `fault`.
    pub fn add(&mut self, fault: &CoalescedFault, result: FaultMapResult) {
        match result {
            FaultMapResult::Mapped { pdb_phys } => {
                self.pages_mapped += 1;
                self.note_pdb(pdb_phys);
            }
            FaultMapResult::AlreadyMapped { pdb_phys } => {
                self.already_mapped += 1;
                self.note_pdb(pdb_phys);
            }
            FaultMapResult::Cancel => self.note_cancel(fault),
            FaultMapResult::Defer => self.deferred += 1,
        }
    }

    /// `other`'s outcome joins this batch (the deferred faults' final results).
    fn merge(&mut self, other: &BatchTally) {
        self.pages_mapped += other.pages_mapped;
        self.already_mapped += other.already_mapped;
        self.cancelled += other.cancelled;
        if self.first_cancelled.is_none() {
            self.first_cancelled = other.first_cancelled;
        }
        if other.multi_pdb {
            self.multi_pdb = true;
        }
        if let Some(pdb) = other.single_pdb {
            self.note_pdb(pdb);
        }
    }
}

/// Fault servicing strategy for ATS / unified-memory (`ZERO_FB`) GPUs.
///
/// Matches `uvm_ats_faults.c` (`service_ats_requests`): on integrated /
/// unified-memory GPUs (e.g. GB10 / DGX Spark) where residency is a CPU NUMA
/// node, populating the range in place preserves 2 MiB transparent huge pages
/// (THP) via `handle_mm_fault()` instead of splitting to 4 KiB order-0 pages
/// through `migrate_vma`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AtsServiceMode {
    /// Populate the faulting range in place, preserving 2 MiB THP PMDs.
    PopulateInPlaceThp,
    /// Use the standard pageable migration path (discrete GPUs, non-CPU
    /// residency, or access-counter servicing).
    MigratePageable,
}

/// Selects the ATS fault-servicing mode for a single request.
#[inline]
pub const fn select_ats_service_mode(
    is_fault_service: bool,
    is_integrated_gpu: bool,
    residency_is_cpu: bool,
) -> AtsServiceMode {
    if is_fault_service && is_integrated_gpu && residency_is_cpu {
        AtsServiceMode::PopulateInPlaceThp
    } else {
        AtsServiceMode::MigratePageable
    }
}

/// Returns the 2 MiB-aligned base VA if `va` falls within a full 2 MiB-aligned
/// sub-range of `[range_base, range_base + range_pages * 4096)`, allowing a
/// single 2 MiB PMD/PDE0 mapping instead of 512 × 4 KiB PTEs.
#[inline]
pub const fn coalesce_2m_pmd_base(va: u64, range_base: u64, range_pages: u32) -> Option<u64> {
    const PAGE_4K: u64 = 4096;
    const PAGE_2M: u64 = 2 * 1024 * 1024;
    let range_end = range_base.saturating_add((range_pages as u64).saturating_mul(PAGE_4K));
    if va < range_base || va >= range_end {
        return None;
    }
    let aligned_va = va & !(PAGE_2M - 1);
    let aligned_end = aligned_va.saturating_add(PAGE_2M);
    if aligned_va >= range_base && aligned_end <= range_end {
        Some(aligned_va)
    } else {
        None
    }
}

/// Callback trait connecting `ReplayableFaultRing` to the UVM page-table tree.
pub trait FaultPageMapper {
    fn set_faulting_gpu(&mut self, _gpu_id: u32) {}
    fn map_fault_page(&mut self, fault: &CoalescedFault) -> FaultMapResult;
}

/// What completing the held batches of several fault rings did ([`ReplayableFaultRing::complete_deferred`]).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct CompletedBatches {
    /// Batches that issued a replay.
    pub replays: u32,
    pub cancelled: u32,
    /// The first cancelled fault, for the Xid of its channel, and its GPU.
    pub first_cancelled: Option<(u32, CoalescedFault)>,
}

impl CompletedBatches {
    /// Adds what `complete_deferred` returned for the ring of `gpu_id`.
    pub fn add(&mut self, gpu_id: u32, result: (ReplayType, u32, Option<CoalescedFault>)) {
        let (replay, cancelled, first_cancelled) = result;
        if replay != ReplayType::None {
            self.replays += 1;
        }
        self.cancelled = self.cancelled.saturating_add(cancelled);
        if self.first_cancelled.is_none() {
            self.first_cancelled = first_cancelled.map(|fault| (gpu_id, fault));
        }
    }
}

/// Outcome of one `service_batch` pass.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ServiceSummary {
    pub raw_fetched: u32,
    pub coalesced_count: u32,
    pub pages_mapped: u32,
    pub already_mapped: u32,
    pub cancelled: u32,
    /// Faults the mapper deferred: the batch's replay waits for [`ReplayableFaultRing::complete_deferred`].
    pub deferred: u32,
    pub replay_issued: ReplayType,
    pub first_cancelled: Option<CoalescedFault>,
}

/// Stateful GV100 replayable fault buffer ring consumer.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ReplayableFaultRing {
    pub enabled: bool,
    /// Where `GET`/`PUT` and the replay register are ([`RingRegs::Gv100`] unless [`Self::attach_gsp_owned`]).
    pub regs: RingRegs,
    pub max_entries: u32,
    pub cached_get: u32,
    pub cached_put: u32,
    pub total_fetched: u64,
    pub total_coalesced: u64,
    pub total_pages_mapped: u64,
    pub total_replays: u64,
    pub total_cancels: u64,
    pub overflow_count: u64,
    /// Retained replay work when `issue_mmu_replay` times out after faults were
    /// already consumed from the hardware ring, so subsequent passes retry instead
    /// of dropping unreplayed or uncancelled faults.
    pub pending_replay_start: bool,
    pub pending_replay_pdb: Option<u64>,
    pub pending_replay_multi_pdb: bool,
    pub pending_cancel_global: bool,
    pub pending_cancel_count: u32,
    pub pending_first_cancelled: Option<CoalescedFault>,
    /// The batch whose deferred faults are outstanding: nothing is fetched, replayed or
    /// cancelled until [`Self::complete_deferred`].
    pub held_batch: Option<BatchTally>,
}

impl Default for ReplayableFaultRing {
    fn default() -> Self {
        Self::new()
    }
}

impl ReplayableFaultRing {
    pub const fn new() -> Self {
        Self {
            enabled: false,
            regs: RingRegs::Gv100,
            max_entries: 0,
            cached_get: 0,
            cached_put: 0,
            total_fetched: 0,
            total_coalesced: 0,
            total_pages_mapped: 0,
            total_replays: 0,
            total_cancels: 0,
            overflow_count: 0,
            pending_replay_start: false,
            pending_replay_pdb: None,
            pending_replay_multi_pdb: false,
            pending_cancel_global: false,
            pending_cancel_count: 0,
            pending_first_cancelled: None,
            held_batch: None,
        }
    }

    /// Stock's batching ([OGKM 615] `uvm_gpu_replayable_faults.c`), on the GSP-owned ring
    /// ([`Self::attach_gsp_owned`], the GA10x path): a batch fetches up to
    /// `uvm_perf_fault_batch_count` entries ([`r620_faults::MAX_BATCH`], :72-77, which the
    /// caller's scratch must hold), and with `UVM_PERF_FAULT_REPLAY_POLICY_BATCH_FLUSH` (the
    /// default, :80) the entries left in the buffer are discarded before the replay
    /// (`fault_buffer_flush_locked`, :600-658, from the service loop at :2984-2998), so stale
    /// duplicates of serviced faults are not serviced again; a fault still unresolved comes back
    /// with the replay. The GV100 ring keeps a batch of `8 * scratch.len()` entries without a
    /// flush until it is measured on that card. Derived from [`Self::regs`] rather than kept in a
    /// field: the ring is copied by value on the GV100 path, and a larger ring makes those copies
    /// `memcpy` calls, which the kernel object must not make.
    ///
    /// [`r620_faults::MAX_BATCH`]: super::r620_faults::MAX_BATCH
    pub const fn batch_flush(&self) -> bool {
        matches!(self.regs, RingRegs::Vf)
    }

    fn record_pending_replay_pdb(&mut self, pdb_phys: Option<u64>, multi_pdb: bool) {
        if multi_pdb || pdb_phys.is_none() {
            self.pending_replay_multi_pdb = true;
            self.pending_replay_pdb = None;
        } else if let Some(pdb) = pdb_phys {
            if !self.pending_replay_multi_pdb {
                match self.pending_replay_pdb {
                    None => self.pending_replay_pdb = Some(pdb),
                    Some(prev) if prev != pdb => {
                        self.pending_replay_multi_pdb = true;
                        self.pending_replay_pdb = None;
                    }
                    _ => {}
                }
            }
        }
    }

    fn clear_pending_replay_start(&mut self) {
        self.pending_replay_start = false;
        self.pending_replay_pdb = None;
        self.pending_replay_multi_pdb = false;
    }

    fn clear_pending_cancel(&mut self) {
        self.pending_cancel_global = false;
        self.pending_cancel_count = 0;
        self.pending_first_cancelled = None;
    }

    /// Retries any retained MMU replay/cancel operations from a prior timeout,
    /// returning `(replay_issued, cancelled_count, first_cancelled)` once completed.
    fn flush_pending_replays(
        &mut self,
        io: &mut impl RegisterIo,
    ) -> Result<(ReplayType, u32, Option<CoalescedFault>), NvStatus> {
        let mut issued = ReplayType::None;
        let mut cancelled = 0u32;
        let mut first_cancelled = None;
        if self.pending_replay_start {
            let target_pdb = if self.pending_replay_multi_pdb {
                None
            } else {
                self.pending_replay_pdb
            };
            issue_replay(io, self.regs, target_pdb, ReplayType::Start)?;
            self.clear_pending_replay_start();
            self.total_replays = self.total_replays.saturating_add(1);
            issued = ReplayType::Start;
        }
        if self.pending_cancel_global {
            issue_replay(io, self.regs, None, ReplayType::CancelGlobal)?;
            cancelled = self.pending_cancel_count;
            first_cancelled = self.pending_first_cancelled.take();
            self.pending_cancel_global = false;
            self.pending_cancel_count = 0;
            self.total_cancels = self.total_cancels.saturating_add(1);
            if issued == ReplayType::None {
                issued = ReplayType::CancelGlobal;
            }
        }
        Ok((issued, cancelled, first_cancelled))
    }

    /// Initializes the ring software state and enables the hardware fault buffer.
    pub fn enable(
        &mut self,
        io: &mut impl RegisterIo,
        phys_addr: u64,
        max_entries: u32,
        enable_hub_intr: bool,
    ) -> Result<u32, NvStatus> {
        let rb = enable_replayable_fault_buffer(io, phys_addr, max_entries, enable_hub_intr)?;
        self.regs = RingRegs::Gv100;
        self.enabled = true;
        self.max_entries = max_entries;
        self.cached_get = read_get_at(io, self.regs.get())?;
        self.cached_put = read_put_at(io, self.regs.put())?.index;
        self.clear_pending_replay_start();
        self.clear_pending_cancel();
        Ok(rb)
    }

    /// Consumes a buffer whose owner programs the hardware (GSP-RM, after
    /// `NV2080_CTRL_CMD_INTERNAL_GMMU_REGISTER_FAULT_BUFFER`): no register but `GET`/`PUT` at `regs` is touched, the
    /// cached pointers start from the hardware's.
    pub fn attach_gsp_owned(
        &mut self,
        io: &mut impl RegisterIo,
        regs: RingRegs,
        max_entries: u32,
    ) -> Result<(), NvStatus> {
        if max_entries == 0 || max_entries > PTR_MASK + 1 {
            return Err(NvStatus::INVALID_ARGUMENT);
        }
        self.regs = regs;
        self.max_entries = max_entries;
        self.cached_get = read_get_at(io, regs.get())? % max_entries;
        self.cached_put = read_put_at(io, regs.put())?.index % max_entries;
        self.clear_pending_replay_start();
        self.clear_pending_cancel();
        self.enabled = true;
        Ok(())
    }

    /// Disables the hardware fault buffer and resets software enable state. A ring attached with
    /// [`Self::attach_gsp_owned`] only stops being consumed: its owner unloads the hardware buffer.
    pub fn disable(&mut self, io: &mut impl RegisterIo) -> Result<(), NvStatus> {
        self.enabled = false;
        self.clear_pending_replay_start();
        self.clear_pending_cancel();
        match self.regs {
            RingRegs::Gv100 => disable_replayable_fault_buffer(io),
            RingRegs::Vf => Ok(()),
        }
    }

    /// Checks whether replayable faults are pending (`uvm_parent_gpu_replayable_faults_pending`,
    /// `uvm_gpu_replayable_faults.c:318-342`):
    /// 0. Retained unreplayed/uncancelled work from a prior replay timeout
    /// 1. Fast path 1: `cached_get != cached_put`
    /// 2. Fast path 2: `VALID` bit set on `ring[cached_get]`
    /// 3. Slow path: read hardware `PUT(1)` over BAR0 and update `cached_put`.
    pub fn has_pending_faults(
        &mut self,
        io: &mut impl RegisterIo,
        ring: &[[u32; 8]],
    ) -> Result<bool, NvStatus> {
        if !self.enabled || self.max_entries == 0 || (self.max_entries as usize) > ring.len() {
            return Ok(false);
        }
        if self.pending_replay_start || self.pending_cancel_global {
            return Ok(true);
        }
        if self.cached_get != self.cached_put {
            return Ok(true);
        }
        let idx = self.cached_get as usize;
        if idx < ring.len() && FaultPacket::is_valid_raw(&ring[idx]) {
            return Ok(true);
        }
        let put = read_put_at(io, self.regs.put())?;
        if put.overflow {
            self.overflow_count = self.overflow_count.saturating_add(1);
        }
        self.cached_put = put.index % self.max_entries;
        Ok(self.cached_get != self.cached_put)
    }

    /// Fetches up to `out_batch.len()` coalesced faults (or at most `max_raw` raw entries)
    /// from the hardware ring, clears each entry's `VALID` bit, coalesces duplicates on
    /// `(inst_ptr, page_va)` keeping the most intrusive access type, and updates hardware `GET(1)`.
    pub fn fetch_and_coalesce(
        &mut self,
        io: &mut impl RegisterIo,
        ring: &mut [[u32; 8]],
        out_batch: &mut [CoalescedFault],
        max_raw: u32,
    ) -> Result<FetchSummary, NvStatus> {
        if !self.enabled
            || self.max_entries == 0
            || (self.max_entries as usize) > ring.len()
            || out_batch.is_empty()
        {
            return Ok(FetchSummary {
                raw_fetched: 0,
                coalesced_count: 0,
                overflow_seen: false,
                getptr_corrupted_seen: false,
            });
        }

        let mut overflow_seen = false;
        let mut getptr_corrupted_seen = false;

        if self.cached_get == self.cached_put {
            let put = read_put_at(io, self.regs.put())?;
            overflow_seen = put.overflow;
            getptr_corrupted_seen = put.getptr_corrupted;
            if overflow_seen {
                self.overflow_count = self.overflow_count.saturating_add(1);
            }
            self.cached_put = put.index % self.max_entries;
        }

        let mut get = self.cached_get;
        let put = self.cached_put;
        let mut raw_fetched = 0u32;
        let mut coalesced_count = 0usize;

        while get != put && raw_fetched < max_raw {
            let slot = &mut ring[get as usize];
            if !FaultPacket::is_valid_raw(slot) {
                // Hardware may still be completing the PCIe write for this slot.
                // Match `FAULT_FETCH_MODE_BATCH_READY`: stop and service what we have.
                break;
            }
            let pkt = FaultPacket::decode(slot);
            FaultPacket::clear_valid_raw(slot);

            let candidate = CoalescedFault::from_packet(&pkt);
            let mut merged = false;
            if !candidate.is_fatal {
                for existing in out_batch[..coalesced_count].iter_mut() {
                    if (existing.page_va == candidate.page_va)
                        & (existing.inst_ptr == candidate.inst_ptr)
                        & !existing.is_fatal
                    {
                        existing.access_type_mask |= candidate.access_type_mask;
                        existing.num_instances = existing.num_instances.saturating_add(1);
                        if access_intrusiveness(candidate.access_type)
                            > access_intrusiveness(existing.access_type)
                        {
                            existing.access_type = candidate.access_type;
                        }
                        merged = true;
                        break;
                    }
                }
            }

            if !merged {
                if coalesced_count >= out_batch.len() {
                    // Restore VALID bit is not possible cleanly; instead we check capacity
                    // before consuming if out_batch is full — wait: check before decoding below.
                    break;
                }
                out_batch[coalesced_count] = candidate;
                coalesced_count += 1;
            }

            raw_fetched += 1;
            get += 1;
            if get >= self.max_entries {
                get = 0;
            }

            // If `out_batch` is now completely full, stop fetching so the next entry
            // stays unread with its VALID bit intact for the next pass.
            if coalesced_count == out_batch.len() {
                break;
            }
        }

        if raw_fetched > 0 || overflow_seen || getptr_corrupted_seen {
            self.cached_get = get;
            write_get_at(io, self.regs.get(), get, true)?;
        }

        self.total_fetched = self.total_fetched.saturating_add(u64::from(raw_fetched));
        self.total_coalesced = self.total_coalesced.saturating_add(coalesced_count as u64);

        Ok(FetchSummary {
            raw_fetched,
            coalesced_count,
            overflow_seen,
            getptr_corrupted_seen,
        })
    }

    /// End-to-end fault service pass:
    /// 1. Fetches & coalesces a batch of replayable faults from the hardware ring.
    /// 2. Maps each serviceable faulting page via `mapper`.
    /// 3. Flushes the GPU TLB and issues `REPLAY_START` (`0x100cbc`) — or
    ///    `REPLAY_CANCEL_GLOBAL` if any unserviceable/fatal fault must be cancelled.
    pub fn service_batch(
        &mut self,
        io: &mut impl RegisterIo,
        ring: &mut [[u32; 8]],
        scratch: &mut [CoalescedFault],
        mapper: &mut impl FaultPageMapper,
    ) -> Result<ServiceSummary, NvStatus> {
        if self.held_batch.is_some() {
            // the deferred faults of the last batch are not serviced yet: fetching now would
            // replay or cancel around them
            return Ok(ServiceSummary {
                raw_fetched: 0,
                coalesced_count: 0,
                pages_mapped: 0,
                already_mapped: 0,
                cancelled: 0,
                deferred: 0,
                replay_issued: ReplayType::None,
                first_cancelled: None,
            });
        }
        let max_raw = if self.batch_flush() {
            super::r620_faults::MAX_BATCH as u32
        } else {
            (scratch.len() as u32).saturating_mul(8).max(16)
        };
        let fetched = self.fetch_and_coalesce(io, ring, scratch, max_raw)?;
        if fetched.raw_fetched == 0 {
            let (replay_issued, cancelled, first_cancelled) =
                if self.pending_replay_start || self.pending_cancel_global {
                    self.flush_pending_replays(io)?
                } else {
                    (ReplayType::None, 0, None)
                };
            return Ok(ServiceSummary {
                raw_fetched: 0,
                coalesced_count: 0,
                pages_mapped: 0,
                already_mapped: 0,
                cancelled,
                deferred: 0,
                replay_issued,
                first_cancelled,
            });
        }

        let duplicates = fetched
            .raw_fetched
            .saturating_sub(fetched.coalesced_count as u32);
        let mut tally = BatchTally {
            flush_update_put: u64::from(duplicates) * 100
                > u64::from(fetched.raw_fetched)
                    * u64::from(super::r620_service::REPLAY_UPDATE_PUT_RATIO),
            ..BatchTally::default()
        };
        for fault in &scratch[..fetched.coalesced_count] {
            let result = if fault.is_fatal {
                FaultMapResult::Cancel
            } else {
                mapper.map_fault_page(fault)
            };
            tally.add(fault, result);
        }

        self.total_pages_mapped = self
            .total_pages_mapped
            .saturating_add(u64::from(tally.pages_mapped));

        // a held batch reports its cancels when they are issued (`complete_deferred`)
        let (replay_issued, cancelled, first_cancelled) = if tally.deferred > 0 {
            self.held_batch = Some(tally);
            (ReplayType::None, 0, None)
        } else {
            self.finish_batch(io, ring, &tally)?
        };

        Ok(ServiceSummary {
            raw_fetched: fetched.raw_fetched,
            coalesced_count: fetched.coalesced_count as u32,
            pages_mapped: tally.pages_mapped,
            already_mapped: tally.already_mapped,
            cancelled,
            deferred: tally.deferred,
            replay_issued,
            first_cancelled,
        })
    }

    /// The deferred faults of the held batch were serviced: `resolved` counts their results
    /// ([`FaultMapResult::Defer`] is not one). The batch then replays or cancels as a whole.
    /// Nothing happens without a held batch.
    pub fn complete_deferred(
        &mut self,
        io: &mut impl RegisterIo,
        ring: &mut [[u32; 8]],
        resolved: &BatchTally,
    ) -> Result<(ReplayType, u32, Option<CoalescedFault>), NvStatus> {
        let Some(mut tally) = self.held_batch.take() else {
            return Ok((ReplayType::None, 0, None));
        };
        tally.merge(resolved);
        self.total_pages_mapped = self
            .total_pages_mapped
            .saturating_add(u64::from(resolved.pages_mapped));
        self.finish_batch(io, ring, &tally)
    }

    /// Records the batch's replay/cancel work, then issues it. With [`Self::batch_flush`] a
    /// batch without cancels first flushes the buffer, as stock's `BATCH_FLUSH` policy does before
    /// its replay (a batch with a fatal fault goes to the cancel path there, :2964-2976).
    fn finish_batch(
        &mut self,
        io: &mut impl RegisterIo,
        ring: &mut [[u32; 8]],
        tally: &BatchTally,
    ) -> Result<(ReplayType, u32, Option<CoalescedFault>), NvStatus> {
        if self.batch_flush() && tally.cancelled == 0 {
            self.flush_entries(io, ring, tally.flush_update_put)?;
        }
        // Record required MMU replay/cancel work BEFORE issuing hardware writes so a
        // FIFO, ACK, or FB-flush timeout retains the unfinished replay/cancel steps for
        // retry on the next pass (preserving partial progress when Start succeeds and a
        // follow-up CancelGlobal times out).
        if tally.cancelled > 0 {
            self.pending_cancel_global = true;
            self.pending_cancel_count = self.pending_cancel_count.saturating_add(tally.cancelled);
            if self.pending_first_cancelled.is_none() {
                self.pending_first_cancelled = tally.first_cancelled;
            }
        }
        if !(tally.cancelled > 0 && tally.pages_mapped == 0 && tally.already_mapped == 0) {
            self.pending_replay_start = true;
            let target_pdb = if tally.multi_pdb {
                None
            } else {
                tally.single_pdb
            };
            self.record_pending_replay_pdb(target_pdb, tally.multi_pdb);
        }
        self.flush_pending_replays(io)
    }
}

impl ReplayableFaultRing {
    /// `fault_buffer_flush_locked`'s walk (uvm_gpu_replayable_faults.c:600-658) through
    /// [`r620_faults::Ring::flush`](super::r620_faults::Ring::flush): PUT read again when
    /// `update_put`, every entry up to it marked invalid, GET written. The replay follows in
    /// [`Self::finish_batch`]. An entry that does not become valid within the bounded wait ends the
    /// walk there (the stock loop waits for it); the next batch fetches it.
    fn flush_entries(
        &mut self,
        io: &mut impl RegisterIo,
        ring: &mut [[u32; 8]],
        update_put: bool,
    ) -> Result<(), NvStatus> {
        if self.max_entries == 0 || (self.max_entries as usize) > ring.len() {
            return Ok(());
        }
        let mut walk = super::r620_faults::Ring {
            cached_get: self.cached_get,
            cached_put: self.cached_put,
            ..super::r620_faults::Ring::new(self.max_entries)
        };
        let mut hw = FlushHw {
            io,
            regs: self.regs,
            ring,
            waits: 0,
            error: None,
        };
        walk.flush(&mut hw, update_put);
        self.cached_get = walk.cached_get;
        self.cached_put = walk.cached_put;
        self.overflow_count = self
            .overflow_count
            .saturating_add(u64::from(walk.overflow_seen));
        hw.error.map_or(Ok(()), Err)
    }
}

/// How often [`FlushHw::relax`] reads PUT while an entry's VALID bit is not set yet.
const FLUSH_WAIT_READS: u32 = 1000;

/// A [`ReplayableFaultRing`]'s buffer and registers as [`r620_faults::FaultHw`] for its flush. A
/// register error ends the walk: reads answer an out-of-range index (the cached one is kept) and
/// the first error is returned.
///
/// [`r620_faults::FaultHw`]: super::r620_faults::FaultHw
struct FlushHw<'a, R: RegisterIo> {
    io: &'a mut R,
    regs: RingRegs,
    ring: &'a mut [[u32; 8]],
    waits: u32,
    error: Option<NvStatus>,
}

impl<R: RegisterIo> FlushHw<'_, R> {
    fn read(&mut self, reg: u32) -> u32 {
        match self.io.read32(reg) {
            Ok(v) => v,
            Err(e) => {
                self.error.get_or_insert(e);
                PTR_MASK
            }
        }
    }
}

impl<R: RegisterIo> super::r620_faults::FaultHw for FlushHw<'_, R> {
    fn read_put(&mut self) -> u32 {
        let reg = self.regs.put();
        self.read(reg)
    }
    fn read_get(&mut self) -> u32 {
        let reg = self.regs.get();
        self.read(reg)
    }
    fn write_get(&mut self, raw: u32) {
        if let Err(e) = self.io.write32(self.regs.get(), raw) {
            self.error.get_or_insert(e);
        }
    }
    fn entry_is_valid(&mut self, index: u32) -> bool {
        self.error.is_none() && FaultPacket::is_valid_raw(&self.ring[index as usize])
    }
    fn read_entry(&mut self, index: u32) -> [u32; 8] {
        self.ring[index as usize]
    }
    fn clear_valid(&mut self, index: u32) {
        FaultPacket::clear_valid_raw(&mut self.ring[index as usize]);
    }
    fn relax(&mut self) -> bool {
        // a register read as the pause, and the entry read again after it
        core::sync::atomic::compiler_fence(core::sync::atomic::Ordering::SeqCst);
        let reg = self.regs.put();
        let _ = self.read(reg);
        self.waits += 1;
        self.error.is_none() && self.waits < FLUSH_WAIT_READS
    }
}

/// Targeted per-channel RC fault cancel matching 580.178.04 `_nv040663rm`:
/// writes `NV_PFB_PRI_MMU_INVALIDATE_PDB` (`0x100cb8`) + `UPPER_PDB` (`0x100cec`) for the
/// faulting channel's instance block / PDB, then writes `NV_PFB_PRI_MMU_INVALIDATE` (`0x100cbc`)
/// with `REPLAY_CANCEL_TARGETED` (`3 << 3`) and `ALL_VA = 0` (bit 1 cleared) and polls
/// `NV_PFB_PRI_MMU_CTRL` (`0x100c80`) bit 15 (`0x8000`) until complete.
pub fn issue_mmu_cancel_targeted<R: RegisterIo>(
    io: &mut R,
    pdb_phys: u64,
    in_sysmem: bool,
) -> Result<(), NvStatus> {
    let aperture_bit: u32 = if in_sysmem { 1 << 1 } else { 0 };
    let lo = ((pdb_phys >> 12) as u32) << 4 | aperture_bit;
    let hi = (pdb_phys >> 40) as u32;
    io.write32(0x0010_0cb8, lo)?;
    io.write32(0x0010_0cec, hi)?;
    // ALL_PDB=0, ALL_VA=0 (targeted), REPLAY_CANCEL_TARGETED (3 << 3), TRIGGER (1 << 31).
    let trigger: u32 = (1 << 31) | (3 << 3) | (1 << 6) | (1 << 7);
    io.write32(0x0010_0cbc, trigger)?;
    for _ in 0..100_000 {
        if (io.read32(0x0010_0c80)? & 0x8000) != 0 {
            return Ok(());
        }
    }
    Err(NvStatus(0x65)) // NV_ERR_TIMEOUT
}

/// Non-replayable MMU fault queue 0 BAR0 registers (`NV_PFB_PRI_MMU_FAULT_BUFFER_*(0)`,
/// `hwref/volta/gv100/dev_fb.h:29-65`: `0x100e24..0x100e34`).
pub const NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_LO: u32 = 0x0010_0e24;
pub const NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_HI: u32 = 0x0010_0e28;
pub const NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_GET: u32 = 0x0010_0e2c;
pub const NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_PUT: u32 = 0x0010_0e30;
pub const NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_SIZE: u32 = 0x0010_0e34;

/// `NV_PFAULT_FAULT_TYPE_POISONED` (`0x0e`, `hwref/{volta,turing,ampere,hopper}/dev_fault.h`)
/// — ECC poison consumption fault.
pub const FAULT_TYPE_POISONED: u8 = 0x0e;

/// Summary of draining non-replayable fault queue 0 (`0x100e24..0x100e34`) and classifying
/// ECC poison faults through `EccPoisonController` (Xid 94 contained vs Xid 95 uncontained).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct NonReplayableDrainSummary {
    pub drained: u32,
    pub poison_contained_xid94: u32,
    pub poison_uncontained_xid95: u32,
}

/// Drains pending entries from non-replayable fault queue 0 (`0x100e2c`/`0x100e30`) and
/// feeds any `FAULT_TYPE_POISONED` (`0x0e`) packets into `poison` for Xid 94/95 containment.
pub fn drain_non_replayable_fault_queue<R: RegisterIo>(
    io: &mut R,
    ring_bytes: &[u8],
    ring_entries: u32,
    poison: &mut crate::gpu::ecc_poison::EccPoisonController,
) -> Result<NonReplayableDrainSummary, NvStatus> {
    use crate::gpu::ecc_poison::{ContainmentVerdict, PoisonSource};
    if ring_entries == 0 || ring_bytes.len() < (ring_entries as usize) * 32 {
        return Err(NvStatus(0x1f));
    }
    let mut get = io.read32(NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_GET)? & 0x000f_ffff;
    let put = io.read32(NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_PUT)? & 0x000f_ffff;
    let mut summary = NonReplayableDrainSummary {
        drained: 0,
        poison_contained_xid94: 0,
        poison_uncontained_xid95: 0,
    };
    while get != put && summary.drained < ring_entries {
        let idx = (get % ring_entries) as usize;
        let off = idx * 32;
        let w0 = u32::from_le_bytes([
            ring_bytes[off],
            ring_bytes[off + 1],
            ring_bytes[off + 2],
            ring_bytes[off + 3],
        ]);
        let w2 = u32::from_le_bytes([
            ring_bytes[off + 8],
            ring_bytes[off + 9],
            ring_bytes[off + 10],
            ring_bytes[off + 11],
        ]);
        let w3 = u32::from_le_bytes([
            ring_bytes[off + 12],
            ring_bytes[off + 13],
            ring_bytes[off + 14],
            ring_bytes[off + 15],
        ]);
        let w7 = u32::from_le_bytes([
            ring_bytes[off + 28],
            ring_bytes[off + 29],
            ring_bytes[off + 30],
            ring_bytes[off + 31],
        ]);
        let fault_type = (w7 & 0x1f) as u8;
        if fault_type == FAULT_TYPE_POISONED {
            let addr = ((u64::from(w3) << 32) | u64::from(w2)) & !0xfff;
            let chid_hint = (w0 >> 12) & 0xfff;
            match poison.handle_poison_event(PoisonSource::FbDram, Some(chid_hint), addr) {
                ContainmentVerdict::ContainedXid94 { .. } => {
                    summary.poison_contained_xid94 += 1;
                }
                ContainmentVerdict::UncontainedXid95 { .. } => {
                    summary.poison_uncontained_xid95 += 1;
                }
            }
        }
        get = (get + 1) % ring_entries;
        summary.drained += 1;
    }
    if summary.drained > 0 {
        io.write32(NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_GET, get)?;
    }
    Ok(summary)
}

#[cfg(test)]
mod tests {
    extern crate std;
    use super::*;
    use std::vec::Vec;

    struct MockGpu {
        writes: Vec<(u32, u32)>,
        put: u32,
        get: u32,
        size: u32,
        inv_status: u32,
        fb_flush: u32,
    }

    impl MockGpu {
        fn new() -> Self {
            Self {
                writes: Vec::new(),
                put: 0,
                get: 0,
                size: 0,
                inv_status: 0x0020_8001, // FIFO space + ACK ready
                fb_flush: 0,
            }
        }
    }

    impl RegisterIo for MockGpu {
        fn read32(&mut self, offset: u32) -> Result<u32, NvStatus> {
            Ok(match offset {
                FAULT_BUFFER_GET => self.get,
                FAULT_BUFFER_PUT => self.put,
                FAULT_BUFFER_SIZE => self.size,
                MMU_INVALIDATE_STATUS => self.inv_status,
                FB_FLUSH_REG => self.fb_flush,
                _ => 0,
            })
        }

        fn write32(&mut self, offset: u32, value: u32) -> Result<(), NvStatus> {
            self.writes.push((offset, value));
            match offset {
                FAULT_BUFFER_GET => {
                    self.get = value & PTR_MASK;
                    if (value & GET_OVERFLOW_CLEAR) != 0 {
                        self.put &= !PUT_OVERFLOW;
                    }
                    if (value & GET_GETPTR_CORRUPTED_CLEAR) != 0 {
                        self.put &= !PUT_GETPTR_CORRUPTED;
                    }
                }
                FAULT_BUFFER_SIZE => self.size = value,
                _ => {}
            }
            Ok(())
        }
    }

    fn make_pkt(
        inst_ptr: u64,
        fault_addr: u64,
        fault_type: u8,
        raw_access: u8,
        valid: bool,
    ) -> [u32; 8] {
        let mut w = [0u32; 8];
        w[0] = (inst_ptr as u32) & !0xfff;
        w[1] = (inst_ptr >> 32) as u32;
        w[2] = (fault_addr as u32) & !0xfff;
        w[3] = (fault_addr >> 32) as u32;
        w[4] = 0x1111_2222;
        w[5] = 0x0000_0001;
        w[6] = 0; // Volta GR subcontext 0
        w[7] = u32::from(fault_type & 0x1f)
            | (1 << 7) // replayable
            | (u32::from(raw_access & 0xf) << 16)
            | (1 << 30) // replayable_en
            | (if valid { 1 << 31 } else { 0 });
        w
    }

    #[test]
    fn encode_invalidate_matches_gv100_hwref() {
        // Normal TLB flush: TRIGGER | ALL_VA | ALL_PDB | SYS_MEMBAR | ACK_GLOBALLY
        assert_eq!(
            encode_mmu_invalidate(true, true, ReplayType::None, true, true),
            0x8000_00c3
        );
        // REPLAY_START: 1 << 3 = 0x08
        assert_eq!(
            encode_mmu_invalidate(true, true, ReplayType::Start, true, true),
            0x8000_00cb
        );
        // REPLAY_START_ACK_ALL: 2 << 3 = 0x10
        assert_eq!(
            encode_mmu_invalidate(true, true, ReplayType::StartAckAll, true, true),
            0x8000_00d3
        );
        // REPLAY_CANCEL_GLOBAL: 4 << 3 = 0x20
        assert_eq!(
            encode_mmu_invalidate(true, true, ReplayType::CancelGlobal, true, true),
            0x8000_00e3
        );
        // Per-PDB REPLAY_START (ALL_PDB = false)
        assert_eq!(
            encode_mmu_invalidate(true, false, ReplayType::Start, true, true),
            0x8000_00c9
        );
    }

    #[test]
    fn enable_and_disable_program_exact_gv100_registers() {
        let mut gpu = MockGpu::new();
        let mut ring = ReplayableFaultRing::new();

        // Reject unaligned physical address or zero entries.
        assert_eq!(
            ring.enable(&mut gpu, 0x1234_5001, 128, true),
            Err(NvStatus::INVALID_ARGUMENT)
        );
        assert_eq!(
            ring.enable(&mut gpu, 0x1234_5000, 0, true),
            Err(NvStatus::INVALID_ARGUMENT)
        );

        let rb = ring
            .enable(&mut gpu, 0x0000_0001_2345_6000, 128, true)
            .unwrap();
        assert_eq!(rb, 128 | SIZE_OVERFLOW_INTR_ENABLE | SIZE_ENABLE);
        assert!(ring.enabled);
        assert_eq!(ring.max_entries, 128);
        assert_eq!(
            gpu.writes,
            std::vec![
                (FAULT_BUFFER_SIZE, 0),
                (FAULT_BUFFER_LO, 0x2345_600d),
                (FAULT_BUFFER_HI, 0x0000_0001),
                (FAULT_BUFFER_GET, 0),
                (
                    FAULT_BUFFER_GET,
                    GET_GETPTR_CORRUPTED_CLEAR | GET_OVERFLOW_CLEAR
                ),
                (
                    FAULT_BUFFER_SIZE,
                    128 | SIZE_OVERFLOW_INTR_ENABLE | SIZE_ENABLE
                ),
                (HUB_INTR_EN_SET, HUB_INTR_REPLAYABLE),
            ]
        );

        gpu.writes.clear();
        ring.disable(&mut gpu).unwrap();
        assert!(!ring.enabled);
        assert_eq!(
            gpu.writes,
            std::vec![
                (HUB_INTR_EN_CLEAR, HUB_INTR_REPLAYABLE),
                (FAULT_BUFFER_SIZE, 0),
            ]
        );
    }

    #[test]
    fn ring_wraparound_valid_clear_and_coalescing() {
        let mut gpu = MockGpu::new();
        let mut ring_state = ReplayableFaultRing::new();
        ring_state.enable(&mut gpu, 0x4000_0000, 4, false).unwrap();
        // Start near end of 4-entry ring so wraparound is exercised: get=3, put=2 (3 entries: 3, 0, 1)
        ring_state.cached_get = 3;
        ring_state.cached_put = 3;
        gpu.put = 2 | PUT_OVERFLOW;

        let mut buf = [[0u32; 8]; 4];
        // Slot 3: read fault on (inst=0x7_fdf0_0000, va=0x7f00_0000_1000)
        buf[3] = make_pkt(0x7_fdf0_0000, 0x7f00_0000_1000, 2, 0x0, true);
        // Slot 0: atomic strong fault on SAME (inst, va) -> should coalesce & upgrade access_type!
        buf[0] = make_pkt(0x7_fdf0_0000, 0x7f00_0000_1000, 2, 0x2, true);
        // Slot 1: write fault on DIFFERENT page va=0x7f00_0000_2000 -> distinct coalesced entry
        buf[1] = make_pkt(0x7_fdf0_0000, 0x7f00_0000_2000, 2, 0x1, true);

        assert!(ring_state.has_pending_faults(&mut gpu, &buf).unwrap());
        gpu.writes.clear();

        let mut batch = [CoalescedFault::empty(); 8];
        let summary = ring_state
            .fetch_and_coalesce(&mut gpu, &mut buf, &mut batch, 16)
            .unwrap();
        assert_eq!(summary.raw_fetched, 3);
        assert_eq!(summary.coalesced_count, 2);
        assert_eq!(ring_state.cached_get, 2);
        // All consumed entries must have VALID cleared.
        assert!(!FaultPacket::is_valid_raw(&buf[3]));
        assert!(!FaultPacket::is_valid_raw(&buf[0]));
        assert!(!FaultPacket::is_valid_raw(&buf[1]));

        // First coalesced entry upgraded from Read -> AtomicStrong with both bits in mask.
        assert_eq!(batch[0].page_va, 0x7f00_0000_1000);
        assert_eq!(batch[0].access_type, AccessType::AtomicStrong);
        assert_eq!(batch[0].num_instances, 2);
        assert_eq!(
            batch[0].access_type_mask,
            access_type_mask_bit(AccessType::Read) | access_type_mask_bit(AccessType::AtomicStrong)
        );
        assert_eq!(batch[1].page_va, 0x7f00_0000_2000);
        assert_eq!(batch[1].access_type, AccessType::Write);
        assert_eq!(batch[1].num_instances, 1);

        // Two-step GET write: index=2 first, then index=2 | CORRUPT_CLEAR | OVERFLOW_CLEAR.
        assert_eq!(
            gpu.writes,
            std::vec![
                (FAULT_BUFFER_GET, 2),
                (
                    FAULT_BUFFER_GET,
                    2 | GET_GETPTR_CORRUPTED_CLEAR | GET_OVERFLOW_CLEAR
                ),
            ]
        );
        assert_eq!(gpu.put & PUT_OVERFLOW, 0);
    }

    #[test]
    fn fault_coalescing_requires_both_keys_and_excludes_fatal_entries() {
        let mut gpu = MockGpu::new();
        let mut state = ReplayableFaultRing::new();
        state.enabled = true;
        state.max_entries = 16;
        state.cached_put = 8;
        let mut ring = [[0; 8]; 16];
        let inst = 0x100000;
        let va = 0x200000;
        ring[0] = make_pkt(inst, va, 1, 0, true);
        ring[1] = make_pkt(inst, va, 2, 0, true);
        ring[2] = make_pkt(inst + 4096, va, 2, 1, true);
        ring[3] = make_pkt(inst, va + 4096, 2, 1, true);
        ring[4] = make_pkt(inst, va, 2, 2, true);
        ring[5] = make_pkt(inst, va, 1, 0, true);
        ring[6] = make_pkt(inst + 4096, va, 2, 0, true);
        ring[7] = make_pkt(inst, va + 4096, 2, 0, true);
        let mut batch = [CoalescedFault::empty(); 8];
        let summary = state
            .fetch_and_coalesce(&mut gpu, &mut ring, &mut batch, 16)
            .unwrap();
        assert_eq!(summary.raw_fetched, 8);
        assert_eq!(summary.coalesced_count, 5);
        assert_eq!(state.cached_get, 8);
        assert_eq!(
            batch[..5]
                .iter()
                .map(|f| (f.inst_ptr, f.page_va, f.is_fatal, f.num_instances))
                .collect::<Vec<_>>(),
            std::vec![
                (inst, va, true, 1),
                (inst, va, false, 2),
                (inst + 4096, va, false, 2),
                (inst, va + 4096, false, 2),
                (inst, va, true, 1)
            ]
        );
        assert_eq!(batch[1].access_type, AccessType::AtomicStrong);
        assert!(ring[..8].iter().all(|p| !FaultPacket::is_valid_raw(p)));
    }

    #[test]
    fn service_batch_maps_page_flushes_tlb_and_issues_replay_start() {
        struct TestMapper {
            mapped_vas: Vec<u64>,
        }
        impl FaultPageMapper for TestMapper {
            fn map_fault_page(&mut self, fault: &CoalescedFault) -> FaultMapResult {
                if fault.page_va == 0x7f00_0001_0000 {
                    self.mapped_vas.push(fault.page_va);
                    FaultMapResult::Mapped {
                        pdb_phys: 0x0000_0001_a000_0000,
                    }
                } else {
                    FaultMapResult::Cancel
                }
            }
        }

        let mut gpu = MockGpu::new();
        let mut ring_state = ReplayableFaultRing::new();
        ring_state.enable(&mut gpu, 0x5000_0000, 8, false).unwrap();
        let mut buf = [[0u32; 8]; 8];
        buf[0] = make_pkt(0x7_fdf0_1000, 0x7f00_0001_0000, 2, 0x1, true);
        buf[1] = make_pkt(0x7_fdf0_1000, 0x7f00_0001_0000, 2, 0x1, true);
        gpu.put = 2;
        gpu.writes.clear();

        let mut scratch = [CoalescedFault::empty(); 8];
        let mut mapper = TestMapper {
            mapped_vas: Vec::new(),
        };
        let out = ring_state
            .service_batch(&mut gpu, &mut buf, &mut scratch, &mut mapper)
            .unwrap();
        assert_eq!(out.raw_fetched, 2);
        assert_eq!(out.coalesced_count, 1);
        assert_eq!(out.pages_mapped, 1);
        assert_eq!(out.cancelled, 0);
        assert_eq!(out.replay_issued, ReplayType::Start);
        assert_eq!(mapper.mapped_vas, std::vec![0x7f00_0001_0000]);

        // Verify exact PDB + REPLAY_START (0x8000_00c9 for per-PDB) + FB flush sequence.
        assert!(gpu.writes.contains(&(MMU_INVALIDATE, 0x8000_00c9)));
        assert!(gpu.writes.contains(&(FB_FLUSH_REG, 1)));
    }

    /// On the GSP-owned ring ([`ReplayableFaultRing::batch_flush`]) the entries a batch left in the
    /// buffer are discarded before its replay (stock's `BATCH_FLUSH` policy,
    /// `fault_buffer_flush_locked`); on the GV100 ring they stay for the next batch.
    #[test]
    fn batch_flush_discards_what_the_batch_left_before_the_replay() {
        struct MapAll;
        impl FaultPageMapper for MapAll {
            fn map_fault_page(&mut self, _: &CoalescedFault) -> FaultMapResult {
                FaultMapResult::Mapped {
                    pdb_phys: 0x1_0000_0000,
                }
            }
        }
        fn five_faults() -> [[u32; 8]; 8] {
            let mut buf = [[0u32; 8]; 8];
            for (i, entry) in buf[..5].iter_mut().enumerate() {
                *entry = make_pkt(
                    0x7_fdf0_1000,
                    0x7f00_0000_0000 + ((i as u64 + 1) << 16),
                    2,
                    0x1,
                    true,
                );
            }
            buf
        }
        fn left(buf: &[[u32; 8]; 8]) -> usize {
            buf[2..5]
                .iter()
                .filter(|e| FaultPacket::is_valid_raw(e))
                .count()
        }
        // a scratch of two: each batch ends after two distinct faults
        let mut scratch = [CoalescedFault::empty(); 2];

        let mut io = MockVf {
            writes: Vec::new(),
            get: 0,
            put: 0,
            invalidate: 0,
        };
        let mut ring = ReplayableFaultRing::new();
        ring.attach_gsp_owned(&mut io, RingRegs::Vf, 8).unwrap();
        assert!(ring.batch_flush());
        let mut buf = five_faults();
        io.put = 5;
        let out = ring
            .service_batch(&mut io, &mut buf, &mut scratch, &mut MapAll)
            .unwrap();
        assert_eq!((out.raw_fetched, out.replay_issued), (2, ReplayType::Start));
        assert_eq!((left(&buf), ring.cached_get), (0, 5));
        assert_eq!(
            io.writes,
            [
                (0x00b8_3028, 2),
                (
                    0x00b8_3028,
                    2 | GET_GETPTR_CORRUPTED_CLEAR | GET_OVERFLOW_CLEAR
                ),
                // the flush, then the replay
                (0x00b8_3028, 5),
                (
                    0x00b8_3028,
                    5 | GET_GETPTR_CORRUPTED_CLEAR | GET_OVERFLOW_CLEAR
                ),
                (0x00b8_30b0, 0x8000_00cb),
            ]
        );

        let mut gpu = MockGpu::new();
        let mut ring_state = ReplayableFaultRing::new();
        ring_state.enable(&mut gpu, 0x5000_0000, 8, false).unwrap();
        assert!(!ring_state.batch_flush());
        let mut buf = five_faults();
        gpu.put = 5;
        let out = ring_state
            .service_batch(&mut gpu, &mut buf, &mut scratch, &mut MapAll)
            .unwrap();
        assert_eq!((out.raw_fetched, out.replay_issued), (2, ReplayType::Start));
        assert_eq!((left(&buf), ring_state.cached_get), (3, 2));
    }

    #[test]
    fn a_deferred_fault_holds_the_batch_replay_until_it_completes() {
        struct DeferMapper;
        impl FaultPageMapper for DeferMapper {
            fn map_fault_page(&mut self, fault: &CoalescedFault) -> FaultMapResult {
                if fault.page_va == 0x7f00_0001_0000 {
                    FaultMapResult::Mapped {
                        pdb_phys: 0x0000_0001_a000_0000,
                    }
                } else {
                    FaultMapResult::Defer
                }
            }
        }

        let mut gpu = MockGpu::new();
        let mut ring_state = ReplayableFaultRing::new();
        ring_state.enable(&mut gpu, 0x5000_0000, 8, false).unwrap();
        let mut buf = [[0u32; 8]; 8];
        buf[0] = make_pkt(0x7_fdf0_1000, 0x7f00_0001_0000, 2, 0x1, true);
        buf[1] = make_pkt(0x7_fdf0_1000, 0x7f00_0002_0000, 2, 0x1, true);
        gpu.put = 2;
        gpu.writes.clear();

        let mut scratch = [CoalescedFault::empty(); 8];
        let out = ring_state
            .service_batch(&mut gpu, &mut buf, &mut scratch, &mut DeferMapper)
            .unwrap();
        assert_eq!(out.pages_mapped, 1);
        assert_eq!(out.deferred, 1);
        assert_eq!(out.replay_issued, ReplayType::None);
        assert!(!gpu.writes.iter().any(|&(reg, _)| reg == MMU_INVALIDATE));
        assert!(ring_state.held_batch.is_some());

        // a new fault waits in the buffer while the batch is held
        buf[2] = make_pkt(0x7_fdf0_1000, 0x7f00_0001_0000, 2, 0x1, true);
        gpu.put = 3;
        let held = ring_state
            .service_batch(&mut gpu, &mut buf, &mut scratch, &mut DeferMapper)
            .unwrap();
        assert_eq!(held.raw_fetched, 0);
        assert!(!gpu.writes.iter().any(|&(reg, _)| reg == MMU_INVALIDATE));

        let mut resolved = BatchTally::default();
        resolved.add(
            &scratch[1],
            FaultMapResult::Mapped {
                pdb_phys: 0x0000_0001_a000_0000,
            },
        );
        let (replay, cancelled, _) = ring_state
            .complete_deferred(&mut gpu, &mut buf, &resolved)
            .unwrap();
        assert_eq!(replay, ReplayType::Start);
        assert_eq!(cancelled, 0);
        assert!(ring_state.held_batch.is_none());
        assert!(gpu.writes.contains(&(MMU_INVALIDATE, 0x8000_00c9)));
        assert_eq!(ring_state.total_pages_mapped, 2);
    }

    #[test]
    fn service_batch_cancels_fatal_fault_globally() {
        struct RejectMapper;
        impl FaultPageMapper for RejectMapper {
            fn map_fault_page(&mut self, _fault: &CoalescedFault) -> FaultMapResult {
                FaultMapResult::Cancel
            }
        }

        let mut gpu = MockGpu::new();
        let mut ring_state = ReplayableFaultRing::new();
        ring_state.enable(&mut gpu, 0x5000_0000, 8, false).unwrap();
        let mut buf = [[0u32; 8]; 8];
        // fault_type = 3 (VA_LIMIT_VIOLATION -> fatal)
        buf[0] = make_pkt(0x7_fdf0_1000, 0xdead_beef_0000, 3, 0x0, true);
        gpu.put = 1;
        gpu.writes.clear();

        let mut scratch = [CoalescedFault::empty(); 8];
        let mut mapper = RejectMapper;
        let out = ring_state
            .service_batch(&mut gpu, &mut buf, &mut scratch, &mut mapper)
            .unwrap();
        assert_eq!(out.raw_fetched, 1);
        assert_eq!(out.cancelled, 1);
        assert_eq!(out.replay_issued, ReplayType::CancelGlobal);
        assert!(gpu.writes.contains(&(MMU_INVALIDATE, 0x8000_00e3)));
    }

    #[test]
    fn fault_type_classification_matches_gv100_dev_fault() {
        for ft in [0u8, 2, 6, 7, 15] {
            assert!(!is_fatal_fault_type(ft), "ft={ft} should be serviceable");
        }
        for ft in [1u8, 3, 4, 5, 8, 9, 10, 11, 12, 13, 14] {
            assert!(is_fatal_fault_type(ft), "ft={ft} should be fatal");
        }
    }

    #[test]
    fn fault_buffer_reg_map_matches_nv040800_nv040801_nv040802() {
        let p = FaultBufferRegMap::gp100();
        assert_eq!(p.get, 0x2a7c);
        assert_eq!(p.put, 0x2a80);
        assert_eq!(p.get_hi, 0x2a84);
        assert_eq!(p.replayable_mask, 0x200);
        assert_eq!(p.fault_status, 0x10_0cf8);

        let v0 = FaultBufferRegMap::gv100(0, 0).unwrap();
        assert_eq!(v0.get, 0x10_0e2c);
        assert_eq!(v0.put, 0x10_0e30);
        assert_eq!(v0.replayable_mask, 0);
        let v1 = FaultBufferRegMap::gv100(1, 0).unwrap();
        assert_eq!(v1.get, 0x10_0e40);
        assert_eq!(v1.put, 0x10_0e44);
        assert_eq!(v1.intr_status, 0x10_0a20);
        assert_eq!(v1.intr_en_set, 0x10_0a2c);
        assert_eq!(v1.intr_en_clear, 0x10_0a34);
        assert_eq!(v1.replayable_mask, 0x0800_0000);
        assert_eq!(v1.fault_status, 0x10_0cf8);
        assert_eq!(
            FaultBufferRegMap::gv100(2, 0),
            Err(NvStatus::INVALID_ARGUMENT)
        );

        let h1 = FaultBufferRegMap::gh100(1, 0x00b8_0000, 0x45).unwrap();
        assert_eq!(h1.get, 0x00b8_3028);
        assert_eq!(h1.put, 0x00b8_302c);
        assert_eq!(h1.intr_status, 0x00b8_1008);
        assert_eq!(h1.intr_en_set, 0x00b8_1208);
        assert_eq!(h1.intr_en_clear, 0x00b8_1408);
        assert_eq!(h1.replayable_mask, 1u32 << 5);
        assert_eq!(h1.fault_status, 0x00b8_3070);
        assert_eq!(
            FaultBufferRegMap::gh100(2, 0, 0),
            Err(NvStatus::INVALID_ARGUMENT)
        );
    }

    #[test]
    fn ats_thp_in_place_fault_policy_and_2m_coalescing() {
        // Integrated ZERO_FB GPU (e.g. GB10 / DGX Spark) with CPU residency populates in place.
        assert_eq!(
            select_ats_service_mode(true, true, true),
            AtsServiceMode::PopulateInPlaceThp
        );
        // Access-counter servicing, discrete GPUs, or GPU residency keep migrate_vma path.
        assert_eq!(
            select_ats_service_mode(false, true, true),
            AtsServiceMode::MigratePageable
        );
        assert_eq!(
            select_ats_service_mode(true, false, true),
            AtsServiceMode::MigratePageable
        );
        assert_eq!(
            select_ats_service_mode(true, true, false),
            AtsServiceMode::MigratePageable
        );

        // 2 MiB PMD coalescing checks.
        let base = 0x7f00_0020_0000u64;
        assert_eq!(coalesce_2m_pmd_base(base + 0x123000, base, 512), Some(base));
        assert_eq!(coalesce_2m_pmd_base(base + 0x1000, base, 511), None);
        assert_eq!(coalesce_2m_pmd_base(base + 0x20_0000, base, 512), None);
        assert_eq!(
            coalesce_2m_pmd_base(base + 0x1000, base + 0x1000, 512),
            None
        );
    }

    #[test]
    fn targeted_rc_cancel_and_non_replayable_poison_drain_match_580_rea() {
        struct MapIo(std::collections::BTreeMap<u32, u32>);
        impl RegisterIo for MapIo {
            fn read32(&mut self, offset: u32) -> Result<u32, NvStatus> {
                Ok(*self.0.get(&offset).unwrap_or(&0))
            }
            fn write32(&mut self, offset: u32, value: u32) -> Result<(), NvStatus> {
                self.0.insert(offset, value);
                Ok(())
            }
        }
        let mut io = MapIo(std::collections::BTreeMap::new());
        io.0.insert(0x0010_0c80, 0x8000);
        issue_mmu_cancel_targeted(&mut io, 0x0000_0012_3456_7000, false).unwrap();
        assert_eq!(
            *io.0.get(&0x0010_0cb8).unwrap(),
            ((0x0000_0012_3456_7000u64 >> 12) as u32) << 4
        );
        // Bit 1 (ALL_VA) must be 0 for targeted cancel, REPLAY_CANCEL_TARGETED = 3 << 3.
        let inv = *io.0.get(&0x0010_0cbc).unwrap();
        assert_eq!(inv & (1 << 1), 0);
        assert_eq!((inv >> 3) & 0x7, 3);

        // Drain 1 non-replayable ECC poison packet (NV_PFAULT_FAULT_TYPE_POISONED = 0x0e) -> Xid 94.
        assert_eq!(
            NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_LO + FAULT_BUFFER_STRIDE,
            FAULT_BUFFER_LO
        );
        assert_eq!(
            NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_HI + FAULT_BUFFER_STRIDE,
            FAULT_BUFFER_HI
        );
        assert_eq!(FAULT_TYPE_POISONED, 0x0e);
        let mut ring = [0u8; 64];
        ring[0..4].copy_from_slice(&(5u32 << 12).to_le_bytes()); // chid hint 5
        ring[8..12].copy_from_slice(&0x0002_3000u32.to_le_bytes());
        ring[28..32].copy_from_slice(&(FAULT_TYPE_POISONED as u32).to_le_bytes());
        io.0.insert(NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_GET, 0);
        io.0.insert(NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_PUT, 1);
        let mut poison = crate::gpu::ecc_poison::EccPoisonController::new(true);
        let sum = drain_non_replayable_fault_queue(&mut io, &ring, 2, &mut poison).unwrap();
        assert_eq!(sum.drained, 1);
        assert_eq!(sum.poison_contained_xid94, 1);
        assert_eq!(sum.poison_uncontained_xid95, 0);
        assert_eq!(
            *io.0.get(&NV_PFB_PRI_MMU_NON_REPLAYABLE_FAULT_GET).unwrap(),
            1
        );
    }

    #[test]
    fn issue_mmu_replay_returns_timeout_on_stalled_fifo_ack_or_fb_flush() {
        // 1. FIFO space never becomes available.
        let mut gpu = MockGpu::new();
        gpu.inv_status = 0x0000_8000;
        assert_eq!(
            issue_mmu_replay(&mut gpu, None, ReplayType::Start),
            Err(NvStatus(0x65))
        );

        // 2. Global ACK bit never asserts.
        gpu.inv_status = 0x0020_0000;
        assert_eq!(
            issue_mmu_replay(&mut gpu, None, ReplayType::Start),
            Err(NvStatus(0x65))
        );

        // 3. FB flush never drains.
        gpu.inv_status = 0x0020_8000;
        gpu.fb_flush = 1;
        assert_eq!(
            issue_mmu_replay(&mut gpu, None, ReplayType::Start),
            Err(NvStatus(0x65))
        );
    }

    #[test]
    fn replay_timeout_retains_pending_work_and_preserves_partial_progress() {
        struct MixedMapper;
        impl FaultPageMapper for MixedMapper {
            fn map_fault_page(&mut self, fault: &CoalescedFault) -> FaultMapResult {
                if fault.page_va == 0x7000_0000 {
                    FaultMapResult::Mapped {
                        pdb_phys: 0x0000_0001_0000_0000,
                    }
                } else {
                    FaultMapResult::Cancel
                }
            }
        }

        // Case 1: FIFO timeout before REPLAY_START retains pending_replay_start and retries cleanly.
        let mut gpu = MockGpu::new();
        let mut ring_state = ReplayableFaultRing::new();
        ring_state
            .enable(&mut gpu, 0x0000_0001_2000_0000, 8, true)
            .unwrap();
        let mut ring = [[0u32; 8]; 8];
        let mut scratch = [CoalescedFault::empty(); 8];
        ring[0] = make_pkt(0x10_0000, 0x7000_0000, 2, 0x0, true);
        gpu.put = 1;
        // Stall FIFO space so REPLAY_START times out after GET advanced.
        gpu.inv_status = 0x0000_8000;
        let mut mapper = MixedMapper;
        assert_eq!(
            ring_state.service_batch(&mut gpu, &mut ring, &mut scratch, &mut mapper),
            Err(NvStatus(0x65))
        );
        assert!(ring_state.pending_replay_start);
        assert_eq!(ring_state.total_replays, 0);
        // Even with empty ring (GET == PUT), has_pending_faults must stay true.
        assert_eq!(ring_state.has_pending_faults(&mut gpu, &ring), Ok(true));
        // Once FIFO recovers, next service_batch retries REPLAY_START and clears pending state.
        gpu.inv_status = 0x0020_8000;
        let sum = ring_state
            .service_batch(&mut gpu, &mut ring, &mut scratch, &mut mapper)
            .unwrap();
        assert_eq!(sum.replay_issued, ReplayType::Start);
        assert!(!ring_state.pending_replay_start);
        assert_eq!(ring_state.total_replays, 1);
        assert_eq!(ring_state.has_pending_faults(&mut gpu, &ring), Ok(false));

        // Case 2: Mixed batch where Start succeeds and follow-up CancelGlobal times out:
        // partial progress (Start) is preserved and only CancelGlobal is retried.
        struct FailSecondReplayIo {
            inner: MockGpu,
            triggers_seen: u32,
            fail_second: bool,
        }
        impl RegisterIo for FailSecondReplayIo {
            fn read32(&mut self, offset: u32) -> Result<u32, NvStatus> {
                if offset == MMU_INVALIDATE_STATUS && self.fail_second && self.triggers_seen >= 1 {
                    return Ok(0x0000_8000); // FIFO stalled for second replay
                }
                self.inner.read32(offset)
            }
            fn write32(&mut self, offset: u32, value: u32) -> Result<(), NvStatus> {
                if offset == MMU_INVALIDATE {
                    self.triggers_seen += 1;
                }
                self.inner.write32(offset, value)
            }
        }
        let mut io2 = FailSecondReplayIo {
            inner: MockGpu::new(),
            triggers_seen: 0,
            fail_second: true,
        };
        let mut ring_state2 = ReplayableFaultRing::new();
        ring_state2
            .enable(&mut io2, 0x0000_0001_2000_0000, 8, true)
            .unwrap();
        let mut ring2 = [[0u32; 8]; 8];
        ring2[0] = make_pkt(0x10_0000, 0x7000_0000, 2, 0x0, true); // mapped
        ring2[1] = make_pkt(0x10_0000, 0x8000_0000, 2, 0x0, true); // cancelled
        io2.inner.put = 2;
        assert_eq!(
            ring_state2.service_batch(&mut io2, &mut ring2, &mut scratch, &mut mapper),
            Err(NvStatus(0x65))
        );
        // Start succeeded (total_replays == 1, pending_replay_start == false), only CancelGlobal pending.
        assert_eq!(ring_state2.total_replays, 1);
        assert_eq!(ring_state2.total_cancels, 0);
        assert!(!ring_state2.pending_replay_start);
        assert!(ring_state2.pending_cancel_global);
        assert_eq!(ring_state2.pending_cancel_count, 1);
        assert_eq!(
            ring_state2
                .pending_first_cancelled
                .map(|f| (f.inst_ptr, f.page_va)),
            Some((0x10_0000, 0x8000_0000))
        );
        assert_eq!(ring_state2.has_pending_faults(&mut io2, &ring2), Ok(true));
        // Unblock FIFO -> empty-ring retry issues ONLY CancelGlobal and delivers the retained
        // fatal-fault identity + cancel count so RC recovery can notify the faulting channel.
        io2.fail_second = false;
        let sum2 = ring_state2
            .service_batch(&mut io2, &mut ring2, &mut scratch, &mut mapper)
            .unwrap();
        assert_eq!(sum2.replay_issued, ReplayType::CancelGlobal);
        assert_eq!(sum2.cancelled, 1);
        assert_eq!(
            sum2.first_cancelled.map(|f| (f.inst_ptr, f.page_va)),
            Some((0x10_0000, 0x8000_0000))
        );
        assert_eq!(ring_state2.total_replays, 1);
        assert_eq!(ring_state2.total_cancels, 1);
        assert_eq!(io2.triggers_seen, 2);
        assert!(!ring_state2.pending_cancel_global);
        assert_eq!(ring_state2.pending_cancel_count, 0);
        assert!(ring_state2.pending_first_cancelled.is_none());
        assert_eq!(ring_state2.has_pending_faults(&mut io2, &ring2), Ok(false));
    }

    /// The VF window of a GPU run by GSP-RM: `GET`/`PUT(1)` and `PRIV_MMU_INVALIDATE` at `0xB80000 + ...`.
    struct MockVf {
        writes: Vec<(u32, u32)>,
        get: u32,
        put: u32,
        invalidate: u32,
    }

    const VF: u32 = 0x00b8_0000;

    impl RegisterIo for MockVf {
        fn read32(&mut self, offset: u32) -> Result<u32, NvStatus> {
            Ok(match offset {
                0x00b8_3028 => self.get,
                0x00b8_302c => self.put,
                0x00b8_30b0 => self.invalidate,
                _ => 0xdead_beef,
            })
        }

        fn write32(&mut self, offset: u32, value: u32) -> Result<(), NvStatus> {
            self.writes.push((offset, value));
            match offset {
                0x00b8_3028 => {
                    self.get = value & PTR_MASK;
                    if (value & GET_OVERFLOW_CLEAR) != 0 {
                        self.put &= !PUT_OVERFLOW;
                    }
                }
                // the command completes at once: TRIGGER reads back clear
                0x00b8_30b0 => self.invalidate = value & !VF_MMU_INVALIDATE_TRIGGER,
                _ => {}
            }
            Ok(())
        }
    }

    #[test]
    fn vf_ring_registers_match_dev_vm() {
        let regs = RingRegs::Vf;
        assert_eq!(regs.get(), 0x00b8_3028);
        assert_eq!(regs.put(), 0x00b8_302c);
        assert_eq!(RingRegs::Gv100.get(), FAULT_BUFFER_GET);
        assert_eq!(RingRegs::Gv100.put(), FAULT_BUFFER_PUT);
        // the same registers `FaultBufferRegMap::gh100` names for buffer 1
        let map = FaultBufferRegMap::gh100(1, VF, 0).unwrap();
        assert_eq!((map.get, map.put), (regs.get(), regs.put()));
    }

    #[test]
    fn gsp_owned_ring_services_through_vf_window_only() {
        struct OneMapper;
        impl FaultPageMapper for OneMapper {
            fn map_fault_page(&mut self, _fault: &CoalescedFault) -> FaultMapResult {
                FaultMapResult::Mapped {
                    pdb_phys: 0x1_0000_0000,
                }
            }
        }
        let mut io = MockVf {
            writes: Vec::new(),
            get: 3,
            put: 3,
            invalidate: 0,
        };
        let mut ring = ReplayableFaultRing::new();
        ring.attach_gsp_owned(&mut io, RingRegs::Vf, 8).unwrap();
        assert!(ring.enabled);
        assert_eq!((ring.cached_get, ring.cached_put), (3, 3));
        // attaching programs nothing: GSP-RM owns LO/HI/SIZE
        assert!(io.writes.is_empty());

        let mut buf = [[0u32; 8]; 8];
        buf[3] = make_pkt(0x7_fdf0_1000, 0x7f00_0001_0000, 2, 0x1, true);
        io.put = 4;
        assert_eq!(ring.has_pending_faults(&mut io, &buf), Ok(true));
        let mut scratch = [CoalescedFault::empty(); 8];
        let out = ring
            .service_batch(&mut io, &mut buf, &mut scratch, &mut OneMapper)
            .unwrap();
        assert_eq!(out.raw_fetched, 1);
        assert_eq!(out.pages_mapped, 1);
        assert_eq!(out.replay_issued, ReplayType::Start);
        assert_eq!(
            io.writes,
            [
                (0x00b8_3028, 4),
                (
                    0x00b8_3028,
                    4 | GET_GETPTR_CORRUPTED_CLEAR | GET_OVERFLOW_CLEAR
                ),
                // TRIGGER | ALL_VA | ALL_PDB | REPLAY_START | SYS_MEMBAR | ACK_GLOBALLY
                (0x00b8_30b0, 0x8000_00cb),
            ]
        );
        assert_eq!(ring.has_pending_faults(&mut io, &buf), Ok(false));

        // disabling a GSP-owned ring writes nothing
        io.writes.clear();
        ring.disable(&mut io).unwrap();
        assert!(!ring.enabled);
        assert!(io.writes.is_empty());
    }

    #[test]
    fn vf_replay_times_out_while_trigger_stays_set() {
        /// Counts the invalidate-lock sections the replay opens and closes.
        struct Stuck {
            begun: u32,
            ended: u32,
        }
        impl RegisterIo for Stuck {
            fn read32(&mut self, _offset: u32) -> Result<u32, NvStatus> {
                assert_eq!(
                    self.begun,
                    self.ended + 1,
                    "registers only inside the section"
                );
                Ok(VF_MMU_INVALIDATE_TRIGGER)
            }
            fn write32(&mut self, _offset: u32, _value: u32) -> Result<(), NvStatus> {
                panic!("no command while the previous one is pending");
            }
            fn begin_mmu_invalidate(&mut self) -> usize {
                self.begun += 1;
                7
            }
            fn end_mmu_invalidate(&mut self, token: usize) {
                assert_eq!(token, 7);
                self.ended += 1;
            }
        }
        let mut io = Stuck { begun: 0, ended: 0 };
        assert_eq!(
            issue_vf_replay(&mut io, ReplayType::Start),
            Err(NvStatus(0x65))
        );
        // the timeout still ends the section
        assert_eq!((io.begun, io.ended), (1, 1));
    }

    #[test]
    fn gsp_owned_ring_rejects_bad_entry_count() {
        let mut io = MockVf {
            writes: Vec::new(),
            get: 0,
            put: 0,
            invalidate: 0,
        };
        let mut ring = ReplayableFaultRing::new();
        assert_eq!(
            ring.attach_gsp_owned(&mut io, RingRegs::Vf, 0),
            Err(NvStatus::INVALID_ARGUMENT)
        );
        assert!(!ring.enabled);
    }
}
