"""A CPU invalidation during a GPU's end waits while the GPU can still confirm a TLB invalidate.

From its ENDING mark until its DMA stop is confirmed, a GA10x GPU is no longer published, but ga10x.rs keeps it
reachable for HMM until nv_rs_uvm_vid_area_ending has retired every HMM mapping of it (nv_rs_uvm_hmm_gpu_unmap). The
uvm_node.c functions run on the host against a fixture whose retire pass confirms only once a scripted number of
attempts failed:

- a callback during the end goes on trying while the GPU is reachable, and the unconfirmed attempt is confirmed by a
  later one instead of leaving the GPU a writable translation;
- one that the GPU never confirms stops after NV_RS_UVM_HMM_END_MS, each try's own wait for the GPU counted (the end
  waits for nv_rs_uvm_lock, which a task reclaiming into the callback may hold), and one whose GPU is out of reach
  stops at once;
- the end's own unmap retires every block of its GPU, the orphans' too but not a lost tree's, and only those, under
  nv_rs_uvm_lock and nv_rs_hmm_lock, with one TLB invalidate a round for all of them, and tries again while the GPU is
  reachable, for at most NV_RS_UVM_HMM_END_MS, with neither lock held between two rounds;
- its eviction holds nv_rs_uvm_lock for each try and not between two.

The notifier itself (nv_rs_hmm_invalidate, hmm_adapter.c) reports an unmap of the block's pages to the deferred faults
(nv_rs_uvm_hmm_vma_unmapped) before it retires them, clamped to the block, and reports no other event.
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "kernel-open/nvidia/uvm_node.c"
ADAPTER = ROOT / "kernel-open/nvidia/hmm_adapter.c"


def definition(source, pattern, name):
    match = re.search(pattern, source)
    if match is None:
        raise AssertionError(f"{name} not found in {SOURCE}")
    return match.group()


def function(source, name):
    return definition(
        source,
        rf"(?m)^(?:static )?(?:bool |int |long |void |struct \w+ \*){name}\([^)]*\)\n\{{[\s\S]*?\n\}}",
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
    bool lost;
    struct list_head link;
    /* fixture: the range retired by the last pass, the passes (or unmaps) and the releases after a confirmation */
    u64 first, last;
    unsigned passes, released;
};
struct nv_rs_uvm_handle {
    struct list_head link;
    struct list_head hmm_blocks;
};
static struct list_head nv_rs_uvm_handles = LIST_HEAD_INIT(nv_rs_uvm_handles);
static struct list_head nv_rs_hmm_orphans = LIST_HEAD_INIT(nv_rs_hmm_orphans);

/* time in ms (HZ 1000): initial lock waits, sleeps and unconfirmed TLB waits advance it */
static unsigned long jiffies, lock_wait;
#define msecs_to_jiffies(m) ((unsigned long)(m))
#define time_after(a, b) ((long)((b) - (a)) < 0)
/* the GPU's TLB poll timeout, spent by each try it does not confirm */
#define POLL 200

/* the GPU: published (not ending), reachable for a TLB invalidate, and how many attempts fail before one confirms */
static bool published, reachable;
static unsigned failing;
static unsigned attempts, sleeps, kept_logs;
static bool uvm_locked, hmm_locked;

struct mutex { int unused; };
static struct mutex nv_rs_uvm_lock;
static void mutex_lock(struct mutex *m)
{
    assert(m == &nv_rs_uvm_lock && !uvm_locked && !hmm_locked);
    jiffies += lock_wait;
    uvm_locked = true;
}
static void mutex_unlock(struct mutex *m) { assert(m == &nv_rs_uvm_lock && uvm_locked && !hmm_locked); uvm_locked = false; }
static void nv_rs_hmm_lock(void)
{
    assert(!hmm_locked);
    jiffies += lock_wait;
    lock_wait = 0;
    hmm_locked = true;
}
static void nv_rs_hmm_unlock(void) { assert(hmm_locked); hmm_locked = false; }
/* neither lock is held across a wait; a file closed then takes its blocks out of the lists */
static struct nv_rs_hmm_block *closes;
static void msleep(unsigned ms)
{
    assert(ms == 1 && !hmm_locked && !uvm_locked);
    sleeps++;
    jiffies += ms;
    if (closes) {
        closes->link.prev->next = closes->link.next;
        closes->link.next->prev = closes->link.prev;
        closes = NULL;
    }
}
#define pr_err_ratelimited(...) (kept_logs++)
#define pr_err(...) (kept_logs++)

bool nv_rs_uvm_hmm_gpu_ending(u32 gpu_id) { assert(hmm_locked); (void)gpu_id; return !published; }
bool nv_rs_uvm_hmm_gpu_flushable(u32 gpu_id) { assert(hmm_locked); (void)gpu_id; return published || reachable; }

/* one TLB invalidate of the GPU: confirmed once `failing` attempts failed, each failure spending POLL */
static bool confirms(void)
{
    attempts++;
    if (!(published || reachable) || failing) {
        if (failing)
            failing--;
        jiffies += POLL;
        return false;
    }
    return true;
}

static bool nv_rs_uvm_hmm_tlb_invalidate(u32 gpu_id) { assert(hmm_locked); (void)gpu_id; return confirms(); }

static bool nv_rs_uvm_hmm_retire_pass(struct nv_rs_hmm_block *block, u64 first, u64 last)
{
    assert(hmm_locked);
    block->passes++;
    block->first = first;
    block->last = last;
    return confirms();
}

/* every block has a page to retire */
static bool nv_rs_uvm_hmm_retire_unmap(struct nv_rs_hmm_block *block, u64 first, u64 last, bool *mapped_left)
{
    assert(hmm_locked);
    (void)mapped_left;
    block->passes++;
    block->first = first;
    block->last = last;
    return true;
}

static void nv_rs_uvm_hmm_retire_release(struct nv_rs_hmm_block *block, u64 first, u64 last)
{
    assert(hmm_locked && first == 0 && last == NV_RS_HMM_BLOCK_PAGES - 1);
    block->released++;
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

    /* a GPU that never confirms during its end: NV_RS_UVM_HMM_END_MS from the first try, its TLB waits counted, then
     * the pages stay held */
    reset(false, true, 1000000);
    unsigned long t0 = jiffies;
    invalidate(&b, 0x40000000, 0x40001000);
    assert(kept_logs == 1 && attempts > 1 && sleeps == attempts - 1);
    assert(jiffies - t0 <= NV_RS_UVM_HMM_END_MS + POLL + 1);
    assert(b.invalidating == 0);

    /* out of reach (the end retired its mappings, or its hardware is gone): one attempt */
    reset(false, false, 0);
    invalidate(&b, 0x40000000, 0x40001000);
    assert(attempts == 1 && sleeps == 0 && kept_logs == 1);

    /* outside the block: nothing to do */
    reset(false, false, 0);
    invalidate(&b, 0x50000000, 0x50001000);
    assert(attempts == 0);

    /* the end's unmap: every block of the GPU, whole, an orphan's too but not a lost tree's, and no other GPU's;
     * one TLB invalidate for all of them, then each block's released pages go */
    struct nv_rs_uvm_handle h1 = { 0 }, h2 = { 0 };
    struct nv_rs_hmm_block a1 = block_at(7), a2 = block_at(9), c1 = block_at(7), o1 = block_at(7), o2 = block_at(7);
    struct nv_rs_hmm_block *all[] = { &a1, &a2, &c1, &o1, &o2 };
    o2.lost = true;
    h1.hmm_blocks.next = h1.hmm_blocks.prev = &h1.hmm_blocks;
    h2.hmm_blocks.next = h2.hmm_blocks.prev = &h2.hmm_blocks;
    list_add_tail(&h1.link, &nv_rs_uvm_handles);
    list_add_tail(&h2.link, &nv_rs_uvm_handles);
    list_add_tail(&a1.link, &h1.hmm_blocks);
    list_add_tail(&a2.link, &h1.hmm_blocks);
    list_add_tail(&c1.link, &h2.hmm_blocks);
    list_add_tail(&o1.link, &nv_rs_hmm_orphans);
    list_add_tail(&o2.link, &nv_rs_hmm_orphans);
    reset(false, true, 0);
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(a1.passes == 1 && c1.passes == 1 && o1.passes == 1 && a2.passes == 0 && o2.passes == 0);
    assert(attempts == 1 && a1.released == 1 && c1.released == 1 && o1.released == 1 && o2.released == 0);
    assert(kept_logs == 0 && sleeps == 0);
    assert(a1.first == 0 && a1.last == NV_RS_HMM_BLOCK_PAGES - 1 && o1.last == NV_RS_HMM_BLOCK_PAGES - 1);
    assert(!uvm_locked && !hmm_locked);

    /* Each initial lock wait exceeds the budget. The first failed flush must still get a retry. */
    for (unsigned k = 0; k < 5; k++)
        all[k]->passes = all[k]->released = 0;
    reset(false, true, 1);
    lock_wait = NV_RS_UVM_HMM_END_MS + 1;
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(a1.passes == 2 && c1.passes == 2 && o1.passes == 2 && attempts == 2 && sleeps == 1 && kept_logs == 0);
    assert(a1.released == 1 && c1.released == 1 && o1.released == 1);

    /* never confirmed: tried for NV_RS_UVM_HMM_END_MS in all, one TLB wait a round whatever the number of blocks,
     * then logged and nothing released */
    for (unsigned k = 0; k < 5; k++)
        all[k]->passes = all[k]->released = 0;
    reset(false, true, 1000000);
    t0 = jiffies;
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(kept_logs == 1 && attempts == a1.passes && attempts > 1 && sleeps == attempts - 1);
    assert(jiffies - t0 <= NV_RS_UVM_HMM_END_MS + POLL + 1);
    assert(a1.released == 0 && c1.released == 0 && o1.released == 0);

    /* a block that goes between two rounds is not visited again */
    for (unsigned k = 0; k < 5; k++)
        all[k]->passes = all[k]->released = 0;
    reset(false, true, 1);
    closes = &c1;
    nv_rs_uvm_hmm_gpu_unmap(7);
    assert(a1.passes == 2 && o1.passes == 2 && c1.passes == 1 && attempts == 2 && sleeps == 1 && kept_logs == 0);
    assert(a1.released == 1 && o1.released == 1 && c1.released == 0);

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
        define(source, "NV_RS_UVM_HMM_END_MS"),
        function(source, "nv_rs_uvm_hmm_invalidate"),
        function(source, "nv_rs_uvm_hmm_gpu_block_step"),
        function(source, "nv_rs_uvm_hmm_gpu_blocks_step"),
        function(source, "nv_rs_uvm_hmm_gpu_unmap"),
        CHECKS,
    )


RETIRE_FIXTURE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
typedef uint64_t u64;
struct nv_rs_hmm_block {
    unsigned gpu_id, slot[2];
    void *dev;
    bool mapped[2], held[2];
    u64 dma[2], pfn[2], stale_dma[2], stale_pfn[2];
};
#define test_bit(i, bits) ((bits)[i])
#define clear_bit(i, bits) ((bits)[i] = false)
static bool test_and_set_bit(u64 i, bool *bits) { bool old = bits[i]; bits[i] = true; return old; }
static bool test_and_clear_bit(u64 i, bool *bits) { bool old = bits[i]; bits[i] = false; return old; }

static unsigned clears[2], flushes, gets[2], pfn_puts[2], unmaps[2];
static bool nv_rs_uvm_hmm_clear_pte(const unsigned *slot, unsigned gpu_id)
{
    clears[*slot]++;
    return *slot != 1 || clears[1] > 1;
}
/* the deferred-page notification of the real one (nv_rs_uvm_hmm_unmapped) has nothing to resolve here */
static bool nv_rs_uvm_hmm_cleared(struct nv_rs_hmm_block *block, u64 i)
{
    return nv_rs_uvm_hmm_clear_pte(&block->slot[i], block->gpu_id);
}
static bool nv_rs_uvm_hmm_tlb_invalidate(unsigned gpu_id)
{
    assert(clears[0] == 1 && clears[1] == (flushes ? 2 : 1));
    flushes++;
    return flushes != 2;
}
static void nv_rs_hmm_pfn_get(u64 pfn) { assert(pfn == 10 || pfn == 11); gets[pfn - 10]++; }
static void nv_rs_hmm_pfn_put(u64 pfn)
{
    if (!pfn) return; /* stale_drop also passes an empty PFN */
    assert((pfn == 10 && flushes == 1) || (pfn == 11 && flushes == 3));
    pfn_puts[pfn - 10]++;
}
static void nv_rs_hmm_dma_unmap(void *dev, u64 dma)
{
    assert((dma == 20 && flushes == 1) || (dma == 21 && flushes == 3));
    unmaps[dma - 20]++;
}
"""

