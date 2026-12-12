//! Helpers shared by the REA-derived control batches.
//!
//! The original handlers clear parameter buffers with `black_box` stores so the
//! kernel module never calls `memset`/`memcpy`; `le::idx` keeps that behavior in one
//! place instead of copying it into every batch.
use crate::rmapi::status;
use nv_rs_abi::NvStatus;

/// The byte fills of `le::idx` (`black_box` stores, never a `memset` call), under the names the batches use.
pub(crate) use crate::le::idx::{fill as fill_slice, zero as zero_slice};

#[inline(never)]
pub(crate) fn zero_and_return(params: &mut [u8], len: usize, ret: NvStatus) -> NvStatus {
    if params.len() < len {
        return status::INVALID_PARAM_STRUCT;
    }
    zero_slice(&mut params[..len]);
    ret
}
