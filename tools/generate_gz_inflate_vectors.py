#!/usr/bin/env python3
"""Record what stock RM's inflate (`src/lib/zlib/inflate.c`) makes of a set of gzip streams.

`gpu::gz_inflate` ports the decoder `gpuInitRegisterAccessMap` runs on the user register access map GSP-RM sends.
This tool compiles the stock decoder of each given open-gpu-kernel-modules tree on the host (`NVGZ_USER`, the
user-mode build the file provides), feeds it the streams in `analysis/gz-inflate/streams.json` the way
`gpuInitRegisterAccessMap` does (gzip header skipped, `utilGzGetData(0, size)`), checks every tree gives the same
answer, and writes `src/nvidia/src/gpu/gz_inflate_vectors.rs`: per stream the byte count stock returns and an FNV-1a
digest of the output.

    python3 tools/generate_gz_inflate_vectors.py --ogkm <580.178.04 tree> [--ogkm <615+ tree> ...] [--check]
    python3 tools/generate_gz_inflate_vectors.py --fresh ...   # rebuild streams.json first

`--fresh` makes the streams again: some with Python's zlib (a newer zlib may encode them differently, which is why
they are kept in streams.json), the rest written bit by bit to reach the decoder's corner cases. Streams on which
stock dereferences a NULL table, frees its tables twice or reads an uninitialized value (see gz_inflate.rs) are not recorded; the Rust
tests cover those.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STREAMS = ROOT / "analysis/gz-inflate/streams.json"
OUT = ROOT / "src/nvidia/src/gpu/gz_inflate_vectors.rs"

HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nvtypes.h"
#include "nvstatus.h"
#include "lib/zlib/inflate.h"

static unsigned long long fnv(const unsigned char *p, unsigned n)
{
    unsigned long long h = 0xcbf29ce484222325ULL;
    while (n--) { h ^= *p++; h *= 0x100000001b3ULL; }
    return h;
}

int main(int argc, char **argv)
{
    unsigned size = (unsigned)strtoul(argv[1], 0, 0);
    static unsigned char in[1 << 22];
    size_t len = fread(in, 1, sizeof(in) - 65536, stdin);
    unsigned char *out = calloc(size ? size : 1, 1);
    NvU32 got;
    if (len < 10) return 3;
#ifdef GZ_STATE_API
    PGZ_INFLATE_STATE st = NULL;
    if (utilGzAllocate(in + 10, size, &st) != NV_OK) return 2;
    got = utilGzGetData(st, 0, size, out);
    utilGzDestroy(st);
#else
    got = utilGzGetData(in + 10, size, 0, size, out);
#endif
    printf("%u %llu\n", got, fnv(out, size));
    return 0;
}
"""

# --- stream construction (--fresh) ---------------------------------------------------------------------------

GZ_HEADER = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x03"
LBASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163,
         195, 227, 258]
LEXT = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0]
DBASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073,
         4097, 6145, 8193, 12289, 16385, 24577]
DEXT = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13]
ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]


class Bits:
    def __init__(self):
        self.out, self.acc, self.n = bytearray(), 0, 0

    def put(self, v, n):
        for i in range(n):
            self.acc |= ((v >> i) & 1) << self.n
            self.n += 1
            if self.n == 8:
                self.out.append(self.acc)
                self.acc, self.n = 0, 0

    def code(self, c):
        code, length = c
        for i in reversed(range(length)):
            self.put((code >> i) & 1, 1)

    def align(self):
        if self.n:
            self.put(0, 8 - self.n)

    def done(self):
        self.align()
        return bytes(self.out)


def canon(lengths):
    count = [0] * 16
    for l in lengths:
        count[l] += 1
    count[0] = 0
    nxt, code = [0] * 16, 0
    for b in range(1, 16):
        code = (code + count[b - 1]) << 1
        nxt[b] = code
    codes = {}
    for s, l in enumerate(lengths):
        if l:
            codes[s] = (nxt[l], l)
            nxt[l] += 1
    return codes


