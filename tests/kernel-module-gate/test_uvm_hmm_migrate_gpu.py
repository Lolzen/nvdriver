"""HMM H4f-2: the pageable UVM_MIGRATE to a GPU, run as C against a scripted model of its callees.

nv_rs_uvm_hmm_migrate, nv_rs_uvm_hmm_migrate_gpu_page, nv_rs_uvm_hmm_migrate_stop, nv_rs_uvm_hmm_migrate_gpu_range and
nv_rs_uvm_hmm_migrate_api are cut out of kernel-open/nvidia/uvm_node.c with the structs and constants they use, and
driven through the ioctl's parameter buffer; so are nv_rs_uvm_mm_notifier_ensure and nv_rs_uvm_refuse_pageable, whose
registration and refusal state stays on one handle across the calls of a scenario. The model decides what the copy, the
PTE map, the destination check and the locks answer; each scenario checks the status the ioctl writes, whether the
asynchronous semaphore is released, and which pages moved, were mapped or were made resident on the CPU (stock
divergence SD-172). A block's pages move together (nv_rs_uvm_hmm_migrate_gpu_block); the scenarios of a single page run
without memory for the block's state. To the CPU, nv_rs_uvm_hmm_migrated_accessed records the residency.

nv_rs_uvm_hmm_region and its parts, the service of a block's GPU faults with the pages prefetched with them, run against
the same model: which pages move in the one copy, and that every page that does not keeps nothing.
"""

import os
import unittest
from pathlib import Path

from c_fixture import CSource, run_c_harness

ROOT = Path(os.environ.get("NV_RS_TEST_ROOT", Path(__file__).resolve().parents[2])).resolve()
UVM_NODE = ROOT / "kernel-open/nvidia/uvm_node.c"


DEFINES = (
    "NV_RS_HMM_BLOCK_SIZE", "NV_RS_HMM_BLOCK_PAGES", "NV_RS_HMM_NOT_MAPPED", "NV_RS_HMM_MAPPED", "NV_RS_HMM_WRITTEN",
    "NV_RS_HMM_NO_PTE", "NV_RS_HMM_TARGET_LIVE", "NV_RS_HMM_TARGET_NOT_PAGEABLE", "NV_RS_HMM_TARGET_GONE",
    "NV_RS_HMM_TARGET_WITHDRAWN", "NV_RS_UVM_MIGRATE_PARAMS_SIZE", "NV_RS_UVM_MIGRATE_STATUS",
    "NV_RS_UVM_HMM_MIGRATE_GONE", "NV_RS_UVM_HMM_MIGRATE_TRIES", "NV_RS_HMM_ACCESSED_KNOWN",
    "NV_RS_HMM_ACCESSED_FIRST", "NV_RS_HMM_ACCESSED_MIGRATED", "NV_RS_HMM_RESIDENT", "NV_RS_HMM_POLICY_SPANS",
)

FUNCTIONS = (
    "u32 nv_rs_uvm_errno_status(",
    "static void nv_rs_uvm_refuse_pageable(",
    "static int nv_rs_uvm_mm_notifier_ensure(",
    "static int nv_rs_uvm_hmm_target_err(",
    "static void nv_rs_uvm_hmm_migrate(struct nv_rs_uvm_deferred *d",
    "static int nv_rs_uvm_hmm_vma(",
    "static bool nv_rs_uvm_hmm_same_block(",
    "static bool nv_rs_uvm_hmm_settled(",
    "static bool nv_rs_uvm_hmm_region_pages(",
    "static bool nv_rs_uvm_hmm_region_span(",
    "static void nv_rs_uvm_hmm_region_drop(",
    "static void nv_rs_uvm_hmm_region_fill(",
    "static void nv_rs_uvm_hmm_region_told(",
    "static bool nv_rs_uvm_hmm_region_check(",
    "static void nv_rs_uvm_hmm_region_map(",
    "static void nv_rs_uvm_hmm_region_migrate(",
    "static void nv_rs_uvm_hmm_prealloc_release(",
    "static void nv_rs_uvm_hmm_region(struct nv_rs_uvm_deferred *work",
    "static void nv_rs_uvm_hmm_api_page(",
    "static int nv_rs_uvm_hmm_migrate_gpu_page(",
    "static int nv_rs_uvm_hmm_migrate_stop(",
    "static int nv_rs_uvm_hmm_migrate_gpu_block(",
    "static int nv_rs_uvm_hmm_migrate_gpu_step(",
    "static int nv_rs_uvm_hmm_migrate_gpu_range(",
    "static int nv_rs_uvm_hmm_accessed_block(",
    "static bool nv_rs_uvm_hmm_map_accessed(",
    "static int nv_rs_uvm_hmm_migrated_accessed(",
    "static int nv_rs_uvm_hmm_migrate_api(",
)

PRELUDE = r"""
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;

#define PAGE_SHIFT 12
#define PAGE_SIZE (1UL << PAGE_SHIFT)
#define PAGE_MASK (~(PAGE_SIZE - 1))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define DECLARE_BITMAP(n, bits) unsigned long n[((bits) + 63) / 64]
#define GFP_KERNEL 0
#define GFP_KERNEL_ACCOUNT 0
#define min(a, b) ((a) < (b) ? (a) : (b))
#define min_t(t, a, b) min((t)(a), (t)(b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define for_each_set_bit(bit, addr, size) \
    for ((bit) = 0; (bit) < (size); (bit)++) \
        if (test_bit(bit, addr))
#define NV_RS_HMM_MIGRATE_NONE 0
#define NV_RS_HMM_MIGRATE_COPY 1
#define NV_RS_HMM_MIGRATE_SAME 2

struct list_head { struct list_head *next, *prev; };
struct mm_struct { int id; };
struct mutex { int locked; };
struct nv_rs_hmm_notifier;
struct nv_rs_hmm_devmem { int id; };
struct nv_rs_hmm_migration { int id; };
typedef struct { int locked; } spinlock_t;
/* the fields of the VA-space file these functions read */
struct nv_rs_uvm_handle {
    void *state;
    bool mm_alive;
    struct mutex mm_notifier_mutex;
    bool mm_notifier;
    bool pageable_refused;
    spinlock_t policy_lock;
    void *policy;
};

static bool test_bit(u64 nr, const unsigned long *addr) { return addr[nr / 64] & (1UL << (nr % 64)); }
static void set_bit(u64 nr, unsigned long *addr) { addr[nr / 64] |= 1UL << (nr % 64); }
static void clear_bit(u64 nr, unsigned long *addr) { addr[nr / 64] &= ~(1UL << (nr % 64)); }
static void bitmap_zero(unsigned long *m, u64 n) { memset(m, 0, (n + 63) / 64 * 8); }
static u64 bitmap_weight(const unsigned long *m, u64 n)
{
    u64 w = 0;

    for (u64 i = 0; i < n; i++)
        w += test_bit(i, m);
    return w;
}
static bool bitmap_empty(const unsigned long *m, u64 n) { return !bitmap_weight(m, n); }
static void bitmap_and(unsigned long *dst, const unsigned long *a, const unsigned long *b, u64 n)
{
    for (u64 i = 0; i < (n + 63) / 64; i++)
        dst[i] = a[i] & b[i];
}
static u64 find_first_bit(const unsigned long *m, u64 n)
{
    u64 i;

    for (i = 0; i < n && !test_bit(i, m); i++)
        ;
    return i;
}
static u64 find_last_bit(const unsigned long *m, u64 n)
{
    for (u64 i = n; i-- > 0;) {
        if (test_bit(i, m))
            return i;
    }
    return n;
}
/* whether there is memory for the state of a block's pages moving together */
static bool m_blocks;
static void *kvzalloc(size_t n, int gfp) { (void)gfp; return m_blocks ? calloc(1, n) : NULL; }
static void *kvmalloc(size_t n, int gfp) { (void)gfp; return malloc(n); }
static void kvfree(void *p) { free(p); }
static void spin_lock(spinlock_t *l) { l->locked++; }
static void spin_unlock(spinlock_t *l) { l->locked--; }
"""

