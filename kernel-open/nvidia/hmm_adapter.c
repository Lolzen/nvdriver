// SPDX-License-Identifier: LicenseRef-MITNC-1.1
/*
 * HMM (615-H step H3a), see hmm_adapter.h. After OGKM 615.71.09 kernel-open/nvidia-uvm/uvm_hmm.c and
 * uvm_va_space_mm.c; used by the fault worker's pass for deferred pageable faults (uvm_node.c, H3b-3).
 */
#include <linux/build_bug.h>
#include <linux/device.h>
#include <linux/dma-mapping.h>
#include <linux/errno.h>
#include <linux/mm.h>
#include <linux/mutex.h>
#include <linux/sched.h>
#include <linux/slab.h>
#include <linux/types.h>
#if IS_ENABLED(CONFIG_HMM_MIRROR) && IS_ENABLED(CONFIG_MMU_NOTIFIER) && (!defined(KBUILD_MODNAME) || defined(NV_RS_GPL_HMM))
#include <linux/hmm.h>
#include <linux/mmu_notifier.h>
#include <linux/userfaultfd_k.h>
#endif

#include "hmm_adapter.h"
#include "uvm_tools_adapter.h"
#include "uvm_node.h"

void *nv_rs_uvm_dev_get(u32 gpu_id);

static DEFINE_MUTEX(nv_rs_hmm_mutex);

void nv_rs_hmm_lock(void)
{
    mutex_lock(&nv_rs_hmm_mutex);
}

void nv_rs_hmm_unlock(void)
{
    mutex_unlock(&nv_rs_hmm_mutex);
}

bool nv_rs_hmm_vma_range_valid(struct mm_struct *mm, u64 start, u64 length)
{
    const u64 end = start + length;
    struct vm_area_struct *vma;

    if (!mm)
        return false;
    vma = find_vma_intersection(mm, (unsigned long)start, (unsigned long)end);
    while (vma && vma->vm_start <= start) {
        if (vma->vm_end >= end)
            return true;
        start = vma->vm_end;
        vma = find_vma_intersection(mm, (unsigned long)start, (unsigned long)end);
    }
    return false;
}

/* stock divergence SD-5247: Linux HMM mirror and MMU interval notifier APIs are
 * EXPORT_SYMBOL_GPL; default non-GPL module builds use the built-in non-HMM fallback
 * below. Build with -DNV_RS_GPL_HMM=1 to enable HMM / pageable access. */
#if IS_ENABLED(CONFIG_HMM_MIRROR) && IS_ENABLED(CONFIG_MMU_NOTIFIER) && (!defined(KBUILD_MODNAME) || defined(NV_RS_GPL_HMM))

/* hmm_pfns are unsigned long in the kernel; the Rust side hands u64 arrays. */
static_assert(sizeof(unsigned long) == sizeof(u64));

struct nv_rs_hmm_notifier {
    struct mmu_interval_notifier mni;
    u64 cookie;
};

/*
 * hmm_invalidate (uvm_hmm.c:416-517): soft-dirty and release events need nothing (a full-range MMU_NOTIFY_UNMAP
 * follows the release in exit_mmap); a non-blockable range (only the OOM reaper) is refused; otherwise the sequence is
 * advanced under the mutex the mapping side holds, so a pending nv_rs_hmm_range_fault result is retried, and the GPU's
 * PTEs in the range are cleared and its TLB invalidated (nv_rs_uvm_hmm_invalidate, uvm_node.c). MMU_NOTIFY_UNMAP, a
 * munmap or mremap (a MAP_FIXED mapping unmaps what it replaces first), also tells the deferred faults that the
 * mapping they were looked at under is gone (nv_rs_uvm_hmm_vma_unmapped); reclaim, migration and copy-on-write come as
 * other events and leave it.
 */
static bool nv_rs_hmm_invalidate(struct mmu_interval_notifier *mni, const struct mmu_notifier_range *range,
                                 unsigned long cur_seq)
{
    u64 cookie = container_of(mni, struct nv_rs_hmm_notifier, mni)->cookie;

    if (range->event == MMU_NOTIFY_SOFT_DIRTY || range->event == MMU_NOTIFY_RELEASE)
        return true;
    /* The driver's own migrations do not invalidate its mappings (stock hmm_invalidate, uvm_hmm.c:447-449, 615.71.09):
     * the migration updates them itself (nv_rs_uvm_hmm_retire_others). Stock relies on the one va_block lock every
     * GPU's fault on the address takes; here each GPU has its own block, so the sequence still advances: a
     * nv_rs_hmm_range_fault result another block got before the page moved is retried rather than mapped (its system
     * page is released once the move completes). Never called with nv_rs_hmm_mutex held: the migrations start
     * without it. NULL owner (no device-private support) never matches a range's owner. */
    if ((range->event == MMU_NOTIFY_MIGRATE || range->event == MMU_NOTIFY_EXCLUSIVE) &&
        nv_rs_hmm_devmem_owner_id() && range->owner == nv_rs_hmm_devmem_owner_id()) {
        mutex_lock(&nv_rs_hmm_mutex);
        mmu_interval_set_seq(mni, cur_seq);
        mutex_unlock(&nv_rs_hmm_mutex);
        return true;
    }
    if (!mmu_notifier_range_blockable(range))
        return false;
    mutex_lock(&nv_rs_hmm_mutex);
    mmu_interval_set_seq(mni, cur_seq);
    if (range->event == MMU_NOTIFY_UNMAP)
        nv_rs_uvm_hmm_vma_unmapped(cookie, range->start, range->end);
    /* the GPU stops mapping the range before the callback returns (H3c), except a GPU that stopped confirming TLB
     * invalidates during its end, whose pages in the range stay held (stock divergence SD-269) */
    nv_rs_uvm_hmm_invalidate(cookie, range->start, range->end);
    mutex_unlock(&nv_rs_hmm_mutex);
    return true;
}

static const struct mmu_interval_notifier_ops nv_rs_hmm_notifier_ops = {
    .invalidate = nv_rs_hmm_invalidate,
};

/*
 * HMM H4f-3: the policy's part of hmm_invalidate (uvm_hmm.c:502-503 [OGKM 615]): an unmap or clear event takes the
 * policy of the range (uvm_va_block_munmap_region -> uvm_va_policy_clear), its end made inclusive as stock
 * computes it; other events leave it. The table is under a leaf spinlock, so a non-blockable range is served too.
 */
static bool nv_rs_hmm_policy_invalidate(struct mmu_interval_notifier *mni, const struct mmu_notifier_range *range,
                                        unsigned long cur_seq)
{
    mmu_interval_set_seq(mni, cur_seq);
    if (range->event == MMU_NOTIFY_UNMAP || range->event == MMU_NOTIFY_CLEAR)
        nv_rs_uvm_hmm_policy_unmapped(container_of(mni, struct nv_rs_hmm_notifier, mni)->cookie, range->start,
                                      range->end - 1);
    return true;
}

static const struct mmu_interval_notifier_ops nv_rs_hmm_policy_notifier_ops = {
    .invalidate = nv_rs_hmm_policy_invalidate,
};

int nv_rs_hmm_register_mm(struct mm_struct *mm)
{
    int ret;

    if (!mm)
        return -EINVAL;
    mmap_write_lock(mm);
    ret = __mmu_notifier_register(NULL, mm);
    mmap_write_unlock(mm);
    return ret;
}

int nv_rs_hmm_register_mm_try(struct mm_struct *mm)
{
    int ret;

    if (!mm)
        return -EINVAL;
    if (!down_write_trylock(&mm->mmap_lock))
        return -EBUSY;
    ret = __mmu_notifier_register(NULL, mm);
    mmap_write_unlock(mm);
    return ret;
}

static int nv_rs_hmm_notifier_insert_ops(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
                                         const struct mmu_interval_notifier_ops *ops,
                                         struct nv_rs_hmm_notifier **out)
{
    struct nv_rs_hmm_notifier *notifier;
    int ret;

    if (!mm || !out || !length)
        return -EINVAL;
    notifier = kzalloc(sizeof(*notifier), GFP_KERNEL);
    if (!notifier)
        return -ENOMEM;
    notifier->cookie = cookie;
    ret = mmu_interval_notifier_insert(&notifier->mni, mm, (unsigned long)start, (unsigned long)length, ops);
    if (ret) {
        kfree(notifier);
        return ret;
    }
    *out = notifier;
    return 0;
}

int nv_rs_hmm_notifier_insert(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
                              struct nv_rs_hmm_notifier **out)
{
    return nv_rs_hmm_notifier_insert_ops(mm, start, length, cookie, &nv_rs_hmm_notifier_ops, out);
}

int nv_rs_hmm_policy_notifier_insert(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
                                     struct nv_rs_hmm_notifier **out)
{
    return nv_rs_hmm_notifier_insert_ops(mm, start, length, cookie, &nv_rs_hmm_policy_notifier_ops, out);
}

void nv_rs_hmm_notifier_remove(struct nv_rs_hmm_notifier *notifier)
{
    if (!notifier)
        return;
    mmu_interval_notifier_remove(&notifier->mni);
    kfree(notifier);
}

int nv_rs_hmm_vma_check(struct mm_struct *mm, u64 addr, u64 *vm_start, u64 *vm_end, bool *writable,
                        bool *io_pfnmap)
{
    struct vm_area_struct *vma;

    if (!mm)
        return -EINVAL;
    vma = find_vma(mm, (unsigned long)addr);
    /* uvm_hmm_vma_is_valid with allow_unreadable_vma false: no userfaultfd, not a UVM mapping, readable */
    if (!vma || addr < vma->vm_start || userfaultfd_armed(vma) || nv_rs_uvm_vma_is_managed(vma) ||
        !(vma->vm_flags & VM_READ))
        return -EFAULT;
    if (vm_start)
        *vm_start = vma->vm_start;
    if (vm_end)
        *vm_end = vma->vm_end;
    if (writable)
        *writable = !!(vma->vm_flags & VM_WRITE);
    if (io_pfnmap)
        *io_pfnmap = !!(vma->vm_flags & (VM_IO | VM_PFNMAP));
    return 0;
}

