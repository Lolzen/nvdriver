"""HMM H3 in uvm_node.c on the host: the block table, the GPU side of an invalidation and the deferred pass.

The functions are taken from kernel-open/nvidia/uvm_node.c as they are and compiled against a fixture that
stands in for the kernel and the Rust side, so the test follows the code (reports/hmm-rea/README.md §11.7-11.9).
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "kernel-open/nvidia/uvm_node.c").read_text()


def definition(start):
    """The top-level definition that begins with `start`: a function up to its closing brace, a struct up to `};`."""
    index = SOURCE.index(start)
    is_struct = start.startswith("struct ") and "(" not in start
    end = SOURCE.index("\n};\n" if is_struct else "\n}\n", index)
    return SOURCE[index:end + 3]


def line(start):
    index = SOURCE.index(start)
    return SOURCE[index:SOURCE.index("\n", index) + 1]


FIXTURE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint32_t u32;
typedef uint64_t u64;
typedef int spinlock_t;
typedef int wait_queue_head_t;
struct mm_struct { int id; };
struct file { int unused; };
struct nv_rs_hmm_notifier { int id; };
struct list_head { struct list_head *next, *prev; };

#define PAGE_SHIFT 12
#define EBUSY 16
#define ESRCH 3
#define EFAULT 14
#define ENOMEM 12
#define GFP_KERNEL_ACCOUNT 0
#define LIST_HEAD(name) struct list_head name = { &(name), &(name) }
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define list_entry(ptr, type, member) container_of(ptr, type, member)
#define list_for_each_entry(pos, head, member) \
    for (pos = list_entry((head)->next, __typeof__(*pos), member); &pos->member != (head); \
         pos = list_entry(pos->member.next, __typeof__(*pos), member))
#define list_for_each_entry_safe(pos, n, head, member) \
    for (pos = list_entry((head)->next, __typeof__(*pos), member), \
         n = list_entry(pos->member.next, __typeof__(*pos), member); &pos->member != (head); \
         pos = n, n = list_entry(n->member.next, __typeof__(*n), member))
#define READ_ONCE(x) (x)
#define max(a, b) ((a) > (b) ? (a) : (b))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define WARN_ON(c) (assert(!(c)), (c))
#define pr_err(...) printf(__VA_ARGS__)
#define pr_info(...) printf(__VA_ARGS__)
#define pr_info_ratelimited(...) printf(__VA_ARGS__)

static void INIT_LIST_HEAD(struct list_head *h) { h->next = h->prev = h; }
static void list_add(struct list_head *n, struct list_head *h)
{
    n->next = h->next; n->prev = h; h->next->prev = n; h->next = n;
}
static void list_del(struct list_head *e) { e->prev->next = e->next; e->next->prev = e->prev; }
static void spin_lock(spinlock_t *l) { assert(!*l); *l = 1; }
static void spin_unlock(spinlock_t *l) { assert(*l); *l = 0; }
static void wake_up(wait_queue_head_t *q) { (void)q; }
static void *kvzalloc(size_t size, int flags) { (void)flags; return calloc(1, size); }
static void kvfree(void *p) { free(p); }

/* the kernel side the code calls, recorded */
static bool hmm_locked, uvm_locked, node_locked;
static bool node_busy, uvm_busy;
static int inserts, insert_fail, removes, unmaps, tlb_invalidates, tlb_fail, mmap_locks, dma_maps;
static u64 insert_start, insert_length, unmapped[64];
static u64 written_offsets[64]; static int writes;
static struct nv_rs_hmm_notifier notifiers[16];

static void nv_rs_hmm_lock(void) { assert(!hmm_locked); hmm_locked = true; }
static void nv_rs_hmm_unlock(void) { assert(hmm_locked); hmm_locked = false; }
static int nv_rs_hmm_notifier_insert(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
                                     struct nv_rs_hmm_notifier **out)
{
    (void)mm; (void)cookie;
    assert(mmap_locks == 1);
    if (insert_fail)
        return -ENOMEM;
    insert_start = start; insert_length = length;
    *out = &notifiers[inserts++];
    return 0;
}
static void nv_rs_hmm_notifier_remove(struct nv_rs_hmm_notifier *n) { (void)n; assert(!hmm_locked); removes++; }
static void nv_rs_hmm_dma_unmap(void *dev, u64 dma) { assert(dev == (void *)0xde5); unmapped[unmaps++] = dma; }
static void nv_rs_uvm_write64_for_dev(void *dev, void *cpu, u64 dma, bool coherent, u32 offset, u64 val)
{
    (void)dma; (void)coherent;
    assert(hmm_locked && dev == (void *)0x7ee && cpu && val == 0);
    written_offsets[writes++] = offset;
}
static bool nv_rs_uvm_hmm_tlb_invalidate(u32 gpu_id)
{
    assert(hmm_locked && gpu_id == 7);
    tlb_invalidates++;
    return !tlb_fail;
}
static void mmap_read_lock(struct mm_struct *mm) { (void)mm; assert(!uvm_locked && !node_locked); mmap_locks++; }
static void mmap_read_unlock(struct mm_struct *mm) { (void)mm; mmap_locks--; }

/* one VMA per test, and the pages hmm_range_fault hands out */
static u64 vma_start, vma_end;
static bool vma_io;
static int range_fault_result;
static u64 next_pfn;
static bool retry;
static int nv_rs_hmm_vma_check(struct mm_struct *mm, u64 addr, u64 *start, u64 *end, bool *writable, bool *io)
{
    (void)mm;
    if (addr < vma_start || addr >= vma_end)
        return -EFAULT;
    *start = vma_start; *end = vma_end; *io = vma_io;
    if (writable)
        *writable = true;
    return 0;
}
static int nv_rs_hmm_range_fault(struct nv_rs_hmm_notifier *n, u64 start, u64 npages, bool write, u64 *pfns,
                                 unsigned long *seq)
{
    (void)n; (void)start; (void)write;
    assert(npages == 1 && mmap_locks == 1);
    if (range_fault_result)
        return range_fault_result;
    *pfns = next_pfn;
    *seq = 41;
    return 0;
}
static bool nv_rs_hmm_read_retry(struct nv_rs_hmm_notifier *n, unsigned long seq)
{
    (void)n;
    assert(hmm_locked && seq == 41);
    return retry;
}
static u64 nv_rs_hmm_dma_map(u32 gpu_id, u64 pfn, void **dev)
{
    assert(hmm_locked && gpu_id == 7);
    dma_maps++;
    *dev = (void *)0xde5;
    return 0xd0000 + (pfn << 12);
}
static bool nv_rs_hmm_pfn_writable(u64 pfn) { return pfn & 1; }

static bool nv_rs_rmapi_node_trylock(void) { if (node_busy) return false; node_locked = true; return true; }
static void nv_rs_rmapi_node_unlock(void) { assert(node_locked); node_locked = false; }
static bool nv_rs_uvm_lock;
static bool mutex_trylock(bool *l) { assert(l == &nv_rs_uvm_lock); if (uvm_busy) return false; uvm_locked = true; return true; }
static void mutex_unlock(bool *l) { assert(l == &nv_rs_uvm_lock && uvm_locked); uvm_locked = false; }

"""


