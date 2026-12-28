// SPDX-License-Identifier: MIT
/*
 * /dev/nvidia-uvm-tools: the event queues and counters a profiler opens on the VA space of another UVM file, as
 * uvm_tools.c of 580.178.04 and 615.71.09. This file owns the node, the program's pinned and mapped buffers, the
 * reference to the UVM file and the wakeups; what the commands and the events do to the buffers is
 * uvm/tools_events.rs. One spinlock covers every tracker (stock: a lock per VA space and one per queue): an event is a
 * few writes, and none is recorded while no tracker exists.
 */
#include <linux/atomic.h>
#include <linux/cdev.h>
#include <linux/errno.h>
#include <linux/file.h>
#include <linux/fs.h>
#include <linux/list.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/poll.h>
#include <linux/sched.h>
#include <linux/slab.h>
#include <linux/smp.h>
#include <linux/spinlock.h>
#include <linux/uaccess.h>
#include <linux/vmalloc.h>
#include <linux/wait.h>
#ifdef CONFIG_COMPAT
#include <linux/compat.h>
#endif

#include "entry_gate.h"
#include "hmm_adapter.h"
#include "rmapi_node.h"
#include "uvm_node.h"
#include "uvm_tools_adapter.h"

/* nv_status.h */
#define NV_RS_OK                       0x00u
#define NV_RS_ILLEGAL_ACTION           0x16u
#define NV_RS_INSUFFICIENT_PERMISSIONS 0x1bu
#define NV_RS_INVALID_ADDRESS          0x1eu
#define NV_RS_INVALID_ARGUMENT         0x1fu
#define NV_RS_NO_MEMORY                0x51u

/* The largest parameter block, UVM_TOOLS_INIT_EVENT_TRACKER_PARAMS, and its fields the adapter reads */
#define NV_RS_UVM_TOOLS_PARAMS         0x38
#define NV_RS_UVM_TOOLS_QUEUE_BUFFER   0x00
#define NV_RS_UVM_TOOLS_CONTROL_BUFFER 0x10
#define NV_RS_UVM_TOOLS_UVM_FD         0x2c

/* A page may be pinned only so often, so that a program cannot overflow its reference count (MAX_PAGE_COUNT) */
#define NV_RS_UVM_TOOLS_PAGE_REFS (1 << 20)

/* Rust (kernel/uvm_tools.rs) */
bool nv_rs_uvm_tools_route(u32 cmd, u32 *size, u32 *status);
u32 nv_rs_uvm_tools_init(void *state, u32 cmd, const u8 *block, u64 *queue_bytes, u64 *control_bytes);
u32 nv_rs_uvm_tools_command(void *state, u32 cmd, const u8 *block, void *control, bool *wake);
bool nv_rs_uvm_tools_poll(void *state, void *control);
bool nv_rs_uvm_tools_deliver(void *state, void *queue, void *control, const void *event);
void nv_rs_uvm_tools_migration(const struct mm_struct *mm, u32 gpu_id, bool to_gpu, int node, u8 cause, u64 address,
                               u64 size, const u64 *cpu_times, const u64 *gpu_times);
void nv_rs_uvm_tools_cpu_fault_event(const struct mm_struct *mm, bool write, u32 cpu, u32 pid, u32 thread, u64 address,
                                     u64 pc);
u64 nv_rs_uvm_tools_gpu_time(u32 gpu_id);
u64 nv_rs_os_cpu_clock(u32 which);
/* called by it */
void nv_rs_uvm_tools_record(const void *event, const void *va_space, const struct mm_struct *mm);

#define NV_RS_UVM_TOOLS_STATE_BYTES 64

struct nv_rs_uvm_tools_buffer {
    struct page **pages;
    void *addr;
    u64 count;
};

/* uvm_tools_event_tracker_t: created by UVM_TOOLS_INIT_EVENT_TRACKER(_V2), once per file */
struct nv_rs_uvm_tools_tracker {
    struct list_head link; /* on nv_rs_uvm_trackers */
    struct file *uvm_file;
    const void *va_space; /* its state */
    struct nv_rs_uvm_tools_buffer queue, control;
    wait_queue_head_t wait;
    u64 state[NV_RS_UVM_TOOLS_STATE_BYTES / sizeof(u64)]; /* Rust's Tracker */
};

static LIST_HEAD(nv_rs_uvm_trackers);
static DEFINE_SPINLOCK(nv_rs_uvm_trackers_lock); /* the list, and every tracker's state and buffers */
static atomic_t nv_rs_uvm_tools_count = ATOMIC_INIT(0);

bool nv_rs_uvm_tools_active(void)
{
    return atomic_read(&nv_rs_uvm_tools_count) != 0;
}

