// SPDX-License-Identifier: MIT
/* Character-device adapter for /dev/nvidia-rs-uvm. User memory is copied here;
 * all UVM ioctl and VA-space rules live in Rust (src/nvidia/src/uvm). */
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/dma-mapping.h>
#include <linux/file.h>
#include <linux/fs.h>
#include <linux/miscdevice.h>
#include <linux/version.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/sched/mm.h>
#include <linux/spinlock.h>
#include <linux/wait.h>
#include <linux/slab.h>
#include <linux/swiotlb.h>
#include <linux/sysfs.h>
#include <linux/uaccess.h>
#include <linux/vmalloc.h>
#include <linux/workqueue.h>
#ifdef CONFIG_COMPAT
#include <linux/compat.h>
#endif
#include "gpu_bridge.h"
#include "gpu_owner.h"
#include "dmabuf_p2p.h"
#include "rmapi_node.h"
#include "uvm_node.h"
#include "hmm_adapter.h"

#define NV_RS_UVM_MAP_EXTERNAL_ALLOCATION 0x21
struct nv_rs_external_map_diagnostic {
    const char *stage;
    s32 gpu_minor;
    u64 mapped_bytes;
};

#define NV_RS_UVM_INITIALIZE 0x30000001
#define NV_RS_UVM_MM_INITIALIZE 0x4b
#define NV_RS_UVM_MIGRATE 0x33

extern size_t nv_rs_uvm_file_size(void);
extern void nv_rs_uvm_set_module_config(u32 bits);
extern size_t nv_rs_uvm_file_align(void);
extern int nv_rs_uvm_file_init(void *file);
extern int nv_rs_uvm_route_size(u32 command, size_t *size);
extern int nv_rs_uvm_route_status_offset(u32 command, size_t *offset);
extern int nv_rs_uvm_file_route_size(const void *file, u32 command, size_t *size);
extern int nv_rs_uvm_file_route_status_offset(const void *file, u32 command, size_t *offset);
extern int nv_rs_uvm_file_ioctl(void *file, u32 command, u8 *block, size_t length,
                                bool mm_same, void *mm_other, bool mm_live,
                                struct nv_rs_external_map_diagnostic *diagnostic);
extern bool nv_rs_uvm_file_mm_enabled(void *file);
extern bool nv_rs_uvm_file_pageable_access(void *file);
extern bool nv_rs_uvm_file_is_mm(void *file);
extern void nv_rs_uvm_file_mm_shutdown(void *file);
extern int nv_rs_uvm_file_mmap(void *file, void *vma, u64 start, u64 end,
                               u64 offset, bool shared_rw, bool same_mm);
extern void nv_rs_uvm_file_vma_closed(void *file, u64 start);
extern void nv_rs_uvm_file_release(void *file);
extern bool nv_rs_uvm_fault_deferred_get(u32 index, void **file, u32 *gpu_id, u64 *va, bool *write);
/* nv_rs_uvm::HmmPteSlot: where a GPU PTE of an HMM page is, in a table of the tree (gpu_id, root_phys) */
struct nv_rs_hmm_pte_slot {
    void *dev;
    void *cpu;
    u64 dma;
    u32 offset;
    bool coherent;
    u64 root_phys;
};
extern bool nv_rs_uvm_fault_deferred_map(u32 index, u64 dma, bool writable,
                                         struct nv_rs_hmm_pte_slot *slot);
extern bool nv_rs_uvm_fault_deferred_map_video(u32 index, u64 offset, bool writable,
                                               struct nv_rs_hmm_pte_slot *slot);
extern u64 nv_rs_uvm_hmm_vram_bytes(u32 gpu_id);
extern bool nv_rs_uvm_hmm_tlb_invalidate(u32 gpu_id);
extern void nv_rs_uvm_fault_deferred_prepare(u32 index);
extern u32 nv_rs_uvm_fault_deferred_complete(u32 *replays, u32 *cancelled_gpu_id,
                                             u64 *cancelled_inst_ptr, u64 *cancelled_va);
extern void nv_rs_uvm_node_cleanup(void);
extern void nv_rs_uvm_retire_gpu_page_trees(struct device *dev);
extern bool nv_rs_uvm_drain_deferred_frees(void);
extern u32 nv_rs_uvm_service_replayable_faults(u32 *pages_mapped_out, u32 *replays_out,
                                               u32 *cancelled_gpu_id_out,
                                               u64 *cancelled_inst_ptr_out,
                                               u64 *cancelled_va_out);

static DEFINE_MUTEX(nv_rs_uvm_lock);
/* rmapi_node.c's lock, taken BEFORE nv_rs_uvm_lock where GPU state changes: UVM calls reach the RM objects of a GPU
 * run by GSP-RM (src/nvidia/kernel/gsp_route.rs) and GSP-RM's RPC channel, which the RM API node uses under its lock.
 * The RM API node pins user pages under its lock (nv_rs_rmapi_os_lock_user_pages: rmapi -> mmap_lock), and the kernel
 * calls our .mmap / vm_ops->close under mmap_lock (mmap_lock -> uvm), so taking the UVM lock first and then the RM API
 * lock (uvm -> rmapi) closes a cycle that lockdep reports and that deadlocks a multi-threaded CUDA process. Order:
 * rmapi, then uvm; the fault worker trylocks both in that order too. */
void nv_rs_rmapi_node_lock(void);
int nv_rs_rmapi_node_trylock(void);
void nv_rs_rmapi_node_unlock(void);

bool nv_rs_uvm_drain_deferred_work(void);
extern void nv_rs_uvm_queue_backing_reclaim(bool retry);

bool nv_rs_uvm_drain_deferred_work(void)
{
    bool pending;

    nv_rs_rmapi_node_lock();
    mutex_lock(&nv_rs_uvm_lock);
    pending = nv_rs_uvm_drain_deferred_frees();
    mutex_unlock(&nv_rs_uvm_lock);
    nv_rs_rmapi_node_unlock();
    return pending;
}

static void nv_rs_uvm_drain_work_fn(struct work_struct *work)
{
    (void)work;
    if (nv_rs_uvm_drain_deferred_work())
        nv_rs_uvm_queue_backing_reclaim(true);
}

static DECLARE_WORK(nv_rs_uvm_drain_work, nv_rs_uvm_drain_work_fn);

void nv_rs_uvm_schedule_deferred_drain(void)
{
    schedule_work(&nv_rs_uvm_drain_work);
}
static atomic_t nv_rs_uvm_fault_poll_active = ATOMIC_INIT(0);
static void nv_rs_uvm_fault_work_fn(struct work_struct *work);
/* HMM H3b: faults on pageable addresses the fault service deferred (below the handle) */
static u32 nv_rs_uvm_deferred_collect(void);
static void nv_rs_uvm_deferred_pass(u32 count);
static DECLARE_DELAYED_WORK(nv_rs_uvm_fault_work, nv_rs_uvm_fault_work_fn);
static const struct file_operations nv_rs_uvm_fops;

/* Zeroed 4 KiB sysmem page helpers for the 5-level GPU page-table tree
 * (streaming-mapped under the widened DMA mask) and UVM semaphore pools,
 * plus 16 KiB coherent contiguous ring for GV100 replayable faults. */
void *nv_rs_uvm_dev_get(u32 gpu_id);
void nv_rs_uvm_dev_put(void *dev_ptr);
int nv_rs_uvm_alloc_pt_page_for_dev(void *dev_ptr, u64 *dma_out, void **cpu_out,
                                    bool *coherent_out);
void nv_rs_uvm_free_pt_page_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                                    bool coherent);
int nv_rs_uvm_alloc_pt_page(u64 *phys_out, void **cpu_out);
void nv_rs_uvm_free_pt_page(void *cpu_ptr);
int nv_rs_uvm_alloc_fault_ring(u32 gpu_id, u64 *dma_out, void **cpu_out,
                               void **dev_out, u32 *entries_out);
void nv_rs_uvm_free_fault_ring(void *dev_ptr, void *cpu_ptr, u64 dma_addr);
u64 nv_rs_uvm_cpu_to_phys(void *cpu_ptr);
u64 nv_rs_uvm_cpu_to_dma(u32 gpu_id, void *cpu_ptr);
void nv_rs_uvm_fault_poll_start(void);
void nv_rs_uvm_fault_poll_stop(void);
void nv_rs_uvm_write64_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                               bool coherent, u32 offset, u64 val);
void nv_rs_uvm_write64_batch_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                                     bool coherent, u32 first_offset,
                                     const u64 *vals, u32 count);
void nv_rs_uvm_zero64_batch_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                                    bool coherent, u32 first_offset, u32 count);
void nv_rs_uvm_write32(void *cpu_ptr, u32 offset, u32 val);
int nv_rs_uvm_insert_page(void *vma_ptr, u64 addr, void *cpu_ptr);
void *nv_rs_uvm_kvzalloc(size_t size);
void nv_rs_uvm_kvfree(void *ptr);
void nv_rs_uvm_cond_resched(void);

/* The RC recovery and Xid 31 of the channel of a cancelled fault; the caller holds the RM API node lock. */
static void nv_rs_uvm_fault_cancelled(u32 gpu_id, u64 inst_ptr, u64 va)
{
    extern u32 nv_rs_rmapi_rc_recover_fault(u32 gpu_id, u64 inst_ptr, u32 xid_code,
                                            u32 *ch_out, u32 *tsg_out, u32 *diag_out);
    u32 chid = 0, tsg_id = 0, diag[3] = {0, 0, 0}, notified;

    notified = nv_rs_rmapi_rc_recover_fault(gpu_id, inst_ptr, 31, &chid, &tsg_id, diag);
    pr_err("NVRM: Xid (PCI:%04x:%02x:%02x.0): 31, pid=%d, name=%s, Channel %08x, TSG %u, FaultVA 0x%llx (inst=0x%llx notified=%u gr_st=0x%x ctx=0x%x eng=0x%x)\n",
           (gpu_id >> 16) & 0xffffu, (gpu_id >> 8) & 0xffu, gpu_id & 0xffu,
           task_pid_nr(current), current->comm, chid, tsg_id, (unsigned long long)va,
           (unsigned long long)inst_ptr, notified, diag[0], diag[1], diag[2]);
}

/* One batch: fetched and serviced under the locks, its pageable faults then without them. Whether the batch had
 * faults (fetched any, or deferred some); false also when a lock was busy. */