MIGRATION_OFF = r"""
/* HMM H4c migration stays off (nv_rs_uvm_hmm_migration false): the pass must not reach it */
struct nv_rs_uvm_deferred;
struct nv_rs_hmm_devmem;
struct nv_rs_hmm_migration;
static void nv_rs_uvm_deferred_prealloc(struct nv_rs_uvm_deferred *d) { (void)d; assert(0); }
static void nv_rs_uvm_deferred_migrate(u32 index, struct nv_rs_uvm_deferred *d, bool writable)
{
    (void)index; (void)d; (void)writable; assert(0);
}
static bool nv_rs_hmm_must_use_sysmem(struct mm_struct *mm, u64 addr) { (void)mm; (void)addr; assert(0); return true; }
static void nv_rs_hmm_devmem_free_page(struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    (void)devmem; (void)offset; assert(0);
}
static void nv_rs_hmm_migration_free(struct nv_rs_hmm_migration *m) { assert(!m); }
"""


RUST_SIDE = r"""
/* the Rust side of the deferred queue (uvm_node.rs), as far as the pass uses it */
struct queued { void *file; u32 gpu_id; u64 va; bool write; };
static struct queued queue[4];
static u32 queued;
static int prepares, maps, completes;
static u64 map_dma[8]; static bool map_writable[8];
static bool map_refuses;
static bool nv_rs_uvm_fault_deferred_get(u32 index, void **file, u32 *gpu_id, u64 *va, bool *write)
{
    assert(uvm_locked && node_locked);
    if (index >= queued)
        return false;
    *file = queue[index].file; *gpu_id = queue[index].gpu_id; *va = queue[index].va; *write = queue[index].write;
    return true;
}
static void nv_rs_uvm_fault_deferred_prepare(u32 index) { assert(uvm_locked && !hmm_locked); (void)index; prepares++; }
static bool nv_rs_uvm_fault_deferred_map(u32 index, u64 dma, bool writable, struct nv_rs_hmm_pte_slot *slot)
{
    assert(uvm_locked && node_locked && hmm_locked);
    map_dma[index] = dma; map_writable[index] = writable; maps++;
    if (!dma || map_refuses)
        return false;
    slot->dev = (void *)0x7ee; slot->cpu = (void *)0x1000; slot->dma = 0x5000;
    slot->offset = 8 * (u32)index; slot->coherent = true; slot->root_phys = 0x900000;
    return true;
}
static u32 nv_rs_uvm_fault_deferred_complete(u32 *replays, u32 *gpu, u64 *inst, u64 *va)
{
    assert(uvm_locked && node_locked && !hmm_locked);
    completes++;
    *replays = 1; *gpu = 0; *inst = 0; *va = 0;
    return (u32)maps;
}
static void nv_rs_uvm_fault_cancelled(u32 gpu_id, u64 inst_ptr, u64 va) { (void)gpu_id; (void)inst_ptr; (void)va; assert(0); }
"""


