// SPDX-License-Identifier: MIT
/*
 * HMM (615-H step H3a), see hmm_adapter.h. After OGKM 615.71.09 kernel-open/nvidia-uvm/uvm_hmm.c and
 * uvm_va_space_mm.c; no caller yet (H3b).
 */
#include <linux/device.h>
#include <linux/dma-mapping.h>
#include <linux/errno.h>
#include <linux/mm.h>
#include <linux/mutex.h>
#include <linux/slab.h>
#include <linux/types.h>
#if IS_ENABLED(CONFIG_HMM_MIRROR) && IS_ENABLED(CONFIG_MMU_NOTIFIER)
#include <linux/hmm.h>
#include <linux/mmu_notifier.h>
#include <linux/userfaultfd_k.h>
#endif

#include "hmm_adapter.h"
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

#if IS_ENABLED(CONFIG_HMM_MIRROR) && IS_ENABLED(CONFIG_MMU_NOTIFIER)

/* hmm_pfns are unsigned long in the kernel; the Rust side hands u64 arrays. */
static_assert(sizeof(unsigned long) == sizeof(u64));

struct nv_rs_hmm_notifier {
    struct mmu_interval_notifier mni;
    u64 cookie;
};

/*
 * hmm_invalidate (uvm_hmm.c:416-517): soft-dirty and release events need nothing (a full-range MMU_NOTIFY_UNMAP
 * follows the release in exit_mmap); a non-blockable range (only the OOM reaper) is refused; otherwise the sequence is
 * advanced under the mutex the mapping side holds, so a pending nv_rs_hmm_range_fault result is retried, and the GPU
 * side of the range goes before the callback returns (nv_rs_uvm_hmm_invalidate: PTEs, TLB, DMA mappings).
 */
static bool nv_rs_hmm_invalidate(struct mmu_interval_notifier *mni, const struct mmu_notifier_range *range,
                                 unsigned long cur_seq)
{
    if (range->event == MMU_NOTIFY_SOFT_DIRTY || range->event == MMU_NOTIFY_RELEASE)
        return true;
    /* The driver's own migrations do not invalidate its mappings (stock hmm_invalidate, uvm_hmm.c:447-449, 615.71.09):
     * the migration updates them itself. NULL owner (no device-private support) never matches a range's owner. */
    if ((range->event == MMU_NOTIFY_MIGRATE || range->event == MMU_NOTIFY_EXCLUSIVE) &&
        nv_rs_hmm_devmem_owner_id() && range->owner == nv_rs_hmm_devmem_owner_id())
        return true;
    if (!mmu_notifier_range_blockable(range))
        return false;
    mutex_lock(&nv_rs_hmm_mutex);
    mmu_interval_set_seq(mni, cur_seq);
    nv_rs_uvm_hmm_invalidate(container_of(mni, struct nv_rs_hmm_notifier, mni)->cookie,
                             range->start, range->end);
    mutex_unlock(&nv_rs_hmm_mutex);
    return true;
}

