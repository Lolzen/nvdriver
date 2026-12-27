"""Which in-flight DMA unmaps a kernel access to client memory waits for in rmapi_node.c, and for how long.

Compiles the production functions that publish an unmap, look for one that overlaps an access, and wait for its end
against host stubs with a clock of their own.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .test_rmapi_amdv1_nl7_guard import RMAPI_NODE_C, extract_c_function
else:
    from test_rmapi_amdv1_nl7_guard import RMAPI_NODE_C, extract_c_function

STUBS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define PAGE_SHIFT 12
#define DMA_ATTR_SKIP_CPU_SYNC (1UL << 5)
#define NV_RS_DMA_SCAN_BUDGET 1024
#define NV_RS_STATUS_BUSY_RETRY 0x03u
#define NV_RS_STATUS_NO_MEMORY 0x51u
#define HZ 1000
#define max_t(type, a, b) ((type)(a) > (type)(b) ? (type)(a) : (type)(b))
struct device { bool coherent; };
#define dev_is_dma_coherent(dev) ((dev)->coherent)
struct list_head { struct list_head *next, *prev; };
static void list_add(struct list_head *entry, struct list_head *head)
{
    entry->next = head->next;
    entry->prev = head;
    head->next->prev = entry;
    head->next = entry;
}
#define list_for_each_entry(pos, head, member)                                                             \
    for (pos = (void *)((char *)(head)->next - offsetof(__typeof__(*pos), member)); &pos->member != (head); \
         pos = (void *)((char *)pos->member.next - offsetof(__typeof__(*pos), member)))
struct nv_rs_rmapi_alloc { bool external_dma; u64 count; void *kernel; };
struct nv_rs_rmapi_dma_map {
    struct device *dev;
    bool needs_sync;
    struct list_head pending_unmap_node;
    struct nv_rs_rmapi_alloc *pending_owner_alloc;
    bool pending_copies_back;
    u32 pending_wait_end;
    u64 first, count; /* the pages it maps */
};
static struct list_head nv_rs_rmapi_pending_unmap_list;
static u32 nv_rs_rmapi_total_pending_dma_unmaps;
static bool nv_rs_rmapi_pending_unmap_had_busy;
static unsigned long jiffies;
static int nv_rs_rmapi_range_overlaps_dma_map_checked(struct nv_rs_rmapi_alloc *a, u64 start_pg, u64 pg_count,
                                                      struct nv_rs_rmapi_alloc *peer,
                                                      struct nv_rs_rmapi_dma_map *dm, size_t *scan_budget)
{
    assert(a == peer && scan_budget);
    return start_pg < dm->first + dm->count && dm->first < start_pg + pg_count;
}
static char mapping;
static void *nv_rs_rmapi_kernel_map_pages(struct nv_rs_rmapi_alloc *alloc) { (void)alloc; return &mapping; }
static struct nv_rs_rmapi_alloc memory = { .count = 16 };
static struct nv_rs_rmapi_alloc *nv_rs_rmapi_alloc_find(u64 token) { return token == 7 ? &memory : NULL; }
static bool locked;
#define mutex_lock(lock) do { assert(!locked); locked = true; } while (0)
#define mutex_unlock(lock) do { assert(locked); locked = false; } while (0)

/* A wait: the unmap that ends in `ends_in` jiffies, if any, raises the count of ended ones; a timeout otherwise. */
static long nv_rs_rmapi_pending_unmap_ends;
static int nv_rs_rmapi_pending_unmap_wq;
static unsigned long ends_in, waited;
static unsigned warned;
#define atomic_long_read(p) (*(p))
#define jiffies_to_msecs(j) ((unsigned)(j))
#define pr_warn_ratelimited(...) (warned++)
#define wait_event_timeout(wq, cond, timeout) do {                   \
        (void)(wq);                                                  \
        assert(!locked && (timeout) > 0 && !(cond));                 \
        waited = ends_in && ends_in < (timeout) ? ends_in : (timeout); \
        jiffies += waited;                                           \
        if (waited == ends_in) {                                     \
            nv_rs_rmapi_pending_unmap_ends++;                        \
            nv_rs_rmapi_total_pending_dma_unmaps = 0;                \
            assert(cond);                                            \
        }                                                            \
    } while (0)
"""

