//! `gsp_request`: every release can encode every request nvidia_rs sends, at the release's own offsets.

extern crate std;
use super::*;
use crate::gpu::gsp_event::{base, Boot, Field, RegOps, RpcAbi, Struct};
use std::{vec, vec::Vec};

fn abis() -> impl Iterator<Item = &'static RpcAbi> {
    core::iter::once(&base::BASE).chain(crate::profile::PROFILES.iter().map(|p| p.rpc))
}

fn rd32(b: &[u8], off: usize) -> u32 {
    u32::from_le_bytes(b[off..off + 4].try_into().unwrap())
}

fn rd64(b: &[u8], off: usize) -> u64 {
    u64::from_le_bytes(b[off..off + 8].try_into().unwrap())
}

fn off(s: &Struct, name: &str) -> usize {
    s.field(name).unwrap().offset as usize
}

#[test]
fn idle_channels_every_release() {
    for abi in abis() {
        let mut out = [0xaau8; 128];
        let list = [(0xc1, 0xd1, 0xe1), (0xc2, 0xd2, 0xe2)];
        let n = idle_channels(abi, 0x10, 500, &list, &mut out)
            .unwrap_or_else(|| panic!("{}: idle_channels", abi.release));
        let s = abi.request("rpc_idle_channels").unwrap();
        let e = abi.request("idle_channel_list").unwrap();
        assert_eq!(
            n,
            off(s, "channel_list") + 2 * e.bytes as usize,
            "{}",
            abi.release
        );
        assert_eq!(rd32(&out, off(s, "flags")), 0x10);
        assert_eq!(rd32(&out, off(s, "timeout")), 500);
        assert_eq!(rd32(&out, off(s, "nchannels")), 2);
        for (i, &(c, d, ch)) in list.iter().enumerate() {
            let at = off(s, "channel_list") + i * e.bytes as usize;
            assert_eq!(rd32(&out, at + off(e, "phClient")), c);
            assert_eq!(rd32(&out, at + off(e, "phDevice")), d);
            assert_eq!(rd32(&out, at + off(e, "phChannel")), ch);
        }
        // the bytes after the payload are not touched
        assert!(out[n..].iter().all(|&b| b == 0xaa), "{}", abi.release);
        // too short a buffer is refused, not truncated
        assert_eq!(idle_channels(abi, 0, 0, &list, &mut out[..n - 1]), None);
        // `IDLE_CHANNELS_MAX_ENTRIES_v03_00` with a 4 KiB message less a 32-byte header
        assert_eq!(
            idle_channels_max(abi, 4096 - 32),
            (4096 - 32 - 12) / 12,
            "{}",
            abi.release
        );
    }
}

#[test]
fn trace_crash_buffer_per_release() {
    for abi in abis() {
        let s = abi.request("rpc_init_gsp_trace_crash_buffer").unwrap();
        let k = trace_crash_buffers(abi);
        // 580.178.04 and 615.71.09: the GSP-RM task's buffer; 620.85.02 on: LIBOS's as well
        let want = if matches!(abi.release, "580.178.04" | "615.71.09") {
            1
        } else {
            2
        };
        assert_eq!(k, want, "{}", abi.release);
        let bufs = [(0x1_2345_6000u64, 1600u32), (0x7_0000_1000, 1600)];
        let mut out = [0u8; 64];
        assert_eq!(
            init_gsp_trace_crash_buffer(abi, &bufs[..k], &mut out),
            Some(s.bytes as usize)
        );
        assert_eq!(rd64(&out, off(s, "pa")), bufs[0].0);
        assert_eq!(rd32(&out, off(s, "size")), 1600);
        if k == 2 {
            assert_eq!(rd64(&out, off(s, "libosPa")), bufs[1].0);
            assert_eq!(rd32(&out, off(s, "libosSize")), 1600);
        }
        // a buffer count the release does not describe is refused
        assert_eq!(
            init_gsp_trace_crash_buffer(abi, &bufs[..3 - k], &mut out),
            None
        );
        // 50 records of 32 bytes in every release so far (`RmGspTraceCrashLoggingBufferSize` default)
        assert_eq!(
            (abi.boot.trace_records, abi.boot.trace_record_bytes),
            (50, 32),
            "{}",
            abi.release
        );
    }
}