#if defined(NV_RS_GUP_REMOTE_HAS_VMAS)
#define nv_rs_get_user_pages_remote(mm, start, n, flags, pages) \
    get_user_pages_remote(mm, start, n, flags, pages, NULL, NULL)
#else
#define nv_rs_get_user_pages_remote(mm, start, n, flags, pages) \
    get_user_pages_remote(mm, start, n, flags, pages, NULL)
#endif

/* uvm_populate_pageable.c's handle_fault (:49-70 [OGKM 615]): each page faulted as a remote access */
static int nv_rs_hmm_handle_fault(struct vm_area_struct *vma, u64 start, u64 end, bool write)
{
    unsigned int flags = FAULT_FLAG_REMOTE | (write ? FAULT_FLAG_WRITE : 0);
    u64 addr;

    for (addr = start; addr < end; addr += PAGE_SIZE) {
        vm_fault_t ret = handle_mm_fault(vma, (unsigned long)addr, flags, NULL);

        if (ret & VM_FAULT_ERROR)
            return vm_fault_to_errno(ret, flags);
        cond_resched();
    }
    return 0;
}

/* uvm_populate_pageable_vma (uvm_populate_pageable.c:92-157 [OGKM 615]) over [start, end), inside one VMA: two rounds
 * of handle_fault, then get_user_pages_remote over the range unless the VMA is VM_IO or VM_PFNMAP (should_use_gup with
 * UVM_POPULATE_PAGEABLE_FLAG_ALLOW_SPECIAL); fewer pages than asked is -ENOMEM. Stock passes no page array; here the
 * pages are taken a batch at a time and put again, which faults the same pages. */
static int nv_rs_hmm_populate_vma(struct vm_area_struct *vma, u64 start, u64 end, bool write, bool special)
{
    struct page *pages[16];
    int err;

    err = nv_rs_hmm_handle_fault(vma, start, end, write);
    if (!err)
        err = nv_rs_hmm_handle_fault(vma, start, end, write);
    if (err || special)
        return err;
    while (start < end) {
        unsigned long n = min_t(u64, ARRAY_SIZE(pages), (end - start) >> PAGE_SHIFT);
        long got = nv_rs_get_user_pages_remote(vma->vm_mm, (unsigned long)start, n, write ? FOLL_WRITE : 0, pages);
        long i;

        if (got < 0)
            return (int)got;
        for (i = 0; i < got; i++)
            put_page(pages[i]);
        if ((unsigned long)got < n)
            return -ENOMEM;
        start += (u64)got << PAGE_SHIFT;
        cond_resched();
    }
    return 0;
}

/* [start, start + length) a VMA at a time: each checked as uvm_hmm_vma_is_valid does, and populated when populate */
static int nv_rs_hmm_vma_walk(struct mm_struct *mm, u64 start, u64 length, bool populate)
{
    const u64 end = start + length;
    u64 addr = start;

    while (addr < end) {
        u64 vm_start = 0, vm_end = 0, stop;
        bool writable = false, special = false;
        struct vm_area_struct *vma;
        int err;

        err = nv_rs_hmm_vma_check(mm, addr, &vm_start, &vm_end, &writable, &special);
        if (err)
            return err;
        vma = find_vma(mm, (unsigned long)addr);
        stop = min(end, vm_end);
        /* hmm_make_resident_cpu: write access on a VM_WRITE VMA; a VM_IO or VM_PFNMAP one is populated for write */
        err = populate ? nv_rs_hmm_populate_vma(vma, addr, stop, writable || special, special) : 0;
        /* stock populates the latter with uvm_populate_pageable_vma and returns its error; hmm_range_fault answers any
         * failed fault of another VMA with -EFAULT (hmm_vma_fault) */
        if (err)
            return special ? err : -EFAULT;
        addr = stop;
    }
    return 0;
}

int nv_rs_hmm_make_resident_cpu(struct mm_struct *mm, u64 start, u64 length)
{
    return nv_rs_hmm_vma_walk(mm, start, length, true);
}

int nv_rs_hmm_vma_eligible_range(struct mm_struct *mm, u64 start, u64 length)
{
    return nv_rs_hmm_vma_walk(mm, start, length, false);
}

static int nv_rs_hmm_range_walk(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, unsigned long flags,
                                u64 *pfns, unsigned long *seq)
{
    struct hmm_range range = {
        .notifier = notifier ? &notifier->mni : NULL,
        .start = (unsigned long)start,
        .end = (unsigned long)(start + npages * PAGE_SIZE),
        .hmm_pfns = (unsigned long *)pfns,
        .default_flags = flags,
        .pfn_flags_mask = 0,
        /* device-private pages are H4 (dev_private_owner = &g_uvm_global in stock) */
        .dev_private_owner = NULL,
    };
    int ret;

    if (!notifier || !pfns || !seq || !npages || (start & ~PAGE_MASK))
        return -EINVAL;
    range.notifier_seq = mmu_interval_read_begin(&notifier->mni);
    ret = hmm_range_fault(&range);
    if (ret)
        return ret;
    *seq = range.notifier_seq;
    return 0;
}

int nv_rs_hmm_range_fault(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, bool write, u64 *pfns,
                          unsigned long *seq)
{
    /* stock asks for write access when the fault is a write or the VMA is writable; the caller decides */
    return nv_rs_hmm_range_walk(notifier, start, npages, HMM_PFN_REQ_FAULT | (write ? HMM_PFN_REQ_WRITE : 0), pfns,
                                seq);
}

int nv_rs_hmm_range_snapshot(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, u64 *pfns,
                             unsigned long *seq)
{
    return nv_rs_hmm_range_walk(notifier, start, npages, 0, pfns, seq);
}

int nv_rs_hmm_page_ready(struct mm_struct *mm, u64 addr, bool write)
{
    struct page *page;
    long got = nv_rs_get_user_pages_remote(mm, (unsigned long)addr, 1, FOLL_NOWAIT | (write ? FOLL_WRITE : 0), &page);

    if (got < 0)
        return (int)got;
    if (!got)
        return -EBUSY;
    put_page(page);
    return 0;
}

bool nv_rs_hmm_read_retry(struct nv_rs_hmm_notifier *notifier, unsigned long seq)
{
    return !notifier || mmu_interval_read_retry(&notifier->mni, seq);
}

void nv_rs_hmm_notifier_settle(struct nv_rs_hmm_notifier *notifier)
{
    if (notifier)
        mmu_interval_read_begin(&notifier->mni);
}

bool nv_rs_hmm_pfn_present(u64 hmm_pfn)
{
    return (hmm_pfn & HMM_PFN_VALID) && !(hmm_pfn & HMM_PFN_ERROR);
}

bool nv_rs_hmm_pfn_writable(u64 hmm_pfn)
{
    return (hmm_pfn & HMM_PFN_VALID) && (hmm_pfn & HMM_PFN_WRITE);
}

/* A reference on the page of `hmm_pfn`, so it is not freed or reused while the GPU may still translate to it (its
 * PTE or TLB entry could not be retired); dropped with nv_rs_hmm_pfn_put once it is. */
void nv_rs_hmm_pfn_get(u64 hmm_pfn)
{
    if (hmm_pfn & HMM_PFN_VALID)
        get_page(hmm_pfn_to_page((unsigned long)hmm_pfn));
}

void nv_rs_hmm_pfn_put(u64 hmm_pfn)
{
    if (hmm_pfn & HMM_PFN_VALID)
        put_page(hmm_pfn_to_page((unsigned long)hmm_pfn));
}

u64 nv_rs_hmm_dma_map(u32 gpu_id, u64 hmm_pfn, void **dev_out)
{
    struct device *dev;
    struct page *page;
    dma_addr_t dma;

    if (!dev_out || !(hmm_pfn & HMM_PFN_VALID))
        return 0;
    *dev_out = NULL;
    dev = nv_rs_uvm_dev_get(gpu_id);
    if (!dev)
        return 0;
    page = hmm_pfn_to_page((unsigned long)hmm_pfn);
    /* the GPU writes the page itself and nothing syncs it for the CPU: a page swiotlb would bounce is not mapped (the
     * page-table pages follow the same rule, nv_rs_uvm_alloc_pt_page_for_dev) */
    if (!nv_rs_uvm_dma_maps_directly(dev, (u64)page_to_phys(page))) {
        put_device(dev);
        return 0;
    }
    dma = dma_map_page(dev, page, 0, PAGE_SIZE, DMA_BIDIRECTIONAL);
    if (dma_mapping_error(dev, dma)) {
        put_device(dev);
        return 0;
    }
    *dev_out = dev;
    return (u64)dma;
}

void nv_rs_hmm_dma_unmap(void *dev_ptr, u64 dma)
{
    struct device *dev = dev_ptr;

    if (!dev)
        return;
    dma_unmap_page(dev, (dma_addr_t)dma, PAGE_SIZE, DMA_BIDIRECTIONAL);
    put_device(dev);
}

#else /* no HMM mirror or MMU notifiers: UVM_IS_CONFIG_HMM() is false and pageable access stays off */

struct nv_rs_hmm_notifier {
    u64 cookie;
};

int nv_rs_hmm_register_mm(struct mm_struct *mm)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_register_mm_try(struct mm_struct *mm)
{
    (void)mm;
    return -EOPNOTSUPP;
}

int nv_rs_hmm_notifier_insert(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
                              struct nv_rs_hmm_notifier **out)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_policy_notifier_insert(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
                                     struct nv_rs_hmm_notifier **out)
{
    return -EOPNOTSUPP;
}

void nv_rs_hmm_notifier_remove(struct nv_rs_hmm_notifier *notifier)
{
}

