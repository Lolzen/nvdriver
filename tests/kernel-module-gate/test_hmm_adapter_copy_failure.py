"""A failed or impossible copy back from a GPU never installs a page that is not a copy of the device page.

The eviction of device pages (nv_rs_hmm_devmem_evict, nv_rs_hmm_devmem_evict_page) and the CPU fault on one
(nv_rs_hmm_devmem_migrate_to_ram, with the pages around it that move with it) are cut out of
kernel-open/nvidia/hmm_adapter.c and run against a model of the migrate_vma / migrate_device calls whose copies fail
where a test says so. A page that a prefetch or migration moved to the GPU keeps its data in video memory after a later
copy failure, is installed only as a copy, and a CPU access to it after its GPU went fails with SIGBUS instead of
reading zeros (stock divergence SD-114).
"""

import os
import unittest
from pathlib import Path

from c_fixture import CSource, run_c_harness

ROOT = Path(os.environ.get("NV_RS_TEST_ROOT", Path(__file__).resolve().parents[2])).resolve()
ADAPTER = ROOT / "kernel-open/nvidia/hmm_adapter.c"


PRELUDE = r"""
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint64_t u64;
typedef uint32_t u32;
typedef unsigned int vm_fault_t;
typedef int spinlock_t;

#define VM_FAULT_OOM 0x0001u
#define VM_FAULT_SIGBUS 0x0002u
#define VM_FAULT_NOPAGE 0x0100u
#define PAGE_SHIFT 12
#define PAGE_SIZE (1UL << PAGE_SHIFT)
#define PAGE_MASK (~(PAGE_SIZE - 1))
#define PFN_PHYS(x) ((u64)(x) << PAGE_SHIFT)
#define GFP_KERNEL 0
#define GFP_HIGHUSER_MOVABLE 1
#define HMM_PFN_VALID (1ULL << 63)
#define MIGRATE_PFN_VALID 1UL
#define MIGRATE_PFN_MIGRATE 2UL
#define MIGRATE_PFN_SHIFT 6
#define MIGRATE_VMA_SELECT_DEVICE_PRIVATE 2
#define MIGRATE_VMA_SELECT_DEVICE_COHERENT 4
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define DECLARE_BITMAP(n, bits) unsigned long n[((bits) + 63) / 64]
#define for_each_set_bit(bit, addr, size) \
    for ((bit) = 0; (bit) < (size); (bit)++) \
        if ((addr)[(bit) / 64] & (1UL << ((bit) % 64)))
static void set_bit(unsigned long i, unsigned long *m) { m[i / 64] |= 1UL << (i % 64); }
static void clear_bit(unsigned long i, unsigned long *m) { m[i / 64] &= ~(1UL << (i % 64)); }
static bool test_bit(unsigned long i, const unsigned long *m) { return m[i / 64] >> (i % 64) & 1; }
static void bitmap_zero(unsigned long *m, unsigned long n) { memset(m, 0, (n + 63) / 64 * 8); }
static u32 bitmap_weight(const unsigned long *m, unsigned long n)
{
    u32 w = 0;

    for (unsigned long i = 0; i < n; i++)
        w += test_bit(i, m);
    return w;
}
static unsigned long find_first_bit(const unsigned long *m, unsigned long n)
{
    unsigned long i;

    for (i = 0; i < n && !test_bit(i, m); i++)
        ;
    return i;
}
static unsigned long find_last_bit(const unsigned long *m, unsigned long n)
{
    unsigned long i;

    for (i = n; i-- > 0;) {
        if (test_bit(i, m))
            return i;
    }
    return n;
}
#define spin_lock_irqsave(l, f) ((void)(l), (f) = 0)
#define spin_unlock_irqrestore(l, f) ((void)(l), (void)(f))

struct list_head { struct list_head *next, *prev; };
#define list_for_each_entry(pos, head, member) \
    for (pos = container_of((head)->next, typeof(*pos), member); &pos->member != (head); \
         pos = container_of(pos->member.next, typeof(*pos), member))

struct dev_pagemap { struct { u64 start; } range; };
struct vm_area_struct { unsigned long vm_start, vm_end; };
struct page {
    struct dev_pagemap *pgmap;
    void *zone_device_data;
    int locked, refs;
    bool device;
    unsigned char data[16];
};
struct vm_fault { struct vm_area_struct *vma; unsigned long address; struct page *page; };
struct migrate_vma {
    struct vm_area_struct *vma;
    unsigned long start, end;
    unsigned long *src, *dst;
    unsigned long flags;
    void *pgmap_owner;
    struct page *fault_page;
};
struct nv_rs_hmm_kept { u32 count, room; };
struct mutex { int held; };
static struct mutex nv_rs_hmm_mutex;
static void mutex_lock(struct mutex *m) { m->held++; }
static void mutex_unlock(struct mutex *m) { m->held--; }
static bool vma_is_anonymous(struct vm_area_struct *vma) { (void)vma; return true; }

#define NPAGES 128
#define DEV_BASE 64
static struct page pages[NPAGES];
static unsigned long page_to_pfn(const struct page *p) { return (unsigned long)(p - pages); }
static struct page *pfn_to_page(u64 pfn) { return &pages[pfn]; }
static struct dev_pagemap *page_pgmap(const struct page *p) { return p->pgmap; }
static unsigned long migrate_pfn(unsigned long pfn) { return (pfn << MIGRATE_PFN_SHIFT) | MIGRATE_PFN_VALID; }
static struct page *migrate_pfn_to_page(unsigned long m)
{
    return (m & MIGRATE_PFN_VALID) ? &pages[m >> MIGRATE_PFN_SHIFT] : NULL;
}

static int failures;
#define CHECK(cond, what) do { if (!(cond)) { fprintf(stderr, "FAIL %s: %s\n", scenario, what); failures++; } } while (0)
static const char *scenario = "";

/* the model: copies fail as scripted, the GPU can go when the RM API lock is taken, installs are recorded */
static int copy_script[8], copy_calls, cleared, allocs, installs, dma_mapped, kept;
static bool die_at_lock, pages_called, setup_migrates = true;
static struct page *installed[8];
/* the CPU fault's neighbours: how many pages after the faulting one the heuristic picks, which of them are not
 * migrated, whether the retirement of several pages fails, and the pages retired last */
static u32 around, copied_pages, alloc_fail_after;
static unsigned long stuck[8], retired[8];
static bool retire_many_fails;
static void set_dead(void);

static void lock_page(struct page *p) { p->locked = 1; }
static void unlock_page(struct page *p) { p->locked = 0; }
static void get_page(struct page *p) { p->refs++; }
static void put_page(struct page *p) { p->refs--; }
static void clear_highpage(struct page *p) { memset(p->data, 0, sizeof(p->data)); cleared++; }
static struct page *alloc_page(int gfp)
{
    (void)gfp;
    if (alloc_fail_after && allocs >= (int)alloc_fail_after)
        return NULL;
    for (int i = 1; i < DEV_BASE; i++) {
        if (!pages[i].refs) {
            pages[i].refs = 1;
            memset(pages[i].data, 0xee, sizeof(pages[i].data));
            allocs++;
            return &pages[i];
        }
    }
    return NULL;
}
static void *kmalloc_array(size_t n, size_t s, int gfp) { (void)gfp; return calloc(n, s); }
static void *kvmalloc_array(size_t n, size_t s, int gfp) { (void)gfp; return calloc(n, s); }
static void *kvzalloc(size_t n, int gfp) { (void)gfp; return calloc(1, n); }
static void kfree(const void *p) { free((void *)p); }
static void kvfree(const void *p) { free((void *)p); }
static struct nv_rs_hmm_kept *nv_rs_hmm_keep_reserve(u32 room)
{
    struct nv_rs_hmm_kept *k = calloc(1, sizeof(*k));

    k->room = room;
    return k;
}
static void nv_rs_hmm_keep_page(struct nv_rs_hmm_kept *k, struct page *page, void *dev, u64 dma)
{
    (void)page; (void)dev; (void)dma;
    CHECK(k->count < k->room, "a record was given more pages than it has room for");
    k->count++;
    kept++;
}
static void nv_rs_hmm_keep(struct nv_rs_hmm_kept *k, u32 gpu_id) { (void)gpu_id; free(k); }
static bool nv_rs_uvm_hmm_cpu_fault_retire(void *block, u64 address, const unsigned long *pages)
{
    (void)block; (void)address;
    CHECK(nv_rs_hmm_mutex.held == 1, "the retirement ran without nv_rs_hmm_lock");
    if (!pages)
        return true;
    memcpy(retired, pages, sizeof(retired));
    return !retire_many_fails;
}
static void nv_rs_uvm_hmm_cpu_fault_pages(void *block, u64 address, u64 vm_start, u64 vm_end, unsigned long *pages)
{
    (void)block; (void)vm_start; (void)vm_end;
    for (u32 i = 1; i <= around; i++)
        set_bit(((address >> PAGE_SHIFT) & 511) + i, pages);
}
static bool nv_rs_hmm_page_kept(struct page *page) { (void)page; return false; }
static void nv_rs_hmm_lock(void) {}
static void nv_rs_hmm_unlock(void) {}
static u64 nv_rs_hmm_dma_map(u32 gpu_id, u64 hmm_pfn, void **dev_out)
{
    (void)gpu_id;
    *dev_out = &dma_mapped;
    dma_mapped++;
    return 0x100000 + ((hmm_pfn & ~HMM_PFN_VALID) << PAGE_SHIFT);
}
static void nv_rs_hmm_dma_unmap(void *dev, u64 dma) { (void)dev; (void)dma; dma_mapped--; }
static int nv_rs_rmapi_node_trylock(void)
{
    if (die_at_lock)
        set_dead();
    return 1;
}
static void nv_rs_rmapi_node_unlock(void) {}
/* uvm_tools_adapter.h, without a tracker: the copy alone */
struct nv_rs_uvm_copy_times { bool taken; };
#define NV_RS_UVM_CAUSE_USER 1
#define NV_RS_UVM_CAUSE_COHERENCE 2
#define NV_RS_UVM_CAUSE_PREFETCH 3
#define nv_rs_uvm_tools_copy(times, ...) ((void)(times), nv_rs_uvm_hmm_copy(__VA_ARGS__))
#define nv_rs_uvm_tools_copy_pages(times, ...) ((void)(times), nv_rs_uvm_hmm_copy_pages(__VA_ARGS__))
#define nv_rs_uvm_tools_migrated(...) ((void)0)
#define nv_rs_uvm_tools_pages_moved(...) ((void)0)
static inline void nv_rs_uvm_tools_page_moved(struct nv_rs_uvm_copy_times *times, const void *mm, u32 gpu_id,
                                              bool to_gpu, int node, u8 cause, u64 address)
{
    (void)times; (void)mm; (void)gpu_id; (void)to_gpu; (void)node; (void)cause; (void)address;
}
#define nv_rs_uvm_tools_cpu_fault(...) ((void)0)
static int nv_rs_uvm_hmm_copy(u32 gpu_id, u64 dst, bool dst_video, u64 src, bool src_video, u64 size)
{
    int err = copy_script[copy_calls < 8 ? copy_calls : 7];

    (void)gpu_id; (void)size;
    copy_calls++;
    if (dst_video || !src_video)
        return -EINVAL;
    if (!err)
        memcpy(pages[(dst - 0x100000) >> PAGE_SHIFT].data, pages[DEV_BASE + (src >> PAGE_SHIFT)].data, 16);
    return err;
}

static int nv_rs_uvm_hmm_copy_pages(u32 gpu_id, u32 count, const u64 *sys, const u64 *vid, bool to_video)
{
    int err = 0;

    CHECK(!to_video && count, "the copy of a CPU fault goes to video memory or has no page");
    /* the script counts one copy per call: a failure leaves none of its pages known to be copied */
    for (u32 i = 0; i < count; i++) {
        if (i)
            copy_calls--;
        err = nv_rs_uvm_hmm_copy(gpu_id, sys[i], false, vid[i], true, PAGE_SIZE);
    }
    copied_pages += count;
    return err;
}

/* a page is installed by finalize only after migrate_*_pages, and only as a copy of its device page */
static void finalize_one(unsigned long src, unsigned long dst);
static int migrate_vma_setup(struct migrate_vma *args)
{
    unsigned long n = (args->end - args->start) >> PAGE_SHIFT;

    for (unsigned long i = 0; i < n; i++) {
        args->src[i] = setup_migrates && !test_bit(i, stuck) ?
                       migrate_pfn(page_to_pfn(args->fault_page) + i) | MIGRATE_PFN_MIGRATE : 0;
        args->dst[i] = 0;
    }
    pages_called = false;
    return 0;
}
static void migrate_vma_pages(struct migrate_vma *args) { (void)args; pages_called = true; }
static void migrate_vma_finalize(struct migrate_vma *args)
{
    for (unsigned long i = 0; i < (args->end - args->start) >> PAGE_SHIFT; i++)
        finalize_one(args->src[i], args->dst[i]);
}
static int migrate_device_range(unsigned long *src, unsigned long pfn, unsigned long n)
{
    (void)n;
    *src = migrate_pfn(pfn) | MIGRATE_PFN_MIGRATE;
    pages_called = false;
    return 0;
}
static void migrate_device_pages(unsigned long *src, unsigned long *dst, unsigned long n)
{
    (void)src; (void)dst; (void)n;
    pages_called = true;
}
static void migrate_device_finalize(unsigned long *src, unsigned long *dst, unsigned long n)
{
    (void)n;
    finalize_one(*src, *dst);
}

static char nv_rs_hmm_devmem_owner;
"""

