//! `NV2080_CTRL_CMD_GPU_EXEC_REG_OPS` on a GSP client and the user register access map it checks offsets against.
//!
//! - `gpu_register_access_map.c`: `gpuConstructUserRegisterAccessMap` (from `gpuStatePreInit`, after the internal
//!   objects and chip info) asks GSP-RM for the map (`NV2080_CTRL_CMD_INTERNAL_GPU_GET_USER_REGISTER_ACCESS_MAP`),
//!   inflates it ([`super::gz_inflate`]) and, when profiling is privileged, clears the profiling ranges;
//!   `gpuSetUserRegisterAccessPermissions[InBulk]`, `gpuGetUserRegisterAccessPermissions`.
//! - `subdevice_ctrl_gpu_regops.c`: `subdeviceCtrlCmdGpuExecRegOps_cmn`'s checks, `initRegStatus`,
//!   `gpuValidateRegOps`, `gpuValidateRegOffset` (`gpu_access.c`); the RPC itself is
//!   [`super::gsp_request::exec_reg_ops`].
//!
//! The map is the same in 580.178.04 through 621.73.03 but for the size of the compressed array
//! ([`RegOps::access_map_compressed_max`], from the release profile). Stock keeps a second copy of the map
//! (`pUnrestrictedRegisterAccessMap`) that nothing reads but its destructor; it is not kept here.

use super::gsp_event::RegOps;
use super::gz_inflate;
use crate::le::idx;
use crate::rmapi::status;
use nv_rs_abi::NvStatus;

/// `NV2080_CTRL_CMD_GPU_EXEC_REG_OPS`.
pub const CMD_GPU_EXEC_REG_OPS: u32 = 0x2080_0122;
/// `NV2080_CTRL_CMD_INTERNAL_GPU_GET_USER_REGISTER_ACCESS_MAP`.
pub const CMD_INTERNAL_GET_USER_REGISTER_ACCESS_MAP: u32 = 0x2080_0a41;

/// `sizeof(NV2080_CTRL_GPU_EXEC_REG_OPS_PARAMS)` (ctrl2080gpu.h, the same in every release).
pub const PARAMS_BYTES: usize = 48;
/// `sizeof(NV2080_CTRL_GPU_REG_OP)`.
pub const REG_OP_BYTES: usize = 32;
/// `RMAPI_PARAM_COPY_MAX_PARAMS_SIZE`: the most `regOps` bytes the embedded parameter copy takes in.
pub const MAX_REG_OPS_BYTES: usize = 1 << 20;

/// `NV2080_CTRL_GPU_EXEC_REG_OPS_PARAMS` offsets.
pub mod params {
    pub const H_CLIENT_TARGET: usize = 0;
    pub const H_CHANNEL_TARGET: usize = 4;
    pub const NON_TRANSACTIONAL: usize = 8;
    pub const REG_OP_COUNT: usize = 20;
    pub const REG_OPS: usize = 24;
    pub const ROUTE_FLAGS: usize = 32;
    pub const ROUTE: usize = 40;
}

/// `NV2080_CTRL_GPU_REG_OP` fields: (name, offset, size), the names the RPC layout uses.
pub const REG_OP_FIELDS: [(&str, usize, usize); 11] = [
    ("regOp", 0, 1),
    ("regType", 1, 1),
    ("regStatus", 2, 1),
    ("regQuad", 3, 1),
    ("regGroupMask", 4, 4),
    ("regSubGroupMask", 8, 4),
    ("regOffset", 12, 4),
    ("regValueHi", 16, 4),
    ("regValueLo", 20, 4),
    ("regAndNMaskHi", 24, 4),
    ("regAndNMaskLo", 28, 4),
];
const OP_STATUS: usize = 2;
const OP_OFFSET: usize = 12;

/// `NV2080_CTRL_GPU_REG_OP_STATUS_*`.
pub mod op_status {
    pub const SUCCESS: u8 = 0x00;
    pub const INVALID_OP: u8 = 0x01;
    pub const INVALID_TYPE: u8 = 0x02;
    pub const INVALID_OFFSET: u8 = 0x04;
    pub const UNSUPPORTED_OP: u8 = 0x08;
    pub const INVALID_MASK: u8 = 0x10;
    pub const NOACCESS: u8 = 0x20;
}

/// The scalar fields of `NV2080_CTRL_GPU_EXEC_REG_OPS_PARAMS`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ExecParams {
    pub h_client_target: u32,
    pub h_channel_target: u32,
    pub non_transactional: bool,
    pub count: u32,
    pub ops: u64,
    pub route_flags: u32,
    pub route: u64,
}