static void nv_rs_uvm_tools_unmap(struct nv_rs_uvm_tools_buffer *buffer)
{
    if (buffer->addr)
        vunmap(buffer->addr);
    if (buffer->count)
        unpin_user_pages_dirty_lock(buffer->pages, buffer->count, true);
    kvfree(buffer->pages);
    memset(buffer, 0, sizeof(*buffer));
}

/* check_vmas: every page of the range is mapped, and none by this module */
static bool nv_rs_uvm_tools_vmas_valid(u64 start, u64 size)
{
    u64 addr = start, end = start + size;

    while (addr < end) {
        struct vm_area_struct *vma = find_vma(current->mm, addr);

        if (!vma || addr < vma->vm_start || nv_rs_uvm_vma_is_managed(vma))
            return false;
        addr = vma->vm_end;
    }
    return true;
}

/* map_user_pages; nv_rs_uvm_tools_destroy undoes what a failure leaves */
static u32 nv_rs_uvm_tools_map(struct nv_rs_uvm_tools_buffer *buffer, u64 user, u64 size)
{
    u64 i, count = DIV_ROUND_UP_ULL(size, PAGE_SIZE);
    long got;

    if (!user || !PAGE_ALIGNED(user) || user + count * PAGE_SIZE < user)
        return NV_RS_INVALID_ADDRESS;
    buffer->pages = kvmalloc_array(count, sizeof(*buffer->pages), GFP_KERNEL_ACCOUNT);
    if (!buffer->pages)
        return NV_RS_NO_MEMORY;
    mmap_read_lock(current->mm);
    if (!nv_rs_uvm_tools_vmas_valid(user, size)) {
        mmap_read_unlock(current->mm);
        return NV_RS_INVALID_ARGUMENT;
    }
    got = nv_rs_pin_user_pages(user, count, FOLL_WRITE, buffer->pages);
    mmap_read_unlock(current->mm);
    if (got < 0)
        return nv_rs_uvm_errno_status(got);
    buffer->count = got;
    if (got != count)
        return NV_RS_INVALID_ARGUMENT;
    for (i = 0; i < count; i++) {
        if (page_count(buffer->pages[i]) > NV_RS_UVM_TOOLS_PAGE_REFS)
            return NV_RS_INVALID_ARGUMENT;
    }
    buffer->addr = vmap(buffer->pages, count, VM_MAP, PAGE_KERNEL);
    return buffer->addr ? NV_RS_OK : NV_RS_NO_MEMORY;
}

/* destroy_event_tracker, for a tracker that is on no list */
static void nv_rs_uvm_tools_destroy(struct nv_rs_uvm_tools_tracker *tracker)
{
    nv_rs_uvm_tools_unmap(&tracker->queue);
    nv_rs_uvm_tools_unmap(&tracker->control);
    if (tracker->uvm_file)
        fput(tracker->uvm_file);
    kfree(tracker);
}

/* create_event_tracker */
static u32 nv_rs_uvm_tools_create(struct file *file, u32 cmd, const u8 *block)
{
    struct nv_rs_uvm_tools_tracker *tracker = kzalloc(sizeof(*tracker), GFP_KERNEL_ACCOUNT);
    u64 queue_user, control_user, queue_bytes = 0, control_bytes = 0;
    u32 status;
    s32 fd;

    if (!tracker)
        return NV_RS_NO_MEMORY;
    init_waitqueue_head(&tracker->wait);
    memcpy(&queue_user, block + NV_RS_UVM_TOOLS_QUEUE_BUFFER, sizeof(queue_user));
    memcpy(&control_user, block + NV_RS_UVM_TOOLS_CONTROL_BUFFER, sizeof(control_user));
    memcpy(&fd, block + NV_RS_UVM_TOOLS_UVM_FD, sizeof(fd));
    status = NV_RS_INSUFFICIENT_PERMISSIONS;
    tracker->uvm_file = fget(fd);
    if (!tracker->uvm_file || !nv_rs_uvm_file_is_uvm(tracker->uvm_file))
        goto fail;
    status = NV_RS_ILLEGAL_ACTION;
    tracker->va_space = nv_rs_uvm_file_va_space(tracker->uvm_file);
    if (!tracker->va_space)
        goto fail;
    status = nv_rs_uvm_tools_init(tracker->state, cmd, block, &queue_bytes, &control_bytes);
    if (status != NV_RS_OK)
        goto fail;
    if (queue_bytes) {
        status = nv_rs_uvm_tools_map(&tracker->queue, queue_user, queue_bytes);
        if (status != NV_RS_OK)
            goto fail;
    }
    status = nv_rs_uvm_tools_map(&tracker->control, control_user, control_bytes);
    if (status != NV_RS_OK)
        goto fail;
    /* on the list before the file names it: the release that takes it off again finds it there */
    spin_lock(&nv_rs_uvm_trackers_lock);
    if (file->private_data) {
        spin_unlock(&nv_rs_uvm_trackers_lock);
        status = NV_RS_INVALID_ARGUMENT;
        goto fail;
    }
    list_add_tail(&tracker->link, &nv_rs_uvm_trackers);
    atomic_inc(&nv_rs_uvm_tools_count);
    /* pairs with the acquire in nv_rs_uvm_tools_tracker_of */
    smp_store_release(&file->private_data, tracker);
    spin_unlock(&nv_rs_uvm_trackers_lock);
    return NV_RS_OK;
fail:
    nv_rs_uvm_tools_destroy(tracker);
    return status;
}