RETIRE_CHECKS = r"""
int main(void)
{
    struct nv_rs_hmm_block b = {
        .slot = {0, 1}, .mapped = {true, true}, .dma = {20, 21}, .pfn = {10, 11},
    };
    /* A confirmed flush releases only the page whose PTE was cleared. */
    assert(!nv_rs_uvm_hmm_retire_pass(&b, 0, 1));
    assert(flushes == 1 && !b.mapped[0] && !b.held[0] && !b.dma[0] && !b.pfn[0]);
    assert(unmaps[0] == 1 && pfn_puts[0] == 1);
    assert(b.mapped[1] && b.held[1] && b.dma[1] == 21 && b.pfn[1] == 11);
    assert(gets[1] == 1 && !unmaps[1] && !pfn_puts[1]);

    /* The second PTE now clears, but its flush fails. Retry the flush alone before releasing the page. */
    assert(!nv_rs_uvm_hmm_retire_pass(&b, 0, 1));
    assert(flushes == 2 && !b.mapped[1] && b.held[1] && b.dma[1] == 21 && b.pfn[1] == 11);
    assert(!unmaps[1] && !pfn_puts[1]);
    assert(nv_rs_uvm_hmm_retire_pass(&b, 0, 1));
    assert(flushes == 3 && clears[0] == 1 && clears[1] == 2);
    assert(!b.mapped[1] && !b.held[1] && !b.dma[1] && !b.pfn[1]);
    for (unsigned i = 0; i < 2; i++)
        assert(gets[i] == 1 && pfn_puts[i] == 1 && unmaps[i] == 1);
    return 0;
}
"""