int nv_rs_hmm_vma_check(struct mm_struct *mm, u64 addr, u64 *vm_start, u64 *vm_end, bool *writable,
                        bool *io_pfnmap)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_make_resident_cpu(struct mm_struct *mm, u64 start, u64 length)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_vma_eligible_range(struct mm_struct *mm, u64 start, u64 length)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_range_fault(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, bool write, u64 *pfns,
                          unsigned long *seq)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_range_snapshot(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, u64 *pfns,
                             unsigned long *seq)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_page_ready(struct mm_struct *mm, u64 addr, bool write)
{
    return -EOPNOTSUPP;
}

bool nv_rs_hmm_read_retry(struct nv_rs_hmm_notifier *notifier, unsigned long seq)
{
    return true;
}

void nv_rs_hmm_notifier_settle(struct nv_rs_hmm_notifier *notifier)
{
}

bool nv_rs_hmm_pfn_present(u64 hmm_pfn)
{
    return false;
}

bool nv_rs_hmm_pfn_writable(u64 hmm_pfn)
{
    return false;
}

void nv_rs_hmm_pfn_get(u64 hmm_pfn)
{
}

void nv_rs_hmm_pfn_put(u64 hmm_pfn)
{
}

u64 nv_rs_hmm_dma_map(u32 gpu_id, u64 hmm_pfn, void **dev_out)
{
    return 0;
}

void nv_rs_hmm_dma_unmap(void *dev_ptr, u64 dma)
{
}

#endif

#if IS_ENABLED(CONFIG_HMM_MIRROR) && IS_ENABLED(CONFIG_MMU_NOTIFIER) && (!defined(KBUILD_MODNAME) || defined(NV_RS_GPL_HMM)) && IS_ENABLED(CONFIG_DEVICE_PRIVATE) && \
    defined(NV_RS_HAVE_MIGRATE_DEVICE_RANGE) && !(defined(CONFIG_ARM64) && !defined(DIRECT_MAP_PHYSMEM_END))
/*
 * HMM H4a: the device-private pages of a GPU's video memory (uvm_devmem.c:192-268, 615.71.09). One
 * MEMORY_DEVICE_PRIVATE pagemap per GPU over its allocatable video memory; a GPU page's PFN is
 * (range.start + video offset) >> PAGE_SHIFT. A range a GPU gave back is kept for the next GPU that needs the same
 * size (devmem_reuse_pagemap, uvm_devmem_deinit) and goes at module unload (uvm_devmem_exit, :562-573).
 * UVM_CAN_USE_DEVICE_PRIVATE_MEMREMAP_PAGES() (uvm_linux.h:110-119) is false on arm64 without DIRECT_MAP_PHYSMEM_END,
 * and UVM_IS_CONFIG_HMM() (uvm_linux.h:89-93) needs migrate_device_range (6.1).
 */
#include <linux/bitmap.h>
#include <linux/fs.h>
#include <linux/highmem.h>
#include <linux/hugetlb.h>
#include <linux/ioport.h>
#include <linux/memremap.h>
#include <linux/migrate.h>
#include <linux/module.h>
#include <linux/rmap.h>
#include <linux/spinlock.h>

#if !defined(NV_RS_HAVE_PAGE_PGMAP)
/* uvm_linux.h:272-276 */
static inline struct dev_pagemap *page_pgmap(const struct page *page)
{
    return page->pgmap;
}
#endif

/* A 2 MiB root of video memory (UVM_CHUNK_SIZE_MAX) split into device pages: stock's PMM takes root chunks from the
 * PMA and hands HMM PAGE_SIZE user chunks (fill_dst_pfn, uvm_hmm.c:2137). `handle` names the root's RM memory object
 * for nv_rs_uvm_hmm_vram_root_free. */
#define NV_RS_HMM_ROOT_BYTES (2ull << 20)
#define NV_RS_HMM_ROOT_PAGES (NV_RS_HMM_ROOT_BYTES >> PAGE_SHIFT)
struct nv_rs_hmm_root {
    struct list_head link;
    u64 offset;
    u32 handle;
    u32 used;
    DECLARE_BITMAP(pages, NV_RS_HMM_ROOT_PAGES);
};

struct nv_rs_hmm_devmem {
    struct list_head link;
    struct dev_pagemap pagemap;
    u64 size;
    /* the GPU the range serves now (set by nv_rs_hmm_devmem_get) */
    u32 gpu_id;
    /* that GPU went (nv_rs_hmm_devmem_set_dead, under the RM API node lock): its video memory is not copied, mapped or
     * added to again, so a GPU later bound at the same gpu_id never reaches it through a page of this range */
    bool dead;
    /* the roots and their pages; page_free runs in any context, so a spinlock and no RM API lock */
    spinlock_t lock;
    struct list_head roots;
};

/* the pgmap owner, as stock's &g_uvm_global: migrate_vma's pgmap_owner and the MMU_NOTIFY_MIGRATE filter */
static char nv_rs_hmm_devmem_owner;
static DEFINE_MUTEX(nv_rs_hmm_devmem_mutex);
static LIST_HEAD(nv_rs_hmm_devmem_unused);

/* devmem_page_free: the page's video memory goes back to its root (the root itself only through
 * nv_rs_hmm_devmem_take_empty_root, under the RM API lock), and the page's pin of the module goes
 * (nv_rs_hmm_migrate_dst). */
static void nv_rs_hmm_devmem_free(struct page *page)
{
    struct nv_rs_hmm_devmem *devmem = container_of(page_pgmap(page), struct nv_rs_hmm_devmem, pagemap);

    page->zone_device_data = NULL;
    nv_rs_hmm_devmem_free_page(devmem, PFN_PHYS(page_to_pfn(page)) - devmem->pagemap.range.start);
    module_put(THIS_MODULE);
}

#if defined(NV_RS_PAGEMAP_OPS_HAS_FOLIO_FREE)
static void nv_rs_hmm_devmem_folio_free(struct folio *folio)
{
    nv_rs_hmm_devmem_free(&folio->page);
}
#else
static void nv_rs_hmm_devmem_page_free(struct page *page)
{
    nv_rs_hmm_devmem_free(page);
}
#endif

extern int nv_rs_rmapi_node_trylock(void);
extern void nv_rs_rmapi_node_unlock(void);

/* A copy nv_rs_uvm_hmm_copy or nv_rs_uvm_hmm_copy_pages submitted but could not see complete (-ETIMEDOUT: the push went
 * to the GPU, its semaphore never came): the GPU may still read or write its pages, so they keep a reference, and the
 * system pages their DMA mapping, until that GPU's DMA is confirmed stopped (nv_rs_hmm_kept_release, from
 * nv_rs_uvm_hmm_gpu_quiesced). Without the confirmation they are never released: a leak, never a reuse. The channel
 * takes no further push after a timeout (uvm_kchan broken), so no later copy of this GPU instance reads or writes video
 * memory the late one may touch. */
struct nv_rs_hmm_kept {
    struct list_head link;
    u32 gpu_id;
    u32 count;
    struct nv_rs_hmm_kept_page {
        /* referenced by the record, or NULL (the zero page) */
        struct page *page;
        /* the page's DMA mapping, if it has one */
        void *dev;
        u64 dma;
    } pages[];
};
static LIST_HEAD(nv_rs_hmm_kept_list);
static DEFINE_SPINLOCK(nv_rs_hmm_kept_lock);

/* A record with room for `room` pages of a copy that may not be confirmed, allocated before the copy is submitted: a
 * copy is not submitted without one, so a page the GPU may still read or write is always released once it stops
 * (nv_rs_hmm_kept_release), never kept for good for want of memory. NULL without memory. Sleeps. */
static struct nv_rs_hmm_kept *nv_rs_hmm_keep_reserve(u32 room)
{
    struct nv_rs_hmm_kept *k = kmalloc(struct_size(k, pages, room), GFP_KERNEL);

    if (k)
        k->count = 0;
    return k;
}

/* `page`'s reference (the caller's), and `dma` on `dev`, pass to the reserved record `k`, which has room for it. */
static void nv_rs_hmm_keep_page(struct nv_rs_hmm_kept *k, struct page *page, void *dev, u64 dma)
{
    k->pages[k->count++] = (struct nv_rs_hmm_kept_page){ .page = page, .dev = dev, .dma = dma };
}

/* The record `k` with its pages is kept until `gpu_id` stops. Called under the RM API node lock, which GPU teardown
 * holds while it confirms the GPU stopped (nv_rs_uvm_hmm_gpu_quiesced): the record is in the list before that release
 * can run. */
static void nv_rs_hmm_keep(struct nv_rs_hmm_kept *k, u32 gpu_id)
{
    pr_warn_ratelimited("nvidia_rs: UVM: HMM: copy on GPU %x not confirmed; its pages are kept until it stops\n",
                        gpu_id);
    k->gpu_id = gpu_id;
    spin_lock(&nv_rs_hmm_kept_lock);
    list_add_tail(&k->link, &nv_rs_hmm_kept_list);
    spin_unlock(&nv_rs_hmm_kept_lock);
}

/* `gpu_id`'s DMA is confirmed stopped (nv_rs_uvm_hmm_gpu_quiesced): the pages its unconfirmed copies kept go. */
void nv_rs_hmm_kept_release(u32 gpu_id)
{
    struct nv_rs_hmm_kept *k, *next;
    LIST_HEAD(gone);
    u32 i;

    spin_lock(&nv_rs_hmm_kept_lock);
    list_for_each_entry_safe(k, next, &nv_rs_hmm_kept_list, link) {
        if (k->gpu_id == gpu_id)
            list_move_tail(&k->link, &gone);
    }
    spin_unlock(&nv_rs_hmm_kept_lock);
    list_for_each_entry_safe(k, next, &gone, link) {
        list_del(&k->link);
        for (i = 0; i < k->count; i++) {
            if (k->pages[i].dma)
                nv_rs_hmm_dma_unmap(k->pages[i].dev, k->pages[i].dma);
            if (k->pages[i].page)
                put_page(k->pages[i].page);
        }
        kfree(k);
    }
}