MODEL = r"""
static int failures;
static const char *scenario = "";
#define CHECK(cond, what) do { if (!(cond)) { fprintf(stderr, "FAIL %s: %s\n", scenario, what); failures++; } } while (0)

/* the model's answers, set per scenario */
static int m_copy_err, m_rm_busy_tries, m_fatal, m_notifier_err;
static struct nv_rs_uvm_handle m_handle;
static u32 m_map_res, m_gone_at_stop, m_withdrawn_at_stop, m_refused_at_stop, m_live_gen;
/* what happened */
static int m_rm_tries, m_copies, m_commits, m_maps, m_resident, m_released, m_kept, m_sleeps, m_stop_checks;
static int m_registers, m_core_refusals;
/* the notifier's registration while other callers want it: it lasts, and one that only tries comes meanwhile */
static bool m_slow_register;
/* a whole CPU invalidation of the block runs during each copy */
static bool m_invalidated;
/* the invalidations under way ended since the last page was isolated */
static bool m_settled;
/* a region's service: the pages the heuristic picks from the first fault on, and the page of the block that is not
 * isolated, that a range owns, that another block still translates, and that the kernel declines to move (0: none) */
static u32 m_around;
static u64 m_stuck, m_unpageable, m_unconfirmed, m_declined;
static bool m_in_region;
/* its setup's first page, and how many destinations, given-back ones, copied, linked and mapped pages and unmapped
 * sources there were */
static u64 m_setup_first;
/* the pages the migration has room for, those one 2 MiB root of video memory gives (0: enough) and what is left */
static u32 m_room, m_root, m_free;
/* this block's own mappings of system pages: how many went before the copy, and whether that is not confirmed */
static int m_retired;
static bool m_own_unconfirmed;
/* a UVM_MIGRATE to the CPU: the snapshots taken, how many a CPU invalidation overtakes, whether a GPU is accessed-by,
 * and the pages mapped for it */
static int m_snapshots, m_overtaken, m_accessed, m_accessed_maps;
static int m_dsts, m_drops, m_copied, m_links, m_region_maps, m_unmaps;
static pthread_mutex_t m_notifier_mutex = PTHREAD_MUTEX_INITIALIZER;
/* the locks this thread holds: what another thread holds must not fail a check here */
static __thread int m_rm_held, m_uvm_held, m_mmap_held;

static struct mutex nv_rs_uvm_lock, nv_rs_uvm_hmm_block_mutex;
static bool nv_rs_uvm_hmm_migration = true;
static struct nv_rs_hmm_devmem m_devmem;
static struct nv_rs_hmm_migration m_mig;
static struct mm_struct m_mm;
static int m_task;
#define current (&m_task)

static int fatal_signal_pending(const int *task) { (void)task; return m_fatal; }
static bool nv_rs_gate_closing(void) { return false; }
static void msleep(unsigned int ms) { (void)ms; m_sleeps++; }
static void cond_resched(void) {}
static void mutex_locked(struct mutex *m) { m->locked = 1; if (m == &nv_rs_uvm_lock) m_uvm_held++; }
/* the notifier's mutex is a real one: the only one two threads take here */
static void mutex_lock(struct mutex *m)
{
    if (m == &m_handle.mm_notifier_mutex) {
        CHECK(!m_mmap_held && !m_uvm_held && !m_rm_held, "the notifier's mutex was taken under a lock");
        pthread_mutex_lock(&m_notifier_mutex);
    }
    mutex_locked(m);
}
static int mutex_trylock(struct mutex *m)
{
    if (m == &m_handle.mm_notifier_mutex && pthread_mutex_trylock(&m_notifier_mutex))
        return 0;
    mutex_locked(m);
    return 1;
}
static void mutex_unlock(struct mutex *m)
{
    m->locked = 0;
    if (m == &nv_rs_uvm_lock)
        m_uvm_held--;
    if (m == &m_handle.mm_notifier_mutex)
        pthread_mutex_unlock(&m_notifier_mutex);
}
static void mmap_read_lock(struct mm_struct *mm) { (void)mm; m_mmap_held++; }
static int mmap_read_trylock(struct mm_struct *mm) { mmap_read_lock(mm); return 1; }
static void mmap_read_unlock(struct mm_struct *mm) { (void)mm; m_mmap_held--; }
static void nv_rs_hmm_lock(void) {}
static void nv_rs_hmm_unlock(void) {}
static int nv_rs_rmapi_node_trylock(void)
{
    if (m_rm_tries++ < m_rm_busy_tries)
        return 0;
    m_rm_held++;
    return 1;
}
static void nv_rs_rmapi_node_unlock(void) { m_rm_held--; }

static struct mm_struct *nv_rs_uvm_mm_retain(struct nv_rs_uvm_handle *va) { (void)va; return &m_mm; }
static void nv_rs_uvm_mm_release(struct nv_rs_uvm_handle *va) { (void)va; }
static int nv_rs_uvm_mm_notifier_ensure(struct nv_rs_uvm_handle *va, struct mm_struct *mm, bool try);
/* __mmu_notifier_register as nv_rs_uvm_mm_notifier_ensure calls it */
static int nv_rs_hmm_register_mm(struct mm_struct *mm)
{
    CHECK(mm == &m_mm, "the notifier was registered on another mm");
    CHECK(!m_mmap_held && !m_uvm_held && !m_rm_held, "the notifier was registered under a lock");
    CHECK(m_handle.mm_notifier_mutex.locked, "the notifier was registered without its mutex");
    m_registers++;
    if (m_slow_register) {
        CHECK(nv_rs_uvm_mm_notifier_ensure(&m_handle, mm, true) == -EBUSY && m_registers == 1,
              "the fault worker did not leave the page to a later pass during a registration");
        usleep(50000);
    }
    return m_notifier_err;
}
static int nv_rs_hmm_register_mm_try(struct mm_struct *mm)
{
    (void)mm;
    CHECK(0, "the ioctl only tried to register the notifier");
    return -EBUSY;
}
static void nv_rs_uvm_file_refuse_pageable(void *file)
{
    CHECK(file == m_handle.state && m_uvm_held, "the refusal was not made on the VA space under nv_rs_uvm_lock");
    m_core_refusals++;
}
static bool nv_rs_hmm_vma_range_valid(struct mm_struct *mm, u64 start, u64 length)
{
    (void)mm; (void)start; (void)length;
    return true;
}
static int nv_rs_hmm_vma_eligible_range(struct mm_struct *mm, u64 start, u64 length)
{
    (void)mm; (void)start; (void)length;
    return 0;
}
static int nv_rs_hmm_vma_check(struct mm_struct *mm, u64 addr, u64 *vm_start, u64 *vm_end, bool *writable,
                               bool *io_pfnmap)
{
    (void)mm; (void)addr;
    *vm_start = 0x10000000;
    *vm_end = 0x20000000;
    *writable = true;
    *io_pfnmap = false;
    return 0;
}
static bool nv_rs_hmm_must_use_sysmem(struct mm_struct *mm, u64 addr) { (void)mm; (void)addr; return false; }
static int nv_rs_hmm_make_resident_cpu(struct mm_struct *mm, u64 start, u64 length)
{
    (void)mm; (void)start; (void)length;
    m_resident++;
    return 0;
}
static u32 nv_rs_uvm_file_semaphore_release(void *file, u64 addr, u32 payload, u64 serial)
{
    (void)file; (void)addr; (void)payload; (void)serial;
    m_released++;
    return 0;
}

/* a device page is pre-allocated for every page */
static void nv_rs_uvm_hmm_prealloc(struct nv_rs_uvm_deferred *d, u32 pages)
{
    CHECK(pages == 1 ? !m_in_region : m_blocks && pages == NV_RS_HMM_BLOCK_PAGES,
          "the migration has room for another number of pages");
    m_room = pages;
    m_free = m_root ? m_root : 1u << 20;
    d->devmem = &m_devmem;
    d->mig = &m_mig;
    d->vid = 0x200000;
    d->vid_held = true;
}
static void nv_rs_hmm_migration_free(struct nv_rs_hmm_migration *m) { (void)m; }
static void nv_rs_hmm_devmem_free_page(struct nv_rs_hmm_devmem *devmem, u64 offset) { (void)devmem; (void)offset; }
static int nv_rs_hmm_devmem_alloc_page(struct nv_rs_hmm_devmem *devmem, u64 *offset)
{
    (void)devmem;
    if (!m_free)
        return -ENOMEM;
    m_free--;
    *offset = 0x400000 + ((u64)m_dsts << PAGE_SHIFT);
    return 0;
}
static struct nv_rs_hmm_block m_block;
static void nv_rs_hmm_notifier_settle(struct nv_rs_hmm_notifier *notifier)
{
    (void)notifier;
    CHECK(!m_rm_held && !m_uvm_held, "waits for an invalidation under a lock");
    m_settled = true;
}
static struct nv_rs_hmm_block *nv_rs_uvm_hmm_block(struct nv_rs_uvm_handle *va, struct mm_struct *mm, u32 gpu_id,
                                                   u64 va_space, u64 addr, u64 vm_start, u64 vm_end)
{
    (void)va; (void)mm; (void)gpu_id; (void)va_space; (void)vm_start; (void)vm_end;
    /* one block at a time: the next one's is fresh */
    if (addr < m_block.start || addr >= m_block.end) {
        memset(&m_block, 0, sizeof(m_block));
        m_block.start = addr & ~(NV_RS_HMM_BLOCK_SIZE - 1);
        m_block.end = m_block.start + NV_RS_HMM_BLOCK_SIZE;
    }
    return &m_block;
}
static bool nv_rs_uvm_devmem_current(u32 gpu_id, const struct nv_rs_hmm_devmem *devmem)
{
    (void)gpu_id;
    return devmem == &m_devmem;
}
static int nv_rs_hmm_migrate_setup(struct nv_rs_hmm_migration *m, struct mm_struct *mm, u64 addr, u32 pages)
{
    (void)m; (void)mm;
    CHECK(m_settled, "a page is isolated while an earlier invalidation is under way");
    m_settled = false;
    CHECK(pages <= m_room, "the migration isolated more pages than it has room for");
    m_setup_first = (addr >> PAGE_SHIFT) & (NV_RS_HMM_BLOCK_PAGES - 1);
    return 0;
}
static int nv_rs_hmm_migrate_kind(const struct nv_rs_hmm_migration *m, u32 i, const struct nv_rs_hmm_devmem *devmem,
                                  const void *block)
{
    (void)m; (void)devmem; (void)block;
    if (m_stuck && m_setup_first + i == m_stuck)
        return NV_RS_HMM_MIGRATE_NONE;
    return m_block.dev_pfn[m_setup_first + i] ? NV_RS_HMM_MIGRATE_SAME : NV_RS_HMM_MIGRATE_COPY;
}
static u64 nv_rs_hmm_migrate_same_offset(const struct nv_rs_hmm_migration *m, u32 i,
                                         const struct nv_rs_hmm_devmem *devmem)
{
    (void)m; (void)i; (void)devmem;
    return 0;
}
static void nv_rs_hmm_migrate_dst(struct nv_rs_hmm_migration *m, u32 i, struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    (void)m; (void)i; (void)devmem; (void)offset;
    m_dsts++;
}
static u64 nv_rs_hmm_migrate_src_dma(const struct nv_rs_hmm_migration *m, u32 i, u32 gpu_id, void **dev_out)
{
    (void)m; (void)gpu_id;
    *dev_out = &m_mig;
    return 0x9000 + ((u64)i << PAGE_SHIFT);
}
#define NUMA_NO_NODE (-1)
static int nv_rs_hmm_migrate_src_node(const struct nv_rs_hmm_migration *m, u32 i) { (void)m; (void)i; return 0; }
static bool nv_rs_hmm_migrate_reserve_keep(struct nv_rs_hmm_migration *m, u32 pages)
{
    (void)m;
    return pages;
}
static void nv_rs_hmm_migrate_keep_page(struct nv_rs_hmm_migration *m, u32 i, void *dev, u64 dma)
{
    (void)m; (void)i; (void)dev;
    CHECK(dma, "a source was kept without its mapping");
    m_kept++;
}
static void nv_rs_hmm_migrate_keep(struct nv_rs_hmm_migration *m, u32 gpu_id)
{
    (void)m; (void)gpu_id;
    CHECK(m_kept && m_rm_held == 1, "no page was kept, or without the RM API node lock");
}
static void nv_rs_hmm_migrate_commit(struct nv_rs_hmm_migration *m) { (void)m; m_commits++; }
static bool nv_rs_hmm_migrate_moved(const struct nv_rs_hmm_migration *m, u32 i)
{
    (void)m;
    return !m_declined || m_setup_first + i != m_declined;
}
static void nv_rs_hmm_migrate_drop_dst(struct nv_rs_hmm_migration *m, u32 i) { (void)m; (void)i; m_drops++; }
static void nv_rs_hmm_migrate_finalize(struct nv_rs_hmm_migration *m) { (void)m; }
static void nv_rs_hmm_dma_unmap(void *dev, u64 dma) { (void)dev; (void)dma; m_unmaps++; }
static bool nv_rs_hmm_pfn_linked(u64 hmm_pfn, const void *block) { (void)block; return hmm_pfn; }
static bool nv_rs_uvm_hmm_block_live(struct nv_rs_hmm_block *block, u64 losses) { (void)block; return !losses; }
static void nv_rs_uvm_hmm_service_pages(const void *table, bool to_cpu, u32 gpu_id, u64 address, u64 start, u64 last,
                                        bool resident_anywhere, const unsigned long *resident,
                                        const unsigned long *faulted, unsigned long *out)
{
    (void)table; (void)gpu_id; (void)address; (void)resident_anywhere; (void)resident;
    CHECK(!to_cpu && m_rm_held == 1 && m_handle.policy_lock.locked == 1, "the pages were picked without the locks");
    CHECK(start == 0x10000000 && last == 0x101fffff, "the region is not the block within its VMA");
    for (u32 i = 0; i < NV_RS_HMM_BLOCK_PAGES / 64; i++)
        out[i] = faulted[i];
    for (u64 first = find_first_bit(faulted, NV_RS_HMM_BLOCK_PAGES), i = 0; i < m_around; i++)
        set_bit(first + i, out);
}
static void nv_rs_uvm_hmm_region_prepare(void *file, u32 gpu_id, u64 va_space, u64 window, unsigned long *pages)
{
    (void)file; (void)gpu_id; (void)va_space;
    CHECK(m_rm_held == 1 && m_uvm_held == 1 && !(window & (NV_RS_HMM_BLOCK_SIZE - 1)),
          "the tables were prepared without the locks");
    if (m_unpageable)
        clear_bit(m_unpageable, pages);
}
static bool nv_rs_uvm_hmm_region_mapped(void *file, u32 gpu_id, u64 va_space, u64 window, const unsigned long *pages,
                                        const unsigned long *faulted, const unsigned long *written, const u64 *vid,
                                        bool writable, struct nv_rs_hmm_pte_slot *slots, unsigned long *mapped)
{
    u64 i;

    (void)file; (void)gpu_id; (void)va_space; (void)window; (void)slots;
    CHECK(writable, "a writable VMA was mapped read-only");
    if (m_in_region)
        CHECK(test_bit(3, faulted) && !test_bit(3, written) && test_bit(4, written), "another access was given");
    else
        CHECK(bitmap_empty(faulted, NV_RS_HMM_BLOCK_PAGES), "a UVM_MIGRATE's page was answered as a fault");
    for_each_set_bit(i, pages, NV_RS_HMM_BLOCK_PAGES) {
        CHECK(vid[i] >= 0x400000, "a page was mapped without its video memory");
        set_bit(i, mapped);
        m_region_maps++;
    }
    return m_map_res != NV_RS_HMM_WRITTEN;
}
static int nv_rs_uvm_hmm_copy_pages(u32 gpu_id, u32 count, const u64 *sys, const u64 *vid, bool to_video)
{
    (void)gpu_id;
    CHECK(m_rm_held == 1 && m_uvm_held == 1 && to_video, "the copy ran without the locks, or the other way");
    /* the model gives a page's source by its place, and its video memory in the order it was isolated */
    for (u32 i = 1; i < count; i++)
        CHECK(sys[i] > sys[i - 1] && vid[i] > vid[i - 1], "the copy's pages were mixed up");
    m_copies++;
    m_copied += (int)count;
    if (m_invalidated)
        m_block.invalidations++;
    return m_copy_err;
}
static u64 nv_rs_hmm_devmem_hmm_pfn(const struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    (void)devmem;
    return offset | 1;
}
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
static int nv_rs_uvm_hmm_copy(u32 gpu_id, u64 dst, bool dst_video, u64 src, bool src_video, u64 size)
{
    (void)gpu_id; (void)dst; (void)src; (void)size;
    m_copies++;
    CHECK(m_rm_held == 1 && m_uvm_held == 1, "the copy ran without the RM API node lock and nv_rs_uvm_lock");
    CHECK(dst_video && !src_video, "the copy does not go from system memory to video memory");
    if (m_invalidated)
        m_block.invalidations++;
    return m_copy_err;
}
static bool nv_rs_uvm_hmm_retire_others(const struct nv_rs_hmm_block *block, u64 addr)
{
    (void)block;
    return !m_unconfirmed || ((addr >> PAGE_SHIFT) & (NV_RS_HMM_BLOCK_PAGES - 1)) != m_unconfirmed;
}
static bool nv_rs_uvm_hmm_tlb_invalidate(u32 gpu_id) { (void)gpu_id; return true; }
static void nv_rs_uvm_hmm_stale_drop(struct nv_rs_hmm_block *block, u64 i) { (void)block; (void)i; }
static bool nv_rs_uvm_hmm_retire(struct nv_rs_hmm_block *block, u64 first, u64 last)
{
    (void)block; (void)first; (void)last;
    return !m_own_unconfirmed;
}
static bool nv_rs_uvm_hmm_retire_mask(struct nv_rs_hmm_block *block, u64 first, u64 last, const unsigned long *only)
{
    CHECK(!first && last == NV_RS_HMM_BLOCK_PAGES - 1 && m_uvm_held == 1 && !m_copies, "retired after the copy");
    for (u64 i = first; i <= last; i++) {
        if (!test_bit(i, only))
            continue;
        CHECK(test_bit(i, block->mapped), "a page the GPU does not map was retired");
        clear_bit(i, block->mapped);
        if (m_own_unconfirmed)
            set_bit(i, block->held);
        block->dma[i] = 0;
        m_retired++;
    }
    return !m_own_unconfirmed;
}
static void nv_rs_uvm_hmm_link(struct nv_rs_hmm_block *block, u64 page, struct nv_rs_hmm_devmem *devmem, u64 vid)
{
    (void)devmem;
    block->dev_pfn[page] = vid | 1;
    m_links++;
}
static void nv_rs_uvm_hmm_page_replaced(struct nv_rs_hmm_block *block, u64 i, u64 dma, u64 pfn)
{
    (void)block; (void)i; (void)dma; (void)pfn;
}
static void nv_rs_uvm_hmm_prepare(u32 gpu_id, u64 va_space, u64 address) { (void)gpu_id; (void)va_space; (void)address; }
static void nv_rs_uvm_hmm_migrated_prepare(void *file, u32 gpu_id, u64 va_space, u64 tree_gen, u64 address)
{
    (void)file; (void)gpu_id; (void)va_space; (void)tree_gen; (void)address;
}
static u32 nv_rs_uvm_hmm_resolved(u32 gpu_id, u64 va_space, u64 address, bool write, u64 dma, bool video, bool writable,
                                  bool requeue, bool page_ok, struct nv_rs_hmm_pte_slot *slot)
{
    (void)gpu_id; (void)va_space; (void)address; (void)write; (void)dma; (void)video; (void)writable; (void)requeue;
    (void)page_ok; (void)slot;
    CHECK(0, "a UVM_MIGRATE page was answered as a fault");
    return NV_RS_HMM_NOT_MAPPED;
}
/* HMM H4f-3: the policy keeps no page of a UVM_MIGRATE in system memory */
static bool nv_rs_uvm_hmm_policy_keeps_cpu(struct nv_rs_uvm_handle *va, u32 gpu_id, u64 addr)
{
    (void)va; (void)gpu_id; (void)addr;
    CHECK(m_in_region, "a UVM_MIGRATE page was held to the residency policy of a fault");
    return false;
}
static void nv_rs_uvm_hmm_cpu_forget(struct nv_rs_uvm_handle *va, u64 addr) { (void)va; (void)addr; }
static void nv_rs_uvm_lock_with_node(bool interruptible)
{
    (void)interruptible;
    m_rm_held++;
    mutex_lock(&nv_rs_uvm_lock);
}
/* GPU 1 is minor 3 */
static u32 nv_rs_uvm_hmm_policy_gpu(u32 processor) { return processor == 5; }
static bool nv_rs_uvm_hmm_policy_target(void *file, u32 gpu_id, u64 *va_space, u64 *tree_gen)
{
    (void)file;
    *va_space = 0xa000;
    *tree_gen = 7;
    return gpu_id == 1;
}
static size_t nv_rs_uvm_hmm_policy_accessed(const void *table, u64 base, u64 length, u64 (*out)[3], size_t cap)
{
    (void)table;
    CHECK(m_handle.policy_lock.locked == 1 && cap, "the policy was read without its lock");
    out[0][0] = base;
    out[0][1] = base + length - 1;
    out[0][2] = 1 << 3;
    return (size_t)m_accessed;
}
/* every page but the second is present */
static int nv_rs_hmm_range_snapshot(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, u64 *pfns,
                                    unsigned long *seq)
{
    (void)notifier; (void)start;
    CHECK(m_mmap_held == 1 && !m_rm_held && !m_uvm_held, "the pages were looked up under another lock");
    for (u64 i = 0; i < npages; i++)
        pfns[i] = i != 1;
    *seq = 0;
    m_snapshots++;
    return 0;
}
static bool nv_rs_hmm_pfn_present(u64 hmm_pfn) { return hmm_pfn; }
static bool nv_rs_hmm_read_retry(struct nv_rs_hmm_notifier *notifier, unsigned long seq)
{
    (void)notifier; (void)seq;
    return m_overtaken && m_overtaken-- > 0;
}
static bool nv_rs_uvm_hmm_cpu_known(struct nv_rs_uvm_handle *va, u64 addr) { (void)va; (void)addr; return false; }
static bool nv_rs_uvm_hmm_gpu_mapped(struct nv_rs_uvm_handle *va, struct mm_struct *mm, u64 addr)
{
    (void)va; (void)mm; (void)addr;
    return false;
}
static u64 nv_rs_uvm_hmm_map(struct nv_rs_uvm_deferred *d)
{
    CHECK(d->api && d->addr != 0x10001000, "a page that is not there was mapped");
    m_accessed_maps++;
    return 0;
}
static u32 nv_rs_uvm_hmm_migrated_map(void *file, u32 gpu_id, u64 va_space, u64 tree_gen, u64 address, u64 vid,
                                      bool video, bool writable, struct nv_rs_hmm_pte_slot *slot)
{
    (void)file; (void)gpu_id; (void)va_space; (void)tree_gen; (void)address; (void)vid; (void)slot;
    CHECK(video, "a moved page was mapped as a system page");
    m_maps++;
    CHECK(writable, "a writable VMA was mapped read-only");
    return m_map_res;
}
/* the destination: live for the tree generation the ioctl named, gone for another one, and gone or withdrawn from
 * the Nth check between pages on when a scenario says so */
static u32 nv_rs_uvm_hmm_migrated_check(void *file, u32 gpu_id, u64 va_space, u64 tree_gen, u64 address)
{
    (void)file; (void)gpu_id; (void)va_space; (void)address;
    CHECK(m_uvm_held == 1, "the destination was checked without nv_rs_uvm_lock");
    if (tree_gen != m_live_gen)
        return NV_RS_HMM_TARGET_GONE;
    if (m_rm_held == 0) {
        m_stop_checks++;
        if (m_gone_at_stop && (u32)m_stop_checks >= m_gone_at_stop)
            return NV_RS_HMM_TARGET_GONE;
        if (m_withdrawn_at_stop && (u32)m_stop_checks >= m_withdrawn_at_stop)
            return NV_RS_HMM_TARGET_WITHDRAWN;
        /* another call's registration failed for good */
        if (m_refused_at_stop && (u32)m_stop_checks >= m_refused_at_stop)
            m_handle.pageable_refused = true;
    }
    return NV_RS_HMM_TARGET_LIVE;
}
"""

