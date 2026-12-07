//! Requests CPU-RM sends to GSP-RM on its own, encoded by field name in the release's layout.
//!
//! The layouts come from [`RpcAbi::request`] (`tools/gsp_rpc_profile.py`, `SENT`): a field that moves between
//! releases moves here with it, a field the code writes that a release lacks makes the encoder return `None`
//! (the caller refuses the request), and a release whose request gains a field is reported by
//! `tools/driver_profile.py` (`rpc:request:*`) to be ported.
//!
//! Every function names the stock sender it encodes (`src/kernel/vgpu/rpc.c` unless noted).

use super::gsp_event::{RpcAbi, Struct};
// byte loops LLVM does not turn into memset/memcpy calls (tools/check_kernel_module.py)
use crate::le::idx::{copy, zero};

fn put(s: &Struct, name: &str, base: usize, out: &mut [u8], v: u64) -> Option<()> {
    let f = s.field(name)?;
    let off = base.checked_add(f.offset as usize)?;
    let n = f.size as usize;
    if f.count != 1 || n > 8 {
        return None;
    }
    let dst = out.get_mut(off..off.checked_add(n)?)?;
    for (i, b) in dst.iter_mut().enumerate() {
        *b = (v >> (8 * i)) as u8;
    }
    Some(())
}

/// `portStringCopy(field, sizeof(field), src, len)`: the string up to its first NUL, cut to leave room for the
/// terminator, then NUL. The rest of the field is left as it is (zero in a fresh request).
fn put_str(s: &Struct, name: &str, out: &mut [u8], src: &[u8]) -> Option<()> {
    let f = s.field(name)?;
    if f.size != 1 || f.count == 0 {
        return None;
    }
    let off = f.offset as usize;
    let dst = out.get_mut(off..off.checked_add(f.count as usize)?)?;
    let len = src.iter().position(|&b| b == 0).unwrap_or(src.len());
    let n = len.min(dst.len() - 1);
    copy(&mut dst[..n], &src[..n]);
    dst[n] = 0;
    Some(())
}

fn zeroed(out: &mut [u8], len: usize) -> Option<&mut [u8]> {
    let b = out.get_mut(..len)?;
    zero(b);
    Some(b)
}

/// One `idle_channel_list_v03_00` entry: `(phClient, phDevice, phChannel)`.
pub type IdleChannel = (u32, u32, u32);

/// `rpcIdleChannels_v03_00`: `flags`, `timeout`, `nchannels`, then one `idle_channel_list_v03_00` per channel.
/// The payload length.
pub fn idle_channels(
    abi: &RpcAbi,
    flags: u32,
    timeout: u32,
    channels: &[IdleChannel],
    out: &mut [u8],
) -> Option<usize> {
    let s = abi.request("rpc_idle_channels")?;
    let e = abi.request("idle_channel_list")?;
    let list = s.field("channel_list")?;
    if list.count != 0 || list.size != e.bytes {
        return None;
    }
    let len = (list.offset as usize).checked_add(channels.len().checked_mul(e.bytes as usize)?)?;
    let b = zeroed(out, len.max(s.bytes as usize))?;
    put(s, "flags", 0, b, flags.into())?;
    put(s, "timeout", 0, b, timeout.into())?;
    put(s, "nchannels", 0, b, channels.len() as u64)?;
    for (i, &(client, device, channel)) in channels.iter().enumerate() {
        let at = list.offset as usize + i * e.bytes as usize;
        put(e, "phClient", at, b, client.into())?;
        put(e, "phDevice", at, b, device.into())?;
        put(e, "phChannel", at, b, channel.into())?;
    }
    Some(len.max(s.bytes as usize))
}

/// `IDLE_CHANNELS_MAX_ENTRIES_v03_00`: the entries that fit in what an RPC of `max_payload` bytes (the message
/// buffer less the RPC header) leaves after `rpc_idle_channels`.
pub fn idle_channels_max(abi: &RpcAbi, max_payload: usize) -> usize {
    match (
        abi.request("rpc_idle_channels"),
        abi.request("idle_channel_list"),
    ) {
        (Some(s), Some(e)) if e.bytes != 0 => {
            max_payload.saturating_sub(s.bytes as usize) / e.bytes as usize
        }
        _ => 0,
    }
}

/// The RATS buffers `INIT_GSP_TRACE_CRASH_BUFFER` describes in this release: the GSP-RM task's, and from 620.85.02
/// on LIBOS's too (`kgspInitRatsCrashBuffer`, `kernel_gsp.c`). 0 when the release has no such request.
pub fn trace_crash_buffers(abi: &RpcAbi) -> usize {
    match abi.request("rpc_init_gsp_trace_crash_buffer") {
        Some(s) if s.field("libosPa").is_some() && s.field("libosSize").is_some() => 2,
        Some(_) => 1,
        None => 0,
    }
}

/// `rpcInitGspTraceCrashBuffer_v03_00`: `pa`, `size`, and where the release has them `libosPa`, `libosSize`
/// (`buffers[1]`). The payload length.
pub fn init_gsp_trace_crash_buffer(
    abi: &RpcAbi,
    buffers: &[(u64, u32)],
    out: &mut [u8],
) -> Option<usize> {
    let s = abi.request("rpc_init_gsp_trace_crash_buffer")?;
    if buffers.len() != trace_crash_buffers(abi) {
        return None;
    }
    let b = zeroed(out, s.bytes as usize)?;
    put(s, "pa", 0, b, buffers[0].0)?;
    put(s, "size", 0, b, buffers[0].1.into())?;
    if let Some(&(pa, size)) = buffers.get(1) {
        put(s, "libosPa", 0, b, pa)?;
        put(s, "libosSize", 0, b, size.into())?;
    }
    Some(s.bytes as usize)
}