UNMAP_FIXTURE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define max(a, b) ((a) > (b) ? (a) : (b))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
enum mmu_notifier_event {
    MMU_NOTIFY_UNMAP, MMU_NOTIFY_CLEAR, MMU_NOTIFY_PROTECTION_VMA, MMU_NOTIFY_PROTECTION_PAGE, MMU_NOTIFY_SOFT_DIRTY,
    MMU_NOTIFY_RELEASE, MMU_NOTIFY_MIGRATE, MMU_NOTIFY_EXCLUSIVE,
};
struct mmu_notifier_range { u64 start, end; enum mmu_notifier_event event; void *owner; bool blockable; };
struct mmu_interval_notifier { unsigned long seq; };
struct nv_rs_hmm_notifier { struct mmu_interval_notifier mni; u64 cookie; };
#define NV_RS_HMM_BLOCK_SIZE (2ULL << 20)
#define NV_RS_HMM_BLOCK_PAGES 4
#define READ_ONCE(x) (x)
struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD_INIT(name) { &(name), &(name) }
static void list_add(struct list_head *node, struct list_head *head)
{
    node->next = head->next;
    node->prev = head;
    head->next->prev = node;
    head->next = node;
}
#define list_for_each_entry(pos, head, member)                                                                       \
    for (pos = container_of((head)->next, __typeof__(*pos), member); &pos->member != (head);                         \
         pos = container_of(pos->member.next, __typeof__(*pos), member))
