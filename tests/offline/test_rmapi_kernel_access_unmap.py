"""Kernel accesses to client memory while a DMA unmap of it is in flight, in rmapi_node.c.

Compiles the production functions that publish and end an unmap, look for one that overlaps an access, and write into
client memory against host stubs; the "unmap" copies old data over the pages as a bounce buffer does.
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
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#define PAGE_SHIFT 12
#define PAGE_SIZE 4096UL
#define DMA_ATTR_SKIP_CPU_SYNC (1UL << 5)
#define NV_RS_DMA_SCAN_BUDGET 1024
#define NV_RS_STATUS_NO_MEMORY 0x51u
#define NV_RS_STATUS_INVALID_ARGUMENT 0x1fu
#define min_t(type, a, b) ((type)(a) < (type)(b) ? (type)(a) : (type)(b))
#define smp_wmb() __atomic_thread_fence(__ATOMIC_RELEASE)
#define wmb() smp_wmb()
#define WRITE_ONCE(x, v) (*(volatile __typeof__(x) *)&(x) = (v))
struct device { bool coherent; };
#define dev_is_dma_coherent(dev) ((dev)->coherent)
struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(name) struct list_head name = { &(name), &(name) }
static void list_insert(struct list_head *entry, struct list_head *prev, struct list_head *next)
{
    entry->next = next;
    entry->prev = prev;
    prev->next = entry;
    next->prev = entry;
}
static void list_add(struct list_head *entry, struct list_head *head) { list_insert(entry, head, head->next); }
static void list_add_tail(struct list_head *entry, struct list_head *head) { list_insert(entry, head->prev, head); }
static void list_del(struct list_head *entry)
{
    entry->prev->next = entry->next;
    entry->next->prev = entry->prev;
}
static void list_del_init(struct list_head *entry)
{
    list_del(entry);
    entry->next = entry->prev = entry;
}
static bool list_empty(const struct list_head *head) { return head->next == head; }
#define list_entry(ptr, type, member) ((type *)(void *)((char *)(ptr) - offsetof(type, member)))
#define list_for_each_entry(pos, head, member)                                                             \
    for (pos = list_entry((head)->next, __typeof__(*pos), member); &pos->member != (head);                 \
         pos = list_entry(pos->member.next, __typeof__(*pos), member))
#define list_for_each_entry_safe(pos, n, head, member)                                                     \
    for (pos = list_entry((head)->next, __typeof__(*pos), member),                                         \
         n = list_entry(pos->member.next, __typeof__(*pos), member); &pos->member != (head);               \
         pos = n, n = list_entry(n->member.next, __typeof__(*pos), member))
#define struct_size(p, member, n) (sizeof(*(p)) + (n) * sizeof((p)->member[0]))
#define GFP_KERNEL 0
static bool no_memory;
static unsigned rewrites; /* allocated */
static void *kmalloc(size_t size, int flags)
{
    (void)flags;
    if (no_memory)
        return NULL;
    rewrites++;
    return malloc(size);
}
static void kfree(void *p)
{
    rewrites--;
    free(p);
}
enum dma_data_direction { DMA_BIDIRECTIONAL };
struct nv_rs_dma_sync_ctx {
    u64 offset;
    u64 length;
    u32 gpu_id;
    bool filter_gpu;
    enum dma_data_direction dir;
};
struct nv_rs_rmapi_alloc { bool external_dma, writable; u64 count; void *kernel; };
struct nv_rs_rmapi_dma_map {
    struct device *dev;
    bool needs_sync;
    struct list_head pending_unmap_node;
    struct nv_rs_rmapi_alloc *pending_owner_alloc;
    bool pending_copies_back;
    u64 first, count; /* the pages it maps */
};
static LIST_HEAD(nv_rs_rmapi_pending_unmap_list);
static u32 nv_rs_rmapi_total_pending_dma_unmaps;
static bool nv_rs_rmapi_pending_unmap_had_busy;
static int nv_rs_rmapi_range_overlaps_dma_map_checked(struct nv_rs_rmapi_alloc *a, u64 start_pg, u64 pg_count,
                                                      struct nv_rs_rmapi_alloc *peer,
                                                      struct nv_rs_rmapi_dma_map *dm, size_t *scan_budget)
{
    assert(a && peer && scan_budget); /* every allocation here has the same pages */
    return start_pg < dm->first + dm->count && dm->first < start_pg + pg_count;
}
static u8 pages[16 * PAGE_SIZE];
static void *nv_rs_rmapi_kernel_map_pages(struct nv_rs_rmapi_alloc *alloc) { (void)alloc; return pages; }
/* 7 and 8: two allocations of the same pages, 9: pages the program may only read */
static struct nv_rs_rmapi_alloc memory[] = {
    { .writable = true, .count = 16 }, { .writable = true, .count = 16 }, { .count = 16 },
};
static bool freed;
static struct nv_rs_rmapi_alloc *nv_rs_rmapi_alloc_find(u64 token)
{
    return token >= 7 && token <= 9 && !freed ? &memory[token - 7] : NULL;
}
static bool locked;
#define mutex_lock(lock) do { assert(!locked); locked = true; } while (0)
#define mutex_unlock(lock) do { assert(locked); locked = false; } while (0)
static bool nv_rs_rmapi_kernel_is_wc(const struct nv_rs_rmapi_alloc *alloc) { (void)alloc; return false; }
static void nv_rs_dma_sync_range_cpu(void *dm, void *ctx) { (void)dm; (void)ctx; }
static void nv_rs_dma_sync_range_dev(void *dm, void *ctx) { (void)dm; (void)ctx; }
static unsigned stores;
static void nv_rs_dma_reg_for_each_alloc(struct nv_rs_rmapi_alloc *alloc, void (*call)(void *, void *), void *ctx)
{
    assert(locked && alloc->kernel && ((struct nv_rs_dma_sync_ctx *)ctx)->gpu_id == 3);
    stores += call == nv_rs_dma_sync_range_dev;
}
static void nv_rs_rmapi_sync_bounced_range_locked(struct nv_rs_rmapi_alloc *alloc,
                                                  const struct nv_rs_dma_sync_ctx *direct, bool for_device)
{
    (void)alloc; (void)direct; (void)for_device;
}
static void nv_rs_rmapi_write_again_locked(void);
static bool nv_rs_rmapi_unmap_copies_into_locked(struct nv_rs_rmapi_alloc *alloc, u64 offset, u64 length);
"""

