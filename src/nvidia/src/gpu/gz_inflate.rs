//! The DEFLATE decoder stock RM runs on the user register access map GSP-RM sends compressed
//! (`src/lib/zlib/inflate.c`, `utilGzGetData`, the same algorithm in 580.178.04, 615.71.09, 620.85.02 and
//! 621.73.03; only its allocation wrapper changed).
//!
//! Stock is the table-driven decoder of gzip 1.2.4 run through a 32 KiB sliding window. This is a canonical
//! bit-at-a-time decoder (the codes are the same canonical Huffman codes) that keeps the window's observable
//! behaviour:
//!
//! - the output is produced into the window and handed out only when the window is full (32 KiB) or the last
//!   block ends (`flush_window`); `utilGzGetData(0, size)` keeps decoding until such a flush has covered `size`
//!   bytes, so an error in the stream after byte `size` but before that flush point fails the call;
//! - the window starts zeroed (`utilGzInit`), so a distance that reaches back before the first byte reads 0;
//! - an incomplete set of code lengths is accepted only when its longest code is 1 bit (`return y != 0 && g != 1`;
//!   stock corrupts its heap on a refused set, see below);
//!   `huft_build` fills the codes it leaves unused with invalid entries (`e == 99`) when every symbol of the set has
//!   a length, and decoding one fails the stream;
//! - a repeat (`16`) before any length repeats length 0 (`l = 0`);
//! - `nl > 286` or `nd > 30` and a repeat past `nl + nd` fail the block.
//!
//! Where stock dereferences a NULL table (a zero-length stored block, which it decodes with the freed literal
//! table; an all-zero code length or literal code; a length code in a block whose distance code is all zero),
//! corrupts its heap (any failure of a dynamic block once its code length table is built: `dynamic_huft_build`
//! leaves `td` pointing into that table or a freed table in the state, and `huft_destroy` frees it; the stock host
//! build aborts) or reads past the stream (a stream that ends before `size` bytes, or one that needs bits past its
//! end), this decoder fails instead. So it does on an unused code of an accepted incomplete set some of whose
//! symbols have no length: stock's `huft_build` lacks gzip's `n = x[g]`, so such an entry takes an uninitialized
//! `v[]` value as its symbol. None of these happens on a stream GSP-RM produced.

/// The gzip member header `gpuInitRegisterAccessMap` skips without looking at it.
pub const GZ_HEADER_BYTES: usize = 10;
/// `GZ_SLIDE_WINDOW_SIZE`: the output is flushed in units of this many bytes.
pub const WINDOW: usize = 32768;

const MAX_BITS: usize = 15;
const MAX_LIT: usize = 288;
const MAX_DIST: usize = 30;
const MAX_LENGTHS: usize = 286 + 30;

/// Why a stream did not inflate.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    /// The stream needs bits past the end of the input.
    Truncated,
    /// A bad block type, stored length complement, code length set, or a code the tables mark invalid.
    Corrupt,
    /// A table stock leaves NULL is used (see the module documentation).
    NullTable,
    /// The last block ended before the output was full.
    Short,
}

/// One canonical Huffman code: the number of codes of each length and the symbols ordered by code.
#[derive(Clone, Copy)]
pub struct Huffman {
    count: [u16; MAX_BITS + 1],
    symbol: [u16; MAX_LIT],
    /// The longest code length (`g`); 0 for an all-zero set.
    max: u8,
}

/// The decoder's working state, large enough that the kernel keeps it on the heap. All-zero bytes are a valid
/// value.
pub struct Scratch {
    lit: Huffman,
    dist: Huffman,
    lengths: [u8; MAX_LENGTHS],
}

impl Scratch {
    pub const fn new() -> Self {
        const H: Huffman = Huffman {
            count: [0; MAX_BITS + 1],
            symbol: [0; MAX_LIT],
            max: 0,
        };
        Self {
            lit: H,
            dist: H,
            lengths: [0; MAX_LENGTHS],
        }
    }
}

impl Default for Scratch {
    fn default() -> Self {
        Self::new()
    }
}

/// What `huft_build` returns for a set of code lengths.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Built {
    /// Complete, or incomplete with a 1-bit longest code (`GZ_STATE_HUFT_OK`).
    Ok,
    /// All lengths zero: `GZ_STATE_HUFT_OK` with a NULL table.
    Empty,
    /// Incomplete (`GZ_STATE_HUFT_INCOMP`).
    Incomplete,
    /// Oversubscribed (`GZ_STATE_HUFT_ERROR`).
    Over,
}