#[test]
fn guest_system_info_only_where_kgspinitrm_sends_it() {
    for abi in abis() {
        assert_eq!(
            abi.boot.guest_system_info,
            abi.release == "580.178.04",
            "{}",
            abi.release
        );
    }
    let abi = &base::BASE;
    assert_eq!(abi.boot.vgx_version, (0x2b, 0x13));
    let id = GuestIdentity {
        driver_version: b"580.178.04",
        version: b"rel/gpu_drv/r580/r582_73-627",
        title: b"Private r582_73 rel/gpu_drv/r580/r582_73-627 unknown\0trailing",
        changelist: 38463315,
    };
    let mut out = [0xffu8; 1024];
    let n = set_guest_system_info(abi, &id, &mut out).unwrap();
    assert_eq!(n, 792);
    let s = abi.request("rpc_set_guest_system_info").unwrap();
    assert_eq!(rd32(&out, off(s, "vgxVersionMajorNum")), 0x2b);
    assert_eq!(rd32(&out, off(s, "vgxVersionMinorNum")), 0x13);
    assert_eq!(rd32(&out, off(s, "guestDriverVersionBufferLength")), 256);
    assert_eq!(rd32(&out, off(s, "guestVersionBufferLength")), 256);
    assert_eq!(rd32(&out, off(s, "guestTitleBufferLength")), 256);
    assert_eq!(rd32(&out, off(s, "guestClNum")), 38463315);
    let title = off(s, "guestTitle");
    assert_eq!(
        &out[title..title + 53],
        b"Private r582_73 rel/gpu_drv/r580/r582_73-627 unknown\0"
    );
    // the string stops at its NUL and the rest of the field is zero
    assert!(out[title + 53..title + 256].iter().all(|&b| b == 0));
    let ver = off(s, "guestDriverVersion");
    assert_eq!(&out[ver..ver + 11], b"580.178.04\0");
    // a string longer than the field keeps its terminator
    let long = [b'x'; 400];
    let id = GuestIdentity {
        driver_version: &long,
        ..id
    };
    set_guest_system_info(abi, &id, &mut out).unwrap();
    assert_eq!(out[ver + 255], 0);
    assert_eq!(out[ver + 254], b'x');
}

/// A future release whose request lost or resized a field nvidia_rs writes is refused, not encoded at old offsets.
#[test]
fn changed_layout_is_refused() {
    static IDLE: [Struct; 2] = [
        Struct {
            name: "rpc_idle_channels_v99_00",
            bytes: 16,
            fields: &[
                Field {
                    name: "flags",
                    offset: 0,
                    size: 4,
                    count: 1,
                },
                Field {
                    name: "timeout",
                    offset: 4,
                    size: 4,
                    count: 1,
                },
                // `nchannels` renamed
                Field {
                    name: "numChannels",
                    offset: 8,
                    size: 4,
                    count: 1,
                },
                Field {
                    name: "channel_list",
                    offset: 16,
                    size: 12,
                    count: 0,
                },
            ],
        },
        Struct {
            name: "idle_channel_list_v03_00",
            bytes: 12,
            fields: &[
                Field {
                    name: "phClient",
                    offset: 0,
                    size: 4,
                    count: 1,
                },
                Field {
                    name: "phDevice",
                    offset: 4,
                    size: 4,
                    count: 1,
                },
                Field {
                    name: "phChannel",
                    offset: 8,
                    size: 4,
                    count: 1,
                },
            ],
        },
    ];
    static NEW: RpcAbi = RpcAbi {
        release: "999.0",
        num_functions: 0,
        num_events: 0,
        functions: &[],
        events: &[],
        dispatch: &[],
        bootup_unlocked: &[],
        bugcodes: &[],
        recovery_types: &[],
        boot: Boot {
            guest_system_info: false,
            vgx_version: (0, 0),
            vgx_min_supported: (0, 0),
            trace_records: 0,
            trace_record_bytes: 0,
        },
        reg_ops: RegOps {
            max_per_rpc: 0,
            access_map_compressed_max: 0,
            access_map_ranges_max: 0,
        },
        layouts: &IDLE,
    };
    let mut out = [0u8; 64];
    assert_eq!(idle_channels(&NEW, 0, 0, &[(1, 2, 3)], &mut out), None);
    assert_eq!(trace_crash_buffers(&NEW), 0);
    assert_eq!(init_gsp_trace_crash_buffer(&NEW, &[], &mut out), None);
    let id = GuestIdentity {
        driver_version: b"",
        version: b"",
        title: b"",
        changelist: 0,
    };
    assert_eq!(set_guest_system_info(&NEW, &id, &mut out), None);
}