TESTS = r"""
static struct nv_rs_hmm_devmem devmem;
static struct nv_rs_hmm_root root;

static void set_dead(void) { devmem.dead = true; }

static void finalize_one(unsigned long src, unsigned long dst)
{
    struct page *s = migrate_pfn_to_page(src), *d = migrate_pfn_to_page(dst);

    if (!d)
        return;
    CHECK(pages_called, "a page was installed without migrate_*_pages");
    CHECK(s && (src & MIGRATE_PFN_MIGRATE), "a page was installed for a source that did not migrate");
    CHECK(s && !memcmp(d->data, s->data, 16), "an installed page is not a copy of its device page");
    if (installs < 8)
        installed[installs] = d;
    installs++;
    d->locked = 0;
    /* the device page is freed (page_free): its root bit goes */
    if (s && s->device) {
        unsigned long bit = page_to_pfn(s) - DEV_BASE;
        root.pages[bit / 64] &= ~(1UL << (bit % 64));
    }
}

static bool evict_all(void *block, u64 hmm_pfn, void *ctx) { (void)block; (void)hmm_pfn; (void)ctx; return true; }

static void reset(const char *name, int n_device, const int *script, int n_script)
{
    scenario = name;
    memset(pages, 0, sizeof(pages));
    memset(&devmem, 0, sizeof(devmem));
    memset(&root, 0, sizeof(root));
    memset(copy_script, 0, sizeof(copy_script));
    if (n_script)
        memcpy(copy_script, script, (size_t)n_script * sizeof(*script));
    copy_calls = cleared = allocs = installs = dma_mapped = kept = 0;
    around = copied_pages = alloc_fail_after = 0;
    memset(stuck, 0, sizeof(stuck));
    memset(retired, 0, sizeof(retired));
    retire_many_fails = false;
    die_at_lock = pages_called = false;
    setup_migrates = true;
    devmem.pagemap.range.start = PFN_PHYS(DEV_BASE);
    devmem.roots.next = devmem.roots.prev = &root.link;
    root.link.next = root.link.prev = &devmem.roots;
    root.offset = 0;
    for (int i = DEV_BASE; i < NPAGES; i++) {
        pages[i].pgmap = &devmem.pagemap;
        pages[i].device = true;
        /* every device page names one block */
        pages[i].zone_device_data = &root;
    }
    /* the committed data a prefetch moved to the GPU: page i holds 'A' + i */
    for (int i = 0; i < n_device; i++) {
        memset(pages[DEV_BASE + i].data, 'A' + i, 16);
        root.pages[0] |= 1UL << i;
    }
}

static int system_pages_held(void)
{
    int n = 0;

    for (int i = 1; i < DEV_BASE; i++)
        n += pages[i].refs;
    return n;
}

static vm_fault_t cpu_fault(int device_index)
{
    struct vm_area_struct vma = { .vm_start = 0x7000000, .vm_end = 0x7200000 };
    struct vm_fault vmf = { .vma = &vma, .address = 0x7000000 + 0x123, .page = &pages[DEV_BASE + device_index] };

    return nv_rs_hmm_devmem_migrate_to_ram(&vmf);
}

int main(void)
{
    {
        const int script[] = { 0, -EIO, 0 };
        u32 left;

        reset("a later copy failure leaves the committed page in video memory", 2, script, 3);
        left = nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false);
        CHECK(left == 1, "the page whose copy failed is not counted as left");
        CHECK(installs == 1 && installed[0]->data[0] == 'A', "the page copied first is not installed with its data");
        CHECK(root.pages[0] == 2, "the page whose copy failed left video memory");
        CHECK(!memcmp(pages[DEV_BASE + 1].data, "BBBBBBBBBBBBBBBB", 16), "the page whose copy failed lost its data");
        CHECK(system_pages_held() == 1, "the page allocated for the failed copy is still held");
        CHECK(!cleared && !dma_mapped, "a page was zeroed or a DMA mapping left");
        left = nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false);
        CHECK(!left && installs == 2 && installed[1]->data[0] == 'B', "the next pass does not move the kept page");
    }
    {
        const int script[] = { 0, -EIO, 0, 0 };
        u32 left;

        reset("after a copy the channel refused the pass copies no further page", 3, script, 4);
        left = nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false);
        CHECK(left == 2 && copy_calls == 2 && installs == 1, "the pass copied after the channel refused a copy");
        CHECK(!memcmp(pages[DEV_BASE + 2].data, "CCCCCCCCCCCCCCCC", 16), "a page not copied lost its data");
        left = nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false);
        CHECK(!left && installs == 3 && installed[1]->data[0] == 'B' && installed[2]->data[0] == 'C',
              "the next pass does not move both pages with their data");
    }
    {
        const int script[] = { 0, -EINVAL, 0, 0 };
        u32 left;

        reset("a copy that failed on its own leaves only its page, and the pass goes on", 3, script, 4);
        left = nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false);
        CHECK(left == 1 && copy_calls == 3 && installs == 2, "the pass stopped at a copy that failed on its own");
        CHECK(installed[0]->data[0] == 'A' && installed[1]->data[0] == 'C', "a page was installed without its data");
        CHECK(root.pages[0] == 2 && !memcmp(pages[DEV_BASE + 1].data, "BBBBBBBBBBBBBBBB", 16),
              "the page whose copy failed left video memory or lost its data");
        CHECK(!cleared && !dma_mapped, "a page was zeroed or a DMA mapping left");
        left = nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false);
        CHECK(!left && installs == 3 && installed[2]->data[0] == 'B', "the next pass does not move the kept page");
    }
    {
        reset("a GPU that went is not evicted", 1, NULL, 0);
        devmem.dead = true;
        CHECK(!nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false), "a dead GPU's page is counted as left");
        CHECK(!copy_calls && !allocs && !installs, "a dead GPU's page was copied, replaced or installed");
    }
    {
        reset("a GPU that goes under the RM API lock is not copied from", 1, NULL, 0);
        die_at_lock = true;
        CHECK(!nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false), "a dead GPU's page is counted as left");
        CHECK(!copy_calls && !installs && !cleared, "a page was installed for a GPU that went");
        CHECK(!system_pages_held() && !dma_mapped, "the new page or its DMA mapping is still held");
    }
    {
        const int script[] = { -ETIMEDOUT };

        reset("an unconfirmed copy keeps both pages and installs neither", 1, script, 1);
        CHECK(nv_rs_hmm_devmem_evict(&devmem, evict_all, NULL, false) == 1, "the page is not left");
        CHECK(!installs && kept == 2, "an unconfirmed copy was installed or its pages not kept");
    }
    {
        reset("a CPU access to a page of a GPU that went fails with SIGBUS", 1, NULL, 0);
        devmem.dead = true;
        CHECK(cpu_fault(0) == VM_FAULT_SIGBUS, "the access does not fail with SIGBUS");
        CHECK(!allocs && !installs && !copy_calls && !cleared, "a zeroed or uncopied page was installed");
    }
    {
        reset("a GPU that goes before the copy fails the CPU access", 1, NULL, 0);
        die_at_lock = true;
        CHECK(cpu_fault(0) == VM_FAULT_SIGBUS, "the access does not fail with SIGBUS");
        CHECK(!installs && !copy_calls && !cleared, "a page was installed for a GPU that went");
        CHECK(!system_pages_held() && !dma_mapped, "the new page or its DMA mapping is still held");
    }
    {
        const int script[] = { -EIO, 0 };

        reset("a CPU access whose copy fails keeps the page, and the next one moves it", 1, script, 2);
        CHECK(cpu_fault(0) == VM_FAULT_SIGBUS, "a failed copy does not fail the access");
        CHECK(!installs && !cleared && !system_pages_held() && !dma_mapped, "a failed copy installed or kept a page");
        CHECK(cpu_fault(0) == 0, "the next access does not succeed");
        CHECK(installs == 1 && installed[0]->data[0] == 'A', "the next access does not install the data");
    }
    {
        reset("a CPU access moves the pages picked around it in one copy", 4, NULL, 0);
        around = 3;
        CHECK(cpu_fault(0) == 0 && installs == 4 && copy_calls == 1, "the pages did not move together");
        for (int i = 0; i < 4; i++)
            CHECK(installed[i]->data[0] == 'A' + i, "a page was installed with another page's data");
        CHECK(retired[0] == 0xf && !dma_mapped && !kept, "a page was not retired, or left mapped or kept");
    }
    {
        reset("a neighbour that is not isolated, or is another block's, stays", 4, NULL, 0);
        around = 3;
        set_bit(1, stuck);
        pages[DEV_BASE + 2].zone_device_data = &devmem;
        CHECK(cpu_fault(0) == 0 && installs == 2 && copied_pages == 2, "the wrong pages moved");
        CHECK(installed[0]->data[0] == 'A' && installed[1]->data[0] == 'D', "a page was installed with other data");
        CHECK(retired[0] == 0x9 && root.pages[0] == 0x6, "a page that stays was retired or freed");
    }
    {
        reset("a neighbour without a system page stays, the faulting page moves", 3, NULL, 0);
        around = 2;
        alloc_fail_after = 1;
        CHECK(cpu_fault(0) == 0 && installs == 1 && installed[0]->data[0] == 'A', "the faulting page did not move");
        CHECK(root.pages[0] == 0x6 && !dma_mapped, "a neighbour left video memory without a copy");
    }
    {
        const int script[] = { -EIO };

        reset("a failed copy of several pages installs none", 3, script, 1);
        around = 2;
        CHECK(cpu_fault(0) == VM_FAULT_SIGBUS && !installs, "a page of a failed copy was installed");
        CHECK(root.pages[0] == 0x7 && !system_pages_held() && !dma_mapped, "a failed copy left pages behind");
    }
    {
        const int script[] = { -ETIMEDOUT };

        reset("an unconfirmed copy of several pages keeps both ends of each", 3, script, 1);
        around = 2;
        CHECK(cpu_fault(0) == VM_FAULT_SIGBUS && !installs, "a page of an unconfirmed copy was installed");
        CHECK(kept == 6 && dma_mapped == 3 && system_pages_held() == 3, "a page of an unconfirmed copy was let go");
    }
    {
        reset("a retirement that is not confirmed copies nothing", 3, NULL, 0);
        around = 2;
        retire_many_fails = true;
        CHECK(cpu_fault(0) == VM_FAULT_NOPAGE && !copy_calls && !installs && !allocs, "a page was copied");
        CHECK(root.pages[0] == 0x7, "a page left video memory");
    }
    if (failures)
        return 1;
    printf("hmm adapter copy failure: all scenarios passed\n");
    return 0;
}
"""