static bool nv_rs_uvm_fault_service_batch(void)
{
    u32 mapped = 0;
    u32 replays = 0;
    u32 raw = 0;
    u32 deferred = 0;
    u32 cancelled_gpu_id = 0;
    u64 cancelled_inst_ptr = 0;
    u64 cancelled_va = 0;

    /* only tried: the RM API side may stop this worker while it holds the lock (same order as elsewhere) */
    if (nv_rs_rmapi_node_trylock()) {
        if (mutex_trylock(&nv_rs_uvm_lock)) {
            raw = nv_rs_uvm_service_replayable_faults(&mapped, &replays,
                                                      &cancelled_gpu_id,
                                                      &cancelled_inst_ptr,
                                                      &cancelled_va);
            deferred = nv_rs_uvm_deferred_collect();
            mutex_unlock(&nv_rs_uvm_lock);
        }
        if (cancelled_inst_ptr != 0)
            nv_rs_uvm_fault_cancelled(cancelled_gpu_id, cancelled_inst_ptr, cancelled_va);
        nv_rs_rmapi_node_unlock();
        if (raw > 0) {
            pr_info_ratelimited("nvidia_rs: UVM replayable fault batch serviced: raw=%u mapped=%u replays=%u\n",
                    raw, mapped, replays);
        }
    }
    if (deferred)
        nv_rs_uvm_deferred_pass(deferred);
    return raw > 0 || deferred > 0;
}

/* uvm_parent_gpu_service_replayable_faults ([OGKM 615] uvm_gpu_replayable_faults.c:2900-3020) services batches until
 * the buffer is empty, at most uvm_perf_fault_max_batches_per_service (20, :103-108) per run of the bottom half. Here
 * the run is the poll worker's: with the limit reached it runs again at once, otherwise after a jiffy. */
#define NV_RS_UVM_FAULT_BATCHES_PER_SERVICE 20

static void nv_rs_uvm_fault_work_fn(struct work_struct *work)
{
    unsigned long delay = 1;
    u32 batches;

    (void)work;
    for (batches = 0; batches < NV_RS_UVM_FAULT_BATCHES_PER_SERVICE; batches++) {
        if (!atomic_read(&nv_rs_uvm_fault_poll_active))
            return;
        if (!nv_rs_uvm_fault_service_batch())
            break;
    }
    if (batches == NV_RS_UVM_FAULT_BATCHES_PER_SERVICE)
        delay = 0;
    if (atomic_read(&nv_rs_uvm_fault_poll_active))
        queue_delayed_work(system_unbound_wq, &nv_rs_uvm_fault_work, delay);
}

void nv_rs_uvm_fault_poll_start(void)
{
    atomic_set(&nv_rs_uvm_fault_poll_active, 1);
    queue_delayed_work(system_unbound_wq, &nv_rs_uvm_fault_work, 1);
}

void nv_rs_uvm_fault_poll_stop(void)
{
    atomic_set(&nv_rs_uvm_fault_poll_active, 0);
    cancel_delayed_work_sync(&nv_rs_uvm_fault_work);
}

/* Mirrors `UvmCpuDmaRecord` in `src/nvidia/src/rmapi/alloc_registry.rs`. */
struct nv_rs_uvm_cpu_dma_record {
    void *cpu_ptr;
    struct page *page;
    u32 gpu_id;
    struct device *dev;
    u64 dma;
};

extern bool nv_rs_uvm_dma_find(void *cpu_ptr, u32 gpu_id, u64 *dma_out);
extern int nv_rs_uvm_dma_insert(void *cpu_ptr, struct page *page, u32 gpu_id,
                                struct device *dev, u64 dma, u64 *existing_dma_out);
extern bool nv_rs_uvm_dma_pop_cpu(void *cpu_ptr, struct nv_rs_uvm_cpu_dma_record *out);
extern u32 nv_rs_uvm_dma_detach_dev(struct device *dev);
extern bool nv_rs_uvm_dma_pop_detached(u32 *head, struct nv_rs_uvm_cpu_dma_record *out);
extern u32 nv_rs_uvm_dma_pop_batch(struct nv_rs_uvm_cpu_dma_record *out, u32 capacity);
extern void nv_rs_uvm_dma_release_storage(void);

/* Leaf mutex serializing Rust's `UvmCpuDmaLedger` (never acquires uvm or rmapi locks). */
static DEFINE_MUTEX(nv_rs_uvm_cpu_dma_lock);

void *nv_rs_uvm_dev_get(u32 gpu_id)
{
    struct device *dev = nv_rs_rmapi_gpu_device_get(gpu_id);
    if (dev)
        nv_rs_rmapi_gpu_negotiate_dma(gpu_id, nv_rs_rmapi_gpu_dma_bits(gpu_id));
    return dev;
}

void nv_rs_uvm_dev_put(void *dev_ptr)
{
    if (dev_ptr)
        put_device(dev_ptr);
}

int nv_rs_uvm_alloc_pt_page_for_dev(void *dev_ptr, u64 *dma_out, void **cpu_out,
                                    bool *coherent_out)
{
    struct device *dev = dev_ptr;
    struct page *page;
    dma_addr_t dma = 0;
    void *cpu;

    if (!dma_out || !cpu_out || !coherent_out)
        return -EINVAL;
    *coherent_out = false;
    if (dev) {
        u64 mask = dma_get_mask(dev);
        u64 limit = dev->bus_dma_limit ? min(mask, dev->bus_dma_limit) : mask;

        /* Prefer normal-memory streaming DMA under the widened DMA mask rather
         * than dma_alloc_coherent(). Probe keeps coherent_dma_mask at 32 bits
         * for 32-bit DMA leases, so coherent page-table pages pull from
         * ZONE_DMA32 and exhaust it under large multi-GPU cudaHostRegister
         * mappings. Skip streaming DMA whenever swiotlb could bounce the page
         * (swiotlb=force, confidential computing, or a page above the device's
         * direct DMA limit), because dma_sync_single_for_device() copies into
         * a bounce buffer with memcpy (which is not guaranteed atomic for 8B
         * GPU PTE/PDE updates) and fall back to dma_alloc_coherent() instead. */
        if (!is_swiotlb_force_bounce(dev) && limit > DMA_BIT_MASK(32)) {
            page = alloc_page(GFP_KERNEL | __GFP_ZERO);
            if (!page)
                return -ENOMEM;
            if ((u64)PFN_PHYS(page_to_pfn(page)) + PAGE_SIZE - 1 <= limit) {
                dma = dma_map_page(dev, page, 0, PAGE_SIZE, DMA_TO_DEVICE);
                if (!dma_mapping_error(dev, dma)) {
                    *dma_out = (u64)dma;
                    *cpu_out = page_address(page);
                    *coherent_out = false;
                    return 0;
                }
            }
            __free_page(page);
        }

        cpu = dma_alloc_coherent(dev, PAGE_SIZE, &dma, GFP_KERNEL);
        if (!cpu)
            return -ENOMEM;
        memset(cpu, 0, PAGE_SIZE);
        *dma_out = (u64)dma;
        *cpu_out = cpu;
        *coherent_out = true;
        return 0;
    }
    return nv_rs_uvm_alloc_pt_page(dma_out, cpu_out);
}

void nv_rs_uvm_free_pt_page_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                                    bool coherent)
{
    struct device *dev = dev_ptr;
    if (!cpu_ptr)
        return;
    if (dev) {
        if (coherent) {
            dma_free_coherent(dev, PAGE_SIZE, cpu_ptr, (dma_addr_t)dma_addr);
        } else {
            dma_unmap_page(dev, (dma_addr_t)dma_addr, PAGE_SIZE, DMA_TO_DEVICE);
            __free_page(virt_to_page(cpu_ptr));
        }
    } else {
        free_page((unsigned long)cpu_ptr);
    }
}

int nv_rs_uvm_alloc_fault_ring(u32 gpu_id, u64 *dma_out, void **cpu_out,
                               void **dev_out, u32 *entries_out)
{
    struct device *dev;
    dma_addr_t dma = 0;
    void *cpu;
    struct page *p;

    if (!dma_out || !cpu_out || !dev_out || !entries_out)
        return -EINVAL;
    dev = nv_rs_uvm_dev_get(gpu_id);
    if (dev) {
        cpu = dma_alloc_coherent(dev, 4 * PAGE_SIZE, &dma, GFP_KERNEL);
        if (!cpu) {
            put_device(dev);
            return -ENOMEM;
        }
        memset(cpu, 0, 4 * PAGE_SIZE);
        *dma_out = (u64)dma;
        *cpu_out = cpu;
        *dev_out = dev;
        *entries_out = (4 * PAGE_SIZE) / 32;
        return 0;
    }
    /* Order 2 = 4 pages = 16 KiB = 512 x 32-byte NVC369_BUF_ENTRY slots. */
    p = alloc_pages(GFP_KERNEL | __GFP_ZERO, 2);
    if (!p)
        return -ENOMEM;
    *dma_out = (u64)PFN_PHYS(page_to_pfn(p));
    *cpu_out = page_address(p);
    *dev_out = NULL;
    *entries_out = (4 * PAGE_SIZE) / 32;
    return 0;
}

void nv_rs_uvm_free_fault_ring(void *dev_ptr, void *cpu_ptr, u64 dma_addr)
{
    struct device *dev = dev_ptr;
    if (!cpu_ptr) {
        if (dev)
            put_device(dev);
        return;
    }
    if (dev) {
        dma_free_coherent(dev, 4 * PAGE_SIZE, cpu_ptr, (dma_addr_t)dma_addr);
        put_device(dev);
    } else {
        __free_pages(virt_to_page(cpu_ptr), 2);
    }
}

/* A fault buffer that GSP-RM writes (src/nvidia/kernel/ga10x_faults.rs): the replayable buffer (at most the 256 pages
 * of NV2080_CTRL_INTERNAL_GMMU_FAULT_BUFFER_MAX_PAGES), or the non-replayable client shadow buffer and its queue (at
 * most the 3000 pages of NV2080_CTRL_INTERNAL_GMMU_CLIENT_SHADOW_FAULT_BUFFER_MAX_PAGES; AD102 asks for 0x221000
 * bytes). `bytes` of zeroed coherent system memory, which is where 615.71.09 CPU-RM puts them
 * (kgmmuFaultBufferGetAddressSpace: ADDR_SYSMEM, cached). Contiguous, so page i is at dma + i * 4 KiB; a size the page
 * allocator cannot give in one piece fails with -ENOMEM and the caller goes on without that buffer. */
int nv_rs_uvm_alloc_fault_buffer(u32 gpu_id, u32 bytes, u64 *dma_out, void **cpu_out,
                                 void **dev_out);
int nv_rs_uvm_alloc_fault_buffer(u32 gpu_id, u32 bytes, u64 *dma_out, void **cpu_out,
                                 void **dev_out)
{
    struct device *dev;
    dma_addr_t dma = 0;
    size_t len = PAGE_ALIGN((size_t)bytes);
    void *cpu;

    if (!dma_out || !cpu_out || !dev_out || bytes == 0 || bytes > 3000u * 4096u)
        return -EINVAL;
    dev = nv_rs_uvm_dev_get(gpu_id);
    if (!dev)
        return -ENODEV;
    cpu = dma_alloc_coherent(dev, len, &dma, GFP_KERNEL);
    if (!cpu) {
        put_device(dev);
        return -ENOMEM;
    }
    memset(cpu, 0, len);
    *dma_out = (u64)dma;
    *cpu_out = cpu;
    *dev_out = dev;
    return 0;
}