TESTS = r"""
static void reset(const char *name)
{
    scenario = name;
    m_copy_err = m_rm_busy_tries = m_fatal = m_notifier_err = 0;
    m_registers = m_core_refusals = 0;
    m_map_res = NV_RS_HMM_MAPPED;
    m_gone_at_stop = m_withdrawn_at_stop = m_refused_at_stop = 0;
    m_slow_register = m_invalidated = m_settled = false;
    m_live_gen = 7;
    m_rm_tries = m_copies = m_commits = m_maps = m_resident = m_released = m_kept = m_sleeps = m_stop_checks = 0;
    m_rm_held = m_uvm_held = m_mmap_held = 0;
    m_around = 0;
    m_stuck = m_unpageable = m_unconfirmed = m_declined = 0;
    m_in_region = false;
    m_dsts = m_drops = m_copied = m_links = m_region_maps = m_unmaps = 0;
    m_blocks = m_own_unconfirmed = false;
    m_root = 0;
    m_retired = m_snapshots = m_overtaken = m_accessed = m_accessed_maps = 0;
    memset(&m_block, 0, sizeof(m_block));
    m_block.start = 0x10000000;
    m_block.end = 0x10200000;
    memset(&m_handle, 0, sizeof(m_handle));
    m_handle.state = &m_block;
    m_handle.mm_alive = true;
}

/* UVM_MIGRATE of `pages` pages at 0x10000000 to GPU 1 or the CPU, asynchronous with a semaphore; returns the status it
 * wrote */
static u32 migrate_to(bool to_gpu, u32 pages, u64 tree_gen)
{
    u8 buf[NV_RS_UVM_MIGRATE_PARAMS_SIZE];
    u64 base = 0x10000000, length = (u64)pages << PAGE_SHIFT, sema = 0x7000;
    u32 flags = 1, payload = 5, st;

    memset(buf, 0, sizeof(buf));
    memcpy(buf, &base, sizeof(base));
    memcpy(buf + 8, &length, sizeof(length));
    memcpy(buf + 32, &flags, sizeof(flags));
    memcpy(buf + 40, &sema, sizeof(sema));
    memcpy(buf + 48, &payload, sizeof(payload));
    CHECK(nv_rs_uvm_hmm_migrate_api(&m_handle, buf, sizeof(buf), to_gpu, to_gpu, 1, 0xa000, tree_gen, 3) == 0,
          "the ioctl itself failed");
    memcpy(&st, buf + NV_RS_UVM_MIGRATE_STATUS, sizeof(st));
    CHECK(!m_rm_held && !m_uvm_held && !m_mmap_held, "a lock is still held after the call");
    return st;
}

static u32 migrate(u32 pages, u64 tree_gen) { return migrate_to(true, pages, tree_gen); }

/* the same to GPU 1 with memory for the state of the pages that move together */
static u32 migrate_blocks(u32 pages)
{
    u32 st;

    m_blocks = true;
    st = migrate(pages, 7);
    CHECK(m_unmaps + m_kept == m_dsts, "a source's mapping was leaked");
    return st;
}

/* the faults of one pass: a read of page 3 and a write of page 4 of a block, and a read in the block after it, with
 * `around` pages picked from page 3 on; which of the block's faults were answered, a bit each */
static struct nv_rs_uvm_deferred m_work[3];
static u32 region(u32 around)
{
    static const u64 addrs[] = { 0x10003000, 0x10004000, 0x10203000 };

    memset(m_work, 0, sizeof(m_work));
    for (int i = 0; i < 3; i++) {
        m_work[i].va = &m_handle;
        m_work[i].mm = &m_mm;
        m_work[i].gpu_id = 1;
        m_work[i].addr = addrs[i];
        m_work[i].write = i == 1;
        m_work[i].migrations = true;
    }
    m_around = around;
    m_in_region = m_blocks = m_handle.mm_notifier = true;
    nv_rs_uvm_hmm_region(m_work, 3);
    CHECK(!m_rm_held && !m_uvm_held && !m_mmap_held && !m_handle.policy_lock.locked, "a lock is still held");
    CHECK(!m_work[2].migrated && !m_work[0].mig, "another block's fault was answered, or the migration kept");
    /* a source's mapping goes with its page's service, or stays with a kept page */
    CHECK(m_unmaps + m_kept == m_dsts, "a source's mapping was leaked");
    return (u32)m_work[0].migrated | (u32)m_work[1].migrated << 1;
}

static pthread_barrier_t m_start;
static void *register_notifier(void *err)
{
    pthread_barrier_wait(&m_start);
    *(int *)err = nv_rs_uvm_mm_notifier_ensure(&m_handle, &m_mm, false);
    return NULL;
}

/* two calls on one VA space without a notifier at once, whose registration answers `answer`: both get `expected` */
static void register_at_once(int answer, int expected)
{
    pthread_t threads[2];
    int errs[2] = { 1, 1 };

    m_notifier_err = answer;
    m_slow_register = true;
    pthread_barrier_init(&m_start, NULL, 2);
    for (int i = 0; i < 2; i++)
        CHECK(!pthread_create(&threads[i], NULL, register_notifier, &errs[i]), "no thread");
    for (int i = 0; i < 2; i++)
        pthread_join(threads[i], NULL);
    pthread_barrier_destroy(&m_start);
    CHECK(errs[0] == expected && errs[1] == expected, "a call did not get the registration's outcome");
    CHECK(m_registers == 1, "the notifier was not registered once");
}

int main(void)
{
    reset("every page moves and is mapped, then the semaphore is released");
    CHECK(migrate(3, 7) == 0x00u, "the status is not NV_OK");
    CHECK(m_copies == 3 && m_commits == 3 && m_maps == 3, "not every page was copied, moved and mapped");
    CHECK(m_released == 1 && !m_resident, "the semaphore was not released once, or a page went to the CPU");
    CHECK(m_stop_checks == 4, "not one check per page and one before the release");

    reset("a PTE that could not be written fails the call with NV_ERR_NO_MEMORY");
    m_map_res = NV_RS_HMM_NO_PTE;
    CHECK(migrate(3, 7) == 0x51u, "the status is not NV_ERR_NO_MEMORY");
    CHECK(m_commits == 1 && m_maps == 1, "the call went on after the page without a PTE");
    CHECK(!m_released, "the semaphore was released");

    reset("a PTE whose TLB invalidate is unconfirmed fails the call with NV_ERR_RC_ERROR");
    m_map_res = NV_RS_HMM_WRITTEN;
    CHECK(migrate(2, 7) == 0x60u && m_maps == 1 && !m_released, "the call did not fail at the first page");

    reset("a failed copy fails the call with NV_ERR_RC_ERROR, the page in system memory");
    m_copy_err = -EIO;
    CHECK(migrate(2, 7) == 0x60u, "the status is not NV_ERR_RC_ERROR");
    CHECK(m_copies == 1 && !m_commits && !m_maps && !m_released, "a page moved or the semaphore was released");

    reset("a copy that timed out fails the call with NV_ERR_TIMEOUT and keeps both pages");
    m_copy_err = -ETIMEDOUT;
    CHECK(migrate(2, 7) == 0x65u, "the status is not NV_ERR_TIMEOUT");
    CHECK(m_kept == 1 && !m_commits && !m_released, "the pages were not kept, or a page moved");

    reset("a page a CPU invalidation retired during its copy is not mapped: its video page may be free afterwards");
    m_invalidated = true;
    CHECK(migrate(2, 7) == 0x00u, "the status is not NV_OK");
    CHECK(m_commits == 2 && !m_maps && !test_bit(0, m_block.mapped), "the page was mapped, or did not move");

    reset("a tree of another generation stops the span before its first page with NV_OK");
    CHECK(migrate(3, 6) == 0x00u, "the status is not NV_OK");
    CHECK(!m_copies && !m_resident && m_released == 1, "a page moved or went to the CPU, or no semaphore release");

    reset("a destination gone between pages stops the span with NV_OK, the pages before it moved");
    m_gone_at_stop = 3;
    CHECK(migrate(4, 7) == 0x00u, "the status is not NV_OK");
    CHECK(m_commits == 2 && !m_resident && m_released == 1, "the span did not stop after two pages");

    reset("a fault service a broken channel withdrew fails the span with NV_ERR_RC_ERROR");
    m_withdrawn_at_stop = 2;
    CHECK(migrate(4, 7) == 0x60u, "the status is not NV_ERR_RC_ERROR");
    CHECK(m_commits == 1 && !m_resident && !m_released, "the span went on, or the semaphore was released");

    reset("a destination whose fault service was withdrawn before the call fails it at the first check");
    m_withdrawn_at_stop = 1;
    CHECK(migrate(3, 7) == 0x60u, "the status is not NV_ERR_RC_ERROR");
    CHECK(!m_copies && !m_resident && !m_released, "a page moved, or the semaphore was released");

    reset("a fault service withdrawn after the last page's check fails the call before the release");
    m_withdrawn_at_stop = 4;
    CHECK(migrate(3, 7) == 0x60u, "the status is not NV_ERR_RC_ERROR");
    CHECK(m_commits == 3 && m_maps == 3 && !m_released, "the pages did not move, or the semaphore was released");

    reset("a last page left on the CPU, then the service withdrawn, fails the call before the release");
    m_rm_busy_tries = 1000;
    m_withdrawn_at_stop = NV_RS_UVM_HMM_MIGRATE_TRIES + 1;
    CHECK(migrate(1, 7) == 0x60u, "the status is not NV_ERR_RC_ERROR");
    CHECK(m_resident == 1 && !m_copies && !m_released, "the page did not go to the CPU, or the release ran");

    reset("a failed notifier registration fails the call with NV_ERR_NO_MEMORY, nothing released");
    m_notifier_err = -ENOMEM;
    CHECK(migrate(2, 7) == 0x51u, "the status is not NV_ERR_NO_MEMORY");
    CHECK(!m_copies && !m_resident && !m_released && !m_stop_checks, "the call went on without a notifier");
    CHECK(m_handle.pageable_refused && !m_handle.mm_notifier && m_core_refusals == 1,
          "the failed registration did not refuse pageable access");

    reset("a notifier registration a signal interrupted fails the call with NV_ERR_BUSY_RETRY");
    m_notifier_err = -EINTR;
    CHECK(migrate(2, 7) == 0x03u && !m_copies && !m_released, "the interrupted call went on or was released");
    CHECK(!m_handle.pageable_refused && !m_handle.mm_notifier && !m_core_refusals,
          "the interrupted registration refused pageable access or was taken as done");
    m_notifier_err = 0;
    CHECK(migrate(2, 7) == 0x00u, "the retry on the same VA space failed");
    CHECK(m_registers == 2 && m_handle.mm_notifier && m_commits == 2 && m_released == 1,
          "the retry did not register again, move the pages and release the semaphore");

    reset("two calls at once register the notifier once");
    register_at_once(0, 0);
    CHECK(m_handle.mm_notifier && !m_handle.pageable_refused && !m_core_refusals, "the VA space has no notifier");

    reset("two calls at once refuse pageable access once when the registration fails");
    register_at_once(-ENOMEM, -ENOMEM);
    CHECK(!m_handle.mm_notifier && m_handle.pageable_refused && m_core_refusals == 1, "not one refusal");
    CHECK(migrate(2, 7) == 0x51u && m_registers == 1 && !m_copies && !m_released,
          "a later call registered again, went on or was released");

    reset("a VA space that refused pageable access during the call fails it before the release");
    m_refused_at_stop = 3;
    CHECK(migrate(2, 7) == 0x51u, "the status is not NV_ERR_NO_MEMORY");
    CHECK(m_commits == 2 && !m_released, "the pages did not move, or the semaphore was released");

    reset("a page whose RM API lock stays busy is made resident on the CPU at its last try");
    m_rm_busy_tries = 1000;
    CHECK(migrate(1, 7) == 0x00u, "the status is not NV_OK");
    CHECK(m_rm_tries == NV_RS_UVM_HMM_MIGRATE_TRIES && m_sleeps == NV_RS_UVM_HMM_MIGRATE_TRIES - 1,
          "the page was not tried NV_RS_UVM_HMM_MIGRATE_TRIES times");
    CHECK(m_resident == 1 && !m_copies && m_released == 1, "the page did not go to the CPU");

    reset("a page whose RM API lock is busy for a while moves once it is free");
    m_rm_busy_tries = 3;
    CHECK(migrate(1, 7) == 0x00u && m_commits == 1 && !m_resident && m_sleeps == 3, "the page did not move");

    reset("a fatal signal ends the call with NV_ERR_BUSY_RETRY");
    m_fatal = 1;
    CHECK(migrate(2, 7) == 0x03u && !m_copies && !m_released, "the call went on after a fatal signal");

    reset("a block's pages move in one copy and one mapping");
    CHECK(migrate_blocks(8) == 0x00u && m_released == 1, "the call failed, or its semaphore was not released");
    CHECK(m_copies == 1 && m_copied == 8 && m_commits == 1 && m_links == 8, "the pages did not move together");
    CHECK(m_region_maps == 8 && !m_maps && m_block.mapped[0] == 0xff && !m_resident, "a page was mapped alone");
    CHECK(m_stop_checks == 3, "not one check per step and one before the release");

    reset("a span over two blocks moves in two copies");
    CHECK(migrate_blocks(600) == 0x00u && m_copies == 2 && m_copied == 600 && !m_maps, "the span did not move");
    CHECK(m_block.start == 0x10200000 && bitmap_weight(m_block.mapped, NV_RS_HMM_BLOCK_PAGES) == 88,
          "the second block's pages were not mapped");

    reset("the pages a full root of video memory has no room for move with the next one");
    m_root = 5;
    CHECK(migrate_blocks(8) == 0x00u && m_copies == 2 && m_copied == 8 && !m_maps, "a page did not move");

    reset("a page that is not isolated with the others is tried alone, then made resident on the CPU");
    m_stuck = 5;
    CHECK(migrate_blocks(8) == 0x00u && m_copies == 1 && m_copied == 7, "the others did not move together");
    CHECK(m_resident == 1 && !test_bit(5, m_block.mapped) && m_released == 1, "the page did not go to the CPU");

    reset("a page the GPU maps in system memory is unmapped there and moves");
    set_bit(2, m_block.mapped);
    m_block.dma[2] = 0x5000;
    CHECK(migrate_blocks(4) == 0x00u && m_retired == 1 && m_copied == 4, "the page was not unmapped or did not move");
    CHECK(m_block.mapped[0] == 0xf && !m_block.dma[2] && m_block.pfn[2], "its new mapping was not recorded");

    reset("a page whose unmap is not confirmed stays in system memory");
    set_bit(2, m_block.mapped);
    m_block.dma[2] = 0x5000;
    m_own_unconfirmed = true;
    CHECK(migrate_blocks(4) == 0x00u && m_copied == 3 && m_resident == 1, "the page moved");
    CHECK(m_block.mapped[0] == 0xb && test_bit(2, m_block.held), "the page was mapped or is not held");

    reset("a page alone that the GPU maps in system memory is unmapped there and moves");
    set_bit(0, m_block.mapped);
    CHECK(migrate(1, 7) == 0x00u && m_copies == 1 && m_maps == 1 && !m_resident, "the page did not move");

    reset("a page the GPU maps in its memory already stays as it is");
    m_block.dev_pfn[1] = 0x3001;
    set_bit(1, m_block.mapped);
    CHECK(migrate_blocks(4) == 0x00u && m_copied == 3 && !m_maps && !m_resident, "the page was touched");

    reset("a block's failed copy fails the call with NV_ERR_RC_ERROR and moves nothing");
    m_copy_err = -EIO;
    CHECK(migrate_blocks(4) == 0x60u && m_copies == 1 && m_drops == 4 && !m_links && !m_released,
          "a page moved, or the call went on");

    reset("a block's copy that timed out fails the call with NV_ERR_TIMEOUT and keeps its pages");
    m_copy_err = -ETIMEDOUT;
    CHECK(migrate_blocks(4) == 0x65u && m_kept == 4 && !m_links && !m_released, "a page moved, or was not kept");

    reset("a block's mappings whose TLB invalidate is unconfirmed fail the call with NV_ERR_RC_ERROR");
    m_map_res = NV_RS_HMM_WRITTEN;
    CHECK(migrate_blocks(4) == 0x60u && m_links == 4 && m_copies == 1 && !m_released, "the call did not fail there");

    reset("a block's pages that a CPU invalidation retired during their copy are mapped where they moved");
    m_invalidated = true;
    CHECK(migrate_blocks(4) == 0x00u && m_copies == 1 && !m_region_maps && m_maps == 4, "a page was copied again");

    reset("a block waits for a busy RM API lock");
    m_rm_busy_tries = 3;
    CHECK(migrate_blocks(4) == 0x00u && m_sleeps == 3 && m_copies == 1 && m_copied == 4, "the block did not move");

    reset("a UVM_MIGRATE to the CPU leaves its pages known there, looked up again after an invalidation");
    m_handle.mm_notifier = true;
    m_overtaken = 1;
    CHECK(migrate_to(false, 4, 7) == 0x00u && m_resident == 1 && m_released == 1, "the call failed");
    CHECK(m_block.cpu_resident[0] == 0xd && m_snapshots == 2 && !m_accessed_maps, "the residency was not recorded");

    reset("a UVM_MIGRATE to the CPU maps the accessed-by GPU to the pages that are there");
    m_accessed = 1;
    CHECK(migrate_to(false, 4, 7) == 0x00u && m_accessed_maps == 3 && m_snapshots == 2, "the pages were not mapped");

    reset("a block's faults and the pages picked with them move in one copy and one mapping");
    CHECK(region(8) == 3 && m_copies == 1 && m_copied == 8 && m_commits == 1, "the pages did not move together");
    CHECK(m_links == 8 && m_region_maps == 8 && !m_drops, "a moved page was not mapped or not linked");
    CHECK(m_block.mapped[0] == 0x7f8 && m_block.pfn[10] && !m_block.dma[10], "a mapping was not recorded");

    reset("a page that is not isolated, not pageable now, or still translated elsewhere stays");
    m_stuck = 5;
    m_unpageable = 6;
    m_unconfirmed = 7;
    CHECK(region(8) == 3 && m_copied == 5 && m_dsts == 7 && m_drops == 2, "the wrong pages moved");
    CHECK(m_block.mapped[0] == 0x718 && m_links == 5, "a page that stays was mapped or linked");

    reset("a page the kernel declines to move is not mapped");
    m_declined = 4;
    CHECK(region(8) == 1 && m_links == 7 && !test_bit(4, m_block.mapped), "the page was mapped or answered");

    reset("a failed copy moves no page");
    m_copy_err = -EIO;
    CHECK(region(8) == 0 && !m_commits && !m_links && m_drops == 8 && !m_kept, "a page moved, or was not given back");

    reset("an unconfirmed copy keeps every page");
    m_copy_err = -ETIMEDOUT;
    CHECK(region(8) == 0 && !m_commits && !m_links && m_kept == 8, "a page moved, or was not kept");

    reset("pages a CPU invalidation retired during their copy move without a mapping");
    m_invalidated = true;
    CHECK(region(8) == 0 && m_links == 8 && !m_region_maps && !m_block.mapped[0], "a page was mapped or answered");

    reset("a page in video memory stays out of it, and one the GPU maps in system memory is unmapped first");
    m_block.dev_pfn[5] = 0x1001;
    set_bit(6, m_block.mapped);
    CHECK(region(8) == 3 && m_copied == 7 && m_retired == 1, "the wrong pages moved");

    reset("a faulting page the GPU maps where it is stays out of it");
    set_bit(4, m_block.mapped);
    CHECK(region(8) == 1 && m_copied == 7 && !m_retired, "the page was unmapped or moved");

    if (failures)
        return 1;
    printf("uvm hmm migrate gpu: all scenarios passed\n");
    return 0;
}
"""


class UvmHmmMigrateGpu(unittest.TestCase):
    def test_pageable_migrate_to_a_gpu(self) -> None:
        text = CSource(UVM_NODE)
        source = "".join((
            PRELUDE,
            *(text.define(name) for name in DEFINES),
            text.struct("nv_rs_hmm_pte_slot"),
            text.struct("nv_rs_hmm_block"),
            text.struct("nv_rs_uvm_deferred"),
            text.struct("nv_rs_uvm_hmm_region"),
            text.struct("nv_rs_uvm_hmm_accessed"),
            MODEL,
            *(text.function(signature) for signature in FUNCTIONS),
            TESTS,
        ))
        run_c_harness("uvm_hmm_migrate_gpu", source, ("-Wno-unused-function", "-pthread"))


if __name__ == "__main__":
    unittest.main()