static const struct mmu_interval_notifier_ops nv_rs_hmm_notifier_ops = {
    .invalidate = nv_rs_hmm_invalidate,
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

int nv_rs_hmm_notifier_insert(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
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
    ret = mmu_interval_notifier_insert(&notifier->mni, mm, (unsigned long)start, (unsigned long)length,
                                       &nv_rs_hmm_notifier_ops);
    if (ret) {
        kfree(notifier);
        return ret;
    }
    *out = notifier;
    return 0;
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

int nv_rs_hmm_range_fault(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, bool write, u64 *pfns,
                          unsigned long *seq)
{
    struct hmm_range range = {
        .notifier = notifier ? &notifier->mni : NULL,
        .start = (unsigned long)start,
        .end = (unsigned long)(start + npages * PAGE_SIZE),
        .hmm_pfns = (unsigned long *)pfns,
        /* stock asks for write access when the fault is a write or the VMA is writable; the caller decides */
        .default_flags = HMM_PFN_REQ_FAULT | (write ? HMM_PFN_REQ_WRITE : 0),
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

bool nv_rs_hmm_read_retry(struct nv_rs_hmm_notifier *notifier, unsigned long seq)
{
    return !notifier || mmu_interval_read_retry(&notifier->mni, seq);
}

u64 nv_rs_hmm_dma_map(u32 gpu_id, u64 hmm_pfn, void **dev_out)
{
    struct device *dev;
    dma_addr_t dma;

    if (!dev_out || !(hmm_pfn & HMM_PFN_VALID))
        return 0;
    *dev_out = NULL;
    dev = nv_rs_uvm_dev_get(gpu_id);
    if (!dev)
        return 0;
    dma = dma_map_page(dev, hmm_pfn_to_page((unsigned long)hmm_pfn), 0, PAGE_SIZE, DMA_BIDIRECTIONAL);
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

/* the page hmm_range_fault returned may be written through (HMM_PFN_WRITE) */
bool nv_rs_hmm_pfn_writable(u64 hmm_pfn)
{
    return (hmm_pfn & HMM_PFN_VALID) && (hmm_pfn & HMM_PFN_WRITE);
}

#else /* no HMM mirror or MMU notifiers: UVM_IS_CONFIG_HMM() is false and pageable access stays off */

struct nv_rs_hmm_notifier {
    u64 cookie;
};

int nv_rs_hmm_register_mm(struct mm_struct *mm)
{
    return -EOPNOTSUPP;
}

int nv_rs_hmm_notifier_insert(struct mm_struct *mm, u64 start, u64 length, u64 cookie,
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

int nv_rs_hmm_range_fault(struct nv_rs_hmm_notifier *notifier, u64 start, u64 npages, bool write, u64 *pfns,
                          unsigned long *seq)
{
    return -EOPNOTSUPP;
}

bool nv_rs_hmm_read_retry(struct nv_rs_hmm_notifier *notifier, unsigned long seq)
{
    return true;
}

u64 nv_rs_hmm_dma_map(u32 gpu_id, u64 hmm_pfn, void **dev_out)
{
    return 0;
}

void nv_rs_hmm_dma_unmap(void *dev_ptr, u64 dma)
{
}

bool nv_rs_hmm_pfn_writable(u64 hmm_pfn)
{
    return false;
}

#endif

#if IS_ENABLED(CONFIG_HMM_MIRROR) && IS_ENABLED(CONFIG_MMU_NOTIFIER) && IS_ENABLED(CONFIG_DEVICE_PRIVATE) && \
    !(defined(CONFIG_ARM64) && !defined(DIRECT_MAP_PHYSMEM_END))
/*
 * HMM H4a: the device-private pages of a GPU's video memory (uvm_devmem.c:192-268, 615.71.09). One
 * MEMORY_DEVICE_PRIVATE pagemap per GPU over its allocatable video memory; a GPU page's PFN is
 * (range.start + video offset) >> PAGE_SHIFT. A range a GPU gave back is kept for the next GPU that needs the same
 * size (devmem_reuse_pagemap, uvm_devmem_deinit) and goes at module unload (uvm_devmem_exit, :562-573).
 * UVM_CAN_USE_DEVICE_PRIVATE_MEMREMAP_PAGES() (uvm_linux.h:110-119) is false on arm64 without DIRECT_MAP_PHYSMEM_END.
 */
#include <linux/ioport.h>
#include <linux/memremap.h>

struct nv_rs_hmm_devmem {
    struct list_head link;
    struct dev_pagemap pagemap;
    u64 size;
};

/* the pgmap owner, as stock's &g_uvm_global: migrate_vma's pgmap_owner and the MMU_NOTIFY_MIGRATE filter */
static char nv_rs_hmm_devmem_owner;
static DEFINE_MUTEX(nv_rs_hmm_devmem_mutex);
static LIST_HEAD(nv_rs_hmm_devmem_unused);

/* No device page is handed out before H4b, so none is freed. */
#if defined(NV_RS_PAGEMAP_OPS_HAS_FOLIO_FREE)
static void nv_rs_hmm_devmem_folio_free(struct folio *folio)
{
    WARN_ONCE(1, "nvidia_rs: HMM device page freed before migration exists\n");
}
#else
static void nv_rs_hmm_devmem_page_free(struct page *page)
{
    WARN_ONCE(1, "nvidia_rs: HMM device page freed before migration exists\n");
}
#endif

/* The CPU fault on a device page (stock devmem_fault -> uvm_va_space_cpu_fault_hmm) migrates it back from H4d on. */
static vm_fault_t nv_rs_hmm_devmem_migrate_to_ram(struct vm_fault *vmf)
{
    return VM_FAULT_SIGBUS;
}

static const struct dev_pagemap_ops nv_rs_hmm_devmem_ops = {
#if defined(NV_RS_PAGEMAP_OPS_HAS_FOLIO_FREE)
    .folio_free = nv_rs_hmm_devmem_folio_free,
#else
    .page_free = nv_rs_hmm_devmem_page_free,
#endif
    .migrate_to_ram = nv_rs_hmm_devmem_migrate_to_ram,
};

/* devmem_reuse_pagemap / devmem_alloc_pagemap: a kept range of this size, else a new one. Sleeps; call it without
 * nv_rs_hmm_lock or the UVM and RM API locks. */
int nv_rs_hmm_devmem_get(u64 size, struct nv_rs_hmm_devmem **out)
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
    devmem->size = size;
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

/* uvm_devmem_deinit: the range is kept for reuse. */
void nv_rs_hmm_devmem_put(struct nv_rs_hmm_devmem *devmem)
{
    if (!devmem)
        return;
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

/* uvm_devmem_exit, at module unload: every GPU has given its range back. */
void nv_rs_hmm_devmem_exit(void)
{
    struct nv_rs_hmm_devmem *devmem, *next;

    mutex_lock(&nv_rs_hmm_devmem_mutex);
    list_for_each_entry_safe(devmem, next, &nv_rs_hmm_devmem_unused, link) {
        list_del(&devmem->link);
        memunmap_pages(&devmem->pagemap);
        release_mem_region(devmem->pagemap.range.start, range_len(&devmem->pagemap.range));
        kfree(devmem);
    }
    mutex_unlock(&nv_rs_hmm_devmem_mutex);
}
#else /* no HMM, no device-private pages, or arm64 without DIRECT_MAP_PHYSMEM_END: H4 stays off */
int nv_rs_hmm_devmem_get(u64 size, struct nv_rs_hmm_devmem **out)
{
    return -EOPNOTSUPP;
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

void nv_rs_hmm_devmem_exit(void)
{
}
#endif