impl ExecParams {
    pub fn parse(p: &[u8]) -> Option<Self> {
        if p.len() != PARAMS_BYTES {
            return None;
        }
        Some(Self {
            h_client_target: idx::u32(p, params::H_CLIENT_TARGET),
            h_channel_target: idx::u32(p, params::H_CHANNEL_TARGET),
            non_transactional: idx::u32(p, params::NON_TRANSACTIONAL) != 0,
            count: idx::u32(p, params::REG_OP_COUNT),
            ops: idx::u64(p, params::REG_OPS),
            route_flags: idx::u32(p, params::ROUTE_FLAGS),
            route: idx::u64(p, params::ROUTE),
        })
    }
}

/// The embedded parameter copy of `regOps` (`embedded_param_copy.c`, `RMAPI_PARAM_COPY_INIT` and
/// `rmapiParamsAcquire`): `regOpCount` x [`REG_OP_BYTES`] in `NvU32` (an overflow is an invalid size), a size
/// without a pointer or a pointer without a size, and a size past [`MAX_REG_OPS_BYTES`], are `INVALID_ARGUMENT`;
/// the bytes to copy in otherwise (0: none, the handler sees a NULL list).
pub fn param_copy(count: u32, ptr: u64) -> Result<usize, NvStatus> {
    let size = count
        .checked_mul(REG_OP_BYTES as u32)
        .ok_or(status::INVALID_ARGUMENT)?;
    if (size != 0) != (ptr != 0) || size as usize > MAX_REG_OPS_BYTES {
        return Err(status::INVALID_ARGUMENT);
    }
    Ok(size as usize)
}

/// `subdeviceCtrlCmdGpuExecRegOps_cmn` up to the RPC: the list checks, `initRegStatus`, `gpuValidateRegOps`.
/// `ops` is the copied-in list (`None`: the user pointer was NULL), `bar0_len` `deviceMappings[0].gpuNvLength`.
pub fn exec_checks(
    p: &ExecParams,
    ops: Option<&mut [u8]>,
    bar0_len: u64,
    admin: bool,
    map: Option<&[u8]>,
) -> Result<(), NvStatus> {
    if p.count == 0 {
        return Err(status::INVALID_PARAM_STRUCT);
    }
    let ops = ops.ok_or(status::INVALID_PARAM_STRUCT)?;
    if (p.h_client_target == 0) != (p.h_channel_target == 0) {
        return Err(status::INVALID_PARAM_STRUCT);
    }
    let n = p.count as usize;
    if ops.len() < n * REG_OP_BYTES {
        return Err(status::INVALID_PARAM_STRUCT);
    }
    for op in ops.as_chunks_mut::<REG_OP_BYTES>().0.iter_mut().take(n) {
        op[OP_STATUS] = op_status::SUCCESS;
    }
    validate(
        &mut ops[..n * REG_OP_BYTES],
        p.non_transactional,
        bar0_len,
        admin,
        map,
    )
}

/// `gpuValidateRegOps` (not from the GSP plugin, permissions checked): mark each operation whose offset
/// `gpuValidateRegOffset` refuses `INVALID_OFFSET`, and stop at the first unless the call is non-transactional.
pub fn validate(
    ops: &mut [u8],
    non_transactional: bool,
    bar0_len: u64,
    admin: bool,
    map: Option<&[u8]>,
) -> Result<(), NvStatus> {
    for op in ops.as_chunks_mut::<REG_OP_BYTES>().0 {
        let offset = idx::u32(op, OP_OFFSET);
        if !offset_valid(offset, bar0_len, admin, map) {
            op[OP_STATUS] |= op_status::INVALID_OFFSET;
            if !non_transactional {
                return Err(status::INVALID_ARGUMENT);
            }
        }
    }
    Ok(())
}

/// `gpuValidateRegOffset(offset, bSkipPermissionValidation = FALSE)`.
pub fn offset_valid(offset: u32, bar0_len: u64, admin: bool, map: Option<&[u8]>) -> bool {
    // NvU64 arithmetic: a BAR0 shorter than 4 bytes wraps and refuses nothing
    if u64::from(offset) > bar0_len.wrapping_sub(4) {
        return false;
    }
    admin || user_access(map, offset)
}