#define list_for_each_entry_safe(pos, n, head, member)                                                               \
    for (pos = container_of((head)->next, __typeof__(*pos), member),                                                 \
        n = container_of(pos->member.next, __typeof__(*pos), member);                                                \
         &pos->member != (head); pos = n, n = container_of(n->member.next, __typeof__(*n), member))
#define test_bit(i, bits) ((bits)[i])
struct mm_struct { int unused; };
struct nv_rs_hmm_block {
    struct list_head link;
    struct mm_struct *mm;
    void *notifier;
    u32 gpu_id;
    u64 va_space, start, end;
    bool kept, treeless, mapped[NV_RS_HMM_BLOCK_PAGES], held[NV_RS_HMM_BLOCK_PAGES];
    u64 dma[NV_RS_HMM_BLOCK_PAGES], stale_dma[NV_RS_HMM_BLOCK_PAGES], stale_pfn[NV_RS_HMM_BLOCK_PAGES];
};
struct nv_rs_uvm_handle { struct list_head link, hmm_blocks; bool mm_notifier; };
static struct list_head nv_rs_uvm_handles = LIST_HEAD_INIT(nv_rs_uvm_handles);
static struct list_head nv_rs_hmm_orphans = LIST_HEAD_INIT(nv_rs_hmm_orphans);
static u64 nv_rs_uvm_hmm_tree_losses;
struct mutex { bool locked; };
static struct mutex nv_rs_hmm_mutex;
static void mutex_lock(struct mutex *m) { assert(!m->locked); m->locked = true; }
static void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = false; }
static void nv_rs_hmm_lock(void) { mutex_lock(&nv_rs_hmm_mutex); }
static void nv_rs_hmm_unlock(void) { mutex_unlock(&nv_rs_hmm_mutex); }
static void nv_rs_uvm_hmm_page_drop(struct nv_rs_hmm_block *block, u64 i) { block->dma[i] = 0; }
static void nv_rs_uvm_hmm_orphan_free(struct nv_rs_hmm_block *block) { assert(false); }
static struct nv_rs_hmm_block *nv_rs_uvm_hmm_block_alloc(struct mm_struct *mm)
{
    return calloc(1, sizeof(struct nv_rs_hmm_block));
}
static void kvfree(void *p) { free(p); }
static int nv_rs_hmm_notifier_insert(struct mm_struct *mm, u64 start, u64 size, u64 cookie, void **out)
{
    *out = (void *)(uintptr_t)cookie;
    return 0;
}
static void mmu_interval_set_seq(struct mmu_interval_notifier *mni, unsigned long seq) { mni->seq = seq; }
static bool mmu_notifier_range_blockable(const struct mmu_notifier_range *range) { return range->blockable; }
static int owner;
static void *nv_rs_hmm_devmem_owner_id(void) { return &owner; }

