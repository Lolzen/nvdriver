//! `regops`: the access map and the checks `subdeviceCtrlCmdGpuExecRegOps_cmn` makes before its RPC.

extern crate std;
use super::*;
use std::{boxed::Box, vec, vec::Vec};

const R: RegOps = RegOps {
    max_per_rpc: 100,
    access_map_compressed_max: 4096,
    access_map_ranges_max: 4096,
};

#[test]
fn permissions_follow_stock_bounds() {
    let mut map = vec![0u8; 8];
    assert_eq!(set_permissions(&mut map, 4, 12, true), Ok(()));
    assert_eq!(map[0], 0b1110);
    assert!(user_access(Some(&map), 8));
    assert!(!user_access(Some(&map), 9));
    assert!(!user_access(Some(&map), 0));
    assert!(!user_access(Some(&map), 64 * 4));
    assert!(!user_access(None, 8));
    assert_eq!(
        set_permissions(&mut map, 2, 4, true),
        Err(status::INVALID_ARGUMENT)
    );
    assert_eq!(
        set_permissions(&mut map, 0, 6, true),
        Err(status::INVALID_ARGUMENT)
    );
    assert_eq!(
        set_permissions(&mut map, 64 * 4, 0, true),
        Err(status::INVALID_ARGUMENT)
    );
    assert_eq!(
        set_permissions(&mut map, 60 * 4, 20, true),
        Err(status::INVALID_ARGUMENT)
    );
    assert_eq!(
        set_permissions_in_bulk(&mut map, &[0; 12], true),
        Err(status::INVALID_ARGUMENT)
    );
}

fn access_params(size: u32, compressed: &[u8], ranges: &[(u32, u32)]) -> Vec<u8> {
    let mut p = vec![0u8; access_map_params_bytes(&R)];
    idx::put_u32(&mut p, 0, size);
    idx::put_u32(&mut p, 4, compressed.len() as u32);
    p[8..8 + compressed.len()].copy_from_slice(compressed);
    let at = 8 + R.access_map_compressed_max as usize;
    idx::put_u32(&mut p, at, (ranges.len() * 8) as u32);
    for (i, &(o, s)) in ranges.iter().enumerate() {
        idx::put_u32(&mut p, at + 4 + i * 8, o);
        idx::put_u32(&mut p, at + 8 + i * 8, s);
    }
    p
}

#[test]
fn access_map_without_data_allows_all_but_profiling() {
    let p = access_params(6, &[], &[(0, 8)]);
    assert_eq!(access_map_bytes(&p), 8);
    let mut map = vec![0u8; 8];
    let mut s = Box::new(gz_inflate::Scratch::new());
    assert_eq!(build_access_map(&R, &p, &mut map, true, &mut s), Ok(()));
    assert_eq!(map, [0xfc, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff]);
    let mut map = vec![0u8; 8];
    assert_eq!(build_access_map(&R, &p, &mut map, false, &mut s), Ok(()));
    assert_eq!(map, [0xff; 8]);
    // a stream that does not inflate to the map size
    let p = access_params(8, &[0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 3, 7], &[]);
    assert_eq!(
        build_access_map(&R, &p, &mut map, true, &mut s),
        Err(status::INFLATE_COMPRESSED_DATA_FAILED)
    );
}

fn op(offset: u32, status_byte: u8) -> [u8; REG_OP_BYTES] {
    let mut o = [0u8; REG_OP_BYTES];
    o[2] = status_byte;
    idx::put_u32(&mut o, 12, offset);
    o
}

#[test]
fn exec_checks_in_stock_order() {
    let mut p = ExecParams::parse(&[0; PARAMS_BYTES]).unwrap();
    assert_eq!(
        exec_checks(&p, None, 0x100_0000, false, None),
        Err(status::INVALID_PARAM_STRUCT)
    );
    p.count = 2;
    assert_eq!(
        exec_checks(&p, None, 0x100_0000, false, None),
        Err(status::INVALID_PARAM_STRUCT)
    );
    let mut ops: Vec<u8> = [op(8, 0x55), op(0x100_0000, 0x55)].concat();
    p.h_client_target = 1;
    assert_eq!(
        exec_checks(&p, Some(&mut ops), 0x100_0000, true, None),
        Err(status::INVALID_PARAM_STRUCT)
    );
    p.h_client_target = 0;
    // transactional: stops at the first refused offset
    assert_eq!(
        exec_checks(&p, Some(&mut ops), 0x100_0000, true, None),
        Err(status::INVALID_ARGUMENT)
    );
    assert_eq!((ops[2], ops[34]), (0, op_status::INVALID_OFFSET));
    p.non_transactional = true;
    let map = [0b100u8; 4];
    assert_eq!(
        exec_checks(&p, Some(&mut ops), 0x100_0000, false, Some(&map)),
        Ok(())
    );
    assert_eq!((ops[2], ops[34]), (0, op_status::INVALID_OFFSET));
    assert_eq!(param_copy(0, 0), Ok(0));
    assert_eq!(param_copy(0, 0x1000), Err(status::INVALID_ARGUMENT));
    assert_eq!(param_copy(1, 0), Err(status::INVALID_ARGUMENT));
    assert_eq!(param_copy(32768, 0x1000), Ok(1 << 20));
    assert_eq!(param_copy(32769, 0x1000), Err(status::INVALID_ARGUMENT));
    // regOpCount x 32 past NvU32: an invalid size, not a small one
    assert_eq!(
        param_copy(0x0800_0001, 0x1000),
        Err(status::INVALID_ARGUMENT)
    );
}