CHECKS = r"""
static struct nv_rs_uvm_handle va;
static struct mm_struct mm = { 1 };

static void reset(void)
{
    hmm_locked = uvm_locked = node_locked = node_busy = uvm_busy = false;
    inserts = insert_fail = removes = unmaps = tlb_invalidates = tlb_fail = mmap_locks = dma_maps = writes = 0;
    retry = false; range_fault_result = 0; vma_io = false; next_pfn = 0x10;
    prepares = maps = completes = 0; map_refuses = false;
    memset(map_dma, 0, sizeof(map_dma));
}

static struct nv_rs_hmm_block *block_at(u32 gpu, u64 addr)
{
    struct nv_rs_hmm_block *b;

    mmap_read_lock(&mm);
    b = nv_rs_uvm_hmm_block(&va, &mm, gpu, addr, vma_start, vma_end);
    mmap_read_unlock(&mm);
    return b;
}

static int blocks(void)
{
    struct nv_rs_hmm_block *b;
    int n = 0;

    list_for_each_entry(b, &va.hmm_blocks, link)
        n++;
    return n;
}

static void block_table(void)
{
    struct nv_rs_hmm_block *a, *b, *c, *d, *e, *f;
    const u64 base = 0x7f0000000000ull;

    reset();
    va.mm_notifier = true;
    /* the 2 MiB block around the fault, clipped to the VMA */
    vma_start = base + 0x100000; vma_end = base + 0x500000;
    a = block_at(7, base + 0x201000);
    assert(a && a->start == base + 0x200000 && a->end == base + 0x400000);
    assert(inserts == 1 && insert_start == a->start && insert_length == 0x200000);
    /* a fault inside it finds it */
    assert(block_at(7, base + 0x3ff000) == a && inserts == 1);
    /* the next block ends at the VMA */
    b = block_at(7, base + 0x450000);
    assert(b && b != a && b->start == base + 0x400000 && b->end == base + 0x500000 && inserts == 2);
    /* another GPU has its own blocks */
    c = block_at(9, base + 0x201000);
    assert(c && c != a && c->gpu_id == 9 && c->start == a->start && inserts == 3);
    /* holes: blocks made for smaller VMAs bound the next one (uvm_range_tree_find_hole_in) */
    vma_start = base + 0x600000; vma_end = base + 0x680000;
    e = block_at(7, base + 0x610000);
    assert(e && e->start == base + 0x600000 && e->end == base + 0x680000);
    vma_start = base + 0x780000; vma_end = base + 0x800000;
    f = block_at(7, base + 0x790000);
    assert(f && f->start == base + 0x780000 && f->end == base + 0x800000);
    vma_start = base + 0x600000; vma_end = base + 0x800000;
    d = block_at(7, base + 0x6a0000);
    assert(d && d->start == base + 0x680000 && d->end == base + 0x780000);
    assert(blocks() == 6 && inserts == 6);
    /* without the notifier registered at UVM_INITIALIZE nothing is inserted under mmap_lock */
    vma_start = base + 0x900000; vma_end = base + 0xa00000;
    va.mm_notifier = false;
    assert(!block_at(7, base + 0x901000) && inserts == 6);
    va.mm_notifier = true;
    /* a failed insert leaves no block */
    insert_fail = 1;
    assert(!block_at(7, base + 0x901000) && blocks() == 6);
    insert_fail = 0;
    /* an empty VMA window gives no block */
    vma_start = base + 0xb00000; vma_end = base + 0xb00000;
    assert(!block_at(7, base + 0xb00000));
    nv_rs_uvm_hmm_blocks_free(&va);
    assert(blocks() == 0 && removes == 6);
    printf("block table: clip to VMA and neighbours, per GPU, refused without notifier\n");
}

static struct nv_rs_hmm_block *mapped_block(u64 start)
{
    struct nv_rs_hmm_block *b = calloc(1, sizeof(*b));
    u64 i;

    b->start = start; b->end = start + 0x200000; b->gpu_id = 7; b->dev = (void *)0xde5;
    b->root_phys = 0x900000; b->notifier = &notifiers[0];
    for (i = 0; i < 8; i++) {
        b->dma[i] = 0xa000 + i; b->pfn[i] = 0x10 + i;
        if (i != 5) {
            b->pte[i].dev = (void *)0x7ee; b->pte[i].cpu = (void *)0x1000; b->pte[i].offset = (u32)(8 * i);
            b->pte[i].root_phys = 0x900000;
        }
    }
    list_add(&b->link, &va.hmm_blocks);
    return b;
}

static void invalidation(void)
{
    const u64 base = 0x7f0000200000ull;
    struct nv_rs_hmm_block *b;

    reset();
    b = mapped_block(base);
    nv_rs_hmm_lock();
    /* pages 2..5: PTEs of 2, 3, 4 cleared (5 has none), one TLB invalidate, then the DMA of 2..5 goes */
    nv_rs_uvm_hmm_invalidate((u64)(uintptr_t)b, base + 0x2000, base + 0x6000);
    assert(writes == 3 && written_offsets[0] == 16 && written_offsets[2] == 32);
    assert(tlb_invalidates == 1 && unmaps == 4 && unmapped[0] == 0xa002 && unmapped[3] == 0xa005);
    assert(!b->dma[2] && !b->pfn[5] && !b->pte[3].cpu && b->dma[1] && b->dma[6]);
    /* nothing mapped there any more: no write, no invalidate */
    nv_rs_uvm_hmm_invalidate((u64)(uintptr_t)b, base + 0x2000, base + 0x6000);
    assert(writes == 3 && tlb_invalidates == 1 && unmaps == 4);
    /* a range outside the block, or only a page without a PTE */
    nv_rs_uvm_hmm_invalidate((u64)(uintptr_t)b, base - 0x10000, base);
    assert(writes == 3 && tlb_invalidates == 1);
    b->dma[5] = 0xa005;
    nv_rs_uvm_hmm_invalidate((u64)(uintptr_t)b, base + 0x5000, base + 0x6000);
    assert(tlb_invalidates == 1 && unmaps == 5);
    /* a range past the block's end is clipped; a failed TLB invalidate still drops the pages */
    tlb_fail = 1;
    nv_rs_uvm_hmm_invalidate((u64)(uintptr_t)b, base + 0x6000, base + 0x400000);
    assert(tlb_invalidates == 2 && unmaps == 7 && !b->dma[7]);
    nv_rs_hmm_unlock();
    list_del(&b->link);
    free(b);
    printf("invalidation: PTEs, one TLB invalidate, then DMA, clipped to the block\n");
}

static void tree_gone(void)
{
    struct nv_rs_hmm_block *a, *b;

    reset();
    INIT_LIST_HEAD(&va.link);
    list_add(&va.link, &nv_rs_uvm_handles);
    a = mapped_block(0x7f0000200000ull);
    b = mapped_block(0x7f0000400000ull);
    b->root_phys = 0x800000;
    nv_rs_uvm_hmm_tree_gone(7, 0x900000);
    assert(!hmm_locked && a->root_phys == 0 && !a->dma[0] && !a->pte[0].cpu && unmaps == 8);
    assert(b->root_phys == 0x800000 && b->dma[0]);
    nv_rs_uvm_hmm_tree_gone(9, 0x800000);
    assert(b->dma[0] && unmaps == 8);
    nv_rs_uvm_hmm_blocks_free(&va);
    assert(blocks() == 0 && unmaps == 16);
    list_del(&va.link);
    printf("tree gone: only the blocks of that tree drop their pages\n");
}

static void run_pass(u32 count)
{
    u32 n;

    assert(nv_rs_rmapi_node_trylock());
    assert(mutex_trylock(&nv_rs_uvm_lock));
    n = nv_rs_uvm_deferred_collect();
    mutex_unlock(&nv_rs_uvm_lock);
    nv_rs_rmapi_node_unlock();
    assert(n == count);
    nv_rs_uvm_deferred_pass(n);
}

static void deferred_pass(void)
{
    const u64 base = 0x7f0000200000ull;
    struct nv_rs_hmm_block *b;

    INIT_LIST_HEAD(&va.link);
    list_add(&va.link, &nv_rs_uvm_handles);
    va.state = (void *)0x5a; va.mm = &mm; va.mm_alive = true; va.mm_notifier = true;
    vma_start = base; vma_end = base + 0x200000;
    queue[0] = (struct queued){ (void *)0x5a, 7, base + 0x3000, true };
    queue[1] = (struct queued){ (void *)0x5a, 7, base + 0x4000, false };

    /* the page did not change: both mapped, the batch completed, the mm let go */
    reset(); queued = 2; next_pfn = 0x11;
    run_pass(2);
    assert(prepares == 2 && maps == 2 && completes == 1 && dma_maps == 2 && va.mm_retained == 0);
    assert(map_dma[0] == 0xd0000 + (0x11 << 12) && map_writable[0]);
    b = list_entry(va.hmm_blocks.next, struct nv_rs_hmm_block, link);
    assert(b->root_phys == 0x900000 && b->pte[3].cpu && b->pfn[3] == 0x11 && b->dma[3]);

    /* sequence moved (mmu_interval_read_retry): nothing is mapped, the batch stays held, the mm is let go */
    reset(); queued = 2; retry = true;
    run_pass(2);
    assert(prepares == 2 && maps == 0 && completes == 0 && va.mm_retained == 0);
    /* hmm_range_fault asked to try again */
    reset(); queued = 2; range_fault_result = -EBUSY;
    run_pass(2);
    assert(maps == 0 && completes == 0 && va.mm_retained == 0);
    /* a busy lock: the next run of the worker starts again */
    reset(); queued = 2; uvm_busy = false;
    queued = 2;
    {
        u32 n;
        assert(nv_rs_rmapi_node_trylock() && mutex_trylock(&nv_rs_uvm_lock));
        n = nv_rs_uvm_deferred_collect();
        mutex_unlock(&nv_rs_uvm_lock);
        nv_rs_rmapi_node_unlock();
        node_busy = true;
        nv_rs_uvm_deferred_pass(n);
        node_busy = false;
    }
    assert(maps == 0 && completes == 0 && va.mm_retained == 0);

    /* the same page again: its DMA is reused; a new page replaces it and the old DMA goes after the replay */
    reset(); queued = 1; next_pfn = 0x11;
    run_pass(1);
    assert(dma_maps == 0 && maps == 1 && unmaps == 0);
    reset(); queued = 1; next_pfn = 0x12;
    run_pass(1);
    assert(dma_maps == 1 && completes == 1 && unmaps == 1 && unmapped[0] == 0xd0000 + (0x11 << 12));
    assert(b->pfn[3] == 0x12 && !map_writable[0]);

    /* a VMA the HMM path does not serve (VM_IO/VM_PFNMAP) and an address outside every VMA are cancelled */
    reset(); queued = 1; vma_io = true;
    run_pass(1);
    assert(maps == 1 && map_dma[0] == 0 && completes == 1);
    reset(); queued = 1; queue[0].va = base + 0x300000;
    run_pass(1);
    assert(maps == 1 && map_dma[0] == 0 && completes == 1);
    queue[0].va = base + 0x3000;
    /* the mm file's release began: no page, cancelled */
    reset(); queued = 1;
    va.mm_alive = false;
    run_pass(1);
    assert(maps == 1 && map_dma[0] == 0 && completes == 1 && va.mm_retained == 0);
    va.mm_alive = true;
    /* a file no handle has (released meanwhile) is cancelled without an mm */
    reset(); queued = 1; queue[0].file = NULL;
    run_pass(1);
    assert(maps == 1 && map_dma[0] == 0 && completes == 1);

    nv_rs_uvm_hmm_blocks_free(&va);
    list_del(&va.link);
    printf("deferred pass: map only with an unchanged sequence, otherwise hold the batch; reuse and replace DMA\n");
}

int main(void)
{
    INIT_LIST_HEAD(&va.hmm_blocks);
    block_table();
    invalidation();
    tree_gone();
    deferred_pass();
    printf("HMM host fixture passed\n");
    return 0;
}
"""


