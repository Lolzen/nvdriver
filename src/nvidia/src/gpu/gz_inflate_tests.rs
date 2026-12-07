//! `gz_inflate` against stock `utilGzGetData` (the vectors are its recorded answers) and the cases where stock
//! faults, which have no vector.

extern crate std;
use super::*;
use std::{boxed::Box, vec, vec::Vec};

#[path = "gz_inflate_vectors.rs"]
mod vectors;

fn fnv(b: &[u8]) -> u64 {
    let mut h = 0xcbf2_9ce4_8422_2325u64;
    for &x in b {
        h ^= u64::from(x);
        h = h.wrapping_mul(0x100_0000_01b3);
    }
    h
}

fn get(stream: &[u8], size: usize) -> (Result<(), Error>, Vec<u8>) {
    let mut s = Box::new(Scratch::new());
    let mut out = vec![0u8; size];
    let r = gz_get_data(stream, &mut out, &mut s);
    (r, out)
}

#[test]
fn stock_vectors() {
    assert!(vectors::VECTORS.len() >= 20);
    for v in vectors::VECTORS {
        let (r, out) = get(v.stream, v.size as usize);
        if v.got == v.size {
            assert_eq!(r, Ok(()), "{}", v.name);
            assert_eq!(fnv(&out), v.fnv, "{}", v.name);
        } else {
            assert_eq!(v.got, 0, "{}: stock returns all or nothing", v.name);
            assert!(r.is_err(), "{}: stock fails, got {:?}", v.name, r);
        }
    }
}

fn stream(name: &str) -> &'static [u8] {
    vectors::VECTORS
        .iter()
        .find(|v| v.name == name)
        .unwrap()
        .stream
}

#[test]
fn zeroed_window_before_the_first_byte() {
    let (r, out) = get(stream("distance_before_start"), 5);
    assert_eq!(r, Ok(()));
    assert_eq!(out, b"A\0\0A\0");
}

#[test]
fn errors_name_the_cause() {
    assert_eq!(get(stream("map_past_end"), 70004).0, Err(Error::Short));
    assert_eq!(get(stream("header_only"), 1).0, Err(Error::Corrupt));
    assert_eq!(get(stream("distance_dummy"), 4).0, Err(Error::Corrupt));
    // the stream cut short: stock reads on into whatever follows it
    let s = stream("text_dynamic");
    assert_eq!(get(&s[..s.len() / 2], 5000).0, Err(Error::Truncated));
    assert_eq!(get(&s[..9], 1).0, Err(Error::Truncated));
}

/// Raw DEFLATE bits, least significant first, Huffman codes most significant first.
#[derive(Default)]
struct W {
    out: Vec<u8>,
    acc: u32,
    n: u32,
}

impl W {
    fn put(&mut self, v: u32, n: u32) {
        for i in 0..n {
            self.acc |= ((v >> i) & 1) << self.n;
            self.n += 1;
            if self.n == 8 {
                self.out.push(self.acc as u8);
                self.acc = 0;
                self.n = 0;
            }
        }
    }
    fn code(&mut self, code: u32, len: u32) {
        for i in (0..len).rev() {
            self.put((code >> i) & 1, 1);
        }
    }
    fn gz(mut self) -> Vec<u8> {
        if self.n != 0 {
            self.put(0, 8 - self.n);
        }
        let mut v = vec![0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 3];
        v.extend(self.out);
        v
    }
}

/// A dynamic block header: `nl` literal/length and `nd` distance codes, the code length code with lengths
/// `cl` (by symbol), then `seq`, each code length symbol sent as a `cl` code (all 3 bits here) with its extra bits.
fn dynamic(w: &mut W, nl: u32, nd: u32, cl: &[(u32, u32)], seq: &[(u32, u32, u32)]) {
    w.put(1, 1);
    w.put(2, 2);
    w.put(nl - 257, 5);
    w.put(nd - 1, 5);
    w.put(19 - 4, 4);
    let mut lens = [0u32; 19];
    for &(sym, len) in cl {
        lens[sym as usize] = len;
    }
    for &o in &ORDER {
        w.put(lens[o as usize], 3);
    }
    for &(code, extra, extra_bits) in seq {
        w.code(code, 3);
        w.put(extra, extra_bits);
    }
}