/* Whether a record of a copy never confirmed keeps `page` (its reference keeps the kernel from moving it). */
static bool nv_rs_hmm_page_kept(struct page *page)
{
    struct nv_rs_hmm_kept *k;
    bool kept = false;
    u32 i;

    spin_lock(&nv_rs_hmm_kept_lock);
    list_for_each_entry(k, &nv_rs_hmm_kept_list, link) {
        for (i = 0; i < k->count && !kept; i++)
            kept = k->pages[i].page == page;
        if (kept)
            break;
    }
    spin_unlock(&nv_rs_hmm_kept_lock);
    return kept;
}

/* One attempt at retiring the GPU PTE of the device page `page` at `addr` (nv_rs_uvm_hmm_cpu_fault_retire, for the
 * block the page's zone_device_data names): true once none is left and its TLB invalidate is confirmed. `pages`, which
 * has `page`, then gets the pages of the 2 MiB window that go back to system memory with it
 * (nv_rs_uvm_hmm_cpu_fault_pages), unless no block names it or its VMA is not anonymous. */
static bool nv_rs_hmm_cpu_fault_begin(struct page *page, unsigned long addr, struct vm_area_struct *vma,
                                      unsigned long *pages)
{
    void *block;
    bool retired;

    mutex_lock(&nv_rs_hmm_mutex);
    block = page->zone_device_data;
    retired = !block || nv_rs_uvm_hmm_cpu_fault_retire(block, addr, NULL);
    if (block && retired && vma_is_anonymous(vma))
        nv_rs_uvm_hmm_cpu_fault_pages(block, addr, vma->vm_start, vma->vm_end, pages);
    mutex_unlock(&nv_rs_hmm_mutex);
    return retired;
}

/* The pages of a CPU fault's service: `src` and `dst` of migrate_vma by the page's place in its region, and for each of
 * the `n` pages to copy its place there, its video memory and its new system page's DMA mapping. */
struct nv_rs_hmm_cpu_region {
    unsigned long src[NV_RS_HMM_ROOT_PAGES];
    unsigned long dst[NV_RS_HMM_ROOT_PAGES];
    u64 vid[NV_RS_HMM_ROOT_PAGES];
    u64 dma[NV_RS_HMM_ROOT_PAGES];
    void *dev[NV_RS_HMM_ROOT_PAGES];
    u32 at[NV_RS_HMM_ROOT_PAGES];
    u32 n;
};

/* The pages of `pages` (their places from `first` on in r->src) that migrate_vma_setup isolated stay in it if they
 * belong to `devmem` and to the block of the faulting page `page`; one attempt at retiring their GPU PTEs, with one TLB
 * invalidate, as nv_rs_hmm_cpu_fault_begin: no GPU maps an isolated page again. */
static bool nv_rs_hmm_cpu_fault_isolated(const struct nv_rs_hmm_cpu_region *r, const struct nv_rs_hmm_devmem *devmem,
                                         struct page *page, unsigned long addr, unsigned long first,
                                         unsigned long *pages)
{
    unsigned long bit;
    void *block;
    bool retired;

    mutex_lock(&nv_rs_hmm_mutex);
    block = page->zone_device_data;
    for_each_set_bit(bit, pages, NV_RS_HMM_ROOT_PAGES) {
        struct page *spage = migrate_pfn_to_page(r->src[bit - first]);

        if (!(r->src[bit - first] & MIGRATE_PFN_MIGRATE) || !spage || page_pgmap(spage) != &devmem->pagemap ||
            spage->zone_device_data != block)
            clear_bit(bit, pages);
    }
    retired = !block || nv_rs_uvm_hmm_cpu_fault_retire(block, addr, pages);
    mutex_unlock(&nv_rs_hmm_mutex);
    return retired;
}

/* alloc_page_on_cpu (uvm_hmm.c:236-242, 615.71.09) for the page at place `at` of the region: a new system page, locked,
 * its destination there, mapped for the GPU. 0, or the fault's answer when the page is the faulting one; another one
 * is then left where it is (fault_alloc_on_cpu ignores the errors of prefetched pages, uvm_hmm.c:2190-2231). */
static vm_fault_t nv_rs_hmm_cpu_fault_alloc(struct nv_rs_hmm_cpu_region *r, const struct nv_rs_hmm_devmem *devmem,
                                            u32 at)
{
    struct page *dpage = alloc_page(GFP_HIGHUSER_MOVABLE);
    void *dev = NULL;
    u64 dma;

    if (!dpage)
        return VM_FAULT_OOM;
    dma = nv_rs_hmm_dma_map(devmem->gpu_id, (u64)(page_to_pfn(dpage) | HMM_PFN_VALID), &dev);
    if (!dma) {
        put_page(dpage);
        return VM_FAULT_SIGBUS;
    }
    lock_page(dpage);
    r->dst[at] = migrate_pfn(page_to_pfn(dpage));
    r->vid[r->n] = PFN_PHYS(page_to_pfn(migrate_pfn_to_page(r->src[at]))) - devmem->pagemap.range.start;
    r->dma[r->n] = dma;
    r->dev[r->n] = dev;
    r->at[r->n++] = at;
    return 0;
}

/* devmem_fault -> uvm_va_space_cpu_fault_hmm -> hmm_block_cpu_fault_locked (uvm_hmm.c:2735-2838, 615.71.09): the CPU
 * touched a device page, which goes back to a new system page, and with it the device pages around it that stock's
 * prefetch heuristic picks (nv_rs_uvm_hmm_cpu_fault_pages), so that a program reading a block back takes a few faults
 * rather than one a page: migrate_vma_setup over their region with the faulting page, the GPU's PTEs of the pages
 * retired and their TLB invalidate confirmed (the block the pages' zone_device_data names,
 * nv_rs_uvm_hmm_cpu_fault_retire) before the copy from video memory, as stock's uvm_va_block_make_resident_copy unmaps
 * every mapped processor before it copies (uvm_va_block.c, 615.71.09), so no GPU write after the copy is lost; then
 * migrate_vma_pages and migrate_vma_finalize, which frees the device pages. A page prefetched with the faulting one
 * that cannot be isolated or given a system page stays where it is. A retire that is not confirmed leaves the device
 * pages where they are (held) and the fault comes again (VM_FAULT_NOPAGE); that hold's reference would keep
 * migrate_vma_setup from isolating the page (migrate_vma_check_page), so a fault retires its page first, before the
 * setup, and all of them once the setup isolated them. A page a copy never confirmed keeps (nv_rs_hmm_keep) is not
 * moved until its GPU stops: the access fails (VM_FAULT_SIGBUS) rather than fault again. mmap_lock is held and the RM
 * API lock comes before it, so that lock is only tried: busy is stock's NV_ERR_BUSY_RETRY, VM_FAULT_NOPAGE, and the
 * fault comes again. A failed copy is VM_FAULT_SIGBUS, as stock's devmem_fault for an error of the fault service
 * (uvm_devmem.c:176-185), and installs no page of the region; one the GPU may still complete keeps the new pages and
 * the device pages it reads (nv_rs_hmm_keep). The access to a page whose GPU went before it could move back
 * (nv_rs_uvm_hmm_gpu_evict) fails too (stock divergence SD-114). */
