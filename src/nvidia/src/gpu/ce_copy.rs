//! Physical memcopy and one-word semaphore release for the Turing and Ampere/Ada copy-engine classes, as stock
//! 615.71.09 UVM encodes them (HMM H4b, `reports/hmm-rea/README.md` §12.5):
//!
//! - `uvm_hal_turing_ce_memcopy` (`uvm_turing_ce.c:248-309`): one `LAUNCH_DMA` per at most `0xFFFFFFFF` bytes; the
//!   first uses the push's pipelining, every later one is pipelined; only the last carries the membar's flush.
//! - `uvm_hal_turing_ce_offset_in_out` (`:146-152`), `turing_get_flush_value` (`:40-59`),
//!   `uvm_hal_turing_ce_semaphore_release` (`:61-81`).
//! - `ce_aperture` / `uvm_hal_ampere_ce_phys_mode` (`uvm_ampere_ce.c:60-110`): both operands physical, so one
//!   `SET_SRC_PHYS_MODE`/`SET_DST_PHYS_MODE` pair; system memory is `COHERENT_SYSMEM`, video memory `LOCAL_FB`.
//! - `plc_mode`: `DISABLE_PLC` on `AMPERE_DMA_COPY_B` (`uvm_ampere_ce.c:113-116`), none before
//!   (`uvm_hal_turing_ce_plc_mode`, `uvm_turing_ce.c:218-221`); `memcopy_copy_type` is 0 before Hopper (`:224-227`).
//!
//! The methods go on the copy-engine subchannel with the headers and offsets of `gv100_ce_scrub` (the field
//! positions and widths are the same in `clc5b5.h`, `clc6b5.h` and `clc7b5.h`).

use super::gv100_ce_scrub::{
    method_inc, push_word, LAUNCH_DMA_DISABLE_PLC, LAUNCH_DMA_DST_PHYSICAL, LAUNCH_DMA_DST_PITCH,
    LAUNCH_DMA_FLUSH_ENABLE, LAUNCH_DMA_SEMAPHORE_ONE_WORD, LAUNCH_DMA_SRC_PHYSICAL,
    LAUNCH_DMA_SRC_PITCH, LAUNCH_DMA_TRANSFER_NONE, LAUNCH_DMA_TRANSFER_NON_PIPELINED,
    LAUNCH_DMA_TRANSFER_PIPELINED, METHOD_LAUNCH_DMA, METHOD_LINE_LENGTH_IN,
    METHOD_OFFSET_IN_UPPER, METHOD_SET_SEMAPHORE_A, METHOD_SET_SRC_PHYS_MODE, SUBCH_CE,
};

/// `NVC5B5_LAUNCH_DMA_FLUSH_TYPE_GL` (`clc7b5.h:92-94`, bit 25): the flush of a GPU-scope membar.
pub const LAUNCH_DMA_FLUSH_TYPE_GL: u32 = 1 << 25;
/// The largest single `LAUNCH_DMA` (`max_single_copy_size`, `uvm_turing_ce.c:252`).
pub const MAX_SINGLE_COPY: u64 = 0xffff_ffff;
/// `*_OFFSET_{IN,OUT}_UPPER_UPPER` and `SET_SEMAPHORE_A_UPPER` are 17 bits (`16:0`).
const UPPER_MASK: u32 = 0x1_ffff;

/// The copy-engine classes this encodes (`uvm_hal.c` class table).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CopyClass {
    /// `TURING_DMA_COPY_A` (`0xC5B5`).
    TuringA,
    /// `AMPERE_DMA_COPY_A` (`0xC6B5`); `memcopy_patch_src` only moves a proxy channel's source, not a kernel one.
    AmpereA,
    /// `AMPERE_DMA_COPY_B` (`0xC7B5`, GA10x and Ada).
    AmpereB,
}

impl CopyClass {
    pub const fn from_class(class: u32) -> Option<Self> {
        match class {
            0xc5b5 => Some(Self::TuringA),
            0xc6b5 => Some(Self::AmpereA),
            0xc7b5 => Some(Self::AmpereB),
            _ => None,
        }
    }

    /// `ce_hal->plc_mode()`.
    const fn plc_mode(self) -> u32 {
        match self {
            Self::AmpereB => LAUNCH_DMA_DISABLE_PLC,
            Self::TuringA | Self::AmpereA => 0,
        }
    }
}

/// Where a physical operand is (`uvm_aperture_t` of a physical `uvm_gpu_address_t`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Aperture {
    /// `UVM_APERTURE_VID`: `LOCAL_FB`.
    Video,
    /// `UVM_APERTURE_SYS`: `COHERENT_SYSMEM`.
    System,
}

impl Aperture {
    /// `ce_aperture()`: the `SET_{SRC,DST}_PHYS_MODE_TARGET` value.
    const fn target(self) -> u32 {
        match self {
            Self::Video => 0,
            Self::System => 1,
        }
    }
}