MIGRATION_SIDE = r"""
/* the H4c/H4d side of hmm_adapter.c and the GPU's device memory, recorded as an event trail */
#define PAGE_SIZE (1ull << PAGE_SHIFT)
#define NV_RS_HMM_MIGRATE_NONE 0
#define NV_RS_HMM_MIGRATE_COPY 1
#define NV_RS_HMM_MIGRATE_SAME 2
struct nv_rs_hmm_devmem { int id; };
struct nv_rs_hmm_migration { int id; };
static struct nv_rs_hmm_devmem devmem_obj;
static struct nv_rs_hmm_migration mig_obj;
static char trail[512];
static void ev(const char *what)
{
    if (trail[0])
        strcat(trail, " ");
    strcat(trail, what);
}
static int setup_result, copy_result, free_pages_left, root_fail, add_root_fail;
static bool commit_result, map_video_refuses, devmem_none, mig_none;
static u64 same_vid, src_dma_result, dst_vid, copied_dst, copied_src, mapped_vid, next_vid, block_vid;
static bool copied_dst_video, copied_src_video, mapped_writable;
static void *block_ptr;

static int nv_rs_hmm_migrate_setup(struct nv_rs_hmm_migration *m, const struct nv_rs_hmm_devmem *devmem,
                                   struct mm_struct *mm, u64 addr)
{
    (void)mm; (void)addr;
    assert(m == &mig_obj && devmem == &devmem_obj && !node_locked && !uvm_locked && !hmm_locked);
    ev("setup");
    return setup_result;
}
static u64 nv_rs_hmm_migrate_same_offset(const struct nv_rs_hmm_migration *m, const struct nv_rs_hmm_devmem *devmem)
{
    (void)m; (void)devmem;
    ev("same");
    return same_vid;
}
static void nv_rs_hmm_migrate_dst(struct nv_rs_hmm_migration *m, struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    (void)m; (void)devmem;
    ev("dst");
    dst_vid = offset;
}
static u64 nv_rs_hmm_migrate_src_dma(const struct nv_rs_hmm_migration *m, u32 gpu_id, void **dev)
{
    (void)m;
    assert(gpu_id == 7);
    ev("src_dma");
    *dev = (void *)0xde5;
    return src_dma_result;
}
static void nv_rs_hmm_migrate_drop_dst(struct nv_rs_hmm_migration *m) { (void)m; assert(!node_locked); ev("drop"); }
static bool nv_rs_hmm_migrate_commit(struct nv_rs_hmm_migration *m)
{
    (void)m;
    assert(node_locked && uvm_locked && !hmm_locked);
    ev("commit");
    return commit_result;
}
static void nv_rs_hmm_migrate_finalize(struct nv_rs_hmm_migration *m)
{
    (void)m;
    /* the GPU mapping is written and every lock but mmap_lock dropped before the old page goes */
    assert(!node_locked && !uvm_locked && !hmm_locked);
    ev("finalize");
}
static int nv_rs_uvm_hmm_copy(u32 gpu_id, u64 dst, bool dst_video, u64 src, bool src_video, u64 size)
{
    assert(node_locked && uvm_locked && !hmm_locked && gpu_id == 7 && size == PAGE_SIZE);
    ev("copy");
    copied_dst = dst; copied_dst_video = dst_video; copied_src = src; copied_src_video = src_video;
    return copy_result;
}
static bool nv_rs_uvm_fault_deferred_map_video(u32 index, u64 offset, bool writable, struct nv_rs_hmm_pte_slot *slot)
{
    assert(node_locked && uvm_locked && hmm_locked && index == 3);
    ev("map");
    mapped_vid = offset; mapped_writable = writable;
    if (map_video_refuses)
        return false;
    slot->dev = (void *)0x7ee; slot->cpu = (void *)0x1000; slot->dma = 0x5000;
    slot->offset = 24; slot->coherent = true; slot->root_phys = 0x900000;
    return true;
}
static void nv_rs_hmm_devmem_set_block(struct nv_rs_hmm_devmem *devmem, u64 offset, void *block)
{
    assert(hmm_locked && devmem == &devmem_obj);
    ev("set_block");
    block_vid = offset; block_ptr = block;
}

/* the preallocation's side */
static struct nv_rs_hmm_devmem *nv_rs_uvm_devmem_get(u32 gpu_id)
{
    assert(gpu_id == 7 && !node_locked);
    ev("devmem");
    return devmem_none ? NULL : &devmem_obj;
}
static struct nv_rs_hmm_migration *nv_rs_hmm_migration_alloc(void) { return mig_none ? NULL : &mig_obj; }
static int nv_rs_hmm_devmem_alloc_page(struct nv_rs_hmm_devmem *devmem, u64 *offset)
{
    assert(devmem == &devmem_obj && !node_locked);
    ev("alloc_page");
    if (!free_pages_left)
        return -ENOMEM;
    free_pages_left--;
    *offset = next_vid;
    next_vid += PAGE_SIZE;
    return 0;
}
static int nv_rs_uvm_hmm_vram_root_alloc(u32 gpu_id, u64 *root, u32 *handle)
{
    assert(gpu_id == 7 && node_locked);
    ev("root_alloc");
    if (root_fail)
        return -ENOMEM;
    *root = 0x200000; *handle = 5;
    return 0;
}
static int nv_rs_hmm_devmem_add_root(struct nv_rs_hmm_devmem *devmem, u64 offset, u32 handle)
{
    assert(devmem == &devmem_obj && !node_locked && offset == 0x200000 && handle == 5);
    ev("add_root");
    if (add_root_fail)
        return -ENOMEM;
    free_pages_left = 512; next_vid = offset;
    return 0;
}
static void nv_rs_uvm_hmm_vram_root_free(u32 gpu_id, u32 handle)
{
    assert(gpu_id == 7 && handle == 5 && node_locked);
    ev("root_free");
}
"""