CASES = r"""
static struct device coherent = { true }, noncoherent = { false };

static void unmap_starts(struct nv_rs_rmapi_dma_map *dm, u64 first, u64 count, unsigned long attrs)
{
    dm->first = first;
    dm->count = count;
    mutex_lock(0);
    nv_rs_rmapi_pending_unmap_add_locked(&memory[0], dm, attrs);
    assert(dm->pending_owner_alloc == &memory[0]);
    mutex_unlock(0);
}
/* The device's data, zeros, goes over the pages if the unmap copies it back; then the unmap ends. */
static bool unmap_ends(struct nv_rs_rmapi_dma_map *dm)
{
    bool kick;

    if (dm->pending_copies_back)
        memset(pages + dm->first * PAGE_SIZE, 0, dm->count * PAGE_SIZE);
    mutex_lock(0);
    kick = nv_rs_rmapi_pending_unmap_end_locked(dm);
    mutex_unlock(0);
    assert(!dm->pending_owner_alloc);
    return kick;
}
static bool copies_into(u64 page) { return nv_rs_rmapi_unmap_copies_into_locked(&memory[0], page * PAGE_SIZE, 8); }
static void put(u64 token, u64 offset, const char *text)
{
    assert(!nv_rs_rmapi_os_kernel_write(3, token, offset, (const u8 *)text, strlen(text)));
    assert(!memcmp(pages + offset, text, strlen(text))); /* at once, whatever is in flight */
}
static bool holds(u64 offset, const char *text) { return !memcmp(pages + offset, text, strlen(text)); }

int main(void)
{
    struct nv_rs_rmapi_dma_map plain = { .dev = &coherent }, bounced = { .dev = &coherent, .needs_sync = true };
    struct nv_rs_rmapi_dma_map cached = { .dev = &noncoherent };
    struct nv_rs_rmapi_dma_map *copying[] = { &bounced, &cached };
    const u64 at = 4 * PAGE_SIZE + 16;

    /* the unmap only takes the translation away: nothing is kept, and a new DMA map waits for it */
    unmap_starts(&plain, 4, 2, 0);
    assert(!copies_into(4));
    put(7, at, "value");
    assert(!rewrites && nv_rs_rmapi_has_pending_dma_unmap_locked(&memory[0], 4, 1) == 1);
    assert(unmap_ends(&plain) && holds(at, "value") && !nv_rs_rmapi_total_pending_dma_unmaps);
    /* the rollback of a map that the device never used copies nothing */
    unmap_starts(&bounced, 4, 2, DMA_ATTR_SKIP_CPU_SYNC);
    assert(!copies_into(4) && !unmap_ends(&bounced));

    for (int i = 0; i < 2; i++) {
        /* data comes back into the pages: what is written there meanwhile is there again after it */
        unmap_starts(copying[i], 4, 2, 0);
        assert(!copies_into(3) && copies_into(4) && copies_into(5) && !copies_into(6));
        put(7, at, "first");
        put(7, 3 * PAGE_SIZE, "beside");
        assert(rewrites == 1 && nv_rs_rmapi_has_pending_dma_unmap_locked(&memory[0], 4, 1) == 1);
        /* in the order written: a later value of the same place, and one of another allocation of the page */
        put(7, at + 32, "old");
        put(8, at + 33, "new");
        put(7, at, "again");
        assert(rewrites == 3);
        stores = 0;
        assert(unmap_ends(copying[i]) && stores == 3 && !rewrites && list_empty(&nv_rs_rmapi_rewrites));
        assert(holds(at, "again") && holds(at + 32, "onew") && holds(3 * PAGE_SIZE, "beside"));
    }

    /* two unmaps: each page is written again when the last one that copies into it has ended */
    unmap_starts(&bounced, 4, 2, 0);
    unmap_starts(&cached, 5, 2, 0);
    put(7, 5 * PAGE_SIZE - 3, "across");
    put(7, 7 * PAGE_SIZE - 3, "beyond");
    assert(rewrites == 3);
    unmap_ends(&bounced);
    assert(rewrites == 2 && holds(5 * PAGE_SIZE - 3, "acr") && !holds(5 * PAGE_SIZE, "oss"));
    unmap_ends(&cached);
    assert(!rewrites && holds(5 * PAGE_SIZE - 3, "across") && holds(7 * PAGE_SIZE - 3, "beyond"));

    /* the memory is freed first; without memory to keep it, the write is still made */
    unmap_starts(&bounced, 4, 2, 0);
    put(7, at, "gone");
    freed = true;
    unmap_ends(&bounced);
    assert(!rewrites && !holds(at, "gone"));
    freed = false;
    unmap_starts(&bounced, 4, 2, 0);
    no_memory = true;
    put(7, at, "once");
    unmap_ends(&bounced);
    assert(!rewrites && !holds(at, "once"));

    /* refused writes are not kept either */
    no_memory = false;
    unmap_starts(&bounced, 4, 2, 0);
    assert(nv_rs_rmapi_os_kernel_write(3, 9, at, (const u8 *)"x", 1) == NV_RS_STATUS_INVALID_ARGUMENT);
    assert(nv_rs_rmapi_os_kernel_write(3, 7, sizeof(pages), (const u8 *)"x", 1) == NV_RS_STATUS_INVALID_ARGUMENT);
    assert(!nv_rs_rmapi_os_kernel_write(3, 7, at, (const u8 *)"x", 0) && !rewrites);
    unmap_ends(&bounced);
    return 0;
}
"""


