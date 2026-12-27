#!/usr/bin/env python3
"""HMM H4 check for nvidia_rs: pages of malloc()/mmap() memory move to video memory on a GPU fault and back to system
memory on the next CPU access (uvm_hmm_migration=1).

Run as the desktop user while nvidia_rs is loaded with uvm_kchan=1 uvm_r620_faults=3 and, for the migration itself,
uvm_hmm_migration=1. Without it (or under the stock driver) the same checks are the comparison run: the values must
be the same, only the INFO lines (video memory used, CPU read-back time) differ. Prints one line per check and
"RESULT PASS" or "RESULT FAIL (n)". With the argument "leave" it only runs the GPU over fresh memory and exits with
the pages still where the GPU left them (case 26 runs that as a child process: teardown with pages on the GPU).
"""
import ctypes as C
import mmap
import resource
import struct
import subprocess
import sys
import time

PTX = rb"""
.version 7.0
.target sm_52
.address_size 64
.visible .entry add_one(.param .u64 p, .param .u32 n)
{
    .reg .pred %p<2>;
    .reg .b32 %r<8>;
    .reg .b64 %rd<4>;
    ld.param.u64 %rd1, [p];
    ld.param.u32 %r1, [n];
    mov.u32 %r2, %ctaid.x;
    mov.u32 %r3, %ntid.x;
    mov.u32 %r4, %tid.x;
    mad.lo.s32 %r5, %r2, %r3, %r4;
    setp.ge.u32 %p1, %r5, %r1;
    @%p1 bra DONE;
    mul.wide.u32 %rd2, %r5, 4;
    add.s64 %rd3, %rd1, %rd2;
    ld.global.u32 %r6, [%rd3];
    add.u32 %r7, %r6, 1;
    st.global.u32 [%rd3], %r7;
DONE:
    ret;
}
.visible .entry store_index(.param .u64 p, .param .u32 n)
{
    .reg .pred %p<2>;
    .reg .b32 %r<8>;
    .reg .b64 %rd<4>;
    ld.param.u64 %rd1, [p];
    ld.param.u32 %r1, [n];
    mov.u32 %r2, %ctaid.x;
    mov.u32 %r3, %ntid.x;
    mov.u32 %r4, %tid.x;
    mad.lo.s32 %r5, %r2, %r3, %r4;
    setp.ge.u32 %p1, %r5, %r1;
    @%p1 bra DONE;
    mul.wide.u32 %rd2, %r5, 4;
    add.s64 %rd3, %rd1, %rd2;
    xor.b32 %r6, %r5, 0x5a5a0000;
    st.global.u32 [%rd3], %r6;
DONE:
    ret;
}
"""

CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS = 88
WORDS_PER_PAGE = 1024
N = 16 << 18  # 16 MiB of u32: eight 2 MiB blocks, 4096 pages
KEY = 0x5A5A0000
# Private anonymous memory, as malloc() gives (Python adds MAP_ANONYMOUS for fileno -1).
PRIVATE = mmap.MAP_PRIVATE

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(f"{'OK  ' if ok else 'FAIL'} {name}: {got!r} (want {want!r})", flush=True)
    return ok


def info(text):
    print(f"INFO {text}", flush=True)


def residency(address, size):
    """Where the pages of [address, address + size) are, from /proc/self/pagemap, without touching them: (in system
    memory, swap-type entry, not populated). This test swaps nothing, so a swap-type entry is a device-private page
    (in video memory, migrate_to_ram on a CPU access). The same helper is in hmm_migrate_check.py and
    hmm_prefetch_check.py: both run with python3 -I, which puts no script directory on the import path."""
    first, count = address >> 12, size >> 12
    with open("/proc/self/pagemap", "rb") as pagemap:
        pagemap.seek(first * 8)
        data = pagemap.read(count * 8)
    present = swapped = 0
    for (entry,) in struct.iter_unpack("<Q", data):
        if entry >> 63 & 1:
            present += 1
        elif entry >> 62 & 1:
            swapped += 1
    return present, swapped, count - present - swapped


def where(label, address, size):
    present, device, none = residency(address, size)
    info(f"pages {label}: {device} device-private (video memory), {present} in system memory, {none} not populated")


def cpu_faults():
    """CPU page faults of this process so far, minor and major: reading back a page that sits in video memory (a
    device-private page) faults (migrate_to_ram), one in system memory does not. Stock's nvidia-uvm reports such a fault
    as a major one, nvidia_rs as a minor one."""
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_minflt + usage.ru_majflt


cuda = C.CDLL("libcuda.so.1")


def cu(name, *args):
    status = getattr(cuda, name)(*args)
    if status != 0:
        print(f"{name} -> {status}", flush=True)
    return status