FIXED_LIT = canon([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8)
FIXED_DIST = canon([5] * 30)


def put_match(b, lit, dist, length, back):
    i = max(i for i in range(29) if LBASE[i] <= length)
    b.code(lit[257 + i])
    b.put(length - LBASE[i], LEXT[i])
    j = max(j for j in range(30) if DBASE[j] <= back)
    b.code(dist[j])
    b.put(back - DBASE[j], DEXT[j])


def header(b, last, btype):
    b.put(1 if last else 0, 1)
    b.put(btype, 2)


def dynamic_header(b, nl, nd, cl_lengths, cl_seq):
    """cl_seq: (symbol, extra) pairs of the code length code."""
    b.put(nl - 257, 5)
    b.put(nd - 1, 5)
    nb = 19
    while nb > 4 and cl_lengths[ORDER[nb - 1]] == 0:
        nb -= 1
    b.put(nb - 4, 4)
    for i in range(nb):
        b.put(cl_lengths[ORDER[i]], 3)
    codes = canon(cl_lengths)
    for sym, extra in cl_seq:
        b.code(codes[sym])
        if sym == 16:
            b.put(extra, 2)
        elif sym == 17:
            b.put(extra, 3)
        elif sym == 18:
            b.put(extra, 7)


def gz(raw):
    return GZ_HEADER + raw


def gz_zlib(data, level, strategy=zlib.Z_DEFAULT_STRATEGY):
    c = zlib.compressobj(level, zlib.DEFLATED, -15, 9, strategy)
    raw = c.compress(data) + c.flush()
    return GZ_HEADER + raw + struct.pack("<II", zlib.crc32(data), len(data) & 0xffffffff)


def lcg(seed):
    x = seed
    while True:
        x = (x * 1103515245 + 12345) & 0x7fffffff
        yield x >> 8


def access_map_like(n, seed):
    """Runs of allowed (0xff) and denied (0x00) register words with a few mixed bytes, like an access map."""
    r = lcg(seed)
    out = bytearray()
    while len(out) < n:
        out += b"\xff" * (next(r) % 300)
        out += b"\x00" * (next(r) % 900)
        for _ in range(next(r) % 4):
            out.append(next(r) & 0xff)
    return bytes(out[:n])


def text_like(n, seed):
    words = [b"gpu", b"register", b"access", b"map", b"allow", b"deny", b"profiling", b"range", b"\n"]
    r = lcg(seed)
    out = bytearray()
    while len(out) < n:
        out += words[next(r) % len(words)] + b" "
    return bytes(out[:n])


def random_bytes(n, seed):
    r = lcg(seed)
    return bytes(next(r) & 0xff for _ in range(n))


def fixed_literals(data, last, trailer_invalid=False):
    b = Bits()
    header(b, last, 1)
    for c in data:
        b.code(FIXED_LIT[c])
    b.code(FIXED_LIT[256])
    if trailer_invalid:
        header(b, True, 3)
    return b.done()


def fresh():
    mp = access_map_like(70000, 1)
    s = []

    def add(name, size, blob, note):
        s.append({"name": name, "size": size, "note": note, "hex": blob.hex()})

    add("map_level9", len(mp), gz_zlib(mp, 9), "access-map-like data over two window flushes, zlib level 9")
    add("map_level1", len(mp), gz_zlib(mp, 1), "the same at zlib level 1")
    add("map_prefix_1000", 1000, gz_zlib(mp, 9), "the first 1000 bytes: decoding runs on to the 32 KiB flush")
    add("map_prefix_40000", 40000, gz_zlib(mp, 9), "the first 40000 bytes: decoding runs on to the 64 KiB flush")
    add("map_past_end", len(mp) + 4, gz_zlib(mp, 9), "4 bytes more than the stream holds")
    tx = text_like(5000, 2)
    add("text_fixed", len(tx), gz_zlib(tx, 9, zlib.Z_FIXED), "fixed Huffman blocks only")
    add("text_dynamic", len(tx), gz_zlib(tx, 9), "dynamic Huffman blocks")
    rb = random_bytes(1500, 3)
    add("stored", len(rb), gz_zlib(rb, 0), "a stored block")

    # an invalid block type after a non-final block that ends before the first flush: stock fails
    data = text_like(1000, 4)
    add("invalid_before_flush", 1000, gz(fixed_literals(data, last=False, trailer_invalid=True)),
        "1000 literals in a non-final block, then block type 3; no flush covered the 1000 bytes")
    add("final_at_size", 1000, gz(fixed_literals(data, last=True)), "the same block, final: flushed at its end")

    # the same invalid block after a non-final block that fills the window: the flush covers the request
    b = Bits()
    header(b, False, 1)
    b.code(FIXED_LIT[ord("a")])
    left = 32767
    while left:
        n = min(258, left)
        if n < 3:
            for _ in range(n):
                b.code(FIXED_LIT[ord("a")])
        else:
            put_match(b, FIXED_LIT, FIXED_DIST, n, 1)
        left -= n
    b.code(FIXED_LIT[256])
    header(b, True, 3)
    add("invalid_after_flush", 1000, gz(b.done()), "a 32 KiB non-final block, then block type 3: never reached")

    # a distance reaching before the first byte reads the zeroed window
    b = Bits()
    header(b, True, 1)
    b.code(FIXED_LIT[ord("A")])
    put_match(b, FIXED_LIT, FIXED_DIST, 4, 3)
    b.code(FIXED_LIT[256])
    add("distance_before_start", 5, gz(b.done()), "literal, then length 4 distance 3")

    # fixed code: distance codes 30 and 31 and length codes 286 and 287 are invalid
    for name, code in (("fixed_distance_30", (30, 5)), ("fixed_distance_31", (31, 5))):
        b = Bits()
        header(b, True, 1)
        b.code(FIXED_LIT[ord("A")])
        b.code(FIXED_LIT[257])
        b.code(code)
        b.code(FIXED_LIT[256])
        add(name, 4, gz(b.done()), "a fixed-code distance code past 29")
    for sym in (286, 287):
        b = Bits()
        header(b, True, 1)
        b.code(FIXED_LIT[ord("A")])
        b.code(FIXED_LIT[sym])
        b.put(0, 5)
        b.code(FIXED_LIT[256])
        add(f"fixed_length_{sym}", 4, gz(b.done()), "a fixed-code length symbol past 285")

    # dynamic: a repeat before any length repeats length 0; a single 1-bit distance code is accepted
    lit = [0] * 286
    lit[ord("a")], lit[256], lit[257] = 2, 2, 1
    lengths = lit[:258] + [1]
    cl = [0] * 19
    cl[16], cl[18], cl[1], cl[2] = 3, 2, 2, 2
    cl[0] = 3

    def run_lengths(ls):
        seq, i = [], 0
        while i < len(ls):
            if ls[i] == 0:
                j = i
                while j < len(ls) and ls[j] == 0 and j - i < 138:
                    j += 1
                n = j - i
                if n >= 11:
                    seq.append((18, n - 11))
                else:
                    seq.extend([(0, 0)] * n)
                i = j
            else:
                seq.append((ls[i], 0))
                i += 1
        return seq

    def dyn(seq, body, cl_lengths, nl=258, nd=1, last=True):
        b = Bits()
        header(b, last, 2)
        dynamic_header(b, nl, nd, cl_lengths, seq)
        body(b)
        return b.done()

    lc = canon(lengths[:258])
    dc = canon(lengths[258:])

    def body_ok(b):
        b.code(lc[ord("a")])
        b.code(lc[257])  # length 3
        b.code(dc[0])  # distance 1
        b.code(lc[256])

    seq = [(16, 3)] + run_lengths(lengths[6:])  # 16 first: six zero lengths
    add("repeat_first", 4, gz(dyn(seq, body_ok, cl)), "code length 16 first repeats length 0; 1-bit distance code")

    def body_dummy(b):
        b.code(lc[ord("a")])
        b.code(lc[257])
        b.code((1, 1))  # the invalid half of the single 1-bit distance code
        b.code(lc[256])

    add("distance_dummy", 4, gz(dyn(run_lengths(lengths), body_dummy, cl)),
        "the unused code of a single 1-bit distance code (every distance symbol has a length: e == 99)")

    # refused before the code length table exists (any later failure of a dynamic block corrupts stock's heap)
    over = [0] * 19
    over[0], over[1], over[2] = 1, 1, 1
    b = Bits()
    header(b, True, 2)
    b.put(1, 5)
    b.put(0, 5)
    b.put(19 - 4, 4)
    for i in range(19):
        b.put(over[ORDER[i]], 3)
    add("code_length_oversubscribed", 1, gz(b.done() + b"\0" * 16), "an oversubscribed code length code")

    b = Bits()
    header(b, True, 2)
    b.put(30, 5)
    b.put(0, 5)
    b.put(0, 4)
    add("hlit_287", 1, gz(b.done() + b"\0" * 16), "287 literal/length codes")
    b = Bits()
    header(b, True, 2)
    b.put(0, 5)
    b.put(30, 5)
    b.put(0, 4)
    add("hdist_31", 1, gz(b.done() + b"\0" * 16), "31 distance codes")

    b = Bits()
    header(b, True, 0)
    b.align()
    raw = b.done() + struct.pack("<HH", 4, 0x1234) + b"abcd"
    add("stored_complement", 4, gz(raw), "a stored length whose complement does not match")
    add("header_only", 1, GZ_HEADER + b"\x07", "block type 3")

    STREAMS.parent.mkdir(parents=True, exist_ok=True)
    STREAMS.write_text(json.dumps({"streams": s}, indent=1) + "\n")


# --- oracle ------------------------------------------------------------------------------------------------------

def tree_version(tree: Path) -> str:
    for line in (tree / "version.mk").read_text().splitlines():
        if line.startswith("NVIDIA_VERSION"):
            return line.split("=")[-1].strip()
    sys.exit(f"{tree}: no NVIDIA_VERSION")


def build(tree: Path, work: Path) -> Path:
    nv = tree / "src/nvidia"
    hdr = (nv / "inc/lib/zlib/inflate.h").read_text()
    exe = work / f"inflate-{tree_version(tree)}"
    (work / "harness.c").write_text(HARNESS)
    flags = ["-DNVGZ_USER", f"-I{tree}/src/common/sdk/nvidia/inc", f"-I{nv}/inc", f"-I{nv}/interface"]
    if "PGZ_INFLATE_STATE pGzState, NvU32 offset" in hdr:
        flags.append("-DGZ_STATE_API")
    subprocess.run(["gcc", "-O1", "-w", *flags, "-o", str(exe), str(work / "harness.c"),
                    str(nv / "src/lib/zlib/inflate.c")], check=True)
    return exe


def run(exe: Path, stream: dict):
    p = subprocess.run([str(exe), str(stream["size"])], input=bytes.fromhex(stream["hex"]),
                       capture_output=True, timeout=30)
    if p.returncode != 0:
        sys.exit(f"{exe.name}: {stream['name']}: exit {p.returncode} (a stream stock faults on is not a vector)")
    got, digest = p.stdout.split()
    return int(got), int(digest)


def render(streams, results, versions) -> str:
    lines = [
        "// Generated by tools/generate_gz_inflate_vectors.py; do not edit.",
        "// What stock utilGzGetData(0, size) returns for each stream (src/lib/zlib/inflate.c built as NVGZ_USER on",
        f"// the host, gzip header skipped as gpuInitRegisterAccessMap does): {', '.join(versions)}.",
        "// `got` is the byte count stock returns (`size` on success), `fnv` the FNV-1a digest of the output.",
        "",
        "pub struct Vector {",
        "    pub name: &'static str,",
        "    pub size: u32,",
        "    pub got: u32,",
        "    pub fnv: u64,",
        "    pub stream: &'static [u8],",
        "}",
        "",
        "#[rustfmt::skip]",
        "pub const VECTORS: &[Vector] = &[",
    ]
    for s, (got, fnv) in zip(streams, results):
        data = bytes.fromhex(s["hex"])
        body = ",".join(str(b) for b in data)
        lines.append(f"Vector{{name:{json.dumps(s['name'])},size:{s['size']},got:{got},fnv:{fnv},stream:&[{body}]}},")
    lines.append("];")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ogkm", action="append", type=Path, default=[],
                    help="open-gpu-kernel-modules tree (580.178.04 first); repeat for each release")
    ap.add_argument("--fresh", action="store_true", help="rebuild analysis/gz-inflate/streams.json first")
    ap.add_argument("--check", action="store_true", help="fail if the vectors file is out of date")
    a = ap.parse_args()
    if not a.ogkm:
        trees = os.environ.get("NV_RS_OGKM_TREES")
        if not trees:
            print("NOTE: skipping gz inflate oracle (pass --ogkm or set NV_RS_OGKM_TREES)")
            return
        a.ogkm = [Path(t) for t in trees.split(os.pathsep)]
    if a.fresh:
        fresh()
    streams = json.loads(STREAMS.read_text())["streams"]
    versions, results = [], None
    with tempfile.TemporaryDirectory() as tmp:
        for tree in a.ogkm:
            exe = build(tree.resolve(), Path(tmp))
            got = [run(exe, s) for s in streams]
            versions.append(tree_version(tree))
            if results is None:
                results = got
            elif got != results:
                diff = [s["name"] for s, x, y in zip(streams, got, results) if x != y]
                sys.exit(f"{versions[-1]} differs from {versions[0]} on {diff}: port gpu::gz_inflate per release")
    text = render(streams, results, versions)
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT.relative_to(ROOT)} is out of date: run tools/generate_gz_inflate_vectors.py")
        print("gz inflate vectors up to date")
        return
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(streams)} streams, {', '.join(versions)})")


if __name__ == "__main__":
    main()