void nv_rs_uvm_free_fault_buffer(void *dev_ptr, void *cpu_ptr, u64 dma_addr, u32 bytes);
void nv_rs_uvm_free_fault_buffer(void *dev_ptr, void *cpu_ptr, u64 dma_addr, u32 bytes)
{
    struct device *dev = dev_ptr;

    if (dev && cpu_ptr)
        dma_free_coherent(dev, PAGE_ALIGN((size_t)bytes), cpu_ptr, (dma_addr_t)dma_addr);
    if (dev)
        put_device(dev);
}

u64 nv_rs_uvm_cpu_to_phys(void *cpu_ptr)
{
    if (!cpu_ptr)
        return 0;
    return (u64)PFN_PHYS(page_to_pfn(virt_to_page(cpu_ptr)));
}

u64 nv_rs_uvm_cpu_to_dma(u32 gpu_id, void *cpu_ptr)
{
    struct device *dev;
    struct page *page;
    dma_addr_t dma;
    u64 existing = 0;
    int rc;

    if (!cpu_ptr)
        return 0;

    mutex_lock(&nv_rs_uvm_cpu_dma_lock);
    if (nv_rs_uvm_dma_find(cpu_ptr, gpu_id, &existing)) {
        mutex_unlock(&nv_rs_uvm_cpu_dma_lock);
        return existing;
    }
    mutex_unlock(&nv_rs_uvm_cpu_dma_lock);

    page = virt_to_page(cpu_ptr);
    dev = nv_rs_uvm_dev_get(gpu_id);
    if (!dev)
        return (u64)PFN_PHYS(page_to_pfn(page));
    /* Hold a page reference across the lifetime of the DMA mapping so concurrent
     * page release cannot reuse the page before dma_unmap_page() completes. */
    get_page(page);
    dma = dma_map_page(dev, page, 0, PAGE_SIZE, DMA_BIDIRECTIONAL);
    if (dma_mapping_error(dev, dma)) {
        put_page(page);
        put_device(dev);
        return 0;
    }

    mutex_lock(&nv_rs_uvm_cpu_dma_lock);
    rc = nv_rs_uvm_dma_insert(cpu_ptr, page, gpu_id, dev, (u64)dma, &existing);
    mutex_unlock(&nv_rs_uvm_cpu_dma_lock);
    if (rc == 0)
        return (u64)dma;

    dma_unmap_page(dev, dma, PAGE_SIZE, DMA_BIDIRECTIONAL);
    put_page(page);
    put_device(dev);
    return rc == 1 ? existing : 0;
}

static void nv_rs_uvm_unmap_cpu_dma(void *cpu_ptr)
{
    struct nv_rs_uvm_cpu_dma_record rec;

    if (!cpu_ptr)
        return;
    for (;;) {
        bool found;

        mutex_lock(&nv_rs_uvm_cpu_dma_lock);
        found = nv_rs_uvm_dma_pop_cpu(cpu_ptr, &rec);
        mutex_unlock(&nv_rs_uvm_cpu_dma_lock);
        if (!found)
            break;
        dma_unmap_page(rec.dev, (dma_addr_t)rec.dma, PAGE_SIZE, DMA_BIDIRECTIONAL);
        put_page(rec.page);
        put_device(rec.dev);
    }
}

void nv_rs_uvm_unmap_gpu_dev(struct device *dev)
{
    struct nv_rs_uvm_cpu_dma_record rec;
    u32 dead_head;

    if (!dev)
        return;
    mutex_lock(&nv_rs_uvm_cpu_dma_lock);
    dead_head = nv_rs_uvm_dma_detach_dev(dev);
    mutex_unlock(&nv_rs_uvm_cpu_dma_lock);
    while (dead_head) {
        bool found;

        mutex_lock(&nv_rs_uvm_cpu_dma_lock);
        found = nv_rs_uvm_dma_pop_detached(&dead_head, &rec);
        mutex_unlock(&nv_rs_uvm_cpu_dma_lock);
        if (!found)
            break;
        dma_unmap_page(rec.dev, (dma_addr_t)rec.dma, PAGE_SIZE, DMA_BIDIRECTIONAL);
        put_page(rec.page);
        put_device(rec.dev);
    }
}

void nv_rs_uvm_retire_pci_dma(struct device *dev)
{
    mutex_lock(&nv_rs_uvm_lock);
    nv_rs_uvm_retire_gpu_page_trees(dev);
    nv_rs_uvm_unmap_gpu_dev(dev);
    mutex_unlock(&nv_rs_uvm_lock);
}

void nv_rs_uvm_write32(void *cpu_ptr, u32 offset, u32 val)
{
    if (cpu_ptr && offset <= PAGE_SIZE - sizeof(u32)) {
        smp_wmb();
        WRITE_ONCE(*(u32 *)((u8 *)cpu_ptr + offset), val);
    }
}

void *nv_rs_uvm_kvzalloc(size_t size)
{
    return kvzalloc(size, GFP_KERNEL);
}

void nv_rs_uvm_kvfree(void *ptr)
{
    kvfree(ptr);
}

void nv_rs_uvm_cond_resched(void)
{
    cond_resched();
}

int nv_rs_uvm_alloc_pt_page(u64 *phys_out, void **cpu_out)
{
    struct page *p;
    if (!phys_out || !cpu_out)
        return -EINVAL;
    p = alloc_page(GFP_KERNEL | __GFP_ZERO);
    if (!p)
        return -ENOMEM;
    *phys_out = (u64)PFN_PHYS(page_to_pfn(p));
    *cpu_out = page_address(p);
    return 0;
}

void nv_rs_uvm_free_pt_page(void *cpu_ptr)
{
    if (!cpu_ptr)
        return;
    nv_rs_uvm_unmap_cpu_dma(cpu_ptr);
    free_page((unsigned long)cpu_ptr);
}

void nv_rs_uvm_write64_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                               bool coherent, u32 offset, u64 val)
{
    struct device *dev = dev_ptr;

    if (!cpu_ptr || offset > PAGE_SIZE - sizeof(u64))
        return;
    if (dev && !coherent)
        dma_sync_single_for_cpu(dev, (dma_addr_t)(dma_addr + offset),
                                sizeof(u64), DMA_TO_DEVICE);
    smp_wmb();
    WRITE_ONCE(*(u64 *)((u8 *)cpu_ptr + offset), val);
    if (dev && !coherent)
        dma_sync_single_for_device(dev, (dma_addr_t)(dma_addr + offset),
                                   sizeof(u64), DMA_TO_DEVICE);
}

static void nv_rs_uvm_store64_batch_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                                            bool coherent, u32 first_offset,
                                            const u64 *vals, u32 count)
{
    struct device *dev = dev_ptr;
    size_t bytes;
    u64 *dst;
    u32 i;

    if (!cpu_ptr || count == 0 || count > PAGE_SIZE / sizeof(u64))
        return;
    bytes = (size_t)count * sizeof(u64);
    if (first_offset > PAGE_SIZE - bytes || (first_offset & (sizeof(u64) - 1)) != 0)
        return;
    if (dev && !coherent)
        dma_sync_single_for_cpu(dev, (dma_addr_t)(dma_addr + first_offset),
                                bytes, DMA_TO_DEVICE);
    smp_wmb();
    dst = (u64 *)((u8 *)cpu_ptr + first_offset);
    if (vals) {
        for (i = 0; i < count; i++)
            WRITE_ONCE(dst[i], vals[i]);
    } else {
        for (i = 0; i < count; i++)
            WRITE_ONCE(dst[i], 0);
    }
    smp_wmb();
    if (dev && !coherent)
        dma_sync_single_for_device(dev, (dma_addr_t)(dma_addr + first_offset),
                                   bytes, DMA_TO_DEVICE);
}

void nv_rs_uvm_write64_batch_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                                     bool coherent, u32 first_offset,
                                     const u64 *vals, u32 count)
{
    if (!vals)
        return;
    nv_rs_uvm_store64_batch_for_dev(dev_ptr, cpu_ptr, dma_addr, coherent,
                                    first_offset, vals, count);
}

void nv_rs_uvm_zero64_batch_for_dev(void *dev_ptr, void *cpu_ptr, u64 dma_addr,
                                    bool coherent, u32 first_offset, u32 count)
{
    nv_rs_uvm_store64_batch_for_dev(dev_ptr, cpu_ptr, dma_addr, coherent,
                                    first_offset, NULL, count);
}

int nv_rs_uvm_insert_page(void *vma_ptr, u64 addr, void *cpu_ptr)
{
    struct vm_area_struct *vma = vma_ptr;
    struct page *page;
    if (!vma || !cpu_ptr)
        return -EINVAL;
#ifdef CONFIG_X86
    /* Pre-set hardware _PAGE_DIRTY on writable anonymous UVM CPU PTEs (safe: _PAGE_RW is set
     * so x86 pfn_pte shadow-stack checks pass, and alloc_page() has mapping == NULL) to avoid
     * hardware dirty-bit RMW PTE walks on first CPU write to each 4 KiB page. */
    {
        pgprot_t cur_prot = READ_ONCE(vma->vm_page_prot);
        if ((vma->vm_flags & VM_WRITE) &&
            (pgprot_val(cur_prot) & _PAGE_RW) &&
            !(pgprot_val(cur_prot) & _PAGE_DIRTY))
            WRITE_ONCE(vma->vm_page_prot,
                       __pgprot(pgprot_val(cur_prot) | _PAGE_DIRTY));
    }
#endif
    page = virt_to_page(cpu_ptr);
    return vm_insert_page(vma, (unsigned long)addr, page);
}

/*
 * The VA space's mm (HMM H2, 615 uvm_va_space_mm.c / uvm.c), for a VA space with an mm association
 * (nv_rs_uvm_file_mm_enabled):
 * - UVM_INITIALIZE keeps the creating mm in the VA-space file's handle with a reference on the structure (mmgrab,
 *   uvm_va_space_mm_register);
 * - UVM_MM_INITIALIZE on a second file takes a user reference on it (mmget_not_zero) and holds the VA-space file
 *   (fget), so that file outlives it;
 * - closing that mm file shuts the VA space down (nv_rs_uvm_file_mm_shutdown), then drops the structure
 *   reference, the user reference and the file (uvm_release_mm: mmdrop in uvm_va_space_mm_unregister, mmput,
 *   fput), with no lock held: mmput can tear the mm down, and that closes this module's VMAs;
 * - a VA-space file closed without an mm file drops the structure reference (uvm_va_space_destroy for
 *   UVM_VA_SPACE_MM_STATE_UNINITIALIZED).
 * mm and mm_uvm_file change under nv_rs_uvm_lock.
 *
 * HMM H3a: other users of the mm (the pageable-fault service, H3b) retain it with nv_rs_uvm_mm_retain while it is
 * bound (uvm_va_space_mm_retain, uvm_va_space_mm.c:241-268) and release it with nv_rs_uvm_mm_release; closing the mm
 * file stops new retainers, then waits for the last one before the mm goes (uvm_va_space_mm_shutdown's
 * last_retainer_wait_queue, :424-426). mm_alive and mm_retained change under mm_lock.
 */