/// A physical address for the copy engine.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PhysAddress {
    pub aperture: Aperture,
    pub address: u64,
}

/// The membar a push asks for after its next operation (`uvm_membar_t`; `UVM_MEMBAR_SYS` unless the push set
/// `UVM_PUSH_FLAG_NEXT_MEMBAR_NONE` or `_GPU`, `uvm_push.h:364-373`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Membar {
    None,
    Gpu,
    Sys,
}

impl Membar {
    /// `turing_get_flush_value()`.
    const fn flush_value(self) -> u32 {
        match self {
            Self::None => 0,
            Self::Gpu => LAUNCH_DMA_FLUSH_ENABLE | LAUNCH_DMA_FLUSH_TYPE_GL,
            Self::Sys => LAUNCH_DMA_FLUSH_ENABLE,
        }
    }
}

/// `uvm_hal_turing_ce_memcopy` of `size` bytes between physical addresses, appended at `*len`. `pipelined` is the
/// push's `UVM_PUSH_FLAG_CE_NEXT_PIPELINED` for the first launch, `membar` the flush of the last. False (and `*len`
/// past what was written) when `out` is too short; nothing for `size == 0`.
#[allow(clippy::too_many_arguments)]
pub fn push_phys_memcopy(
    class: CopyClass,
    dst: PhysAddress,
    src: PhysAddress,
    size: u64,
    pipelined: bool,
    membar: Membar,
    out: &mut [u32],
    len: &mut usize,
) -> bool {
    if size == 0 {
        return true;
    }
    // uvm_hal_ampere_ce_phys_mode: both physical
    let src_dst_type = LAUNCH_DMA_SRC_PHYSICAL | LAUNCH_DMA_DST_PHYSICAL;
    if !push_word(out, len, method_inc(SUBCH_CE, METHOD_SET_SRC_PHYS_MODE, 2))
        || !push_word(out, len, src.aperture.target())
        || !push_word(out, len, dst.aperture.target())
    {
        return false;
    }
    let mut pipelined_value = if pipelined {
        LAUNCH_DMA_TRANSFER_PIPELINED
    } else {
        LAUNCH_DMA_TRANSFER_NON_PIPELINED
    };
    let (mut src_address, mut dst_address, mut rest) = (src.address, dst.address, size);
    while rest > 0 {
        let this_time = rest.min(MAX_SINGLE_COPY);
        // a flush/membar only after the last operation
        let flush = if this_time == rest {
            membar.flush_value()
        } else {
            0
        };
        if !push_word(out, len, method_inc(SUBCH_CE, METHOD_OFFSET_IN_UPPER, 4))
            || !push_word(out, len, ((src_address >> 32) as u32) & UPPER_MASK)
            || !push_word(out, len, src_address as u32)
            || !push_word(out, len, ((dst_address >> 32) as u32) & UPPER_MASK)
            || !push_word(out, len, dst_address as u32)
            || !push_word(out, len, method_inc(SUBCH_CE, METHOD_LINE_LENGTH_IN, 1))
            || !push_word(out, len, this_time as u32)
            || !push_word(out, len, method_inc(SUBCH_CE, METHOD_LAUNCH_DMA, 1))
            || !push_word(
                out,
                len,
                LAUNCH_DMA_SRC_PITCH
                    | LAUNCH_DMA_DST_PITCH
                    | flush
                    | src_dst_type
                    | class.plc_mode()
                    | pipelined_value,
            )
        {
            return false;
        }
        pipelined_value = LAUNCH_DMA_TRANSFER_PIPELINED;
        src_address = src_address.wrapping_add(this_time);
        dst_address = dst_address.wrapping_add(this_time);
        rest -= this_time;
    }
    true
}

/// `uvm_hal_turing_ce_semaphore_release`: write `payload` to the 4 bytes at GPU VA `sem_va` after the push's
/// earlier work, with `membar`'s flush. False when `out` is too short.
pub fn push_semaphore_release(
    class: CopyClass,
    sem_va: u64,
    payload: u32,
    membar: Membar,
    out: &mut [u32],
    len: &mut usize,
) -> bool {
    push_word(out, len, method_inc(SUBCH_CE, METHOD_SET_SEMAPHORE_A, 3))
        && push_word(out, len, ((sem_va >> 32) as u32) & UPPER_MASK)
        && push_word(out, len, sem_va as u32)
        && push_word(out, len, payload)
        && push_word(out, len, method_inc(SUBCH_CE, METHOD_LAUNCH_DMA, 1))
        && push_word(
            out,
            len,
            membar.flush_value()
                | LAUNCH_DMA_TRANSFER_NONE
                | LAUNCH_DMA_SEMAPHORE_ONE_WORD
                | class.plc_mode(),
        )
}

#[cfg(test)]
#[path = "ce_copy_tests.rs"]
mod tests;