static vm_fault_t nv_rs_hmm_devmem_migrate_to_ram(struct vm_fault *vmf)
{
    struct nv_rs_hmm_devmem *devmem = container_of(page_pgmap(vmf->page), struct nv_rs_hmm_devmem, pagemap);
    unsigned long addr = vmf->address & PAGE_MASK, first, bit;
    DECLARE_BITMAP(pages, NV_RS_HMM_ROOT_PAGES);
    struct migrate_vma args = {
        .vma = vmf->vma,
        .flags = MIGRATE_VMA_SELECT_DEVICE_PRIVATE | MIGRATE_VMA_SELECT_DEVICE_COHERENT,
        .pgmap_owner = &nv_rs_hmm_devmem_owner,
        .fault_page = vmf->page,
    };
    struct nv_rs_hmm_kept *kept = NULL;
    struct nv_rs_hmm_cpu_region *r;
    struct nv_rs_uvm_copy_times times = {};
    vm_fault_t ret = 0;
    u32 i, fault;
    int err;

    bitmap_zero(pages, NV_RS_HMM_ROOT_PAGES);
    set_bit((addr >> PAGE_SHIFT) & (NV_RS_HMM_ROOT_PAGES - 1), pages);
    /* the invalidation of our own migration is skipped by the notifier (the owner filter): the GPU side of the page
     * goes here, before the copy reads it. Not for a GPU that went: its PTEs were retired when it went
     * (nv_rs_uvm_hmm_gpu_evict) and it is not copied from; a GPU that goes meanwhile fails the retire, and the fault
     * that comes again finds it gone. Before the setup, so that a confirmed retire drops an earlier attempt's hold. */
    if (!nv_rs_hmm_devmem_dead(devmem) && !nv_rs_hmm_cpu_fault_begin(vmf->page, addr, vmf->vma, pages))
        return VM_FAULT_NOPAGE;
    r = kvzalloc(sizeof(*r), GFP_KERNEL);
    if (!r)
        return VM_FAULT_OOM;
    first = find_first_bit(pages, NV_RS_HMM_ROOT_PAGES);
    fault = (u32)(((addr >> PAGE_SHIFT) & (NV_RS_HMM_ROOT_PAGES - 1)) - first);
    args.start = addr - ((unsigned long)fault << PAGE_SHIFT);
    args.end = args.start + ((find_last_bit(pages, NV_RS_HMM_ROOT_PAGES) - first + 1) << PAGE_SHIFT);
    args.src = r->src;
    args.dst = r->dst;
    if (migrate_vma_setup(&args)) {
        kvfree(r);
        return VM_FAULT_SIGBUS;
    }
    if (!(r->src[fault] & MIGRATE_PFN_MIGRATE)) {
        /* another fault or a migration moved it already, or a copy the GPU may still complete keeps it */
        if (nv_rs_hmm_page_kept(vmf->page))
            ret = VM_FAULT_SIGBUS;
        goto finalize;
    }
    /* isolated now: no GPU maps them from here on, unless one did since the retire above */
    if (!nv_rs_hmm_devmem_dead(devmem) && !nv_rs_hmm_cpu_fault_isolated(r, devmem, vmf->page, addr, first, pages)) {
        ret = VM_FAULT_NOPAGE;
        goto finalize;
    }
    /* the data of a page of a GPU that went went with it: the access fails, and no zeroed page stands in for the data
     * (stock divergence SD-114). The page stays (dst 0) until its mapping goes. */
    if (nv_rs_hmm_devmem_dead(devmem)) {
        ret = VM_FAULT_SIGBUS;
        goto finalize;
    }
    /* no copy is submitted without the record that keeps both ends of every page if it is not confirmed */
    kept = nv_rs_hmm_keep_reserve(2 * (u32)bitmap_weight(pages, NV_RS_HMM_ROOT_PAGES));
    if (!kept) {
        ret = VM_FAULT_OOM;
        goto finalize;
    }
    for_each_set_bit(bit, pages, NV_RS_HMM_ROOT_PAGES) {
        ret = nv_rs_hmm_cpu_fault_alloc(r, devmem, (u32)(bit - first));
        if (ret && bit - first == fault)
            goto drop;
    }
    ret = 0;
    if (!nv_rs_rmapi_node_trylock()) {
        ret = VM_FAULT_NOPAGE;
        goto drop;
    }
    /* the GPU went since the check above: not copied from (its gpu_id may name another GPU by now), and the access
     * fails as above */
    if (nv_rs_hmm_devmem_dead(devmem)) {
        err = -ENODEV;
    } else {
        nv_rs_uvm_tools_cpu_fault(vmf->vma->vm_mm, addr, vmf->flags & FAULT_FLAG_WRITE);
        err = nv_rs_uvm_tools_copy_pages(&times, devmem->gpu_id, r->n, r->dma, r->vid, false);
    }
    if (err == -ETIMEDOUT) {
        /* the GPU may still write the new pages and read the device pages: the new ones stay referenced and mapped, and
         * are not installed, and the device pages referenced, so that their video memory is not handed out again (kept
         * before the RM API lock goes, so that a teardown taking it next releases them) */
        for (i = 0; i < r->n; i++) {
            struct page *dpage = migrate_pfn_to_page(r->dst[r->at[i]]);
            struct page *spage = migrate_pfn_to_page(r->src[r->at[i]]);

            unlock_page(dpage);
            nv_rs_hmm_keep_page(kept, dpage, r->dev[i], r->dma[i]);
            get_page(spage);
            nv_rs_hmm_keep_page(kept, spage, NULL, 0);
            r->dst[r->at[i]] = 0;
        }
        nv_rs_hmm_keep(kept, devmem->gpu_id);
        kept = NULL;
        r->n = 0;
    }
    nv_rs_rmapi_node_unlock();
    if (err) {
        ret = VM_FAULT_SIGBUS;
        goto drop;
    }
    migrate_vma_pages(&args);
    for (i = 0; i < r->n; i++) {
        u32 at = r->at[i];

        if (r->src[at] & MIGRATE_PFN_MIGRATE)
            nv_rs_uvm_tools_page_moved(&times, vmf->vma->vm_mm, devmem->gpu_id, false,
                                       page_to_nid(migrate_pfn_to_page(r->dst[at])),
                                       at == fault ? NV_RS_UVM_CAUSE_COHERENCE : NV_RS_UVM_CAUSE_PREFETCH,
                                       args.start + ((u64)at << PAGE_SHIFT));
        nv_rs_hmm_dma_unmap(r->dev[i], r->dma[i]);
    }
    nv_rs_uvm_tools_pages_moved(&times, vmf->vma->vm_mm, devmem->gpu_id, false);
    goto finalize;
drop:
    /* nothing copied: migrate_vma_finalize must not install the pages */
    for (i = 0; i < r->n; i++) {
        struct page *dpage = migrate_pfn_to_page(r->dst[r->at[i]]);

        nv_rs_hmm_dma_unmap(r->dev[i], r->dma[i]);
        unlock_page(dpage);
        put_page(dpage);
        r->dst[r->at[i]] = 0;
    }
finalize:
    migrate_vma_finalize(&args);
    kfree(kept);
    kvfree(r);
    return ret;
}

static const struct dev_pagemap_ops nv_rs_hmm_devmem_ops = {
#if defined(NV_RS_PAGEMAP_OPS_HAS_FOLIO_FREE)
    .folio_free = nv_rs_hmm_devmem_folio_free,
#else
    .page_free = nv_rs_hmm_devmem_page_free,
#endif
    .migrate_to_ram = nv_rs_hmm_devmem_migrate_to_ram,
};

/* devmem_reuse_pagemap / devmem_alloc_pagemap: a kept range of this size, else a new one, for `gpu_id`. Sleeps; call it
 * without nv_rs_hmm_lock or the UVM and RM API locks. */
int nv_rs_hmm_devmem_get(u32 gpu_id, u64 size, struct nv_rs_hmm_devmem **out)
{
    struct nv_rs_hmm_devmem *devmem;
    struct resource *res;
    void *ptr;

    if (!out || !size || (size & ~PAGE_MASK))
        return -EINVAL;
    mutex_lock(&nv_rs_hmm_devmem_mutex);
    list_for_each_entry(devmem, &nv_rs_hmm_devmem_unused, link) {
        if (devmem->size == size) {
            list_del_init(&devmem->link);
            devmem->gpu_id = gpu_id;
            devmem->dead = false;
            mutex_unlock(&nv_rs_hmm_devmem_mutex);
            *out = devmem;
            return 0;
        }
    }
    mutex_unlock(&nv_rs_hmm_devmem_mutex);

    res = request_free_mem_region(&iomem_resource, size, "nvidia-rs-hmm");
    if (IS_ERR(res))
        return PTR_ERR(res);
    devmem = kzalloc(sizeof(*devmem), GFP_KERNEL);
    if (!devmem) {
        release_mem_region(res->start, resource_size(res));
        return -ENOMEM;
    }
    INIT_LIST_HEAD(&devmem->link);
    spin_lock_init(&devmem->lock);
    INIT_LIST_HEAD(&devmem->roots);
    devmem->size = size;
    devmem->gpu_id = gpu_id;
    devmem->pagemap.type = MEMORY_DEVICE_PRIVATE;
    devmem->pagemap.range.start = res->start;
    devmem->pagemap.range.end = res->end;
    devmem->pagemap.nr_range = 1;
    devmem->pagemap.ops = &nv_rs_hmm_devmem_ops;
    devmem->pagemap.owner = &nv_rs_hmm_devmem_owner;
    /* the NUMA node does not matter for device-private pages */
    ptr = memremap_pages(&devmem->pagemap, NUMA_NO_NODE);
    if (IS_ERR(ptr)) {
        kfree(devmem);
        release_mem_region(res->start, resource_size(res));
        return PTR_ERR(ptr);
    }
    *out = devmem;
    return 0;
}

/* uvm_devmem_deinit: the range is kept for reuse. Every root has gone back first (nv_rs_hmm_devmem_take_empty_root). */
void nv_rs_hmm_devmem_put(struct nv_rs_hmm_devmem *devmem)
{
    if (!devmem)
        return;
    WARN_ON(!list_empty(&devmem->roots));
    mutex_lock(&nv_rs_hmm_devmem_mutex);
    list_add_tail(&devmem->link, &nv_rs_hmm_devmem_unused);
    mutex_unlock(&nv_rs_hmm_devmem_mutex);
}

/* uvm_devmem_get_gpu_pfn */
u64 nv_rs_hmm_devmem_pfn(const struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    return (devmem->pagemap.range.start + offset) >> PAGE_SHIFT;
}

const void *nv_rs_hmm_devmem_owner_id(void)
{
    return &nv_rs_hmm_devmem_owner;
}

/* The GPU of `devmem` goes (nv_rs_uvm_hmm_gpu_evict, under the RM API node lock): from now on its pages are not copied
 * from or to, mapped, or given new roots. */
void nv_rs_hmm_devmem_set_dead(struct nv_rs_hmm_devmem *devmem)
{
    WRITE_ONCE(devmem->dead, true);
}

/* Whether the GPU of `devmem` went. Final once true; read under the RM API node lock before video memory is used. */
bool nv_rs_hmm_devmem_dead(const struct nv_rs_hmm_devmem *devmem)
{
    return READ_ONCE(devmem->dead);
}

/* Whether a root is left (a device page still in use). */
bool nv_rs_hmm_devmem_has_roots(struct nv_rs_hmm_devmem *devmem)
{
    unsigned long flags;
    bool any;

    spin_lock_irqsave(&devmem->lock, flags);
    any = !list_empty(&devmem->roots);
    spin_unlock_irqrestore(&devmem->lock, flags);
    return any;
}

/* A root's record, allocated before its video memory so that adding it cannot fail once that is allocated. Sleeps. */
struct nv_rs_hmm_root *nv_rs_hmm_root_alloc(void)
{
    return kzalloc(sizeof(struct nv_rs_hmm_root), GFP_KERNEL);
}

void nv_rs_hmm_root_free(struct nv_rs_hmm_root *root)
{
    kfree(root);
}

/* A root from nv_rs_uvm_hmm_vram_root_alloc joins the device's pages in `root` (nv_rs_hmm_root_alloc), which the device
 * owns from then on. -EINVAL for a range the device does not span: the caller keeps `root` and frees the video
 * memory. */
int nv_rs_hmm_devmem_add_root(struct nv_rs_hmm_devmem *devmem, struct nv_rs_hmm_root *root, u64 offset, u32 handle)
{
    unsigned long flags;

    if (!devmem || !root || !IS_ALIGNED(offset, NV_RS_HMM_ROOT_BYTES) || offset >= devmem->size ||
        devmem->size - offset < NV_RS_HMM_ROOT_BYTES)
        return -EINVAL;
    root->offset = offset;
    root->handle = handle;
    spin_lock_irqsave(&devmem->lock, flags);
    list_add_tail(&root->link, &devmem->roots);
    spin_unlock_irqrestore(&devmem->lock, flags);
    return 0;
}