struct nv_rs_uvm_handle {
    void *state;
    /* VA-space file: the mm UVM_INITIALIZE grabbed; NULL once its mm file released it */
    struct mm_struct *mm;
    /* mm file: the VA-space file it holds */
    struct file *mm_uvm_file;
    /* VA-space file: the mm is bound (UVM_VA_SPACE_MM_STATE_ALIVE) and how many hold it */
    spinlock_t mm_lock;
    bool mm_alive;
    unsigned int mm_retained;
    wait_queue_head_t mm_wait;
    /* VA-space file: __mmu_notifier_register succeeded on the mm (pageable access only) */
    bool mm_notifier;
    /* on nv_rs_uvm_handles, under nv_rs_uvm_lock: the fault worker finds the file of a deferred fault */
    struct list_head link;
    /* VA-space file: the HMM blocks of its mm; only the fault worker adds one, while it retains the
     * mm, and they go once the mm file's release saw the last retainer leave */
    struct list_head hmm_blocks;
};

static LIST_HEAD(nv_rs_uvm_handles);

struct mm_struct *nv_rs_uvm_mm_retain(struct nv_rs_uvm_handle *va)
{
    struct mm_struct *mm = NULL;

    if (!va)
        return NULL;
    spin_lock(&va->mm_lock);
    if (va->mm_alive && va->mm) {
        va->mm_retained++;
        mm = va->mm;
    }
    spin_unlock(&va->mm_lock);
    return mm;
}

void nv_rs_uvm_mm_release(struct nv_rs_uvm_handle *va)
{
    bool wake;

    if (!va)
        return;
    spin_lock(&va->mm_lock);
    if (!WARN_ON(va->mm_retained == 0))
        va->mm_retained--;
    wake = va->mm_retained == 0 && !va->mm_alive;
    spin_unlock(&va->mm_lock);
    if (wake)
        wake_up(&va->mm_wait);
}

static bool nv_rs_uvm_mm_unretained(struct nv_rs_uvm_handle *va)
{
    bool none;

    spin_lock(&va->mm_lock);
    none = va->mm_retained == 0;
    spin_unlock(&va->mm_lock);
    return none;
}

bool nv_rs_uvm_vma_is_managed(struct vm_area_struct *vma)
{
    return vma && vma->vm_file && vma->vm_file->f_op == &nv_rs_uvm_fops;
}

#define NV_RS_HMM_BLOCK_SIZE (2ull << 20)
#define NV_RS_HMM_BLOCK_PAGES (NV_RS_HMM_BLOCK_SIZE >> PAGE_SHIFT)

/* A uvm_va_block_t of an HMM range (uvm_hmm.c:603 hmm_va_block_find_create) for one GPU: at most
 * the 2 MiB-aligned block around the fault, clipped to its VMA and to the blocks around it, with the
 * MMU interval notifier over it and the pages the GPU maps (H3b maps them where the CPU has them). */
struct nv_rs_hmm_block {
    struct list_head link;
    u64 start;
    u64 end;
    u32 gpu_id;
    struct nv_rs_hmm_notifier *notifier;
    /* the device every dma below is mapped for, NULL until the first */
    void *dev;
    /* the page tree the PTEs below are in (its root), 0 when none: set by the first mapping, cleared when
     * the tree goes (nv_rs_uvm_hmm_tree_gone) */
    u64 root_phys;
    /* indexed by the page's place in its 2 MiB-aligned block: the hmm pfn, its dma address and its GPU PTE */
    u64 pfn[NV_RS_HMM_BLOCK_PAGES];
    u64 dma[NV_RS_HMM_BLOCK_PAGES];
    struct nv_rs_hmm_pte_slot pte[NV_RS_HMM_BLOCK_PAGES];
};

/* Drops the pages of [first, last] of the block: DMA unmapped, PTE records forgotten. Their GPU PTEs are
 * gone (invalidated) or their tree is (tree_gone, release). */
static void nv_rs_uvm_hmm_block_drop(struct nv_rs_hmm_block *block, u64 first, u64 last)
{
    u64 i;

    for (i = first; i <= last; i++) {
        if (block->dma[i])
            nv_rs_hmm_dma_unmap(block->dev, block->dma[i]);
        block->dma[i] = 0;
        block->pfn[i] = 0;
        memset(&block->pte[i], 0, sizeof(block->pte[i]));
    }
}

/* hmm_invalidate's GPU side (uvm_hmm.c:416-517), nv_rs_hmm_lock held: the block's PTEs in [start, end) are
 * cleared, the GPU's TLB is invalidated and waited for (uvm_tracker_wait), then the pages' DMA mappings go
 * (uvm_va_block_remove_cpu_chunks). Called from hmm_adapter.c's notifier callback. */
void nv_rs_uvm_hmm_invalidate(u64 cookie, u64 start, u64 end)
{
    struct nv_rs_hmm_block *block = (struct nv_rs_hmm_block *)(uintptr_t)cookie;
    u64 base, first, last, i;
    bool cleared = false;

    if (!block)
        return;
    start = max(start, block->start);
    end = min(end, block->end);
    if (start >= end)
        return;
    base = block->start & ~(NV_RS_HMM_BLOCK_SIZE - 1);
    first = (start - base) >> PAGE_SHIFT;
    last = ((end - 1) - base) >> PAGE_SHIFT;
    for (i = first; i <= last; i++) {
        struct nv_rs_hmm_pte_slot *pte = &block->pte[i];

        if (!block->dma[i] || !pte->cpu)
            continue;
        nv_rs_uvm_write64_for_dev(pte->dev, pte->cpu, pte->dma, pte->coherent, pte->offset, 0);
        cleared = true;
    }
    if (cleared && !nv_rs_uvm_hmm_tlb_invalidate(block->gpu_id))
        pr_err("nvidia_rs: HMM invalidation: GPU %08x TLB invalidate did not complete\n", block->gpu_id);
    nv_rs_uvm_hmm_block_drop(block, first, last);
}

/* A page tree goes (SysmemPageTree::destroy, nv_rs_uvm_lock held): the blocks forget the PTEs they keep in
 * its tables and let their pages' DMA mappings go, as nothing on the GPU maps them any more. */
void nv_rs_uvm_hmm_tree_gone(u32 gpu_id, u64 root_phys)
{
    struct nv_rs_uvm_handle *handle;
    struct nv_rs_hmm_block *block;

    nv_rs_hmm_lock();
    list_for_each_entry(handle, &nv_rs_uvm_handles, link) {
        list_for_each_entry(block, &handle->hmm_blocks, link) {
            if (block->gpu_id != gpu_id || block->root_phys != root_phys)
                continue;
            nv_rs_uvm_hmm_block_drop(block, 0, NV_RS_HMM_BLOCK_PAGES - 1);
            block->root_phys = 0;
        }
    }
    nv_rs_hmm_unlock();
}

static void nv_rs_uvm_hmm_blocks_free(struct nv_rs_uvm_handle *va)
{
    struct nv_rs_hmm_block *block, *next;

    list_for_each_entry_safe(block, next, &va->hmm_blocks, link) {
        /* mmu_interval_notifier_remove waits for a running invalidation of the block */
        nv_rs_hmm_notifier_remove(block->notifier);
        /* the VA space's channels are stopped (mm shutdown), so the GPU no longer reads these PTEs */
        nv_rs_hmm_lock();
        list_del(&block->link);
        nv_rs_uvm_hmm_block_drop(block, 0, NV_RS_HMM_BLOCK_PAGES - 1);
        nv_rs_hmm_unlock();
        kvfree(block);
    }
}

/* The block of gpu_id that covers addr, created over the hole around it when there is none
 * (uvm_range_tree_find_hole_in). The caller holds mmap_lock and retains the mm. */
static struct nv_rs_hmm_block *nv_rs_uvm_hmm_block(struct nv_rs_uvm_handle *va, struct mm_struct *mm,
                                                    u32 gpu_id, u64 addr, u64 vm_start, u64 vm_end)
{
    struct nv_rs_hmm_block *block;
    u64 start = max(vm_start, addr & ~(NV_RS_HMM_BLOCK_SIZE - 1));
    u64 end = min(vm_end, (addr & ~(NV_RS_HMM_BLOCK_SIZE - 1)) + NV_RS_HMM_BLOCK_SIZE);

    list_for_each_entry(block, &va->hmm_blocks, link) {
        if (block->gpu_id != gpu_id)
            continue;
        if (addr >= block->start && addr < block->end)
            return block;
        if (block->end <= addr)
            start = max(start, block->end);
        else if (block->start > addr)
            end = min(end, block->start);
    }
    /* mmu_interval_notifier_insert under mmap_lock needs the notifier registered beforehand
     * (uvm_va_space_mm_register at UVM_INITIALIZE), as in the module */
    if (!READ_ONCE(va->mm_notifier) || start >= end)
        return NULL;
    block = kvzalloc(sizeof(*block), GFP_KERNEL_ACCOUNT);
    if (!block)
        return NULL;
    block->start = start;
    block->end = end;
    block->gpu_id = gpu_id;
    if (nv_rs_hmm_notifier_insert(mm, start, end - start, (u64)(uintptr_t)block, &block->notifier)) {
        kvfree(block);
        return NULL;
    }
    list_add(&block->link, &va->hmm_blocks);
    return block;
}

/* HMM step 3b: UVM_MIGRATE on a span no UVM VA range overlaps. Stock takes the VA space's mm and its mmap_lock before
 * the VA space lock (uvm_va_space_mm_or_current_retain_lock, [OGKM 615] uvm_migrate.c:879) and then accepts the span
 * only when VMAs cover it without a gap (uvm_is_valid_vma_range, uvm_policy.c:40-58) and each is one HMM serves
 * (hmm_va_block_find_create -> uvm_hmm_vma_is_valid, uvm_hmm.c:605-627); otherwise NV_ERR_INVALID_ADDRESS. Here the
 * check runs before the RM API lock and nv_rs_uvm_lock (mmap_lock comes first, as in a page fault on a UVM mapping),
 * and the Rust side reads its result under nv_rs_uvm_lock. A span without a bound mm is invalid, as in stock (no mm). */
static bool nv_rs_uvm_migrate_span;