impl Huffman {
    fn build(&mut self, lengths: &[u8]) -> Built {
        let mut i = 0;
        while i <= MAX_BITS {
            self.count[i] = core::hint::black_box(0);
            i += 1;
        }
        for &l in lengths {
            self.count[l as usize] += 1;
        }
        if self.count[0] as usize == lengths.len() {
            self.max = 0;
            return Built::Empty;
        }
        let mut max = MAX_BITS;
        while self.count[max] == 0 {
            max -= 1;
        }
        self.max = max as u8;
        // Kraft sum up to the longest code: `y` in huft_build
        let mut left: i32 = 1;
        let mut len = 1;
        while len <= max {
            left = (left << 1) - i32::from(self.count[len]);
            if left < 0 {
                return Built::Over;
            }
            len += 1;
        }
        let mut offs = [0u16; MAX_BITS + 1];
        let mut len = 1;
        while len < MAX_BITS {
            offs[len + 1] = offs[len] + self.count[len];
            len += 1;
        }
        for (sym, &l) in lengths.iter().enumerate() {
            if l != 0 {
                self.symbol[offs[l as usize] as usize] = sym as u16;
                offs[l as usize] += 1;
            }
        }
        if left != 0 && max != 1 {
            Built::Incomplete
        } else {
            Built::Ok
        }
    }

    /// The next symbol, or `None` for a code `huft_build` filled with an invalid entry (after reading the longest
    /// code's bits).
    fn decode(&self, bits: &mut Bits) -> Result<Option<u16>, Error> {
        let (mut code, mut first, mut index) = (0i32, 0i32, 0i32);
        let mut len = 1;
        while len <= self.max as usize {
            code |= bits.get(1)? as i32;
            let count = i32::from(self.count[len]);
            if code - count < first {
                return Ok(Some(self.symbol[(index + (code - first)) as usize]));
            }
            index += count;
            first = (first + count) << 1;
            code <<= 1;
            len += 1;
        }
        Ok(None)
    }
}

struct Bits<'a> {
    input: &'a [u8],
    pos: usize,
    buf: u32,
    cnt: u32,
}

impl Bits<'_> {
    fn get(&mut self, need: u32) -> Result<u32, Error> {
        let mut val = self.buf;
        while self.cnt < need {
            let b = *self.input.get(self.pos).ok_or(Error::Truncated)?;
            self.pos += 1;
            val |= u32::from(b) << self.cnt;
            self.cnt += 8;
        }
        self.buf = val >> need;
        self.cnt -= need;
        Ok(val & ((1u32 << need) - 1))
    }

    /// `n = k & 7; DUMPBITS(n)`: drop the bits up to the next byte boundary.
    fn align(&mut self) {
        self.buf = 0;
        self.cnt = 0;
    }
}

struct Out<'a> {
    out: &'a mut [u8],
    total: usize,
}

impl Out<'_> {
    /// Store one byte; `true` once a flush has covered the whole output.
    fn put(&mut self, b: u8) -> bool {
        if let Some(slot) = self.out.get_mut(self.total) {
            *slot = b;
        }
        self.total += 1;
        self.total.is_multiple_of(WINDOW) && self.total >= self.out.len()
    }

    /// The byte `dist` back; the zeroed window before the first byte. Past the output the value is not kept
    /// (nothing reads it).
    fn back(&self, dist: usize) -> u8 {
        if dist > self.total {
            return 0;
        }
        self.out.get(self.total - dist).copied().unwrap_or(0)
    }
}

const LBASE: [u16; 29] = [
    3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131,
    163, 195, 227, 258,
];
const LEXT: [u8; 29] = [
    0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0,
];
const DBASE: [u16; 30] = [
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537,
    2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577,
];
const DEXT: [u8; 30] = [
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13,
    13,
];
/// `border`: the order the code length code lengths arrive in.
const ORDER: [u8; 19] = [
    16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15,
];

/// Decode the literal/length and distance codes of one block. `Ok(true)` once the output is done.
fn codes(bits: &mut Bits, out: &mut Out, lit: &Huffman, dist: &Huffman) -> Result<bool, Error> {
    if lit.max == 0 {
        return Err(Error::NullTable);
    }
    loop {
        let sym = lit.decode(bits)?.ok_or(Error::Corrupt)? as usize;
        if sym < 256 {
            if out.put(sym as u8) {
                return Ok(true);
            }
            continue;
        }
        if sym == 256 {
            return Ok(false);
        }
        // 286 and 287 (fixed code only) carry `cplext` 99
        let l = sym - 257;
        if l >= LBASE.len() {
            return Err(Error::Corrupt);
        }
        let len = usize::from(LBASE[l]) + bits.get(LEXT[l].into())? as usize;
        if dist.max == 0 {
            return Err(Error::NullTable);
        }
        let d = dist.decode(bits)?.ok_or(Error::Corrupt)? as usize;
        if d >= DBASE.len() {
            return Err(Error::Corrupt);
        }
        let back = usize::from(DBASE[d]) + bits.get(DEXT[d].into())? as usize;
        let mut n = 0;
        while n < len {
            if out.put(out.back(back)) {
                return Ok(true);
            }
            n += 1;
        }
    }
}

