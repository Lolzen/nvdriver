// Vectors hand-derived from stock 615.71.09 `uvm_turing_ce.c` / `uvm_ampere_ce.c` and the `clc5b5.h`/`clc7b5.h`
// field encodings (see the module comment).
use super::*;

const SYS: PhysAddress = PhysAddress {
    aperture: Aperture::System,
    address: 0x1_2345_6000,
};
const VID: PhysAddress = PhysAddress {
    aperture: Aperture::Video,
    address: 0x2_0000_0000,
};

#[test]
fn class_ids() {
    assert_eq!(CopyClass::from_class(0xc5b5), Some(CopyClass::TuringA));
    assert_eq!(CopyClass::from_class(0xc6b5), Some(CopyClass::AmpereA));
    assert_eq!(CopyClass::from_class(0xc7b5), Some(CopyClass::AmpereB));
    assert_eq!(CopyClass::from_class(0xc3b5), None);
}

#[test]
fn ada_sys_to_vid_page() {
    let mut out = [0u32; 16];
    let mut len = 0;
    assert!(push_phys_memcopy(
        CopyClass::AmpereB,
        VID,
        SYS,
        0x1000,
        false,
        Membar::Sys,
        &mut out,
        &mut len
    ));
    assert_eq!(
        &out[..len],
        &[
            0x2002_8098, // SET_SRC_PHYS_MODE, 2
            1,           // COHERENT_SYSMEM
            0,           // LOCAL_FB
            0x2004_8100, // OFFSET_IN_UPPER, 4
            0x1,
            0x2345_6000,
            0x2,
            0,
            0x2001_8106, // LINE_LENGTH_IN
            0x1000,
            0x2001_80c0, // LAUNCH_DMA
            0x0400_3186, // DISABLE_PLC | DST/SRC_PHYSICAL | DST/SRC_PITCH | FLUSH_ENABLE (SYS) | NON_PIPELINED
        ]
    );
}

#[test]
fn turing_vid_to_sys_pipelined_without_membar() {
    let mut out = [0u32; 16];
    let mut len = 0;
    assert!(push_phys_memcopy(
        CopyClass::TuringA,
        SYS,
        VID,
        0x20_0000,
        true,
        Membar::None,
        &mut out,
        &mut len
    ));
    assert_eq!(len, 12);
    assert_eq!(&out[1..3], &[0, 1]);
    assert_eq!(&out[4..8], &[0x2, 0, 0x1, 0x2345_6000]);
    assert_eq!(out[9], 0x20_0000);
    assert_eq!(out[11], 0x0000_3181);
}

#[test]
fn gpu_membar_flushes_gl() {
    let mut out = [0u32; 16];
    let mut len = 0;
    assert!(push_phys_memcopy(
        CopyClass::AmpereA,
        VID,
        VID,
        8,
        false,
        Membar::Gpu,
        &mut out,
        &mut len
    ));
    assert_eq!(out[11], 0x0200_3186);
}

#[test]
fn copies_over_4g_split_and_flush_last() {
    let mut out = [0u32; 32];
    let mut len = 0;
    assert!(push_phys_memcopy(
        CopyClass::AmpereB,
        VID,
        SYS,
        0x1_0000_0000,
        false,
        Membar::Sys,
        &mut out,
        &mut len
    ));
    assert_eq!(len, 21);
    // first launch: 0xFFFFFFFF bytes, no flush, non-pipelined
    assert_eq!(out[9], 0xffff_ffff);
    assert_eq!(out[11], 0x0400_3182);
    // second: 1 byte at +0xFFFFFFFF, flushed, pipelined
    assert_eq!(
        &out[12..17],
        &[0x2004_8100, 0x2, 0x2345_5fff, 0x2, 0xffff_ffff]
    );
    assert_eq!(out[18], 1);
    assert_eq!(out[20], 0x0400_3185);
}

#[test]
fn upper_address_is_17_bits() {
    let far = PhysAddress {
        aperture: Aperture::Video,
        address: 0xfffe_0001_0000_0000,
    };
    let mut out = [0u32; 16];
    let mut len = 0;
    assert!(push_phys_memcopy(
        CopyClass::AmpereB,
        far,
        far,
        4,
        false,
        Membar::None,
        &mut out,
        &mut len
    ));
    assert_eq!(out[4], 0x0_0001);
    assert_eq!(out[6], 0x0_0001);
}

#[test]
fn empty_copy_writes_nothing() {
    let mut out = [0u32; 4];
    let mut len = 0;
    assert!(push_phys_memcopy(
        CopyClass::AmpereB,
        VID,
        SYS,
        0,
        false,
        Membar::Sys,
        &mut out,
        &mut len
    ));
    assert_eq!(len, 0);
}

#[test]
fn short_buffer_fails() {
    let mut out = [0u32; 11];
    let mut len = 0;
    assert!(!push_phys_memcopy(
        CopyClass::AmpereB,
        VID,
        SYS,
        0x1000,
        false,
        Membar::Sys,
        &mut out,
        &mut len
    ));
    let mut len = 0;
    assert!(!push_semaphore_release(
        CopyClass::AmpereB,
        0x10_0000,
        1,
        Membar::Sys,
        &mut out[..5],
        &mut len
    ));
}

#[test]
fn semaphore_release() {
    let mut out = [0u32; 8];
    let mut len = 0;
    assert!(push_semaphore_release(
        CopyClass::AmpereB,
        0x2_0002_0000_1000,
        0x55,
        Membar::Sys,
        &mut out,
        &mut len
    ));
    assert_eq!(
        &out[..len],
        &[
            0x2003_8090,
            0x0_0002,
            0x0000_1000,
            0x55,
            0x2001_80c0,
            0x0400_000c
        ]
    );
    let mut len = 0;
    assert!(push_semaphore_release(
        CopyClass::TuringA,
        0x2000,
        7,
        Membar::Gpu,
        &mut out,
        &mut len
    ));
    assert_eq!(out[5], 0x0200_000c);
    let mut len = 0;
    assert!(push_semaphore_release(
        CopyClass::AmpereA,
        0x2000,
        7,
        Membar::None,
        &mut out,
        &mut len
    ));
    assert_eq!(out[5], 0x0000_0008);
}