static bool nv_rs_uvm_hmm_span_valid(struct nv_rs_uvm_handle *va, u64 base, u64 length)
{
    struct mm_struct *mm;
    u64 addr = base, end = base + length, vm_start = 0, vm_end = end;
    bool writable, io, ok = true;

    if (!length || end < base)
        return false;
    mm = nv_rs_uvm_mm_retain(va);
    if (!mm)
        return false;
    mmap_read_lock(mm);
    while (ok && addr < end) {
        ok = !nv_rs_hmm_vma_check(mm, addr, &vm_start, &vm_end, &writable, &io);
        addr = vm_end;
    }
    mmap_read_unlock(mm);
    nv_rs_uvm_mm_release(va);
    return ok;
}

/* Under nv_rs_uvm_lock, from the Rust side's Backend::hmm_migrate. */
bool nv_rs_uvm_hmm_migrate_span_valid(void)
{
    return nv_rs_uvm_migrate_span;
}

/* HMM H4c: migration to the GPU on a GPU fault (uvm_hmm_va_block_service_locked). Off by default, as in stock: its
 * uvm_disable_sam_migration defaults to true ([OGKM 615] uvm_va_space.c:50-54), so pageable.migrations_enabled is
 * off (:205-217) and HMM pages stay in system memory (uvm_hmm_must_use_sysmem, uvm_hmm.c:4027); the nvdiag 26 and 27
 * stock runs show it. Off, pageable faults keep H3's remote mapping of the system page. On is stock with
 * uvm_disable_sam_migration=0 (H4c-H4e). */
static bool nv_rs_uvm_hmm_migration;
module_param_named(uvm_hmm_migration, nv_rs_uvm_hmm_migration, bool, 0444);
MODULE_PARM_DESC(uvm_hmm_migration,
                 "HMM: migrate pageable memory to the faulting GPU (stock: uvm_disable_sam_migration=0; default off, as stock)");

/* Each GPU's device-private pages (uvm_devmem.c), set up at its first migration; given back in H4e. */
#define NV_RS_UVM_DEVMEM_GPUS 32
static struct {
    u32 gpu_id;
    struct nv_rs_hmm_devmem *devmem;
} nv_rs_uvm_devmem[NV_RS_UVM_DEVMEM_GPUS];
static DEFINE_MUTEX(nv_rs_uvm_devmem_mutex);

/* The device memory of `gpu_id`, set up on first use over its client heap. Sleeps; called without the UVM lock and
 * mmap_lock. NULL when it cannot be set up now (the RM API lock busy, no heap, no device-private support). */
static struct nv_rs_hmm_devmem *nv_rs_uvm_devmem_get(u32 gpu_id)
{
    struct nv_rs_hmm_devmem *devmem = NULL;
    u32 i, free_slot = NV_RS_UVM_DEVMEM_GPUS;
    u64 bytes;

    mutex_lock(&nv_rs_uvm_devmem_mutex);
    for (i = 0; i < NV_RS_UVM_DEVMEM_GPUS; i++) {
        if (nv_rs_uvm_devmem[i].devmem && nv_rs_uvm_devmem[i].gpu_id == gpu_id) {
            devmem = nv_rs_uvm_devmem[i].devmem;
            goto out;
        }
        if (!nv_rs_uvm_devmem[i].devmem && free_slot == NV_RS_UVM_DEVMEM_GPUS)
            free_slot = i;
    }
    if (free_slot == NV_RS_UVM_DEVMEM_GPUS || !nv_rs_rmapi_node_trylock())
        goto out;
    bytes = nv_rs_uvm_hmm_vram_bytes(gpu_id);
    nv_rs_rmapi_node_unlock();
    if (!bytes || nv_rs_hmm_devmem_get(gpu_id, bytes, &devmem)) {
        devmem = NULL;
        goto out;
    }
    nv_rs_uvm_devmem[free_slot].gpu_id = gpu_id;
    nv_rs_uvm_devmem[free_slot].devmem = devmem;
out:
    mutex_unlock(&nv_rs_uvm_devmem_mutex);
    return devmem;
}

/* Whether `block` (a device page's zone_device_data) is one of the VA space `ctx`'s blocks. */
static bool nv_rs_uvm_hmm_block_of(void *block, void *ctx)
{
    struct nv_rs_uvm_handle *va = ctx;
    struct nv_rs_hmm_block *b;

    if (!block)
        return false;
    list_for_each_entry(b, &va->hmm_blocks, link) {
        if ((void *)b == block)
            return true;
    }
    return false;
}

/* Empty roots go back to the RM video allocator. Called with no lock held (it takes the RM API lock). */
static void nv_rs_uvm_hmm_roots_release(void)
{
    u64 offset;
    u32 i, handle;

    mutex_lock(&nv_rs_uvm_devmem_mutex);
    for (i = 0; i < NV_RS_UVM_DEVMEM_GPUS; i++) {
        struct nv_rs_hmm_devmem *devmem = nv_rs_uvm_devmem[i].devmem;

        while (devmem && nv_rs_hmm_devmem_take_empty_root(devmem, &offset, &handle)) {
            nv_rs_rmapi_node_lock();
            nv_rs_uvm_hmm_vram_root_free(nv_rs_uvm_devmem[i].gpu_id, handle);
            nv_rs_rmapi_node_unlock();
        }
    }
    mutex_unlock(&nv_rs_uvm_devmem_mutex);
}

/* uvm_hmm_unregister_gpu at the VA space's end (uvm_hmm.c:322-375): its device pages go back to system memory before
 * its blocks go, so no page names a freed block, then the emptied roots go back. Retried until done, as stock (a
 * device-private page cannot be pinned). Its GPU VA spaces are stopped (mm shutdown); no lock is held. */
static void nv_rs_uvm_hmm_evict(struct nv_rs_uvm_handle *va)
{
    u32 i, left;

    if (list_empty(&va->hmm_blocks))
        return;
    do {
        left = 0;
        mutex_lock(&nv_rs_uvm_devmem_mutex);
        for (i = 0; i < NV_RS_UVM_DEVMEM_GPUS; i++) {
            if (nv_rs_uvm_devmem[i].devmem)
                left += nv_rs_hmm_devmem_evict(nv_rs_uvm_devmem[i].devmem, nv_rs_uvm_hmm_block_of, va);
        }
        mutex_unlock(&nv_rs_uvm_devmem_mutex);
        if (left)
            msleep(1);
    } while (left);
    nv_rs_uvm_hmm_roots_release();
}

/* uvm_devmem_deinit at module unload: every VA space is gone, so the roots are empty and the ranges are kept for
 * nv_rs_hmm_devmem_exit. */
static void nv_rs_uvm_hmm_devmem_release(void)
{
    u32 i;

    nv_rs_uvm_hmm_roots_release();
    mutex_lock(&nv_rs_uvm_devmem_mutex);
    for (i = 0; i < NV_RS_UVM_DEVMEM_GPUS; i++) {
        if (nv_rs_uvm_devmem[i].devmem)
            nv_rs_hmm_devmem_put(nv_rs_uvm_devmem[i].devmem);
        nv_rs_uvm_devmem[i].devmem = NULL;
    }
    mutex_unlock(&nv_rs_uvm_devmem_mutex);
}

/* One deferred fault through the worker's pass. */
struct nv_rs_uvm_deferred {
    /* the VA-space file, its mm retained; NULL when it has no live mm (the fault is cancelled) */
    struct nv_rs_uvm_handle *va;
    struct mm_struct *mm;
    struct nv_rs_hmm_block *block;
    u32 gpu_id;
    u64 addr;
    bool write;
    /* 0: pfn and seq hold the page; -EBUSY: ask again; other: cancel */
    int err;
    u64 pfn;
    unsigned long seq;
    /* a dma the new page replaced, unmapped once the batch replayed (its TLB entries are gone) */
    u64 stale_dma;
    /* H4c: the GPU's device memory, a pre-allocated page of it (`vid`, `vid_held` until a migration takes it), the
     * migration's state, and whether the migration decided the fault (mapped here, not in the pass) */
    struct nv_rs_hmm_devmem *devmem;
    struct nv_rs_hmm_migration *mig;
    u64 vid;
    bool vid_held;
    bool migrated;
};

/* the deferred faults of one pass: at most the Rust side's queue (MAX_DEFERRED) */
#define NV_RS_UVM_DEFERRED_MAX 256
static struct nv_rs_uvm_deferred nv_rs_uvm_deferred[NV_RS_UVM_DEFERRED_MAX];

/* Under nv_rs_uvm_lock: each deferred fault's VA-space file, with its mm retained
 * (uvm_va_space_mm_or_current_retain), so the file stays until the pass releases it. */
static u32 nv_rs_uvm_deferred_collect(void)
{
    u32 n = 0;

    while (n < NV_RS_UVM_DEFERRED_MAX) {
        struct nv_rs_uvm_deferred *d = &nv_rs_uvm_deferred[n];
        struct nv_rs_uvm_handle *handle;
        void *state = NULL;

        memset(d, 0, sizeof(*d));
        if (!nv_rs_uvm_fault_deferred_get(n, &state, &d->gpu_id, &d->addr, &d->write))
            break;
        list_for_each_entry(handle, &nv_rs_uvm_handles, link) {
            if (handle->state == state) {
                d->mm = nv_rs_uvm_mm_retain(handle);
                if (d->mm)
                    d->va = handle;
                break;
            }
        }
        n++;
    }
    return n;
}

/* Before mmap_lock: the GPU's device memory and a free page of it for the migration (uvm_va_block_populate_pages_gpu:
 * stock pre-allocates the destination before migrate_vma_setup locks the source). A new 2 MiB root comes from the RM
 * video allocator when every root is full. Nothing held on failure: the fault keeps H3's path. */
static void nv_rs_uvm_deferred_prealloc(struct nv_rs_uvm_deferred *d)
{
    u64 root = 0;
    u32 handle = 0;
    int err;

    d->devmem = nv_rs_uvm_devmem_get(d->gpu_id);
    if (!d->devmem)
        return;
    d->mig = nv_rs_hmm_migration_alloc();
    if (!d->mig)
        return;
    if (nv_rs_hmm_devmem_alloc_page(d->devmem, &d->vid)) {
        if (!nv_rs_rmapi_node_trylock())
            return;
        err = nv_rs_uvm_hmm_vram_root_alloc(d->gpu_id, &root, &handle);
        nv_rs_rmapi_node_unlock();
        if (err)
            return;
        if (nv_rs_hmm_devmem_add_root(d->devmem, root, handle)) {
            /* the root goes back; when the lock is busy it stays allocated to HMM until the GPU goes (H4e) */
            if (nv_rs_rmapi_node_trylock()) {
                nv_rs_uvm_hmm_vram_root_free(d->gpu_id, handle);
                nv_rs_rmapi_node_unlock();
            }
            return;
        }
        if (nv_rs_hmm_devmem_alloc_page(d->devmem, &d->vid))
            return;
    }
    d->vid_held = true;
}