static unsigned gone, retired;
static u64 gone_start, gone_end;
static void nv_rs_uvm_hmm_mapping_gone(u32 gpu_id, u64 va_space, u64 start, u64 end)
{
    assert(nv_rs_hmm_mutex.locked && gpu_id == 3 && va_space == 0x7000 && !retired);
    gone++;
    gone_start = start;
    gone_end = end;
}
static void nv_rs_uvm_hmm_invalidate(u64 cookie, u64 start, u64 end)
{
    assert(nv_rs_hmm_mutex.locked && cookie && start < end);
    retired++;
}
"""

UNMAP_CHECKS = r"""
static struct mm_struct mm;
static struct nv_rs_uvm_handle file = { .hmm_blocks = LIST_HEAD_INIT(file.hmm_blocks), .mm_notifier = true };
static struct nv_rs_hmm_block *block;

/* the fault worker's lookup of a page of the block, collected when `losses` trees had gone */
static bool look_up(u64 losses)
{
    struct nv_rs_hmm_block *found = nv_rs_uvm_hmm_block(&file, &mm, 3, 0x7000, 0x40001000, 0x40000000, 0x40200000);

    assert(found && (!block || found == block));
    block = found;
    return nv_rs_uvm_hmm_block_live(block, losses);
}

static bool notify(enum mmu_notifier_event event, void *by, bool blockable)
{
    struct nv_rs_hmm_notifier n = { .cookie = (u64)(uintptr_t)block };
    struct mmu_notifier_range range = {
        .start = 0x3ff00000, .end = 0x40003000, .event = event, .owner = by, .blockable = blockable,
    };

    gone = retired = 0;
    return nv_rs_hmm_invalidate(&n.mni, &range, 5);
}