/* A free page of some root: its video memory offset. -ENOMEM when every root is full (add one, then retry). */
int nv_rs_hmm_devmem_alloc_page(struct nv_rs_hmm_devmem *devmem, u64 *offset)
{
    struct nv_rs_hmm_root *root;
    unsigned long flags, bit;
    int ret = -ENOMEM;

    spin_lock_irqsave(&devmem->lock, flags);
    list_for_each_entry(root, &devmem->roots, link) {
        bit = find_first_zero_bit(root->pages, NV_RS_HMM_ROOT_PAGES);
        if (bit < NV_RS_HMM_ROOT_PAGES) {
            __set_bit(bit, root->pages);
            root->used++;
            *offset = root->offset + ((u64)bit << PAGE_SHIFT);
            ret = 0;
            break;
        }
    }
    spin_unlock_irqrestore(&devmem->lock, flags);
    return ret;
}

/* The page at video memory offset `offset` is free again: from page_free, or a pre-allocated page that did not
 * migrate (gpu_chunk_free_preallocated). An offset no root holds, or a free page, is ignored. */
void nv_rs_hmm_devmem_free_page(struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    struct nv_rs_hmm_root *root;
    unsigned long flags;

    spin_lock_irqsave(&devmem->lock, flags);
    list_for_each_entry(root, &devmem->roots, link) {
        if (offset - root->offset < NV_RS_HMM_ROOT_BYTES && offset >= root->offset) {
            if (__test_and_clear_bit((offset - root->offset) >> PAGE_SHIFT, root->pages))
                root->used--;
            break;
        }
    }
    spin_unlock_irqrestore(&devmem->lock, flags);
}

/* A root without a used page leaves the device: its offset and handle for nv_rs_uvm_hmm_vram_root_free. False when
 * every root has a page in use. */
bool nv_rs_hmm_devmem_take_empty_root(struct nv_rs_hmm_devmem *devmem, u64 *offset, u32 *handle)
{
    struct nv_rs_hmm_root *root, *found = NULL;
    unsigned long flags;

    spin_lock_irqsave(&devmem->lock, flags);
    list_for_each_entry(root, &devmem->roots, link) {
        if (!root->used) {
            list_del(&root->link);
            found = root;
            break;
        }
    }
    spin_unlock_irqrestore(&devmem->lock, flags);
    if (!found)
        return false;
    *offset = found->offset;
    *handle = found->handle;
    kfree(found);
    return true;
}

/* uvm_devmem_exit, at module unload: every GPU has given its range back. No device page exists here: each one pins
 * the module (nv_rs_hmm_migrate_dst), so memunmap_pages does not wait for a reference that never goes. */
void nv_rs_hmm_devmem_exit(void)
{
    struct nv_rs_hmm_devmem *devmem, *next;

    struct nv_rs_hmm_kept *k, *k_next;

    /* the records of copies never confirmed: their system pages and DMA mappings stay as they are (the GPU was not
     * seen to stop) */
    spin_lock(&nv_rs_hmm_kept_lock);
    list_for_each_entry_safe(k, k_next, &nv_rs_hmm_kept_list, link) {
        list_del(&k->link);
        kfree(k);
    }
    spin_unlock(&nv_rs_hmm_kept_lock);
    mutex_lock(&nv_rs_hmm_devmem_mutex);
    list_for_each_entry_safe(devmem, next, &nv_rs_hmm_devmem_unused, link) {
        list_del(&devmem->link);
        memunmap_pages(&devmem->pagemap);
        release_mem_region(devmem->pagemap.range.start, range_len(&devmem->pagemap.range));
        kfree(devmem);
    }
    mutex_unlock(&nv_rs_hmm_devmem_mutex);
}
/* vma_has_cow_sharing (uvm_hmm.c:3994-4011) */
static bool nv_rs_hmm_vma_has_cow_sharing(struct vm_area_struct *vma)
{
    if (!vma || !vma->anon_vma)
        return false;
    /* child: the chain has entries for ancestor anon_vmas besides its own */
    if (!list_is_singular(&vma->anon_vma_chain))
        return true;
    /* parent: its anon_vma has children from fork() (racy, as stock: at worst a page is not migrated) */
    return READ_ONCE(vma->anon_vma->num_children) > 1;
}

/* uvm_hmm_must_use_sysmem with migrations enabled (uvm_hmm.c:4015-4040): the page at `addr` stays in system memory
 * and the GPU maps it remotely. Caller holds mmap_lock. */
bool nv_rs_hmm_must_use_sysmem(struct mm_struct *mm, u64 addr)
{
    struct vm_area_struct *vma = vma_lookup(mm, (unsigned long)addr);
    /* VM_SPECIAL and is_vm_hugetlb_page() spelled out: Linux 7.4 has neither */
    const unsigned long unmovable = VM_IO | VM_DONTEXPAND | VM_PFNMAP | VM_MIXEDMAP | VM_HUGETLB;

    return !vma || nv_rs_hmm_vma_has_cow_sharing(vma) || !vma_is_anonymous(vma) || (vma->vm_flags & unmovable) ||
           vma_is_dax(vma);
}

/* The migration of a region of pages to a GPU (uvm_hmm_va_block_service_locked, uvm_hmm.c:3050-3200); page `i` in the
 * calls below is the i-th after its start. */
struct nv_rs_hmm_migration {
    struct migrate_vma args;
    /* the record nv_rs_hmm_migrate_keep needs for the sources and the destinations (nv_rs_hmm_migrate_reserve_keep),
     * freed by nv_rs_hmm_migrate_finalize when not used */
    struct nv_rs_hmm_kept *keep;
    /* the most pages a region has, and args.src and then args.dst of that many */
    u32 room;
    unsigned long pfns[];
};

struct nv_rs_hmm_migration *nv_rs_hmm_migration_alloc(u32 pages)
{
    struct nv_rs_hmm_migration *m = kvzalloc(struct_size(m, pfns, 2 * (size_t)pages), GFP_KERNEL);

    if (m) {
        m->room = pages;
        m->args.src = m->pfns;
        m->args.dst = m->pfns + pages;
    }
    return m;
}

void nv_rs_hmm_migration_free(struct nv_rs_hmm_migration *m)
{
    kvfree(m);
}

/* migrate_vma_setup for the `pages` pages from `addr` on in one VMA (mmap_lock held; migrate_vma_setup_locked): the
 * source pages are locked and their CPU mappings replaced by migration entries until nv_rs_hmm_migrate_finalize, which
 * the caller calls after success. Returns 0 or a negative errno. */
int nv_rs_hmm_migrate_setup(struct nv_rs_hmm_migration *m, struct mm_struct *mm, u64 addr, u32 pages)
{
    int ret;

    if (pages > m->room)
        return -EINVAL;
    m->args.vma = vma_lookup(mm, (unsigned long)addr);
    if (!m->args.vma)
        return -EFAULT;
    m->args.start = (unsigned long)addr & PAGE_MASK;
    m->args.end = m->args.start + ((unsigned long)pages << PAGE_SHIFT);
    m->args.flags = MIGRATE_VMA_SELECT_SYSTEM | MIGRATE_VMA_SELECT_DEVICE_PRIVATE | MIGRATE_VMA_SELECT_DEVICE_COHERENT;
    m->args.pgmap_owner = &nv_rs_hmm_devmem_owner;
    ret = migrate_vma_setup(&m->args);
    if (ret < 0) {
        m->args.vma = NULL;
        return ret;
    }
    return 0;
}

/* What nv_rs_hmm_migrate_setup found for page `i`: NV_RS_HMM_MIGRATE_NONE (nothing isolated: H3's remote mapping),
 * _COPY (a system page or none, to copy or zero) or _SAME (already a page of `devmem` that `block` holds: only the GPU
 * mapping, fill_dst_pfn's same_devmem case). A device page of `devmem` that another block holds, or none, is _NONE too:
 * stock's device page belongs to one VA space's block (gpu_chunk_add, uvm_hmm.c:1887), and H3's hmm_range_fault then
 * brings it back to system memory (dev_private_owner NULL), where the faulting block maps it. */
int nv_rs_hmm_migrate_kind(const struct nv_rs_hmm_migration *m, u32 i, const struct nv_rs_hmm_devmem *devmem,
                           const void *block)
{
    struct page *page;

    if (!(m->args.src[i] & MIGRATE_PFN_MIGRATE))
        return NV_RS_HMM_MIGRATE_NONE;
    page = migrate_pfn_to_page(m->args.src[i]);
    if (page && is_zone_device_page(page)) {
        /* a device page of another GPU or driver: not migrated here (stock copies GPU to GPU) */
        if (page_pgmap(page) != &devmem->pagemap)
            return NV_RS_HMM_MIGRATE_NONE;
        /* the link changes under nv_rs_hmm_lock; only a migration into `block` (the fault worker's, or a pageable
         * UVM_MIGRATE's) sets it to `block` */
        if (READ_ONCE(page->zone_device_data) != block)
            return NV_RS_HMM_MIGRATE_NONE;
        return NV_RS_HMM_MIGRATE_SAME;
    }
    return NV_RS_HMM_MIGRATE_COPY;
}

/* The copy source of a _COPY page for the GPU: the system page, or the zero page for an empty anonymous page
 * (dmamap_src_sysmem_and_fill_dst: "a zero page will be allocated on the GPU"). Released with nv_rs_hmm_dma_unmap. */
u64 nv_rs_hmm_migrate_src_dma(const struct nv_rs_hmm_migration *m, u32 i, u32 gpu_id, void **dev_out)
{
    struct page *page = migrate_pfn_to_page(m->args.src[i]);

    if (!page)
        page = ZERO_PAGE(0);
    return nv_rs_hmm_dma_map(gpu_id, (u64)(page_to_pfn(page) | HMM_PFN_VALID), dev_out);
}