/* uvm_hmm_va_block_service_locked for the faulting page, under mmap_lock: copy it to the pre-allocated device page,
 * migrate_vma_pages, map the video page on the GPU, and only then migrate_vma_finalize
 * (uvm_hmm_gpu_fault_finalize_and_map), so the GPU never maps a released page: a system page H3 had mapped is
 * TLB-invalidated before finalize frees it. The RM API and UVM locks come before mmap_lock, so they are only tried
 * here (reports/hmm-rea §12.6): busy, the batch is tried again. Nothing isolated or a failed copy leaves the fault to
 * H3's remote mapping. Sets d->migrated when the fault was decided here. */
static void nv_rs_uvm_deferred_migrate(u32 index, struct nv_rs_uvm_deferred *d, bool writable)
{
    struct nv_rs_hmm_block *block = d->block;
    struct nv_rs_hmm_pte_slot slot = { 0 };
    u64 page = (d->addr >> PAGE_SHIFT) & (NV_RS_HMM_BLOCK_PAGES - 1);
    u64 vid = d->vid, src = 0, stale_dma = 0;
    void *dev = NULL;
    int what;

    what = nv_rs_hmm_migrate_setup(d->mig, d->devmem, d->mm, d->addr);
    if (what < 0)
        return;
    if (what == NV_RS_HMM_MIGRATE_NONE)
        goto finalize;
    if (what == NV_RS_HMM_MIGRATE_SAME) {
        vid = nv_rs_hmm_migrate_same_offset(d->mig, d->devmem);
    } else {
        /* the page is the migration's now: if it does not move, migrate_vma_finalize gives it back (page_free) */
        nv_rs_hmm_migrate_dst(d->mig, d->devmem, vid);
        d->vid_held = false;
        src = nv_rs_hmm_migrate_src_dma(d->mig, d->gpu_id, &dev);
        if (!src)
            goto drop;
    }
    if (!nv_rs_rmapi_node_trylock()) {
        d->err = -EBUSY;
        goto drop;
    }
    if (!mutex_trylock(&nv_rs_uvm_lock)) {
        nv_rs_rmapi_node_unlock();
        d->err = -EBUSY;
        goto drop;
    }
    if (what == NV_RS_HMM_MIGRATE_COPY && nv_rs_uvm_hmm_copy(d->gpu_id, vid, true, src, false, PAGE_SIZE)) {
        mutex_unlock(&nv_rs_uvm_lock);
        nv_rs_rmapi_node_unlock();
        goto drop;
    }
    /* a page the kernel did not move stays where it is: H3's remote mapping (the destination goes in finalize) */
    if (what == NV_RS_HMM_MIGRATE_COPY && !nv_rs_hmm_migrate_commit(d->mig)) {
        mutex_unlock(&nv_rs_uvm_lock);
        nv_rs_rmapi_node_unlock();
        goto finalize;
    }
    nv_rs_uvm_fault_deferred_prepare(index);
    nv_rs_hmm_lock();
    if (nv_rs_uvm_fault_deferred_map_video(index, vid, writable, &slot)) {
        nv_rs_hmm_devmem_set_block(d->devmem, vid, block);
        stale_dma = block->dma[page];
        block->root_phys = slot.root_phys;
        block->pte[page] = slot;
        block->dma[page] = 0;
        block->pfn[page] = 0;
        if (stale_dma)
            nv_rs_uvm_hmm_tlb_invalidate(d->gpu_id);
    }
    nv_rs_hmm_unlock();
    mutex_unlock(&nv_rs_uvm_lock);
    nv_rs_rmapi_node_unlock();
    d->migrated = true;
    goto finalize;
drop:
    /* nothing copied: the destination goes back before finalize could install it */
    nv_rs_hmm_migrate_drop_dst(d->mig);
finalize:
    nv_rs_hmm_migrate_finalize(d->mig);
    if (src)
        nv_rs_hmm_dma_unmap(dev, src);
    if (stale_dma)
        nv_rs_hmm_dma_unmap(block->dev, stale_dma);
}

/* Without the UVM and RM API locks: hmm_range_fault on the faulting page (hmm_make_resident_cpu,
 * uvm_hmm.c:2479), under the mm's mmap_lock taken first (uvm_va_space_mm.h:155); with migration on, a page that
 * may move goes to the GPU first (H4c). */
static void nv_rs_uvm_deferred_fault(u32 index, struct nv_rs_uvm_deferred *d)
{
    u64 vm_start = 0, vm_end = 0;
    bool io_pfnmap = false, writable = false;

    if (!d->va) {
        d->err = -ESRCH;
        return;
    }
    if (nv_rs_uvm_hmm_migration)
        nv_rs_uvm_deferred_prealloc(d);
    mmap_read_lock(d->mm);
    d->err = nv_rs_hmm_vma_check(d->mm, d->addr, &vm_start, &vm_end, &writable, &io_pfnmap);
    if (!d->err && io_pfnmap)
        d->err = -EFAULT;
    if (!d->err) {
        d->block = nv_rs_uvm_hmm_block(d->va, d->mm, d->gpu_id, d->addr, vm_start, vm_end);
        if (!d->block)
            d->err = -ENOMEM;
    }
    if (!d->err && d->vid_held && !nv_rs_hmm_must_use_sysmem(d->mm, d->addr))
        nv_rs_uvm_deferred_migrate(index, d, writable);
    if (!d->err && !d->migrated)
        d->err = nv_rs_hmm_range_fault(d->block->notifier, d->addr, 1, d->write, &d->pfn, &d->seq);
    mmap_read_unlock(d->mm);
    if (d->vid_held) {
        nv_rs_hmm_devmem_free_page(d->devmem, d->vid);
        d->vid_held = false;
    }
}

/* Under both locks and nv_rs_hmm_lock, the page unchanged since hmm_range_fault: its dma for the
 * GPU, then the GPU PTE. A fault without a page is cancelled. */
static void nv_rs_uvm_deferred_map(u32 index, struct nv_rs_uvm_deferred *d)
{
    struct nv_rs_hmm_block *block = d->block;
    struct nv_rs_hmm_pte_slot slot = { 0 };
    u64 page, dma = 0;
    void *dev = NULL;

    /* the mm file's release started: the VA space is shut down (UVM_VA_SPACE_MM_STATE_RELEASED) */
    if (d->err || !d->va || !d->va->mm_alive) {
        nv_rs_uvm_fault_deferred_map(index, 0, false, &slot);
        return;
    }
    page = (d->addr >> PAGE_SHIFT) & (NV_RS_HMM_BLOCK_PAGES - 1);
    if (block->dma[page] && block->pfn[page] == d->pfn) {
        dma = block->dma[page];
    } else {
        dma = nv_rs_hmm_dma_map(block->gpu_id, d->pfn, &dev);
        if (dma) {
            if (!block->dev)
                block->dev = dev;
            d->stale_dma = block->dma[page];
            block->dma[page] = dma;
            block->pfn[page] = d->pfn;
        }
    }
    if (nv_rs_uvm_fault_deferred_map(index, dma, nv_rs_hmm_pfn_writable(d->pfn), &slot)) {
        /* one tree per block: a GPU VA space registered anew after its tree went starts afresh */
        block->root_phys = slot.root_phys;
        block->pte[page] = slot;
    }
}

/* The deferred faults of the last service: hmm_range_fault without the locks, then, with them,
 * map the pages and end the held batches. A page that changed meanwhile, or a lock that is
 * busy, leaves the batch held for the next run of the worker, which starts the pass again. */
static void nv_rs_uvm_deferred_pass(u32 count)
{
    u32 i, mapped = 0, replays = 0, cancelled_gpu_id = 0;
    u64 cancelled_inst_ptr = 0, cancelled_va = 0;
    bool again = false, done = false;

    for (i = 0; i < count; i++)
        nv_rs_uvm_deferred_fault(i, &nv_rs_uvm_deferred[i]);
    if (nv_rs_rmapi_node_trylock()) {
        if (mutex_trylock(&nv_rs_uvm_lock)) {
            /* the page tables first: nothing may allocate under nv_rs_hmm_lock (reclaim can invalidate) */
            for (i = 0; i < count; i++) {
                if (!nv_rs_uvm_deferred[i].err && !nv_rs_uvm_deferred[i].migrated)
                    nv_rs_uvm_fault_deferred_prepare(i);
            }
            nv_rs_hmm_lock();
            for (i = 0; i < count; i++) {
                struct nv_rs_uvm_deferred *d = &nv_rs_uvm_deferred[i];

                if (d->err == -EBUSY ||
                    (!d->err && !d->migrated && nv_rs_hmm_read_retry(d->block->notifier, d->seq)))
                    again = true;
            }
            if (!again) {
                for (i = 0; i < count; i++) {
                    if (!nv_rs_uvm_deferred[i].migrated)
                        nv_rs_uvm_deferred_map(i, &nv_rs_uvm_deferred[i]);
                }
            }
            nv_rs_hmm_unlock();
            if (!again) {
                mapped = nv_rs_uvm_fault_deferred_complete(&replays, &cancelled_gpu_id,
                                                          &cancelled_inst_ptr, &cancelled_va);
                done = true;
            }
            mutex_unlock(&nv_rs_uvm_lock);
        }
        if (cancelled_inst_ptr != 0)
            nv_rs_uvm_fault_cancelled(cancelled_gpu_id, cancelled_inst_ptr, cancelled_va);
        nv_rs_rmapi_node_unlock();
    }
    for (i = 0; i < count; i++) {
        struct nv_rs_uvm_deferred *d = &nv_rs_uvm_deferred[i];

        if (done && d->stale_dma)
            nv_rs_hmm_dma_unmap(d->block->dev, d->stale_dma);
        if (d->va)
            nv_rs_uvm_mm_release(d->va);
        nv_rs_hmm_migration_free(d->mig);
        d->mig = NULL;
    }
    if (done)
        pr_info_ratelimited("nvidia_rs: UVM deferred faults serviced: faults=%u mapped=%u replays=%u\n",
                count, mapped, replays);
}

static int nv_rs_uvm_open(struct inode *inode, struct file *file)
{
    struct nv_rs_uvm_handle *handle;
    int err;
    (void)inode;
    if (nv_rs_uvm_file_align() > ARCH_KMALLOC_MINALIGN ||
        nv_rs_uvm_file_size() > 4 * 1024 * 1024)
        return -EINVAL;
    handle = kzalloc(sizeof(*handle), GFP_KERNEL_ACCOUNT);
    if (!handle)
        return -ENOMEM;
    spin_lock_init(&handle->mm_lock);
    init_waitqueue_head(&handle->mm_wait);
    INIT_LIST_HEAD(&handle->link);
    INIT_LIST_HEAD(&handle->hmm_blocks);
    handle->state = kvzalloc(nv_rs_uvm_file_size(), GFP_KERNEL_ACCOUNT);
    if (!handle->state) {
        kfree(handle);
        return -ENOMEM;
    }
    nv_rs_rmapi_node_lock();
    err = nv_rs_uvm_file_init(handle->state);
    if (!err) {
        mutex_lock(&nv_rs_uvm_lock);
        list_add(&handle->link, &nv_rs_uvm_handles);
        mutex_unlock(&nv_rs_uvm_lock);
    }
    nv_rs_rmapi_node_unlock();
    if (err) {
        kvfree(handle->state);
        kfree(handle);
        return err;
    }
    file->private_data = handle;
    return 0;
}