#[test]
fn stock_null_tables_are_refused() {
    // a zero-length stored block: stock decodes it with the freed literal table
    let mut w = W::default();
    w.put(1, 1);
    w.put(0, 2);
    w.put(0, 5);
    w.put(0, 16);
    w.put(0xffff, 16);
    assert_eq!(get(&w.gz(), 1).0, Err(Error::NullTable));

    // an all-zero code length code (nb = 4, every length 0)
    let mut w = W::default();
    w.put(1, 1);
    w.put(2, 2);
    w.put(0, 5);
    w.put(0, 5);
    w.put(0, 4);
    w.put(0, 12);
    assert_eq!(get(&w.gz(), 1).0, Err(Error::NullTable));

    // a code length code of eight 3-bit codes (symbols 0..7, code = symbol) sending only zeros: an all-zero
    // literal code
    let cl: Vec<(u32, u32)> = (0..8).map(|s| (s, 3)).collect();
    let mut w = W::default();
    let seq: Vec<(u32, u32, u32)> = (0..258).map(|_| (0, 0, 0)).collect();
    dynamic(&mut w, 257, 1, &cl, &seq);
    w.put(0, 16);
    assert_eq!(get(&w.gz(), 1).0, Err(Error::NullTable));

    // 'a' 1 bit, 256 and 257 2 bits, an all-zero distance code, then a length code
    let mut lengths = [0u32; 258];
    lengths[97] = 1;
    lengths[256] = 2;
    lengths[257] = 2;
    let seq: Vec<(u32, u32, u32)> = lengths
        .iter()
        .chain(core::iter::once(&0))
        .map(|&l| (l, 0, 0))
        .collect();
    let mut w = W::default();
    dynamic(&mut w, 258, 1, &cl, &seq);
    w.code(0, 1); // 'a'
    w.code(3, 2); // 257: canonical codes 'a' 0, 256 10, 257 11
    w.put(0, 8);
    assert_eq!(get(&w.gz(), 4).0, Err(Error::NullTable));
}

#[test]
fn stock_heap_faults_are_refused() {
    let cl: Vec<(u32, u32)> = (0..8).map(|s| (s, 3)).collect();
    // an incomplete literal code ('a' and 256 two bits each)
    let mut lengths = [0u32; 259];
    lengths[97] = 2;
    lengths[256] = 2;
    lengths[258] = 1;
    let seq: Vec<(u32, u32, u32)> = lengths.iter().map(|&l| (l, 0, 0)).collect();
    let mut w = W::default();
    dynamic(&mut w, 258, 1, &cl, &seq);
    w.put(0, 8);
    assert_eq!(get(&w.gz(), 1).0, Err(Error::Corrupt));

    // zero runs past nl + nd: code length code 18 (1 bit) and 0..=1 (2 bits)
    let mut w = W::default();
    w.put(1, 1);
    w.put(2, 2);
    w.put(0, 5);
    w.put(0, 5);
    w.put(19 - 4, 4);
    for &o in &ORDER {
        w.put(
            match o {
                18 => 1,
                0 | 1 => 2,
                _ => 0,
            },
            3,
        );
    }
    w.code(0, 1);
    w.put(127, 7);
    w.code(0, 1);
    w.put(127, 7);
    assert_eq!(get(&w.gz(), 1).0, Err(Error::Corrupt));

    // a single 1-bit code length code (symbol 9) whose unused half stock reads from an uninitialized v[]
    let mut w = W::default();
    w.put(1, 1);
    w.put(2, 2);
    w.put(0, 5);
    w.put(0, 5);
    w.put(19 - 4, 4);
    for &o in &ORDER {
        w.put(u32::from(o == 9), 3);
    }
    w.code(0, 1);
    w.code(1, 1);
    w.put(0, 32);
    assert_eq!(get(&w.gz(), 1).0, Err(Error::Corrupt));
}

#[test]
fn empty_output_reads_nothing() {
    let mut s = Box::new(Scratch::new());
    assert_eq!(gz_get_data(&[0; 10], &mut [], &mut s), Ok(()));
    assert_eq!(gz_get_data(&[0; 9], &mut [], &mut s), Err(Error::Truncated));
}