MIGRATION_CHECKS = r"""
static struct nv_rs_hmm_block mblock;
static struct nv_rs_uvm_deferred md;
static const u64 addr = 0x7f0000003000ull; /* page 3 of its block */

static void mreset(void)
{
    hmm_locked = uvm_locked = node_locked = node_busy = uvm_busy = false;
    unmaps = tlb_invalidates = tlb_fail = prepares = 0;
    trail[0] = 0;
    setup_result = NV_RS_HMM_MIGRATE_COPY; copy_result = 0; commit_result = true; map_video_refuses = false;
    same_vid = 0x3000; src_dma_result = 0xabc000; dst_vid = copied_dst = copied_src = mapped_vid = block_vid = 0;
    block_ptr = NULL;
    devmem_none = mig_none = false; free_pages_left = 1; next_vid = 0x1000; root_fail = add_root_fail = 0;
    memset(&mblock, 0, sizeof(mblock));
    mblock.gpu_id = 7; mblock.dev = (void *)0xde5;
    memset(&md, 0, sizeof(md));
    md.gpu_id = 7; md.addr = addr; md.block = &mblock;
    md.devmem = &devmem_obj; md.mig = &mig_obj; md.vid = 0x1000; md.vid_held = true;
}

static void expect(const char *want)
{
    if (strcmp(trail, want)) {
        printf("trail \"%s\", want \"%s\"\n", trail, want);
        assert(0);
    }
}

static void migrate(void)
{
    nv_rs_uvm_deferred_migrate(3, &md, true);
    assert(!node_locked && !uvm_locked && !hmm_locked);
}

static void migration(void)
{
    /* a system page moves: copy, commit, map, then finalize */
    mreset();
    migrate();
    expect("setup dst src_dma copy commit map set_block finalize");
    assert(md.migrated && !md.err && !md.vid_held && prepares == 1);
    assert(dst_vid == 0x1000 && copied_dst == 0x1000 && copied_dst_video && copied_src == 0xabc000 && !copied_src_video);
    assert(mapped_vid == 0x1000 && mapped_writable && block_vid == 0x1000 && block_ptr == &mblock);
    assert(mblock.pte[3].root_phys == 0x900000 && mblock.root_phys == 0x900000 && mblock.dma[3] == 0);
    assert(tlb_invalidates == 0 && unmaps == 1 && unmapped[0] == 0xabc000);

    /* a page H3 had mapped: its TLB entries go under the lock, its dma after finalize */
    mreset();
    mblock.dma[3] = 0x5550000; mblock.pfn[3] = 0x77;
    migrate();
    expect("setup dst src_dma copy commit map set_block finalize");
    assert(md.migrated && tlb_invalidates == 1 && mblock.dma[3] == 0 && mblock.pfn[3] == 0);
    assert(unmaps == 2 && unmapped[0] == 0xabc000 && unmapped[1] == 0x5550000);

    /* the RM API lock busy: the destination goes back before finalize, the batch is tried again */
    mreset();
    node_busy = true;
    migrate();
    expect("setup dst src_dma drop finalize");
    assert(md.err == -EBUSY && !md.migrated && unmaps == 1 && prepares == 0);

    /* the UVM lock busy: the same, with the RM API lock released */
    mreset();
    uvm_busy = true;
    migrate();
    expect("setup dst src_dma drop finalize");
    assert(md.err == -EBUSY && !md.migrated);

    /* a failed copy: nothing installed, the fault keeps H3's path */
    mreset();
    copy_result = -5;
    migrate();
    expect("setup dst src_dma copy drop finalize");
    assert(!md.err && !md.migrated && unmaps == 1);

    /* the kernel did not move the page: finalize gives the destination back itself */
    mreset();
    commit_result = false;
    migrate();
    expect("setup dst src_dma copy commit finalize");
    assert(!md.err && !md.migrated && prepares == 0);

    /* already a page of this GPU: only the mapping */
    mreset();
    setup_result = NV_RS_HMM_MIGRATE_SAME;
    migrate();
    expect("setup same map set_block finalize");
    assert(md.migrated && mapped_vid == 0x3000 && block_vid == 0x3000 && md.vid_held && unmaps == 0);

    /* nothing isolated, or setup failed */
    mreset();
    setup_result = NV_RS_HMM_MIGRATE_NONE;
    migrate();
    expect("setup finalize");
    assert(!md.migrated && !md.err && md.vid_held);
    mreset();
    setup_result = -14;
    migrate();
    expect("setup");
    assert(!md.migrated && !md.err);

    /* no DMA address for the source */
    mreset();
    src_dma_result = 0;
    migrate();
    expect("setup dst src_dma drop finalize");
    assert(!md.migrated && unmaps == 0);

    /* the tree takes no mapping: decided (cancelled), nothing linked */
    mreset();
    map_video_refuses = true;
    migrate();
    expect("setup dst src_dma copy commit map finalize");
    assert(md.migrated && block_ptr == NULL);
}

static void prealloc(void)
{
    /* a free page of a root */
    mreset();
    md.vid_held = false; md.devmem = NULL; md.mig = NULL; md.vid = 0;
    nv_rs_uvm_deferred_prealloc(&md);
    expect("devmem alloc_page");
    assert(md.vid_held && md.vid == 0x1000 && md.mig == &mig_obj && !node_locked);

    /* every root full: a new root from the RM allocator, then its first page */
    mreset();
    md.vid_held = false; free_pages_left = 0;
    nv_rs_uvm_deferred_prealloc(&md);
    expect("devmem alloc_page root_alloc add_root alloc_page");
    assert(md.vid_held && md.vid == 0x200000 && !node_locked);

    /* the RM API lock busy: nothing held */
    mreset();
    md.vid_held = false; free_pages_left = 0; node_busy = true;
    nv_rs_uvm_deferred_prealloc(&md);
    expect("devmem alloc_page");
    assert(!md.vid_held);

    /* the root cannot join: it goes back */
    mreset();
    md.vid_held = false; free_pages_left = 0; add_root_fail = 1;
    nv_rs_uvm_deferred_prealloc(&md);
    expect("devmem alloc_page root_alloc add_root root_free");
    assert(!md.vid_held && !node_locked);

    /* no device memory, or no migration state */
    mreset();
    md.vid_held = false; devmem_none = true;
    nv_rs_uvm_deferred_prealloc(&md);
    expect("devmem");
    assert(!md.vid_held);
    mreset();
    md.vid_held = false; mig_none = true;
    nv_rs_uvm_deferred_prealloc(&md);
    expect("devmem");
    assert(!md.vid_held);
}

int main(void)
{
    migration();
    prealloc();
    printf("HMM migration fixture passed\n");
    return 0;
}
"""