def launch(function, address, count):
    pointer = C.c_uint64(address)
    n = C.c_uint32(count)
    params = (C.c_void_p * 2)(C.addressof(pointer), C.addressof(n))
    status = cu("cuLaunchKernel", function, (count + 255) // 256, 1, 1, 256, 1, 1, 0, None, params, None)
    if status == 0:
        status = cu("cuCtxSynchronize")
    return status


def free_mib():
    free, total = C.c_size_t(), C.c_size_t()
    cu("cuMemGetInfo_v2", C.byref(free), C.byref(total))
    return free.value >> 20


def sample(count):
    """Word indices checked per page: the first, one in the middle and the last."""
    for page in range(count // WORDS_PER_PAGE):
        base = page * WORDS_PER_PAGE
        yield base
        yield base + WORDS_PER_PAGE // 2
        yield base + WORDS_PER_PAGE - 1


def mismatches(values, count, expect):
    """(number of sampled words that differ, first such index) over every page."""
    bad, first = 0, None
    for i in sample(count):
        if values[i] != expect(i):
            bad += 1
            if first is None:
                first = i
    return bad, first


def fresh(count):
    buffer = mmap.mmap(-1, count * 4, flags=PRIVATE)
    return buffer, (C.c_uint32 * count).from_buffer(buffer)


if cu("cuInit", 0) != 0:
    sys.exit(1)
device = C.c_int()
cu("cuDeviceGet", C.byref(device), 0)
context = C.c_void_p()
cu("cuCtxCreate_v2", C.byref(context), 0, device)
module = C.c_void_p()
if cu("cuModuleLoadData", C.byref(module), C.c_char_p(PTX)) != 0:
    sys.exit(1)
add_one, store_index = C.c_void_p(), C.c_void_p()
cu("cuModuleGetFunction", C.byref(add_one), module, b"add_one")
cu("cuModuleGetFunction", C.byref(store_index), module, b"store_index")

if len(sys.argv) > 1 and sys.argv[1] == "leave":
    # GPU-only use of fresh memory, then exit: the pages stay wherever the GPU fault put them.
    keep, keep_values = fresh(4 * N)
    status = launch(store_index, C.addressof(keep_values), 4 * N)
    print(f"leave: store_index status {status}, free {free_mib()} MiB", flush=True)
    sys.exit(0 if status == 0 else 1)

pageable = C.c_int(-1)
cu("cuDeviceGetAttribute", C.byref(pageable), CU_DEVICE_ATTRIBUTE_PAGEABLE_MEMORY_ACCESS, device)
check("pageableMemoryAccess", pageable.value, 1)
if pageable.value != 1:
    print("RESULT FAIL (pageable memory access is off: nvidia_rs needs uvm_kchan=1 uvm_r620_faults=3)", flush=True)
    sys.exit(1)

# 1. the GPU writes first: untouched pages start as zero pages (on the GPU with migration), then the CPU reads them
#    back (with migration: migrate_to_ram)
before = free_mib()
first, first_values = fresh(N)
check("GPU writes untouched memory", launch(store_index, C.addressof(first_values), N), 0)
info(f"video memory used by 16 MiB GPU-written pages: {before - free_mib()} MiB "
     f"(with migration about 16, without about 0)")
where("the GPU wrote", C.addressof(first_values), N * 4)
start, faults = time.monotonic(), cpu_faults()
check("CPU reads what the GPU wrote (sampled words, every page)",
      mismatches(first_values, N, lambda i: i ^ KEY), (0, None))
faults = cpu_faults() - faults
info(f"CPU read-back of 16 MiB: {1000 * (time.monotonic() - start):.0f} ms")
# the clearest sign of migration: CPU faults while reading pages the GPU wrote (8 or more for 16 MiB when they moved
# to video memory: one per migrated range, up to one per page; 0 when they stayed in system memory)
info(f"CPU faults while reading back: {faults} -> {'MIGRATED' if faults >= 8 else 'not migrated'}")

# 2. back and forth: per round the CPU writes one word of every page (the page comes back) and the GPU adds 1 to
#    every word (the page goes to the GPU again)
cpu_rounds = 0
for round_ in range(1, 9):
    for page in range(N // WORDS_PER_PAGE):
        first_values[page * WORDS_PER_PAGE] += 1
    cpu_rounds += 1
    if launch(add_one, C.addressof(first_values), N) != 0:
        check(f"GPU round {round_}", "launch failed", 0)
        break
    bad = mismatches(first_values, N, lambda i, r=round_, c=cpu_rounds:
                     (i ^ KEY) + r + (c if i % WORDS_PER_PAGE == 0 else 0))
    if not check(f"round {round_}: CPU and GPU writes both kept", bad, (0, None)):
        break

# 3. the CPU writes first, then the GPU: system pages migrate to the GPU and their contents with them
second, second_values = fresh(N)
for i in sample(N):
    second_values[i] = i
check("GPU adds 1 to CPU-written memory", launch(add_one, C.addressof(second_values), N), 0)
check("CPU sees the CPU values plus 1",
      mismatches(second_values, N, lambda i: i + 1), (0, None))

# 4. munmap while the pages are on the GPU, then new memory at the same size
check("GPU writes before munmap", launch(store_index, C.addressof(second_values), N), 0)
del second_values
try:
    second.close()
except BufferError:
    info("munmap skipped: the buffer is still referenced")
third, third_values = fresh(N)
check("GPU on new memory after munmap", launch(store_index, C.addressof(third_values), N), 0)
check("its pages read back", mismatches(third_values, N, lambda i: i ^ KEY), (0, None))

# 5. another process leaves 64 MiB on the GPU and exits: teardown brings the pages home; this one keeps working
before = free_mib()
child = subprocess.run([sys.executable, "-I", __file__, "leave"], capture_output=True, text=True, timeout=120)
print(child.stdout.strip(), flush=True)
check("process that left pages on the GPU exits cleanly", child.returncode, 0)
time.sleep(1)
info(f"video memory after that process ended: {before - free_mib()} MiB more used than before (want about 0)")
check("GPU here still works after it", launch(add_one, C.addressof(third_values), N), 0)
check("and its pages are right", mismatches(third_values, N, lambda i: (i ^ KEY) + 1), (0, None))

print("RESULT", "PASS" if fails == 0 else f"FAIL ({fails})", flush=True)
sys.exit(1 if fails else 0)