int main(void)
{
    static const enum mmu_notifier_event others[] = {
        MMU_NOTIFY_CLEAR, MMU_NOTIFY_PROTECTION_VMA, MMU_NOTIFY_PROTECTION_PAGE, MMU_NOTIFY_MIGRATE,
    };

    list_add(&file.link, &nv_rs_uvm_handles);
    /* a new block found for a page whose tree went meanwhile reports nothing; one found for a live tree does */
    nv_rs_uvm_hmm_tree_gone(3, 0x7000);
    assert(!look_up(0) && notify(MMU_NOTIFY_UNMAP, NULL, true) && !gone && retired == 1);
    assert(look_up(1) && notify(MMU_NOTIFY_UNMAP, NULL, true));
    assert(gone == 1 && retired == 1 && gone_start == 0x40000000 && gone_end == 0x40003000);
    /* the mapping stays: the pages are retired, nothing is reported */
    for (unsigned i = 0; i < sizeof(others) / sizeof(others[0]); i++)
        assert(notify(others[i], NULL, true) && !gone && retired == 1);
    /* the driver's own migration, the mm's release, and a range that may not block */
    assert(notify(MMU_NOTIFY_MIGRATE, &owner, true) && !gone && !retired);
    assert(notify(MMU_NOTIFY_RELEASE, NULL, true) && !gone && !retired);
    assert(!notify(MMU_NOTIFY_CLEAR, NULL, false) && !gone && !retired);
    /* its tree went: another process's tree may have its name, so only the block's pages are retired */
    nv_rs_uvm_hmm_tree_gone(3, 0x7000);
    assert(notify(MMU_NOTIFY_UNMAP, NULL, true) && !gone && retired == 1);
    /* a page collected before that does not bring the reports back, one of a new tree of the file does */
    assert(!look_up(1) && notify(MMU_NOTIFY_UNMAP, NULL, true) && !gone && retired == 1);
    assert(look_up(2) && notify(MMU_NOTIFY_UNMAP, NULL, true) && gone == 1 && retired == 1);
    /* another tree's end leaves the block as it is */
    nv_rs_uvm_hmm_tree_gone(3, 0x8000);
    assert(notify(MMU_NOTIFY_UNMAP, NULL, true) && gone == 1 && retired == 1);
    free(block);
    assert(!nv_rs_hmm_mutex.locked);
    return 0;
}
"""

EVICT_FIXTURE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define NV_RS_UVM_DEVMEM_GPUS 4
struct mutex { bool locked; };
static struct mutex nv_rs_uvm_devmem_mutex, nv_rs_uvm_lock;
static void mutex_lock(struct mutex *m)
{
    assert(!m->locked && (m == &nv_rs_uvm_lock) == nv_rs_uvm_devmem_mutex.locked);
    m->locked = true;
}
static void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = false; }
struct nv_rs_hmm_devmem { bool dead; unsigned busy_tries, roots, puts; };
static struct { u32 gpu_id; struct nv_rs_hmm_devmem *devmem; } nv_rs_uvm_devmem[NV_RS_UVM_DEVMEM_GPUS];
static unsigned tries_made, sleeps, warned;
static void msleep(unsigned ms)
{
    assert(ms == 1 && !nv_rs_uvm_lock.locked && nv_rs_uvm_devmem_mutex.locked);
    sleeps++;
}
#define pr_warn(...) (warned++)
static bool nv_rs_uvm_hmm_gpu_evictable(void *block, u64 hmm_pfn, void *ctx) { return true; }
static bool nv_rs_hmm_devmem_dead(const struct nv_rs_hmm_devmem *d) { return d->dead; }
static u32 nv_rs_hmm_devmem_evict(struct nv_rs_hmm_devmem *d, bool (*evictable)(void *, u64, void *), void *ctx,
                                  bool rm_locked)
{
    assert(nv_rs_uvm_lock.locked && !d->dead && evictable == nv_rs_uvm_hmm_gpu_evictable && !ctx && rm_locked);
    tries_made++;
    return tries_made <= d->busy_tries ? 2 : 0;
}
static bool nv_rs_hmm_devmem_take_empty_root(struct nv_rs_hmm_devmem *d, u64 *offset, u32 *handle)
{
    if (!d->roots || warned)
        return false;
    *offset = 0;
    *handle = d->roots--;
    return true;
}
static void nv_rs_uvm_hmm_vram_root_free(u32 gpu_id, u32 handle) { assert(gpu_id == 5 && handle); }
static void nv_rs_hmm_devmem_set_dead(struct nv_rs_hmm_devmem *d) { assert(!nv_rs_uvm_lock.locked); d->dead = true; }
static bool nv_rs_hmm_devmem_has_roots(const struct nv_rs_hmm_devmem *d) { return d->roots; }
static void nv_rs_hmm_devmem_put(struct nv_rs_hmm_devmem *d) { d->puts++; }
"""