static struct nv_rs_uvm_tools_tracker *nv_rs_uvm_tools_tracker_of(struct file *file)
{
    return smp_load_acquire(&file->private_data);
}

static int nv_rs_uvm_tools_open(struct inode *inode, struct file *file)
{
    file->private_data = NULL; /* cdev_open leaves it to the driver */
    return 0;
}

static int nv_rs_uvm_tools_release(struct inode *inode, struct file *file)
{
    struct nv_rs_uvm_tools_tracker *tracker = nv_rs_uvm_tools_tracker_of(file);

    if (!tracker)
        return 0;
    spin_lock(&nv_rs_uvm_trackers_lock);
    list_del(&tracker->link);
    atomic_dec(&nv_rs_uvm_tools_count);
    spin_unlock(&nv_rs_uvm_trackers_lock);
    nv_rs_uvm_tools_destroy(tracker);
    return 0;
}

static long nv_rs_uvm_tools_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
    struct nv_rs_uvm_tools_tracker *tracker = nv_rs_uvm_tools_tracker_of(file);
    u64 params[NV_RS_UVM_TOOLS_PARAMS / sizeof(u64)] = {};
    u8 *block = (u8 *)params;
    u32 size, status_at, status = NV_RS_INVALID_ARGUMENT;
    bool wake = false;

    if (!nv_rs_uvm_tools_route(cmd, &size, &status_at) || size > sizeof(params))
        return -EINVAL;
    if (copy_from_user(block, (const void __user *)arg, size))
        return -EFAULT;
    if (size == sizeof(params)) {
        status = nv_rs_uvm_tools_create(file, cmd, block);
    } else if (tracker) {
        spin_lock(&nv_rs_uvm_trackers_lock);
        status = nv_rs_uvm_tools_command(tracker->state, cmd, block, tracker->control.addr, &wake);
        spin_unlock(&nv_rs_uvm_trackers_lock);
        if (wake)
            wake_up_all(&tracker->wait);
    }
    memcpy(block + status_at, &status, sizeof(status));
    return copy_to_user((void __user *)arg, block, size) ? -EFAULT : 0;
}

static long nv_rs_uvm_tools_ioctl_entry(struct file *file, unsigned int cmd, unsigned long arg)
{
    long result = nv_rs_gate_enter();

    if (result)
        return result;
    result = nv_rs_uvm_tools_ioctl(file, cmd, arg);
    nv_rs_gate_exit();
    return result;
}

#ifdef CONFIG_COMPAT
static long nv_rs_uvm_tools_compat_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
    return nv_rs_uvm_tools_ioctl_entry(file, cmd, (unsigned long)compat_ptr(arg));
}
#endif

/* uvm_tools_poll, with the wait queue joined before the check: stock joins it afterwards, so an event in between
 * wakes nobody */
static __poll_t nv_rs_uvm_tools_poll_entry(struct file *file, poll_table *wait)
{
    struct nv_rs_uvm_tools_tracker *tracker = nv_rs_uvm_tools_tracker_of(file);
    bool ready;

    if (!tracker || !tracker->queue.addr)
        return EPOLLERR;
    poll_wait(file, &tracker->wait, wait);
    spin_lock(&nv_rs_uvm_trackers_lock);
    ready = nv_rs_uvm_tools_poll(tracker->state, tracker->control.addr);
    spin_unlock(&nv_rs_uvm_trackers_lock);
    return ready ? EPOLLIN | EPOLLRDNORM : 0;
}

static const struct file_operations nv_rs_uvm_tools_fops = {
    .owner = THIS_MODULE,
    .open = nv_rs_uvm_tools_open,
    .release = nv_rs_uvm_tools_release,
    .unlocked_ioctl = nv_rs_uvm_tools_ioctl_entry,
#ifdef CONFIG_COMPAT
    .compat_ioctl = nv_rs_uvm_tools_compat_ioctl,
#endif
    .poll = nv_rs_uvm_tools_poll_entry,
};

static struct cdev nv_rs_uvm_tools_cdev;