SPAN_CHECKS = r"""
/* HMM step 3b: UVM_MIGRATE's span check before the locks (one VMA, [vma_start, vma_end)) */
static struct nv_rs_uvm_handle va;
static struct mm_struct mm = { 1 };

int main(void)
{
    va.mm = &mm; va.mm_alive = true;
    vma_start = 0x7f0000000000ull; vma_end = vma_start + 0x400000;

    /* covered by the VMA: valid, mmap_lock and the mm retain both given back */
    assert(nv_rs_uvm_hmm_span_valid(&va, vma_start, 0x200000));
    assert(nv_rs_uvm_hmm_span_valid(&va, vma_start + 0x200000, 0x200000));
    assert(mmap_locks == 0 && va.mm_retained == 0);
    /* past its end, before its start, empty or wrapping: invalid */
    assert(!nv_rs_uvm_hmm_span_valid(&va, vma_start + 0x200000, 0x201000));
    assert(!nv_rs_uvm_hmm_span_valid(&va, vma_start - 0x1000, 0x2000));
    assert(!nv_rs_uvm_hmm_span_valid(&va, vma_start, 0));
    assert(!nv_rs_uvm_hmm_span_valid(&va, ~0ull - 0xfff, 0x2000));
    assert(mmap_locks == 0 && va.mm_retained == 0);
    /* no bound mm (its mm file is gone): invalid, without taking mmap_lock */
    va.mm_alive = false;
    assert(!nv_rs_uvm_hmm_span_valid(&va, vma_start, 0x1000));
    assert(mmap_locks == 0 && va.mm_retained == 0);
    printf("HMM migrate span fixture passed\n");
    return 0;
}
"""