EVICT_CHECKS = r"""
static void evict(struct nv_rs_hmm_devmem *d)
{
    tries_made = sleeps = warned = 0;
    nv_rs_uvm_devmem[1].gpu_id = 5;
    nv_rs_uvm_devmem[1].devmem = d;
    nv_rs_uvm_hmm_gpu_evict(5);
    assert(!nv_rs_uvm_lock.locked && !nv_rs_uvm_devmem_mutex.locked);
}

int main(void)
{
    struct nv_rs_hmm_devmem now = { .roots = 2 }, later = { .roots = 1, .busy_tries = 3 };
    struct nv_rs_hmm_devmem never = { .roots = 1, .busy_tries = ~0u };

    evict(&now);
    assert(tries_made == 1 && !sleeps && !warned && now.dead && now.puts == 1 && !nv_rs_uvm_devmem[1].devmem);
    evict(&later);
    assert(tries_made == 4 && sleeps == 3 && !warned && later.dead && later.puts == 1);
    /* pages that never move: given up, the device retired with its roots kept */
    evict(&never);
    assert(tries_made == NV_RS_UVM_HMM_EVICT_TRIES && warned == 1 && never.dead && !never.puts);
    assert(nv_rs_uvm_devmem[1].devmem == &never);
    /* a retired device is not evicted again */
    evict(&never);
    assert(!tries_made);
    return 0;
}
"""


class HmmEndInvalidateTest(unittest.TestCase):
    def test_the_eviction_at_the_end_holds_no_uvm_lock_between_its_tries(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.run_fixture((
            EVICT_FIXTURE,
            define(source, "NV_RS_UVM_HMM_EVICT_TRIES"),
            function(source, "nv_rs_uvm_hmm_gpu_evict"),
            EVICT_CHECKS,
        ))

    def test_the_notifier_reports_an_unmap_of_a_live_tree_and_no_other_event(self):
        source = SOURCE.read_text(encoding="utf-8")
        helpers = ("vma_unmapped", "tree_gone", "block", "block_live")
        self.run_fixture((
            UNMAP_FIXTURE,
            *(function(source, "nv_rs_uvm_hmm_" + h) for h in helpers),
            function(ADAPTER.read_text(encoding="utf-8"), "nv_rs_hmm_invalidate"),
            UNMAP_CHECKS,
        ))

    def test_confirmed_flush_retries_failed_pte_clear_before_release(self):
        source = SOURCE.read_text(encoding="utf-8")
        helpers = ("stale_drop", "page_drop", "page_hold", "retire_unmap", "retire_release", "retire_pass")
        self.run_fixture((RETIRE_FIXTURE, *(function(source, "nv_rs_uvm_hmm_" + h) for h in helpers), RETIRE_CHECKS))

    def test_an_invalidation_during_the_end_waits_while_the_gpu_can_confirm(self):
        self.run_fixture(program(SOURCE.read_text(encoding="utf-8")))

    def run_fixture(self, parts):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "uvm-hmm-end-invalidate.c"
            binary = Path(tmp) / "uvm-hmm-end-invalidate"
            src.write_text("\n".join(parts))
            subprocess.run(
                [os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                 "-Wno-unused-parameter", "-Wno-unused-function", src, "-o", binary],
                check=True,
            )
            subprocess.run([binary], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