/* uvm_tools_init. As stock, the module makes no /dev entry: nvidia-modprobe does, with this number. */
int nv_rs_uvm_tools_node_add(dev_t devno)
{
    cdev_init(&nv_rs_uvm_tools_cdev, &nv_rs_uvm_tools_fops);
    nv_rs_uvm_tools_cdev.owner = THIS_MODULE;
    return cdev_add(&nv_rs_uvm_tools_cdev, devno, 1);
}

void nv_rs_uvm_tools_node_del(void)
{
    cdev_del(&nv_rs_uvm_tools_cdev);
}

/* An event for the trackers of the VA space `va_space` (the state of its UVM file), else of the VA space whose
 * program has `mm`, else of every VA space (uvm_tools_record_event, uvm_tools_broadcast_event). */
void nv_rs_uvm_tools_record(const void *event, const void *va_space, const struct mm_struct *mm)
{
    struct nv_rs_uvm_tools_tracker *tracker;

    spin_lock(&nv_rs_uvm_trackers_lock);
    list_for_each_entry(tracker, &nv_rs_uvm_trackers, link) {
        if (va_space ? tracker->va_space != va_space :
                       mm && !nv_rs_uvm_file_has_mm(tracker->uvm_file, mm))
            continue;
        if (nv_rs_uvm_tools_deliver(tracker->state, tracker->queue.addr, tracker->control.addr, event))
            wake_up_all(&tracker->wait);
    }
    spin_unlock(&nv_rs_uvm_trackers_lock);
}

static void nv_rs_uvm_tools_copy_begin(struct nv_rs_uvm_copy_times *times, u32 gpu_id)
{
    times->taken = nv_rs_uvm_tools_active();
    if (times->taken) {
        times->cpu[0] = nv_rs_os_cpu_clock(3);
        times->gpu[0] = nv_rs_uvm_tools_gpu_time(gpu_id);
    }
}

static int nv_rs_uvm_tools_copy_end(struct nv_rs_uvm_copy_times *times, u32 gpu_id, int err)
{
    if (times->taken) {
        times->gpu[1] = nv_rs_uvm_tools_gpu_time(gpu_id);
        times->cpu[1] = nv_rs_os_cpu_clock(3);
    }
    return err;
}

int nv_rs_uvm_tools_copy(struct nv_rs_uvm_copy_times *times, u32 gpu_id, u64 dst, bool dst_video, u64 src,
                         bool src_video, u64 size)
{
    nv_rs_uvm_tools_copy_begin(times, gpu_id);
    return nv_rs_uvm_tools_copy_end(times, gpu_id, nv_rs_uvm_hmm_copy(gpu_id, dst, dst_video, src, src_video, size));
}

int nv_rs_uvm_tools_copy_pages(struct nv_rs_uvm_copy_times *times, u32 gpu_id, u32 count, const u64 *sys,
                               const u64 *vid, bool to_video)
{
    nv_rs_uvm_tools_copy_begin(times, gpu_id);
    return nv_rs_uvm_tools_copy_end(times, gpu_id, nv_rs_uvm_hmm_copy_pages(gpu_id, count, sys, vid, to_video));
}

void nv_rs_uvm_tools_migrated(const struct nv_rs_uvm_copy_times *times, const struct mm_struct *mm, u32 gpu_id,
                              bool to_gpu, int node, u8 cause, u64 address, u64 size)
{
    if (times->taken)
        nv_rs_uvm_tools_migration(mm, gpu_id, to_gpu, node, cause, address, size, times->cpu, times->gpu);
}

void nv_rs_uvm_tools_pages_moved(struct nv_rs_uvm_copy_times *times, const struct mm_struct *mm, u32 gpu_id,
                                 bool to_gpu)
{
    if (times->size)
        nv_rs_uvm_tools_migrated(times, mm, gpu_id, to_gpu, times->node, times->cause, times->address, times->size);
    times->size = 0;
}

void nv_rs_uvm_tools_page_moved(struct nv_rs_uvm_copy_times *times, const struct mm_struct *mm, u32 gpu_id, bool to_gpu,
                                int node, u8 cause, u64 address)
{
    if (!times->taken)
        return;
    if (times->size && (address != times->address + times->size || node != times->node || cause != times->cause))
        nv_rs_uvm_tools_pages_moved(times, mm, gpu_id, to_gpu);
    if (!times->size) {
        times->address = address;
        times->node = node;
        times->cause = cause;
    }
    times->size += PAGE_SIZE;
}

void nv_rs_uvm_tools_cpu_fault(const struct mm_struct *mm, u64 address, bool write)
{
    if (nv_rs_uvm_tools_active())
        nv_rs_uvm_tools_cpu_fault_event(mm, write, raw_smp_processor_id(), task_tgid_nr(current), task_pid_nr(current),
                                        address, KSTK_EIP(current));
}