CASES = r"""
static struct device coherent = { true }, noncoherent = { false };

static void unmap_starts(struct nv_rs_rmapi_dma_map *dm, unsigned long attrs)
{
    nv_rs_rmapi_pending_unmap_list.next = nv_rs_rmapi_pending_unmap_list.prev = &nv_rs_rmapi_pending_unmap_list;
    nv_rs_rmapi_total_pending_dma_unmaps = 0;
    dm->first = 4;
    dm->count = 2;
    nv_rs_rmapi_pending_unmap_add_locked(&memory, dm, attrs);
    assert(nv_rs_rmapi_total_pending_dma_unmaps == 1 && dm->pending_owner_alloc == &memory);
}

static u32 access(u64 page) { return nv_rs_rmapi_kernel_range_locked(&memory, page << PAGE_SHIFT, 8); }
static bool wait_for(u64 page) { return nv_rs_rmapi_os_wait_pending_unmap(7, page << PAGE_SHIFT, 8); }

int main(void)
{
    struct nv_rs_rmapi_dma_map plain = { .dev = &coherent }, bounced = { .dev = &coherent, .needs_sync = true };
    struct nv_rs_rmapi_dma_map cached = { .dev = &noncoherent };
    struct nv_rs_rmapi_dma_map *copying[] = { &bounced, &cached };

    /* near the wrap of the clock */
    jiffies = -50UL;
    /* the unmap only takes the translation away: an access never waits for it, a new DMA map does */
    unmap_starts(&plain, 0);
    assert(access(4) == 0 && memory.kernel == &mapping);
    assert(nv_rs_rmapi_has_pending_dma_unmap_locked(&memory, 4, 1) == 1);
    /* the rollback of a map that the device never used copies nothing */
    unmap_starts(&bounced, DMA_ATTR_SKIP_CPU_SYNC);
    assert(access(4) == 0);

    for (int i = 0; i < 2; i++) {
        /* data comes back into the pages: accesses to them wait, others do not */
        unmap_starts(copying[i], 0);
        assert(access(4) == NV_RS_STATUS_BUSY_RETRY && access(5) == NV_RS_STATUS_BUSY_RETRY);
        assert(access(3) == 0 && access(6) == 0);
        /* its end ends the wait, and the access can be made */
        ends_in = 30;
        assert(wait_for(4) && waited == 30 && access(4) == 0);
        /* nothing to wait for: it ended before the wait, other pages, the memory is gone */
        waited = 0;
        assert(wait_for(4) && !waited);
        ends_in = 0;
        unmap_starts(copying[i], 0);
        assert(wait_for(3) && nv_rs_rmapi_os_wait_pending_unmap(8, 4 << PAGE_SHIFT, 8) && !waited);
        /* one that hangs: a tenth of a second from its start, however late the wait begins */
        jiffies += HZ / 10 - 1;
        assert(wait_for(4) && waited == 1 && !warned);
        /* after that no write waits for it or is made: its copy would undo it */
        assert(!wait_for(4) && !wait_for(5) && waited == 1 && warned == 2);
        assert(access(4) == NV_RS_STATUS_BUSY_RETRY && access(3) == 0);
        warned = 0;
        /* a new DMA map of the pages still waits for its end */
        assert(nv_rs_rmapi_has_pending_dma_unmap_locked(&memory, 4, 1) == 1);
    }
    return 0;
}
"""


class KernelAccessDuringUnmapTests(unittest.TestCase):
    def test_only_an_unmap_that_copies_back_is_waited_for_and_not_for_long(self) -> None:
        source = RMAPI_NODE_C.read_text(encoding="utf-8")
        wait = next(line for line in source.splitlines() if line.startswith("#define NV_RS_UNMAP_COPY_WAIT"))
        functions = "\n\n".join(extract_c_function(source, name) for name in (
            "nv_rs_rmapi_pending_unmap_add_locked",
            "nv_rs_rmapi_pending_unmap_overlaps_locked",
            "nv_rs_rmapi_has_pending_dma_unmap_budget_locked",
            "nv_rs_rmapi_has_pending_dma_unmap_locked",
            "nv_rs_rmapi_unmap_copies_into_locked",
            "nv_rs_rmapi_kernel_range_locked",
        ))
        start = source.index("bool nv_rs_rmapi_os_wait_pending_unmap(u64 token, u64 offset, u64 length)\n{")
        functions += "\n\n" + source[start:source.index("\n}", start) + 2]
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "kernel-access-unmap"
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", str(probe)],
                           input=f"{STUBS}\n{wait}\n{functions}\n{CASES}", text=True, check=True, timeout=60)
            subprocess.run([str(probe)], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