/// The guest identity `RmRpcSetGuestSystemInfo` sends: `NV_VERSION_STRING`, `NV_BUILD_BRANCH_VERSION`,
/// `NV_DISPLAY_DRIVER_TITLE` and `NV_BUILD_CHANGELIST_NUM` (the values `NV0000_CTRL_CMD_SYSTEM_GET_BUILD_VERSION`
/// reports, `rmapi::abi::Identity`).
pub struct GuestIdentity<'a> {
    pub driver_version: &'a [u8],
    pub version: &'a [u8],
    pub title: &'a [u8],
    pub changelist: u32,
}

/// `NV0000_CTRL_CMD_SYSTEM_GET_VGX_SYSTEM_INFO_BUFFER_SIZE` rounded up to `NvU32`: the length each string's
/// `*BufferLength` field states.
pub const GUEST_INFO_STRING_BYTES: u32 = 256;

/// `RmRpcSetGuestSystemInfo`: the release's VGX version ([`super::gsp_event::Boot::vgx_version`]) and the guest
/// identity. The payload length.
pub fn set_guest_system_info(abi: &RpcAbi, id: &GuestIdentity, out: &mut [u8]) -> Option<usize> {
    let s = abi.request("rpc_set_guest_system_info")?;
    let b = zeroed(out, s.bytes as usize)?;
    let (major, minor) = abi.boot.vgx_version;
    put(s, "vgxVersionMajorNum", 0, b, major.into())?;
    put(s, "vgxVersionMinorNum", 0, b, minor.into())?;
    put(
        s,
        "guestDriverVersionBufferLength",
        0,
        b,
        GUEST_INFO_STRING_BYTES.into(),
    )?;
    put_str(s, "guestDriverVersion", b, id.driver_version)?;
    put(
        s,
        "guestVersionBufferLength",
        0,
        b,
        GUEST_INFO_STRING_BYTES.into(),
    )?;
    put_str(s, "guestVersion", b, id.version)?;
    put(
        s,
        "guestTitleBufferLength",
        0,
        b,
        GUEST_INFO_STRING_BYTES.into(),
    )?;
    put_str(s, "guestTitle", b, id.title)?;
    put(s, "guestClNum", 0, b, id.changelist.into())?;
    Some(s.bytes as usize)
}

/// `RPC_VERSION_FROM_VGX_VERSION(major, minor)` (`vgpu_version.h`): `NV_RPC_VERSION_NUMBER_MAJOR` 31:24,
/// `_MINOR` 23:16.
pub fn rpc_version(major: u32, minor: u32) -> u32 {
    ((major & 0xff) << 24) | ((minor & 0xff) << 16)
}

/// What `RmRpcSetGuestSystemInfo` makes of GSP-RM's answer to `SET_GUEST_SYSTEM_INFO` that `_issueRpcAndWait`
/// passed (`rpc_result` success).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GuestInfoVerdict {
    /// `rpc_result_private` `NV_OK`: the VGX version the answer carries is the one in effect (`rpcVgxVersion`,
    /// `rpcSetIpVersion`).
    Agreed((u32, u32)),
    /// GSP-RM refused (`rpc_result_private`) and asks for another VGX version no older than
    /// `NV_VGPU_GRIDSW_VERSION_MIN_SUPPORTED_INTERNAL`: the answer, as it stands, is sent again and the status of
    /// that second `_issueRpcAndWait` decides (its `rpc_result_private` is not looked at).
    Retry((u32, u32)),
    /// GSP-RM refused with the same VGX version, or asks for one older than the minimum (stock then sends three
    /// `NV_RM_RPC_LOG` lines, `too_old`): the call fails with `rpc_result_private`.
    Refused { status: u32, too_old: bool },
}

/// The VGX version GSP-RM's answer carries (`vgxVersionMajorNum`, `vgxVersionMinorNum`, at the release's offsets).
pub fn guest_system_info_vgx(abi: &RpcAbi, reply: &[u8]) -> Option<(u32, u32)> {
    let s = abi.request("rpc_set_guest_system_info")?;
    let rd = |name: &str| -> Option<u32> {
        let f = s.field(name)?;
        if f.size != 4 || f.count != 1 {
            return None;
        }
        let off = f.offset as usize;
        // a reply too short to hold the field is no answer, not version 0
        reply.get(off..off.checked_add(4)?)?;
        Some(crate::le::u32(reply, off))
    };
    Some((rd("vgxVersionMajorNum")?, rd("vgxVersionMinorNum")?))
}

/// `RmRpcSetGuestSystemInfo` after the first `_issueRpcAndWait` returned `NV_OK`: `result_private` is the answer's
/// `rpc_result_private`, `reply` its payload (the request buffer GSP-RM wrote back).
pub fn guest_system_info_verdict(
    abi: &RpcAbi,
    result_private: u32,
    reply: &[u8],
) -> Option<GuestInfoVerdict> {
    let got = guest_system_info_vgx(abi, reply)?;
    if result_private == 0 {
        return Some(GuestInfoVerdict::Agreed(got));
    }
    if got == abi.boot.vgx_version {
        return Some(GuestInfoVerdict::Refused {
            status: result_private,
            too_old: false,
        });
    }
    let (min_major, min_minor) = abi.boot.vgx_min_supported;
    Some(
        if rpc_version(got.0, got.1) >= rpc_version(min_major, min_minor) {
            GuestInfoVerdict::Retry(got)
        } else {
            GuestInfoVerdict::Refused {
                status: result_private,
                too_old: true,
            }
        },
    )
}

#[cfg(test)]
#[path = "gsp_request_tests.rs"]
mod tests;