/* The NUMA node of the system page that the _COPY page `i` is read from, NUMA_NO_NODE for an empty anonymous page. */
int nv_rs_hmm_migrate_src_node(const struct nv_rs_hmm_migration *m, u32 i)
{
    struct page *page = migrate_pfn_to_page(m->args.src[i]);

    return page ? page_to_nid(page) : NUMA_NO_NODE;
}

/* The copy of page `i` from nv_rs_hmm_migrate_src_dma at `dma` on `dev` into its destination device page was not
 * confirmed (-ETIMEDOUT): until the GPU's DMA is confirmed stopped (nv_rs_hmm_kept_release), the source page keeps a
 * reference and the mapping, which the GPU may still read, and the destination a reference, so that its video memory,
 * which the GPU may still write, is not handed out again: nv_rs_hmm_migrate_drop_dst then leaves it allocated, its root
 * is not empty and stays with the device, not the RM allocator. It names no block (a scan of the device skips it).
 * nv_rs_hmm_migrate_keep then keeps the pages. Both under the RM API node lock. */
void nv_rs_hmm_migrate_keep_page(struct nv_rs_hmm_migration *m, u32 i, void *dev, u64 dma)
{
    struct page *page = migrate_pfn_to_page(m->args.src[i]), *dpage = migrate_pfn_to_page(m->args.dst[i]);

    if (page)
        get_page(page);
    nv_rs_hmm_keep_page(m->keep, page, dev, dma);
    if (dpage) {
        dpage->zone_device_data = NULL;
        get_page(dpage);
        nv_rs_hmm_keep_page(m->keep, dpage, NULL, 0);
    }
}

void nv_rs_hmm_migrate_keep(struct nv_rs_hmm_migration *m, u32 gpu_id)
{
    nv_rs_hmm_keep(m->keep, gpu_id);
    m->keep = NULL;
}

/* The record nv_rs_hmm_migrate_keep takes, for `pages` pages, before the copy is submitted: false without memory, and
 * the copy is then not submitted. Sleeps. */
bool nv_rs_hmm_migrate_reserve_keep(struct nv_rs_hmm_migration *m, u32 pages)
{
    m->keep = nv_rs_hmm_keep_reserve(2 * pages);
    return m->keep;
}

/* fill_dst_pfn (uvm_hmm.c:2121-2176): the destination of page `i` is the device page at video memory `offset` of
 * `devmem`, from nv_rs_hmm_devmem_alloc_page. If the kernel does not migrate it, migrate_vma_finalize frees it
 * (page_free). Each device page pins the module from here until its page_free: its pagemap's ops (migrate_to_ram,
 * page_free) are this module's, and a page a CPU page table or a kept record still holds (an eviction that did not
 * finish, a copy never confirmed) must never reach unloaded code; rmmod reports the module in use meanwhile. */
void nv_rs_hmm_migrate_dst(struct nv_rs_hmm_migration *m, u32 i, struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    struct page *dpage = pfn_to_page(nv_rs_hmm_devmem_pfn(devmem, offset));

#if defined(NV_RS_ZONE_DEVICE_PAGE_INIT_HAS_PGMAP)
    zone_device_page_init(dpage, page_pgmap(dpage), 0);
#else
    zone_device_page_init(dpage);
#endif
    __module_get(THIS_MODULE);
    m->args.dst[i] = migrate_pfn(page_to_pfn(dpage));
}

/* migrate_vma_pages, after the copies; nv_rs_hmm_migrate_moved then tells whether page `i` moved (its source is still
 * marked to migrate). */
void nv_rs_hmm_migrate_commit(struct nv_rs_hmm_migration *m)
{
    migrate_vma_pages(&m->args);
}

bool nv_rs_hmm_migrate_moved(const struct nv_rs_hmm_migration *m, u32 i)
{
    return !!(m->args.src[i] & MIGRATE_PFN_MIGRATE);
}

/* The device page at video memory `offset` of `devmem` as an hmm pfn, for a page reference on it
 * (nv_rs_hmm_pfn_get). */
u64 nv_rs_hmm_devmem_hmm_pfn(const struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    return nv_rs_hmm_devmem_pfn(devmem, offset) | HMM_PFN_VALID;
}

/* uvm_hmm_pmm_gpu_evict_pfn (uvm_hmm.c:235-275 in 580.178.04): the device page at `offset` goes back to a new system
 * page, whoever maps it (migrate_device_range). Only a copied page is installed: where stock installs a zeroed page
 * after a failed copy (its memzero_page), the device page stays here (stock divergence SD-114), and so does a page of a
 * GPU that went (nv_rs_hmm_devmem_dead), which is not copied from; its next CPU access fails (migrate_to_ram). The GPU
 * mapping is not touched: callers evict once that GPU VA space is stopped. The source page is locked here, so the RM
 * API lock is only tried, unless the caller holds it (`rm_locked`, GPU removal). 0, or -EBUSY to try again (stock
 * NV_ERR_BUSY_RETRY whenever the page did not move), or -ENOMEM (stock NV_ERR_NO_MEMORY: tried again as well; also
 * without a record for a copy that may not be confirmed, so the copy is not submitted), or -EIO for a copy the channel
 * refused (no ready channel: every later copy on it fails the same way), -EINVAL for a copy that failed on its own (its
 * push could not be written), or -ENODEV for a GPU that went. A copy the GPU may still complete keeps its page
 * (nv_rs_hmm_keep) and is tried again with a new one. */
static int nv_rs_hmm_devmem_evict_page(struct nv_rs_hmm_devmem *devmem, u64 offset, bool rm_locked)
{
    unsigned long src = 0, dst = 0;
    struct nv_rs_hmm_kept *kept;
    struct page *dpage, *spage;
    void *dev = NULL;
    u64 dma = 0;
    int err;

    if (migrate_device_range(&src, nv_rs_hmm_devmem_pfn(devmem, offset), 1))
        return -EBUSY;
    if (!(src & MIGRATE_PFN_MIGRATE))
        goto finalize;
    if (nv_rs_hmm_devmem_dead(devmem)) {
        /* nothing to copy from: the device page stays (dst 0), finalize restores it */
        migrate_device_finalize(&src, &dst, 1);
        return -ENODEV;
    }
    dpage = alloc_page(GFP_HIGHUSER_MOVABLE);
    if (!dpage) {
        migrate_device_finalize(&src, &dst, 1);
        return -ENOMEM;
    }
    lock_page(dpage);
    kept = nv_rs_hmm_keep_reserve(2);
    if (!kept) {
        unlock_page(dpage);
        put_page(dpage);
        migrate_device_finalize(&src, &dst, 1);
        return -ENOMEM;
    }
    dma = nv_rs_hmm_dma_map(devmem->gpu_id, (u64)(page_to_pfn(dpage) | HMM_PFN_VALID), &dev);
    if (!dma || (!rm_locked && !nv_rs_rmapi_node_trylock())) {
        if (dma)
            nv_rs_hmm_dma_unmap(dev, dma);
        kfree(kept);
        unlock_page(dpage);
        put_page(dpage);
        migrate_device_finalize(&src, &dst, 1);
        return -EBUSY;
    }
    /* not copied from once the GPU went (checked again under the lock) */
    err = nv_rs_hmm_devmem_dead(devmem) ? -ENODEV :
          nv_rs_uvm_hmm_copy(devmem->gpu_id, dma, false, offset, true, PAGE_SIZE);
    if (err == -ETIMEDOUT) {
        /* kept before the RM API lock goes: the new page the GPU may still write, and the device page it may still
         * read, whose video memory is then not handed out again */
        unlock_page(dpage);
        nv_rs_hmm_keep_page(kept, dpage, dev, dma);
        spage = migrate_pfn_to_page(src);
        if (spage) {
            get_page(spage);
            nv_rs_hmm_keep_page(kept, spage, NULL, 0);
        }
        nv_rs_hmm_keep(kept, devmem->gpu_id);
        kept = NULL;
    }
    if (!rm_locked)
        nv_rs_rmapi_node_unlock();
    kfree(kept);
    if (err == -ETIMEDOUT) {
        migrate_device_finalize(&src, &dst, 1);
        return -EBUSY;
    }
    nv_rs_hmm_dma_unmap(dev, dma);
    if (err) {
        /* nothing copied: the new page is not installed, and the device page keeps the data (dst 0) */
        unlock_page(dpage);
        put_page(dpage);
        migrate_device_finalize(&src, &dst, 1);
        return err == -ENODEV || err == -EIO ? err : -EINVAL;
    }
    dst = migrate_pfn(page_to_pfn(dpage));
    migrate_device_pages(&src, &dst, 1);
finalize:
    migrate_device_finalize(&src, &dst, 1);
    return (src & MIGRATE_PFN_MIGRATE) ? 0 : -EBUSY;
}

/* uvm_hmm_unregister_gpu's scan (uvm_hmm.c:340-368): every used device page that `evictable` takes (called with
 * nv_rs_hmm_lock held, so the page's block, its zone_device_data, cannot go meanwhile; the page's hmm pfn tells it
 * which) goes back to system memory. Racy like stock's: a page freed or reused meanwhile is skipped or found again
 * next time. Returns how many pages taken could not be evicted now and may be later: none of a GPU that went; after
 * a copy the channel refused the pass copies no further page, as each would fail the same way, and counts them
 * untried, while a copy that failed on its own leaves only its page and the pass goes on; 1, with no page scanned,
 * when the scan's arrays cannot be allocated. `rm_locked`: the caller holds the RM API node lock (GPU removal).
 * Sleeps; called without nv_rs_hmm_lock and mmap_lock. */