class HmmHostFixture(unittest.TestCase):
    def test_hmm_blocks_invalidation_and_deferred_pass(self):
        source = "\n".join((
            FIXTURE,
            definition("struct nv_rs_hmm_pte_slot {"),
            definition("struct nv_rs_uvm_handle {"),
            line("static LIST_HEAD(nv_rs_uvm_handles);"),
            definition("struct mm_struct *nv_rs_uvm_mm_retain("),
            definition("void nv_rs_uvm_mm_release("),
            line("#define NV_RS_HMM_BLOCK_SIZE"),
            line("#define NV_RS_HMM_BLOCK_PAGES"),
            definition("struct nv_rs_hmm_block {"),
            definition("static void nv_rs_uvm_hmm_block_drop("),
            definition("void nv_rs_uvm_hmm_invalidate("),
            definition("void nv_rs_uvm_hmm_tree_gone("),
            definition("static void nv_rs_uvm_hmm_blocks_free("),
            definition("static struct nv_rs_hmm_block *nv_rs_uvm_hmm_block("),
            line("static bool nv_rs_uvm_hmm_migration;"),
            definition("struct nv_rs_uvm_deferred {"),
            line("#define NV_RS_UVM_DEFERRED_MAX"),
            line("static struct nv_rs_uvm_deferred nv_rs_uvm_deferred["),
            MIGRATION_OFF,
            RUST_SIDE,
            definition("static u32 nv_rs_uvm_deferred_collect(void)\n{"),
            definition("static void nv_rs_uvm_deferred_fault("),
            definition("static void nv_rs_uvm_deferred_map("),
            definition("static void nv_rs_uvm_deferred_pass(u32 count)\n{"),
            CHECKS,
        ))
        self.assertIn("HMM host fixture passed", run(source))

    def test_hmm_migration(self):
        source = "\n".join((
            FIXTURE,
            definition("struct nv_rs_hmm_pte_slot {"),
            definition("struct nv_rs_uvm_handle {"),
            line("#define NV_RS_HMM_BLOCK_SIZE"),
            line("#define NV_RS_HMM_BLOCK_PAGES"),
            definition("struct nv_rs_hmm_block {"),
            definition("struct nv_rs_uvm_deferred {"),
            RUST_SIDE,
            MIGRATION_SIDE,
            definition("static void nv_rs_uvm_deferred_prealloc("),
            definition("static void nv_rs_uvm_deferred_migrate("),
            MIGRATION_CHECKS,
        ))
        self.assertIn("HMM migration fixture passed", run(source))

    def test_hmm_migrate_span(self):
        source = "\n".join((
            FIXTURE,
            definition("struct nv_rs_hmm_pte_slot {"),
            definition("struct nv_rs_uvm_handle {"),
            definition("struct mm_struct *nv_rs_uvm_mm_retain("),
            definition("void nv_rs_uvm_mm_release("),
            definition("static bool nv_rs_uvm_hmm_span_valid("),
            SPAN_CHECKS,
        ))
        self.assertIn("HMM migrate span fixture passed", run(source))


def run(source):
    """Compile `source` with the sanitizers and run it; its standard output."""
    out = ROOT / "target/hmm-fixture"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as work:
        src = Path(work) / "hmm.c"
        binary = Path(work) / "hmm"
        src.write_text(source)
        subprocess.run(
            [os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
             "-Wno-unused-function", "-fsanitize=address,undefined", "-g", str(src), "-o", str(binary)],
            check=True,
        )
        return subprocess.run([binary], check=True, timeout=30, capture_output=True, text=True).stdout


if __name__ == "__main__":
    unittest.main()
