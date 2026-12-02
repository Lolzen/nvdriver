//! Replays `tools/oracle_gmcapi_615.py` on the GMCAPI functions of `gsp_615.rs` and compares the log with NVIDIA's
//! compiled 615.71.09 `gmcapiDispatch`, `gpuSendGmcRpc_KERNEL` and `_kgspRpcDrainOneEvent`
//! (`gsp_615_gmc_vectors.rs`).
extern crate std;

use super::*;
use crate::gpu::gsp_rpc::{
    GmcApiHeader, GMCAPI_HEADER_BYTES, GMCAPI_HEADER_COMMAND_FLAGS_RESPONSE,
};
use crate::gpu::nvgmc_keys::gmcapi::FLAGS_FIRE_AND_FORGET;
use std::format;
use std::string::String;
use std::vec::Vec;

#[allow(dead_code)]
pub(super) enum GmcStep {
    Event {
        command: u32,
        size: usize,
    },
    Request {
        command: u32,
        sequence: u32,
        size: u32,
        max_response: u32,
        status: u32,
        answer_size: u32,
    },
    Drain {
        nvdm_type: u8,
        word: u32,
        sequence: u32,
        expected_func: u32,
        expected_sequence: u32,
    },
}

mod vectors {
    use super::GmcStep;
    include!("gsp_615_gmc_vectors.rs");
}

const NV_WARN_MORE_PROCESSING_REQUIRED: u32 = 0x10005;

fn fnv(b: &[u8]) -> u64 {
    let mut h = 0xcbf2_9ce4_8422_2325u64;
    for &x in b {
        h ^= u64::from(x);
        h = h.wrapping_mul(0x0000_0100_0000_01b3);
    }
    h
}

/// `gmcapiCommand(pGpu, command, data, size, NULL, NULL)` as the reference harness logs it.
fn event(log: &mut Vec<String>, command: u32, data: &[u8]) -> u32 {
    match check_gmc_event(command, data) {
        Ok(GmcEvent::ExecHsBinary(_)) | Ok(GmcEvent::Kernel(_)) => {
            log.push(format!("H {command} {}", data.len()));
            0
        }
        Ok(GmcEvent::Physical(e)) => {
            let sync = u32::from(e.flags & FLAGS_FIRE_AND_FORGET == 0);
            log.push(format!("RPC {command} {} {sync}", data.len()));
            0
        }
        Err(s) => {
            if s == gmc::ERR_INTERNAL_RM_ERROR {
                log.push(String::from("ASSERT"));
            }
            s
        }
    }
}

#[test]
fn gmcapi_matches_reference_trace() {
    let mut data = std::vec![0u8; 0x10000];
    for (i, b) in data.iter_mut().enumerate() {
        *b = (i as u32).wrapping_mul(13).wrapping_add(5) as u8;
    }
    let mut buf = std::vec![0u8; 0x10000];
    let mut log: Vec<String> = Vec::new();
    for step in vectors::SCRIPT {
        match *step {
            GmcStep::Event { command, size } => {
                log.push(format!("event {command:#x} {size}"));
                let r = event(&mut log, command, &data[..size]);
                log.push(format!("-> {r}"));
            }
            GmcStep::Request {
                command,
                sequence,
                size,
                max_response,
                status,
                answer_size,
            } => {
                log.push(format!("request {command:#x} {sequence} {size}"));
                // the caller places the request data behind the header (`portMemCopy(pRpcHdr->data, ...)`)
                let n = (size as usize).min(buf.len() - GMCAPI_HEADER_BYTES);
                buf[GMCAPI_HEADER_BYTES..GMCAPI_HEADER_BYTES + n].copy_from_slice(&data[..n]);
                match stage_gmc_request(&mut buf, command, sequence, size, max_response) {
                    Err(s) => {
                        log.push(String::from("ASSERT"));
                        log.push(format!("-> {s} {max_response} {size} 0"));
                    }
                    Ok(len) => {
                        log.push(format!("SEND 38 {len} 1 {}", fnv(&buf[..len as usize])));
                        // GSP-RM's answer, as the fake kgspSendRpc writes it
                        GmcApiHeader::response(command, answer_size, u64::from(sequence), status)
                            .encode(&mut buf)
                            .unwrap();
                        match finish_gmc_response(&buf, max_response) {
                            Err(s) => {
                                log.push(String::from("ASSERT"));
                                log.push(format!("-> {s} {max_response} {size} {sequence}"));
                            }
                            Ok((st, sz)) => {
                                assert_eq!(st, status);
                                assert_eq!(sz, if status == 0 { answer_size } else { 0 });
                                log.push(format!("-> 0 {st} {answer_size} {sequence}"));
                            }
                        }
                    }
                }
            }
            GmcStep::Drain {
                nvdm_type,
                word,
                sequence,
                expected_func,
                expected_sequence,
            } => {
                log.push(format!(
                    "drain {nvdm_type:#x} {word:#x} {sequence} {expected_func:#x} {expected_sequence}"
                ));
                buf[..64].fill(0);
                if nvdm_type == crate::gpu::gsp_rpc::NVDM_TYPE_RM_RPC {
                    buf[12..16].copy_from_slice(&word.to_le_bytes());
                    buf[24..28].copy_from_slice(&sequence.to_le_bytes());
                } else {
                    buf[0..4].copy_from_slice(&word.to_le_bytes());
                    buf[4..8].copy_from_slice(&24u32.to_le_bytes());
                    buf[8..16].copy_from_slice(&u64::from(sequence).to_le_bytes());
                }
                let r =
                    match classify_status_record(nvdm_type, &buf, expected_func, expected_sequence)
                    {
                        StatusRecord::Awaited => {
                            if nvdm_type == crate::gpu::gsp_rpc::NVDM_TYPE_GMCAPI
                                && word & GMCAPI_HEADER_COMMAND_FLAGS_RESPONSE == 0
                            {
                                log.push(String::from("ASSERT")); // NV_ASSERT(command & ..._RESPONSE)
                            }
                            NV_WARN_MORE_PROCESSING_REQUIRED
                        }
                        StatusRecord::RpcEvent { function, sequence } => {
                            log.push(format!("EV {function} {sequence}"));
                            0
                        }
                        StatusRecord::GmcEvent { command, size } => {
                            let payload = buf
                                [GMCAPI_HEADER_BYTES..GMCAPI_HEADER_BYTES + size as usize]
                                .to_vec();
                            event(&mut log, command, &payload);
                            0 // a failed event is only logged
                        }
                        StatusRecord::Ignored => 0,
                    };
                log.push(format!("-> {r}"));
            }
        }
    }
    assert_eq!(log.len(), vectors::TRACE.len(), "trace length");
    for (i, (got, want)) in log.iter().zip(vectors::TRACE.iter()).enumerate() {
        assert_eq!(got, want, "trace line {i}");
    }
}

#[test]
fn hs_binary_params_decode() {
    let mut b = [0u8; hs_params::BYTES];
    for (i, x) in b.iter_mut().enumerate() {
        *x = i as u8;
    }
    let p = HsBinaryParams::decode(&b).unwrap();
    assert_eq!(p.imem_phys_addr, 0x0706_0504_0302_0100);
    assert_eq!(p.dmem_phys_addr, 0x0f0e_0d0c_0b0a_0908);
    assert_eq!(p.ucode_imem_va, 0x2322_2120);
    assert_eq!(p.ucode_id, 0x4342_4140);
    assert_eq!(HsBinaryParams::decode(&b[..79]), None);
}