u32 nv_rs_hmm_devmem_evict(struct nv_rs_hmm_devmem *devmem, bool (*evictable)(void *block, u64 hmm_pfn, void *ctx),
                           void *ctx, bool rm_locked)
{
    struct nv_rs_hmm_root *root;
    u32 count = 0, n_roots = 0, n, i, j, left = 0;
    bool channel_stopped = false;
    u64 *roots, *pages;
    unsigned long flags, bit;
    int err;

    /* a GPU that went is not copied from: its pages stay until their mappings go */
    if (nv_rs_hmm_devmem_dead(devmem))
        return 0;
    spin_lock_irqsave(&devmem->lock, flags);
    list_for_each_entry(root, &devmem->roots, link)
        count++;
    spin_unlock_irqrestore(&devmem->lock, flags);
    if (!count)
        return 0;
    roots = kvmalloc_array(count, sizeof(*roots), GFP_KERNEL);
    pages = kmalloc_array(NV_RS_HMM_ROOT_PAGES, sizeof(*pages), GFP_KERNEL);
    if (!roots || !pages) {
        kvfree(roots);
        kfree(pages);
        return 1;
    }
    spin_lock_irqsave(&devmem->lock, flags);
    list_for_each_entry(root, &devmem->roots, link) {
        if (n_roots == count)
            break;
        roots[n_roots++] = root->offset;
    }
    spin_unlock_irqrestore(&devmem->lock, flags);
    for (i = 0; i < n_roots; i++) {
        n = 0;
        /* nv_rs_hmm_lock before the device's spinlock, as page_drop's page_free under it */
        nv_rs_hmm_lock();
        spin_lock_irqsave(&devmem->lock, flags);
        list_for_each_entry(root, &devmem->roots, link) {
            if (root->offset != roots[i])
                continue;
            for_each_set_bit(bit, root->pages, NV_RS_HMM_ROOT_PAGES) {
                u64 offset = root->offset + ((u64)bit << PAGE_SHIFT);

                if (evictable(pfn_to_page(nv_rs_hmm_devmem_pfn(devmem, offset))->zone_device_data,
                              nv_rs_hmm_devmem_hmm_pfn(devmem, offset), ctx))
                    pages[n++] = offset;
            }
            break;
        }
        spin_unlock_irqrestore(&devmem->lock, flags);
        nv_rs_hmm_unlock();
        for (j = 0; j < n; j++) {
            /* once the channel refused a copy the rest of this pass is not copied (left, and tried again by the
             * caller); a copy that failed on its own stops only its page */
            err = channel_stopped ? -EIO : nv_rs_hmm_devmem_evict_page(devmem, pages[j], rm_locked);
            if (err == -EIO)
                channel_stopped = true;
            if (err && err != -ENODEV)
                left++;
        }
    }
    kvfree(roots);
    kfree(pages);
    return left;
}

/* The block whose GPU PTE maps the device page at `offset`: the CPU fault on it retires that PTE (migrate_to_ram).
 * Changes under nv_rs_hmm_lock. */
void nv_rs_hmm_devmem_set_block(struct nv_rs_hmm_devmem *devmem, u64 offset, void *block)
{
    pfn_to_page(nv_rs_hmm_devmem_pfn(devmem, offset))->zone_device_data = block;
}

/* Whether `hmm_pfn` is a device page of `block` now: a record of a page that went back to system memory names one that
 * is free, or another block's. Under nv_rs_hmm_lock. */
bool nv_rs_hmm_pfn_linked(u64 hmm_pfn, const void *block)
{
    struct page *page;

    if (!(hmm_pfn & HMM_PFN_VALID))
        return false;
    page = hmm_pfn_to_page((unsigned long)hmm_pfn);
    return is_device_private_page(page) && page->zone_device_data == block;
}

/* The device page of `hmm_pfn` forgets `block` (the block goes); nothing for a system page or another block's. Under
 * nv_rs_hmm_lock. */
void nv_rs_hmm_pfn_unlink(u64 hmm_pfn, void *block)
{
    struct page *page;

    if (!(hmm_pfn & HMM_PFN_VALID))
        return;
    page = hmm_pfn_to_page((unsigned long)hmm_pfn);
    if (is_device_private_page(page) && page->zone_device_data == block)
        page->zone_device_data = NULL;
}

/* A _COPY page that does not reach migrate_vma_pages gives its destination back, so migrate_vma_finalize does not
 * install an uncopied page: unlocked and released, it returns to its root (page_free). */
void nv_rs_hmm_migrate_drop_dst(struct nv_rs_hmm_migration *m, u32 i)
{
    struct page *dpage = migrate_pfn_to_page(m->args.dst[i]);

    if (!dpage)
        return;
    unlock_page(dpage);
    put_page(dpage);
    m->args.dst[i] = 0;
}

/* The video memory offset of the device page that a _SAME page is. */
u64 nv_rs_hmm_migrate_same_offset(const struct nv_rs_hmm_migration *m, u32 i, const struct nv_rs_hmm_devmem *devmem)
{
    return PFN_PHYS(m->args.src[i] >> MIGRATE_PFN_SHIFT) - devmem->pagemap.range.start;
}

/* migrate_vma_finalize: the pages are unlocked and the source (moved) or the destination (not moved) released.
 * The GPU mapping of the new page is written before this (uvm_hmm_gpu_fault_finalize_and_map). */
void nv_rs_hmm_migrate_finalize(struct nv_rs_hmm_migration *m)
{
    kfree(m->keep);
    m->keep = NULL;
    if (m->args.vma)
        migrate_vma_finalize(&m->args);
    m->args.vma = NULL;
}
#else /* no HMM, no device-private pages, or arm64 without DIRECT_MAP_PHYSMEM_END: H4 stays off */
int nv_rs_hmm_devmem_get(u32 gpu_id, u64 size, struct nv_rs_hmm_devmem **out)
{
    return -EOPNOTSUPP;
}

void nv_rs_hmm_devmem_set_block(struct nv_rs_hmm_devmem *devmem, u64 offset, void *block)
{
}

void nv_rs_hmm_pfn_unlink(u64 hmm_pfn, void *block)
{
}

void nv_rs_hmm_migrate_drop_dst(struct nv_rs_hmm_migration *m, u32 i)
{
}

void nv_rs_hmm_devmem_put(struct nv_rs_hmm_devmem *devmem)
{
}

u64 nv_rs_hmm_devmem_pfn(const struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    return 0;
}

const void *nv_rs_hmm_devmem_owner_id(void)
{
    return NULL;
}

void nv_rs_hmm_devmem_set_dead(struct nv_rs_hmm_devmem *devmem)
{
}

bool nv_rs_hmm_devmem_dead(const struct nv_rs_hmm_devmem *devmem)
{
    return true;
}

bool nv_rs_hmm_devmem_has_roots(struct nv_rs_hmm_devmem *devmem)
{
    return false;
}

struct nv_rs_hmm_root *nv_rs_hmm_root_alloc(void)
{
    return NULL;
}

void nv_rs_hmm_root_free(struct nv_rs_hmm_root *root)
{
}

int nv_rs_hmm_devmem_add_root(struct nv_rs_hmm_devmem *devmem, struct nv_rs_hmm_root *root, u64 offset, u32 handle)
{
    return -EOPNOTSUPP;
}

void nv_rs_hmm_kept_release(u32 gpu_id)
{
}

int nv_rs_hmm_devmem_alloc_page(struct nv_rs_hmm_devmem *devmem, u64 *offset)
{
    return -EOPNOTSUPP;
}

void nv_rs_hmm_devmem_free_page(struct nv_rs_hmm_devmem *devmem, u64 offset)
{
}

bool nv_rs_hmm_devmem_take_empty_root(struct nv_rs_hmm_devmem *devmem, u64 *offset, u32 *handle)
{
    return false;
}

bool nv_rs_hmm_must_use_sysmem(struct mm_struct *mm, u64 addr)
{
    return true;
}

struct nv_rs_hmm_migration *nv_rs_hmm_migration_alloc(u32 pages)
{
    return NULL;
}

void nv_rs_hmm_migration_free(struct nv_rs_hmm_migration *m)
{
}

int nv_rs_hmm_migrate_setup(struct nv_rs_hmm_migration *m, struct mm_struct *mm, u64 addr, u32 pages)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_migrate_kind(const struct nv_rs_hmm_migration *m, u32 i, const struct nv_rs_hmm_devmem *devmem,
                           const void *block)
{
    return NV_RS_HMM_MIGRATE_NONE;
}

void nv_rs_hmm_migrate_keep_page(struct nv_rs_hmm_migration *m, u32 i, void *dev, u64 dma)
{
}

void nv_rs_hmm_migrate_keep(struct nv_rs_hmm_migration *m, u32 gpu_id)
{
}

bool nv_rs_hmm_migrate_reserve_keep(struct nv_rs_hmm_migration *m, u32 pages)
{
    return false;
}

u64 nv_rs_hmm_migrate_src_dma(const struct nv_rs_hmm_migration *m, u32 i, u32 gpu_id, void **dev_out)
{
    return 0;
}

int nv_rs_hmm_migrate_src_node(const struct nv_rs_hmm_migration *m, u32 i)
{
    return NUMA_NO_NODE;
}

void nv_rs_hmm_migrate_dst(struct nv_rs_hmm_migration *m, u32 i, struct nv_rs_hmm_devmem *devmem, u64 offset)
{
}

void nv_rs_hmm_migrate_commit(struct nv_rs_hmm_migration *m)
{
}

bool nv_rs_hmm_migrate_moved(const struct nv_rs_hmm_migration *m, u32 i)
{
    return false;
}

bool nv_rs_hmm_pfn_linked(u64 hmm_pfn, const void *block)
{
    return false;
}

u32 nv_rs_hmm_devmem_evict(struct nv_rs_hmm_devmem *devmem, bool (*evictable)(void *block, u64 hmm_pfn, void *ctx),
                           void *ctx, bool rm_locked)
{
    return 0;
}

void nv_rs_hmm_migrate_finalize(struct nv_rs_hmm_migration *m)
{
}

u64 nv_rs_hmm_migrate_same_offset(const struct nv_rs_hmm_migration *m, u32 i, const struct nv_rs_hmm_devmem *devmem)
{
    return 0;
}

u64 nv_rs_hmm_devmem_hmm_pfn(const struct nv_rs_hmm_devmem *devmem, u64 offset)
{
    return 0;
}

void nv_rs_hmm_devmem_exit(void)
{
}
#endif