class HmmAdapterCopyFailure(unittest.TestCase):
    def test_no_page_is_installed_that_is_not_a_copy(self) -> None:
        text = CSource(ADAPTER)
        source = "".join((
            PRELUDE,
            text.define("NV_RS_HMM_ROOT_BYTES"),
            text.define("NV_RS_HMM_ROOT_PAGES"),
            text.struct("nv_rs_hmm_root"),
            text.struct("nv_rs_hmm_devmem"),
            text.function("u64 nv_rs_hmm_devmem_pfn("),
            text.function("u64 nv_rs_hmm_devmem_hmm_pfn("),
            text.function("bool nv_rs_hmm_devmem_dead("),
            text.function("static bool nv_rs_hmm_cpu_fault_begin("),
            text.struct("nv_rs_hmm_cpu_region"),
            text.function("static bool nv_rs_hmm_cpu_fault_isolated("),
            text.function("static vm_fault_t nv_rs_hmm_cpu_fault_alloc("),
            text.function("static vm_fault_t nv_rs_hmm_devmem_migrate_to_ram("),
            text.function("static int nv_rs_hmm_devmem_evict_page("),
            text.function("u32 nv_rs_hmm_devmem_evict("),
            TESTS,
        ))
        run_c_harness("hmm_adapter_copy_failure", source, ("-Wno-unused-function",))


if __name__ == "__main__":
    unittest.main()