static int nv_rs_uvm_release(struct inode *inode, struct file *file)
{
    struct nv_rs_uvm_handle *handle = file->private_data;
    struct mm_struct *mm = NULL;
    (void)inode;
    if (!handle)
        return 0;
    nv_rs_rmapi_node_lock();
    mutex_lock(&nv_rs_uvm_lock);
    if (handle->mm_uvm_file) {
        /* uvm_release_mm: the VA space is shut down before its mm goes */
        struct nv_rs_uvm_handle *va = handle->mm_uvm_file->private_data;

        nv_rs_uvm_file_mm_shutdown(va->state);
        /* UVM_VA_SPACE_MM_STATE_RELEASED: no new retainers */
        spin_lock(&va->mm_lock);
        va->mm_alive = false;
        spin_unlock(&va->mm_lock);
        mm = va->mm;
        va->mm = NULL;
    } else {
        /* a VA space whose mm was never bound (uvm_va_space_destroy) */
        mm = handle->mm;
        handle->mm = NULL;
    }
    nv_rs_uvm_file_release(handle->state);
    list_del(&handle->link);
    mutex_unlock(&nv_rs_uvm_lock);
    nv_rs_rmapi_node_unlock();
    if (handle->mm_uvm_file) {
        struct nv_rs_uvm_handle *va = handle->mm_uvm_file->private_data;

        /* the last retainer is done with the mm before it goes (uvm_va_space_mm_shutdown) */
        wait_event(va->mm_wait, nv_rs_uvm_mm_unretained(va));
        /* uvm_hmm_unregister_gpu: device pages back to system memory first; uvm_hmm_va_space_destroy: the blocks'
         * notifiers go while the mm is still grabbed */
        nv_rs_uvm_hmm_evict(va);
        nv_rs_uvm_hmm_blocks_free(va);
        /* uvm_va_space_mm_unregister's mmdrop, then uvm_release_mm's mmput and fput */
        if (mm) {
            mmdrop(mm);
            mmput(mm);
        }
        fput(handle->mm_uvm_file);
    } else if (mm) {
        mmdrop(mm);
    }
    kvfree(handle->state);
    kfree(handle);
    return 0;
}

/* nvidia_rs extension (not in NVIDIA's UVM ABI): export the video memory behind a CUDA device pointer as a
 * dma-buf fd. libcuda's own cuMemGetHandleForAddressRange(DMA_BUF_FD) refuses this GPU in user space
 * (CU_DEVICE_ATTRIBUTE_DMA_BUF_SUPPORTED=0) before asking the kernel; this asks the kernel directly. Issued on
 * the process's own /dev/nvidia-uvm VA-space fd (the one libcuda opened): [va, va + size) must lie inside one
 * cuMemAlloc / cuMemMap external mapping of it, page aligned, and the memory's RM client must belong to rm_fd
 * (an RM file the caller holds, as for NV_ESC_EXPORT_TO_DMABUF_FD). status is the NV_STATUS (0 = fd is valid). */
#define NV_RS_UVM_EXPORT_DMABUF 0x4e520001u
struct nv_rs_uvm_export_dmabuf_params {
    u64 va;     /* IN: CUDA device pointer */
    u64 size;   /* IN: bytes */
    u32 flags;  /* IN: bit 0 = the dma-buf may be mmap()ed by the CPU (write-combined BAR1); others 0 */
    s32 fd;     /* OUT */
    u32 status; /* OUT */
    s32 rm_fd;  /* IN: the RM control (or device) fd whose client owns the memory, as UVM's rmCtrlFd */
};
extern int nv_rs_uvm_file_external_object(void *file, u64 va, u64 len, u32 *client, u32 *object,
                                          u64 *offset);
extern int nv_rs_rmapi_export_dmabuf_object(int rm_fd, u32 h_client, u32 h_memory, u64 offset,
                                            u64 size, bool allow_mmap, u32 *status_out,
                                            struct nv_rs_dmabuf_pending *pending);

static long nv_rs_uvm_export_dmabuf(struct nv_rs_uvm_handle *handle, unsigned long arg)
{
    struct nv_rs_uvm_export_dmabuf_params p;
    struct nv_rs_dmabuf_pending pending = { 0 };
    u32 client = 0, object = 0;
    u64 offset = 0;
    int rc;

    if (!handle)
        return -EBADFD;
    if (copy_from_user(&p, (void __user *)arg, sizeof(p)))
        return -EFAULT;
    p.fd = -1;
    p.status = 0;
    if (p.flags & ~1u) {
        p.status = 0x0000001fu; /* NV_ERR_INVALID_ARGUMENT */
        goto out;
    }
    /* the lookup only reads this file's VA space; the export resolves the memory again under
     * the RM API lock, so a mapping that changes in between exports memory the caller still
     * owns or fails */
    if (mutex_lock_interruptible(&nv_rs_uvm_lock))
        return -ERESTARTSYS;
    rc = nv_rs_uvm_file_external_object(handle->state, p.va, p.size, &client, &object, &offset);
    mutex_unlock(&nv_rs_uvm_lock);
    if (rc != 0) {
        p.status = 0x0000001eu; /* NV_ERR_INVALID_ADDRESS: no external mapping covers [va, va + size) */
    } else {
        rc = nv_rs_rmapi_export_dmabuf_object(p.rm_fd, client, object, offset, p.size,
                                              p.flags & 1u, &p.status, &pending);
        if (rc == -ERESTARTSYS)
            return rc; /* a signal, not a bad argument: restart the call */
        if (rc >= 0)
            p.fd = rc;
    }
    if (p.status != 0)
        pr_info_ratelimited("nvidia_rs: UVM export dmabuf va=0x%llx size=0x%llx (client 0x%x memory 0x%x offset 0x%llx): status 0x%x\n",
                            p.va, p.size, client, object, offset, p.status);
out:
    /* the fd is installed only once the reply carrying it has arrived */
    if (copy_to_user((void __user *)arg, &p, sizeof(p))) {
        nv_rs_dmabuf_publish_fd(&pending, false);
        return -EFAULT;
    }
    nv_rs_dmabuf_publish_fd(&pending, true);
    return 0;
}

static long nv_rs_uvm_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
    struct nv_rs_uvm_handle *handle = file->private_data;
    struct file *target_file = NULL;
    struct nv_rs_uvm_handle *other_handle = NULL;
    struct mm_struct *put_mm = NULL;
    struct mm_struct *register_mm = NULL;
    void *mm_other = NULL;
    bool mm_same = false;
    bool mm_live = false;
    size_t size = 0;
    u8 *buf = NULL;
    int route, rc;
    bool span_valid = false;
    struct nv_rs_external_map_diagnostic diagnostic = { 0 };

    if (!handle)
        return -EBADFD;
    if (cmd == NV_RS_UVM_EXPORT_DMABUF)
        return nv_rs_uvm_export_dmabuf(handle, arg);
    route = nv_rs_uvm_file_route_size(handle->state, cmd, &size);
    if (route < 0)
        return route;
    if (route == 1)
        return 0;
    buf = kvmalloc(size ? size : 1, GFP_KERNEL);
    if (!buf)
        return -ENOMEM;
    if (size && copy_from_user(buf, (void __user *)arg, size)) {
        kvfree(buf);
        return -EFAULT;
    }
    if (cmd == NV_RS_UVM_MM_INITIALIZE && size >= 4) {
        s32 target_fd;
        memcpy(&target_fd, buf, sizeof(target_fd));
        target_file = fget(target_fd);
        if (target_file && target_file->f_op == &nv_rs_uvm_fops) {
            struct nv_rs_uvm_handle *other = target_file->private_data;
            if (other == handle)
                mm_same = true;
            else if (other) {
                mm_other = other->state;
                other_handle = other;
            }
        }
    }
    if (cmd == NV_RS_UVM_MIGRATE && size >= 16) {
        u64 base, length;

        memcpy(&base, buf, sizeof(base));
        memcpy(&length, buf + 8, sizeof(length));
        span_valid = nv_rs_uvm_hmm_span_valid(handle, base, length);
    }
    nv_rs_rmapi_node_lock();
    if (mutex_lock_interruptible(&nv_rs_uvm_lock)) {
        nv_rs_rmapi_node_unlock();
        if (target_file)
            fput(target_file);
        kvfree(buf);
        return -ERESTARTSYS;
    }
    nv_rs_uvm_migrate_span = span_valid;
    if (other_handle && other_handle->mm) {
        /* uvm_api_mm_initialize: a user reference on the VA space's mm, kept only if the call binds it */
        mm_live = mmget_not_zero(other_handle->mm);
        if (mm_live)
            put_mm = other_handle->mm;
    }
    {
        bool was_mm = nv_rs_uvm_file_is_mm(handle->state);

        rc = nv_rs_uvm_file_ioctl(handle->state, cmd, buf, size, mm_same, mm_other, mm_live, &diagnostic);
        if (cmd == NV_RS_UVM_MM_INITIALIZE && put_mm && !was_mm && nv_rs_uvm_file_is_mm(handle->state)) {
            /* bound: this file now holds the user reference and the VA-space file */
            spin_lock(&other_handle->mm_lock);
            other_handle->mm_alive = true;
            spin_unlock(&other_handle->mm_lock);
            handle->mm_uvm_file = target_file;
            target_file = NULL;
            put_mm = NULL;
        }
    }
    /* uvm_va_space_mm_register: the VA space keeps its creating mm */
    if (cmd == NV_RS_UVM_INITIALIZE && !handle->mm && current->mm &&
        nv_rs_uvm_file_mm_enabled(handle->state)) {
        mmgrab(current->mm);
        handle->mm = current->mm;
        register_mm = nv_rs_uvm_file_pageable_access(handle->state) ? current->mm : NULL;
    }
    if (nv_rs_runtime_engines()) {
        size_t status_off = 0;
        u32 rm_st = 0;
        if (nv_rs_uvm_file_route_status_offset(handle->state, cmd, &status_off) == 0 && status_off + 4 <= size)
            memcpy(&rm_st, buf + status_off, sizeof(rm_st));
        if (rc != 0 || rm_st != 0) {
            u64 a0 = 0, a1 = 0;
            if (size >= 8)
                memcpy(&a0, buf, sizeof(a0));
            if (size >= 16)
                memcpy(&a1, buf + 8, sizeof(a1));
            if (cmd == NV_RS_UVM_MAP_EXTERNAL_ALLOCATION) {
                if (diagnostic.stage)
                    pr_info_ratelimited("nvidia_rs: rt UVM cmd=0x%x rc=%d rmStatus=0x%x stage=%s gpu_minor=%d mapped_bytes=%llu requested_bytes=%llu\n",
                                        cmd, rc, rm_st, diagnostic.stage, diagnostic.gpu_minor,
                                        diagnostic.mapped_bytes, a1);
                else
                    pr_info_ratelimited("nvidia_rs: rt UVM cmd=0x%x rc=%d rmStatus=0x%x requested_bytes=%llu\n",
                                        cmd, rc, rm_st, a1);
            } else
                pr_info("nvidia_rs: rt UVM cmd=0x%x rc=%d rmStatus=0x%x a0=0x%llx a1=0x%llx\n",
                    cmd, rc, rm_st, (unsigned long long)a0, (unsigned long long)a1);
        }
    }
    mutex_unlock(&nv_rs_uvm_lock);
    nv_rs_rmapi_node_unlock();
    if (put_mm)
        mmput(put_mm);
    /* uvm_va_space_mm_register's __mmu_notifier_register for pageable access, with none of our locks held (it takes
     * the mmap_lock for write); without it the pageable-fault service leaves this VA space's faults alone */
    if (register_mm) {
        int nrc = nv_rs_hmm_register_mm(register_mm);

        WRITE_ONCE(handle->mm_notifier, nrc == 0);
        if (nrc)
            pr_warn_ratelimited("nvidia_rs: UVM: mmu notifier registration failed (%d); no pageable faults for this VA space\n",
                                nrc);
    }
    if (target_file)
        fput(target_file);
    if (rc == 0 && size && copy_to_user((void __user *)arg, buf, size))
        rc = -EFAULT;
    kvfree(buf);
    return rc;
}