class KernelAccessDuringUnmapTests(unittest.TestCase):
    def test_a_write_is_made_at_once_and_again_after_an_unmap_that_copies_back(self) -> None:
        source = RMAPI_NODE_C.read_text(encoding="utf-8")
        start = source.index("struct nv_rs_rmapi_rewrite {")
        kept = source[start:source.index("static LIST_HEAD(nv_rs_rmapi_rewrites);", start)]
        functions = "\n\n".join(extract_c_function(source, name) for name in (
            "nv_rs_rmapi_pending_unmap_add_locked",
            "nv_rs_rmapi_pending_unmap_end_locked",
            "nv_rs_rmapi_pending_unmap_overlaps_locked",
            "nv_rs_rmapi_has_pending_dma_unmap_budget_locked",
            "nv_rs_rmapi_has_pending_dma_unmap_locked",
            "nv_rs_rmapi_unmap_copies_into_locked",
            "nv_rs_rmapi_kernel_mapped_locked",
            "nv_rs_rmapi_kernel_store_locked",
            "nv_rs_rmapi_write_again_later_locked",
            "nv_rs_rmapi_write_again_locked",
            "nv_rs_rmapi_os_kernel_write",
        ))
        code = f"{STUBS}\n{kept}\nstatic LIST_HEAD(nv_rs_rmapi_rewrites);\n{functions}\n{CASES}"
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "kernel-access-unmap"
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-fno-strict-aliasing", "-x", "c", "-",
                            "-o", str(probe)], input=code, text=True, check=True, timeout=60)
            subprocess.run([str(probe)], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