/// `fixed_huft_build`: the fixed literal/length code (288 symbols) and the 30-symbol 5-bit distance code, left
/// incomplete as stock builds it (codes 30 and 31 are invalid).
fn fixed(s: &mut Scratch) {
    let mut i = 0;
    while i < MAX_LIT {
        s.lengths[i] = match i {
            0..=143 => 8,
            144..=255 => 9,
            256..=279 => 7,
            _ => 8,
        };
        i += 1;
    }
    let _ = s.lit.build(&s.lengths[..MAX_LIT]);
    let mut i = 0;
    while i < MAX_DIST {
        s.lengths[i] = 5;
        i += 1;
    }
    let _ = s.dist.build(&s.lengths[..MAX_DIST]);
}

/// `dynamic_huft_build`.
fn dynamic(bits: &mut Bits, s: &mut Scratch) -> Result<(), Error> {
    let nl = bits.get(5)? as usize + 257;
    let nd = bits.get(5)? as usize + 1;
    let nb = bits.get(4)? as usize + 4;
    if nl > 286 || nd > 30 {
        return Err(Error::Corrupt);
    }
    let mut cl = [0u8; 19];
    for &o in ORDER.iter().take(nb) {
        cl[o as usize] = bits.get(3)? as u8;
    }
    // the code length code lives in the literal slot until the literal code replaces it
    match s.lit.build(&cl) {
        Built::Ok => {}
        Built::Empty => return Err(Error::NullTable),
        Built::Incomplete | Built::Over => return Err(Error::Corrupt),
    }
    let n = nl + nd;
    let (mut i, mut last) = (0usize, 0u8);
    while i < n {
        let sym = s.lit.decode(bits)?.ok_or(Error::Corrupt)?;
        let (rep, val) = match sym {
            0..=15 => {
                last = sym as u8;
                (1, last)
            }
            16 => (3 + bits.get(2)? as usize, last),
            17 => {
                last = 0;
                (3 + bits.get(3)? as usize, 0)
            }
            _ => {
                last = 0;
                (11 + bits.get(7)? as usize, 0)
            }
        };
        if i + rep > n {
            return Err(Error::Corrupt);
        }
        let mut r = 0;
        while r < rep {
            s.lengths[i] = val;
            i += 1;
            r += 1;
        }
    }
    let Scratch { lit, dist, lengths } = s;
    match lit.build(&lengths[..nl]) {
        Built::Ok => {}
        // stock decodes with the NULL table
        Built::Empty => {}
        Built::Incomplete | Built::Over => return Err(Error::Corrupt),
    }
    match dist.build(&lengths[nl..n]) {
        Built::Ok | Built::Empty => Ok(()),
        Built::Incomplete | Built::Over => Err(Error::Corrupt),
    }
}

/// Inflate the raw DEFLATE stream `input` into `out` the way `utilGzGetData(state, 0, out.len(), out)` does,
/// succeeding where it returns `out.len()`.
pub fn inflate(input: &[u8], out: &mut [u8], s: &mut Scratch) -> Result<(), Error> {
    if out.is_empty() {
        return Ok(());
    }
    let mut bits = Bits {
        input,
        pos: 0,
        buf: 0,
        cnt: 0,
    };
    let mut out = Out { out, total: 0 };
    loop {
        let last = bits.get(1)? == 1;
        let done = match bits.get(2)? {
            0 => {
                bits.align();
                let len = bits.get(16)?;
                if len != !bits.get(16)? & 0xffff {
                    return Err(Error::Corrupt);
                }
                if len == 0 {
                    return Err(Error::NullTable);
                }
                let mut done = false;
                let mut n = 0;
                while n < len && !done {
                    done = out.put(bits.get(8)? as u8);
                    n += 1;
                }
                done
            }
            1 => {
                fixed(s);
                codes(&mut bits, &mut out, &s.lit, &s.dist)?
            }
            2 => {
                dynamic(&mut bits, s)?;
                codes(&mut bits, &mut out, &s.lit, &s.dist)?
            }
            _ => return Err(Error::Corrupt),
        };
        if done {
            return Ok(());
        }
        if last {
            // the final flush
            return if out.total >= out.out.len() {
                Ok(())
            } else {
                Err(Error::Short)
            };
        }
    }
}

/// `gpuInitRegisterAccessMap`: skip the gzip header and inflate exactly `out.len()` bytes.
pub fn gz_get_data(compressed: &[u8], out: &mut [u8], s: &mut Scratch) -> Result<(), Error> {
    let body = compressed.get(GZ_HEADER_BYTES..).ok_or(Error::Truncated)?;
    inflate(body, out, s)
}

#[cfg(test)]
#[path = "gz_inflate_tests.rs"]
mod tests;
