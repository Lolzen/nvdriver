"""A CPU invalidation during a GPU's end waits while the GPU can still confirm a TLB invalidate.

From its ENDING mark until its DMA stop is confirmed, a GA10x GPU is no longer published, but ga10x.rs keeps it
reachable for HMM until nv_rs_uvm_vid_area_ending has retired every HMM mapping of it (nv_rs_uvm_hmm_gpu_unmap). The
uvm_node.c functions run on the host against a fixture whose retire pass confirms only once a scripted number of
attempts failed:

- a callback during the end goes on trying while the GPU is reachable, and the unconfirmed attempt is confirmed by a
  later one instead of leaving the GPU a writable translation;
- one that the GPU never confirms stops after NV_RS_UVM_HMM_END_TRIES attempts (the end waits for nv_rs_uvm_lock,
  which a task reclaiming into the callback may hold), and one whose GPU is out of reach stops at once;
- the end's own unmap retires every block of its GPU, and only those, under nv_rs_uvm_lock and nv_rs_hmm_lock, and
  tries again while the GPU is reachable.
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "kernel-open/nvidia/uvm_node.c"


def definition(source, pattern, name):
    match = re.search(pattern, source)
    if match is None:
        raise AssertionError(f"{name} not found in {SOURCE}")
    return match.group()


def function(source, name):
    return definition(
        source,
        rf"(?m)^(?:static )?(?:bool|int|long|void) {name}\([^)]*\)\n\{{[\s\S]*?\n\}}",
        name,
    )


def define(source, name):
    return definition(source, rf"(?m)^#define {name} .*$", name)


FIXTURE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

typedef uint32_t u32;
typedef uint64_t u64;
#define PAGE_SHIFT 12
#define NV_RS_HMM_BLOCK_SIZE (2ULL << 20)
#define NV_RS_HMM_BLOCK_PAGES 512
#define max(a, b) ((a) > (b) ? (a) : (b))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))

struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD_INIT(name) { &(name), &(name) }
static void list_add_tail(struct list_head *node, struct list_head *head)
{
    node->prev = head->prev;
    node->next = head;
    head->prev->next = node;
    head->prev = node;
}
#define list_for_each_entry(pos, head, member)                                                                       \
    for (pos = container_of((head)->next, __typeof__(*pos), member); &pos->member != (head);                         \
         pos = container_of(pos->member.next, __typeof__(*pos), member))

struct nv_rs_hmm_block {
    u32 gpu_id;
    u64 start, end;
    int invalidating;
    struct list_head link;
    /* fixture: the range retired by the last pass */
    u64 first, last;
    unsigned passes;
};
struct nv_rs_uvm_handle {
    struct list_head link;
    struct list_head hmm_blocks;
};
static struct list_head nv_rs_uvm_handles = LIST_HEAD_INIT(nv_rs_uvm_handles);

/* the GPU: published (not ending), reachable for a TLB invalidate, and how many attempts fail before one confirms */
static bool published, reachable;
static unsigned failing;
static unsigned attempts, sleeps, kept_logs;
static bool uvm_locked, hmm_locked;

struct mutex { int unused; };
static struct mutex nv_rs_uvm_lock;
static void mutex_lock(struct mutex *m) { assert(m == &nv_rs_uvm_lock && !uvm_locked && !hmm_locked); uvm_locked = true; }
static void mutex_unlock(struct mutex *m) { assert(m == &nv_rs_uvm_lock && uvm_locked && !hmm_locked); uvm_locked = false; }
static void nv_rs_hmm_lock(void) { assert(!hmm_locked); hmm_locked = true; }
static void nv_rs_hmm_unlock(void) { assert(hmm_locked); hmm_locked = false; }
static void msleep(unsigned ms) { assert(ms == 1 && !hmm_locked); sleeps++; }
#define pr_err_ratelimited(...) (kept_logs++)
#define pr_err(...) (kept_logs++)

bool nv_rs_uvm_hmm_gpu_ending(u32 gpu_id) { assert(hmm_locked); (void)gpu_id; return !published; }
bool nv_rs_uvm_hmm_gpu_flushable(u32 gpu_id) { assert(hmm_locked); (void)gpu_id; return published || reachable; }

static bool nv_rs_uvm_hmm_retire_pass(struct nv_rs_hmm_block *block, u64 first, u64 last)
{
    assert(hmm_locked);
    attempts++;
    block->passes++;
    block->first = first;
    block->last = last;
    if (!(published || reachable) || failing) {
        if (failing)
            failing--;
        return false;
    }
    return true;
}
"""