/// `RmRpcSetGuestSystemInfo` after `_issueRpcAndWait`: agreed, retried with the version GSP-RM asks for when it is
/// no older than `NV_VGPU_GRIDSW_VERSION_MIN_SUPPORTED_INTERNAL` (0x25.0x0E in every release so far), refused
/// otherwise.
#[test]
fn guest_system_info_answer() {
    for abi in abis() {
        assert_eq!(abi.boot.vgx_min_supported, (0x25, 0x0e), "{}", abi.release);
    }
    let abi = &base::BASE;
    let s = abi.request("rpc_set_guest_system_info").unwrap();
    let reply = |major: u32, minor: u32| {
        let mut b = [0u8; 792];
        b[off(s, "vgxVersionMajorNum")..][..4].copy_from_slice(&major.to_le_bytes());
        b[off(s, "vgxVersionMinorNum")..][..4].copy_from_slice(&minor.to_le_bytes());
        b
    };
    use GuestInfoVerdict::*;
    assert_eq!(
        guest_system_info_verdict(abi, 0, &reply(0x2b, 0x13)),
        Some(Agreed((0x2b, 0x13)))
    );
    // NV_OK with other numbers: what the answer carries is what holds (rpcVgxVersion)
    assert_eq!(
        guest_system_info_verdict(abi, 0, &reply(0x2a, 0x01)),
        Some(Agreed((0x2a, 0x01)))
    );
    // refused with the version sent: fails with rpc_result_private
    assert_eq!(
        guest_system_info_verdict(abi, 0x56, &reply(0x2b, 0x13)),
        Some(Refused {
            status: 0x56,
            too_old: false
        })
    );
    // an older version, at or above the minimum: sent again
    assert_eq!(
        guest_system_info_verdict(abi, 0x56, &reply(0x25, 0x0e)),
        Some(Retry((0x25, 0x0e)))
    );
    // below the minimum (the minor number counts within the same major)
    assert_eq!(
        guest_system_info_verdict(abi, 0x56, &reply(0x25, 0x0d)),
        Some(Refused {
            status: 0x56,
            too_old: true
        })
    );
    // newer than ours is >= the minimum as well
    assert_eq!(
        guest_system_info_verdict(abi, 0x56, &reply(0x2c, 0x00)),
        Some(Retry((0x2c, 0x00)))
    );
    assert_eq!(rpc_version(0x2b, 0x13), 0x2b13_0000);
    // a reply that does not reach the fields is no answer
    let r = reply(0x2b, 0x13);
    assert_eq!(
        guest_system_info_verdict(abi, 0, &r[..off(s, "vgxVersionMinorNum") + 3]),
        None
    );
}

fn reg_op(offset: u32, value: u32) -> [u8; REG_OP_BYTES] {
    let mut o = [0u8; REG_OP_BYTES];
    o[0] = 1; // NV2080_CTRL_GPU_REG_OP_WRITE_32
    o[2] = 0x5a; // stale status: sent as it stands
    o[4..8].copy_from_slice(&0x11u32.to_le_bytes());
    o[12..16].copy_from_slice(&offset.to_le_bytes());
    o[20..24].copy_from_slice(&value.to_le_bytes());
    o[28..32].copy_from_slice(&0xffff_ffffu32.to_le_bytes());
    o
}

fn exec_params(count: u32) -> ExecParams {
    ExecParams {
        h_client_target: 0xc1,
        h_channel_target: 0xc2,
        non_transactional: true,
        count,
        ops: 0x7fff_0000,
        route_flags: 2,
        route: 0x1_0000_0003,
    }
}