/// `gpuGetUserRegisterAccessPermissions` once the GPU is constructed: no map (the chip has none, `size` 0) allows
/// nothing; an offset past the map or not 4-byte aligned is refused.
pub fn user_access(map: Option<&[u8]>, offset: u32) -> bool {
    let Some(map) = map else {
        return false;
    };
    let bit = (offset / 4) as usize;
    if bit >= map.len() * 8 || !offset.is_multiple_of(4) {
        return false;
    }
    map[bit / 8] & (1 << (bit % 8)) != 0
}

/// `gpuSetUserRegisterAccessPermissions`: allow or deny the registers `[offset, offset + size)`.
pub fn set_permissions(
    map: &mut [u8],
    offset: u32,
    size: u32,
    allow: bool,
) -> Result<(), NvStatus> {
    if offset & 3 != 0 || size & 3 != 0 {
        return Err(status::INVALID_ARGUMENT);
    }
    let bits = map.len() * 8;
    let (first, count) = ((offset / 4) as usize, (size / 4) as usize);
    if first >= bits || first + count > bits {
        return Err(status::INVALID_ARGUMENT);
    }
    let mut i = first;
    while i < first + count {
        if allow {
            map[i / 8] |= 1 << (i % 8);
        } else {
            map[i / 8] &= !(1 << (i % 8));
        }
        i += 1;
    }
    Ok(())
}

/// `gpuSetUserRegisterAccessPermissionsInBulk`: `pairs` holds `(offset, size)` `NvU32` pairs.
pub fn set_permissions_in_bulk(map: &mut [u8], pairs: &[u8], allow: bool) -> Result<(), NvStatus> {
    if pairs.len() & 7 != 0 {
        return Err(status::INVALID_ARGUMENT);
    }
    for pair in pairs.as_chunks::<8>().0 {
        set_permissions(map, idx::u32(pair, 0), idx::u32(pair, 4), allow)?;
    }
    Ok(())
}

/// `sizeof(NV2080_CTRL_INTERNAL_GPU_GET_USER_REGISTER_ACCESS_MAP_PARAMS)`: `userRegisterAccessMapSize`,
/// `compressedSize`, `compressedData[]`, `profilingRangesSize`, `profilingRanges[]` (bytes).
pub fn access_map_params_bytes(r: &RegOps) -> usize {
    12 + r.access_map_compressed_max as usize + r.access_map_ranges_max as usize
}

/// The map size `gpuConstructUserRegisterAccessMap` takes from GSP-RM's answer: `NV_ALIGN_UP(size, 4)` in `NvU32`
/// (0: the chip has no map, and stock keeps none).
pub fn access_map_bytes(params: &[u8]) -> usize {
    (idx::u32(params, 0).wrapping_add(3) & !3) as usize
}

/// `gpuConstructUserRegisterAccessMap` from GSP-RM's answer `params` into `map` (of
/// [`access_map_bytes`]): all allowed without compressed data, else `gpuInitRegisterAccessMap`; then, with
/// profiling privileged (`RmProfilingAdminOnly`, true unless the registry says 0), the profiling ranges denied.
///
/// A `compressedSize` or `profilingRangesSize` past its array fails here (stock reads on past it).
pub fn build_access_map(
    r: &RegOps,
    params: &[u8],
    map: &mut [u8],
    profiling_privileged: bool,
    scratch: &mut gz_inflate::Scratch,
) -> Result<(), NvStatus> {
    if params.len() < access_map_params_bytes(r) || map.len() != access_map_bytes(params) {
        return Err(status::INVALID_ARGUMENT);
    }
    let cmax = r.access_map_compressed_max as usize;
    let compressed = idx::u32(params, 4) as usize;
    if compressed == 0 {
        idx::fill(map, 0xff);
    } else {
        if compressed > cmax {
            return Err(status::INFLATE_COMPRESSED_DATA_FAILED);
        }
        gz_inflate::gz_get_data(&params[8..8 + compressed], map, scratch)
            .map_err(|_| status::INFLATE_COMPRESSED_DATA_FAILED)?;
    }
    let ranges = idx::u32(params, 8 + cmax) as usize;
    if profiling_privileged && ranges > 0 {
        if ranges > r.access_map_ranges_max as usize {
            return Err(status::INVALID_ARGUMENT);
        }
        let at = 12 + cmax;
        set_permissions_in_bulk(map, &params[at..at + ranges], false)?;
    }
    Ok(())
}

#[cfg(test)]
#[path = "regops_tests.rs"]
mod tests;