CHECKS = r"""
static void reset(bool is_published, bool is_reachable, unsigned fail)
{
    published = is_published;
    reachable = is_reachable;
    failing = fail;
    attempts = sleeps = kept_logs = 0;
}

/* the notifier calls it under nv_rs_hmm_lock */
static void invalidate(struct nv_rs_hmm_block *b, u64 start, u64 end)
{
    nv_rs_hmm_lock();
    nv_rs_uvm_hmm_invalidate((u64)(uintptr_t)b, start, end);
    nv_rs_hmm_unlock();
}

static struct nv_rs_hmm_block block_at(u32 gpu_id)
{
    struct nv_rs_hmm_block b = { .gpu_id = gpu_id, .start = 0x40000000, .end = 0x40200000 };
    return b;
}

int main(void)
{
    struct nv_rs_hmm_block b = block_at(1);

    /* a live GPU: tried until confirmed */
    reset(true, true, 5);
    invalidate(&b, 0x40001000, 0x40003000);
    assert(attempts == 6 && sleeps == 5 && kept_logs == 0 && b.invalidating == 0);
    assert(b.first == 1 && b.last == 2);

    /* its end has begun, but it can still confirm: the unconfirmed attempt does not end the wait */
    reset(false, true, 3);
    invalidate(&b, 0x40000000, 0x40001000);
    assert(attempts == 4 && sleeps == 3 && kept_logs == 0 && b.invalidating == 0);

    /* a GPU that never confirms during its end: NV_RS_UVM_HMM_END_TRIES attempts, then the pages stay held */
    reset(false, true, 1000000);
    invalidate(&b, 0x40000000, 0x40001000);
    assert(attempts == NV_RS_UVM_HMM_END_TRIES && sleeps == NV_RS_UVM_HMM_END_TRIES - 1 && kept_logs == 1);
    assert(b.invalidating == 0);

    /* out of reach (the end retired its mappings, or its hardware is gone): one attempt */
    reset(false, false, 0);
    invalidate(&b, 0x40000000, 0x40001000);
    assert(attempts == 1 && sleeps == 0 && kept_logs == 1);

    /* outside the block: nothing to do */
    reset(false, false, 0);
    invalidate(&b, 0x50000000, 0x50001000);
    assert(attempts == 0);

    /* the end's unmap: every block of the GPU, whole, and no other GPU's */
    struct nv_rs_uvm_handle h1 = { 0 }, h2 = { 0 };
    struct nv_rs_hmm_block a1 = block_at(7), a2 = block_at(9), c1 = block_at(7);
    h1.hmm_blocks.next = h1.hmm_blocks.prev = &h1.hmm_blocks;
    h2.hmm_blocks.next = h2.hmm_blocks.prev = &h2.hmm_blocks;
    list_add_tail(&h1.link, &nv_rs_uvm_handles);
    list_add_tail(&h2.link, &nv_rs_uvm_handles);
    list_add_tail(&a1.link, &h1.hmm_blocks);
    list_add_tail(&a2.link, &h1.hmm_blocks);
    list_add_tail(&c1.link, &h2.hmm_blocks);
    reset(false, true, 0);
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(a1.passes == 1 && c1.passes == 1 && a2.passes == 0 && kept_logs == 0 && sleeps == 0);
    assert(a1.first == 0 && a1.last == NV_RS_HMM_BLOCK_PAGES - 1);
    assert(!uvm_locked && !hmm_locked);

    /* an attempt not confirmed is tried again while the GPU is reachable */
    reset(false, true, 1);
    a1.passes = c1.passes = 0;
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(a1.passes == 2 && c1.passes == 2 && sleeps == 1 && kept_logs == 0);

    /* never confirmed: NV_RS_UVM_HMM_END_TRIES rounds, then logged */
    reset(false, true, 1000000);
    a1.passes = 0;
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(a1.passes == NV_RS_UVM_HMM_END_TRIES && sleeps == NV_RS_UVM_HMM_END_TRIES - 1 && kept_logs == 1);

    /* out of reach: one round, logged */
    reset(false, false, 0);
    a1.passes = 0;
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(a1.passes == 1 && sleeps == 0 && kept_logs == 1);
    assert(!uvm_locked && !hmm_locked);
    puts("ok");
    return 0;
}
"""


def program(source):
    return (
        FIXTURE,
        define(source, "NV_RS_UVM_HMM_END_TRIES"),
        function(source, "nv_rs_uvm_hmm_invalidate"),
        function(source, "nv_rs_uvm_hmm_gpu_unmap"),
        CHECKS,
    )


class HmmEndInvalidateTest(unittest.TestCase):
    def test_an_invalidation_during_the_end_waits_while_the_gpu_can_confirm(self):
        source = SOURCE.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "uvm-hmm-end-invalidate.c"
            binary = Path(tmp) / "uvm-hmm-end-invalidate"
            src.write_text("\n".join(program(source)))
            subprocess.run(
                [os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                 "-Wno-unused-parameter", "-Wno-unused-function", src, "-o", binary],
                check=True,
            )
            subprocess.run([binary], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