#[test]
fn exec_reg_ops_chunks_every_release() {
    for abi in abis() {
        let r = abi.reg_ops.max_per_rpc as usize;
        assert_eq!(r, 100, "{}", abi.release);
        let rpc = abi.request("rpc_gpu_exec_reg_ops").unwrap();
        assert_eq!(rpc.bytes, 56, "{}", abi.release);
        let need = exec_reg_ops_max_payload(abi).unwrap();
        assert_eq!(need, 56 + 100 * 32);
        let count = 150u32;
        let mut ops: Vec<u8> = (0..count).flat_map(|i| reg_op(i * 4, i)).collect();
        let mut buf = vec![0u8; need];
        let mut sent = Vec::new();
        let st = exec_reg_ops_run(
            abi,
            0xa1,
            0xa2,
            &exec_params(count),
            &mut ops,
            &mut buf,
            |b, declared, total| {
                let n = rd32(b, 8 + 20) as usize;
                sent.push((declared, total, n));
                assert_eq!((rd32(b, 0), rd32(b, 4)), (0xa1, 0xa2));
                assert_eq!((rd32(b, 8), rd32(b, 12)), (0xc1, 0xc2));
                // reserved00 (where the control has bNonTransactional) and regOps stay zero
                assert_eq!((rd32(b, 16), rd64(b, 8 + 40)), (0, 0));
                assert_eq!((rd32(b, 8 + 24), rd64(b, 8 + 32)), (2, 0x1_0000_0003));
                let first = rd32(b, 56 + 12) / 4;
                for i in 0..n {
                    let at = 56 + i * 32;
                    assert_eq!((b[at], b[at + 2], rd32(b, at + 4)), (1, 0x5a, 0x11));
                    assert_eq!(rd32(b, at + 12), (first + i as u32) * 4);
                    assert_eq!(rd32(b, at + 28), 0xffff_ffff);
                    // GSP-RM's answer
                    b[at + 2] = 0;
                    let lo = rd32(b, at + 20) ^ 0xffff;
                    b[at + 20..at + 24].copy_from_slice(&lo.to_le_bytes());
                    b[at + 16..at + 20].copy_from_slice(&7u32.to_le_bytes());
                }
                // the second chunk is refused by GSP-RM: skipped, and its status is the call's
                Ok(if first == 0 { 0 } else { 0x1f })
            },
        );
        assert_eq!(st, 0x1f, "{}", abi.release);
        assert_eq!(sent, vec![(56, 56 + 3200, 100), (56, 56 + 1600, 50)]);
        for i in 0..count as usize {
            let o = &ops[i * 32..i * 32 + 32];
            if i < 100 {
                assert_eq!((o[2], rd32(o, 16), rd32(o, 20)), (0, 7, i as u32 ^ 0xffff));
            } else {
                assert_eq!((o[2], rd32(o, 16), rd32(o, 20)), (0x5a, 0, i as u32));
            }
        }

        // a failed transport on the first chunk does not stop the second, whose status wins
        let mut ops: Vec<u8> = (0..count).flat_map(|i| reg_op(i * 4, i)).collect();
        let mut calls = 0;
        let st = exec_reg_ops_run(
            abi,
            1,
            2,
            &exec_params(count),
            &mut ops,
            &mut buf,
            |b, _, _| {
                calls += 1;
                if calls == 1 {
                    Err(0x65)
                } else {
                    // GSP-RM's answer for the second chunk: every operation succeeded
                    let n = rd32(b, 8 + 20) as usize;
                    for i in 0..n {
                        b[56 + i * 32 + 2] = 0;
                    }
                    Ok(0)
                }
            },
        );
        assert_eq!((st, calls), (0, 2));
        assert_eq!(ops[2], 0x5a, "chunk 1 results not copied");
        assert_eq!(ops[100 * 32 + 2], 0, "chunk 2 results copied");

        assert_eq!(
            exec_reg_ops_run(
                abi,
                1,
                2,
                &exec_params(0),
                &mut ops,
                &mut buf,
                |_, _, _| unreachable!()
            ),
            0x1f // NV_ERR_INVALID_ARGUMENT
        );
        assert_eq!(
            exec_reg_ops_run(
                abi,
                1,
                2,
                &exec_params(1),
                &mut ops,
                &mut buf[..need - 1],
                |_, _, _| unreachable!()
            ),
            0x02 // NV_ERR_BUFFER_TOO_SMALL
        );
        assert_eq!(
            exec_reg_ops(abi, 1, 2, &exec_params(101), &ops[..101 * 32], &mut buf),
            None
        );
    }
}