#ifdef CONFIG_COMPAT
static long nv_rs_uvm_compat_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
    return nv_rs_uvm_ioctl(file, cmd, (unsigned long)compat_ptr(arg));
}
#endif

static void nv_rs_uvm_vma_close(struct vm_area_struct *vma)
{
    struct nv_rs_uvm_handle *handle;
    if (!vma || !vma->vm_file)
        return;
    handle = vma->vm_file->private_data;
    if (!handle)
        return;
    mutex_lock(&nv_rs_uvm_lock);
    nv_rs_uvm_file_vma_closed(handle->state, (u64)vma->vm_start);
    mutex_unlock(&nv_rs_uvm_lock);
}

static const struct vm_operations_struct nv_rs_uvm_vm_ops = {
    .close = nv_rs_uvm_vma_close,
};

static int nv_rs_uvm_mmap(struct file *file, struct vm_area_struct *vma)
{
    struct nv_rs_uvm_handle *handle = file->private_data;
    bool shared_rw;
    int rc;

    if (!handle)
        return -EBADFD;
    shared_rw = (vma->vm_flags & (VM_SHARED | VM_READ | VM_WRITE)) ==
                (VM_SHARED | VM_READ | VM_WRITE);
#if defined(NV_RS_HAVE_VMA_FLAGS_SET_WORD)
    vma_flags_set_word(&vma->flags, VM_MIXEDMAP | VM_DONTEXPAND | VM_DONTCOPY);
#elif defined(NV_RS_HAVE_VM_FLAGS_SET) || LINUX_VERSION_CODE >= KERNEL_VERSION(6, 3, 0)
    vm_flags_set(vma, VM_MIXEDMAP | VM_DONTEXPAND | VM_DONTCOPY);
#else
    vma->vm_flags |= VM_MIXEDMAP | VM_DONTEXPAND | VM_DONTCOPY;
#endif
    vma->vm_ops = &nv_rs_uvm_vm_ops;

    if (mutex_lock_interruptible(&nv_rs_uvm_lock))
        return -ERESTARTSYS;
    rc = nv_rs_uvm_file_mmap(handle->state, vma, (u64)vma->vm_start,
                             (u64)vma->vm_end,
                             (u64)vma->vm_pgoff << PAGE_SHIFT,
                             shared_rw, true);
    mutex_unlock(&nv_rs_uvm_lock);
    if (nv_rs_runtime_engines() && rc != 0)
        pr_info("nvidia_rs: rt UVM mmap [0x%lx, 0x%lx) off=0x%lx rc=%d\n",
                vma->vm_start, vma->vm_end, vma->vm_pgoff << PAGE_SHIFT, rc);
    return rc;
}

static const struct file_operations nv_rs_uvm_fops = {
    .owner = THIS_MODULE,
    .open = nv_rs_uvm_open,
    .release = nv_rs_uvm_release,
    .mmap = nv_rs_uvm_mmap,
    .unlocked_ioctl = nv_rs_uvm_ioctl,
#ifdef CONFIG_COMPAT
    .compat_ioctl = nv_rs_uvm_compat_ioctl,
#endif
    /* Match stock 580.178.04 uvm_fops: omit .llseek (NULL -> -ESPIPE on all kernels). */
};

static struct miscdevice nv_rs_uvm_device = {
    .minor = MISC_DYNAMIC_MINOR,
    .name = "nvidia-rs-uvm",
    .fops = &nv_rs_uvm_fops,
    .mode = 0666,
};

static bool uvm_sysfs_compat;
module_param(uvm_sysfs_compat, bool, 0444);
MODULE_PARM_DESC(uvm_sysfs_compat,
                 "Expose /sys/module/nvidia_uvm for built-in UVM when nvidia_rs owns major 195 (default 0)");
static bool nv_rs_sysfs_nvidia_uvm_linked;

/*
 * The stock open module's switches for the VA space's mm and HMM (OGKM 615.71.09 uvm_va_space_mm.c:159,
 * uvm_hmm.c:29), same names, types and defaults. They count only with a 6xx driver profile, and only for what the
 * kernel side implements (uvm_node.rs: hmm_support).
 */
static int uvm_enable_va_space_mm = 1;
module_param(uvm_enable_va_space_mm, int, 0444);
MODULE_PARM_DESC(uvm_enable_va_space_mm,
                 "Set to 0 to disable UVM from using mmu_notifiers to create an association between a UVM VA space "
                 "and a process. This will also disable pageable memory access via either ATS or HMM.");
static bool uvm_disable_hmm;
module_param(uvm_disable_hmm, bool, 0444);
MODULE_PARM_DESC(uvm_disable_hmm, "Force-disable HMM functionality in the UVM driver. Default: false.");

/* ModuleConfig bits (nv_rs_core::uvm::va_space). */
#define NV_RS_UVM_CFG_MMU_NOTIFIERS      0x1u
#define NV_RS_UVM_CFG_CONFIG_HMM         0x2u
#define NV_RS_UVM_CFG_ENABLE_VA_SPACE_MM 0x4u
#define NV_RS_UVM_CFG_DISABLE_HMM        0x8u

static u32 nv_rs_uvm_module_config(void)
{
    u32 bits = 0;

    /* UVM_CAN_USE_MMU_NOTIFIERS() (uvm_linux.h:121-125) */
    if (IS_ENABLED(CONFIG_MMU_NOTIFIER))
        bits |= NV_RS_UVM_CFG_MMU_NOTIFIERS;
    /* UVM_IS_CONFIG_HMM() (uvm_linux.h:90-94); migrate_device_range() probed by kernel-open/compat_probes.mk */
#if defined(CONFIG_HMM_MIRROR) && defined(CONFIG_DEVICE_PRIVATE) && defined(NV_RS_HAVE_MIGRATE_DEVICE_RANGE)
    bits |= NV_RS_UVM_CFG_CONFIG_HMM;
#endif
    if (uvm_enable_va_space_mm)
        bits |= NV_RS_UVM_CFG_ENABLE_VA_SPACE_MM;
    if (uvm_disable_hmm)
        bits |= NV_RS_UVM_CFG_DISABLE_HMM;
    return bits;
}

int nv_rs_uvm_node_init(void)
{
    struct kobject *module = &THIS_MODULE->mkobj.kobj;
    int status;

    nv_rs_uvm_set_module_config(nv_rs_uvm_module_config());
    status = misc_register(&nv_rs_uvm_device);

    if (status)
        return status;

    /* CUDA probes initstate before asking nvidia-modprobe to load stock UVM. */
    if (uvm_sysfs_compat && nv_rs_rmapi_owns_standard_nodes() && module->parent)
        nv_rs_sysfs_nvidia_uvm_linked =
            sysfs_create_link_nowarn(module->parent, module, "nvidia_uvm") == 0;
    return 0;
}

static void nv_rs_uvm_drain_cpu_dma_ht(void)
{
    struct nv_rs_uvm_cpu_dma_record records[16] = {};

    for (;;) {
        u32 count, i;

        mutex_lock(&nv_rs_uvm_cpu_dma_lock);
        count = nv_rs_uvm_dma_pop_batch(records, ARRAY_SIZE(records));
        mutex_unlock(&nv_rs_uvm_cpu_dma_lock);
        if (!count)
            break;
        for (i = 0; i < count; i++) {
            dma_unmap_page(records[i].dev, (dma_addr_t)records[i].dma,
                           PAGE_SIZE, DMA_BIDIRECTIONAL);
            put_page(records[i].page);
            put_device(records[i].dev);
        }
    }
    mutex_lock(&nv_rs_uvm_cpu_dma_lock);
    nv_rs_uvm_dma_release_storage();
    mutex_unlock(&nv_rs_uvm_cpu_dma_lock);
}

void nv_rs_uvm_node_exit(void)
{
    if (nv_rs_sysfs_nvidia_uvm_linked) {
        sysfs_remove_link(THIS_MODULE->mkobj.kobj.parent, "nvidia_uvm");
        nv_rs_sysfs_nvidia_uvm_linked = false;
    }
    nv_rs_uvm_fault_poll_stop();
    misc_deregister(&nv_rs_uvm_device);
    cancel_work_sync(&nv_rs_uvm_drain_work);
    nv_rs_rm_api_lock();
    nv_rs_rmapi_node_lock();
    mutex_lock(&nv_rs_uvm_lock);
    nv_rs_uvm_node_cleanup();
    mutex_unlock(&nv_rs_uvm_lock);
    nv_rs_rmapi_node_unlock();
    nv_rs_rm_api_unlock();
    cancel_work_sync(&nv_rs_uvm_drain_work);
    nv_rs_uvm_drain_cpu_dma_ht();
    /* uvm_devmem_deinit, uvm_devmem_exit: the device-private ranges go with the module */
    nv_rs_uvm_hmm_devmem_release();
    nv_rs_hmm_devmem_exit();
}
