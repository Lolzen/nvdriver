"""Host test of kernel-open/nvidia/uvm_tools_adapter.c, compiled unmodified: the order of the checks in
UVM_TOOLS_INIT_EVENT_TRACKER with the status each one gives, that every failure and the release give back the pinned
pages and the UVM file, and which trackers an event reaches. The commands and the events themselves are covered by
src/nvidia/src/uvm/tools_events_tests.rs."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NVIDIA_DIR = ROOT / "kernel-open/nvidia"

# not errno.h: the C library's own <errno.h> takes the numbers from <linux/errno.h>
LINUX_HEADERS = ("atomic", "cdev", "compat", "file", "fs", "list", "mm", "module", "poll", "sched", "slab",
                 "smp", "spinlock", "types", "uaccess", "version", "vmalloc", "wait")

MOCK_H = r"""
#ifndef MOCK_H
#define MOCK_H
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
typedef unsigned int __poll_t;

#define __user
#define PAGE_SIZE 4096UL
#define PAGE_ALIGNED(x) (!((x) & (PAGE_SIZE - 1)))
#define DIV_ROUND_UP_ULL(n, d) (((n) + (d) - 1) / (d))
#define GFP_KERNEL_ACCOUNT 0
#define FOLL_WRITE 1
#define VM_MAP 4
#define PAGE_KERNEL 0
#define EPOLLIN 0x1u
#define EPOLLERR 0x8u
#define EPOLLRDNORM 0x40u
#define THIS_MODULE NULL
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))

struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(name) struct list_head name = { &(name), &(name) }
static inline void list_add_tail(struct list_head *e, struct list_head *head)
{
    e->prev = head->prev;
    e->next = head;
    head->prev->next = e;
    head->prev = e;
}
static inline void list_del(struct list_head *e)
{
    e->prev->next = e->next;
    e->next->prev = e->prev;
}
#define list_for_each_entry(pos, head, member) \
    for (pos = container_of((head)->next, __typeof__(*pos), member); &pos->member != (head); \
         pos = container_of(pos->member.next, __typeof__(*pos), member))

typedef struct { int v; } atomic_t;
#define ATOMIC_INIT(i) { (i) }
#define atomic_read(a) ((a)->v)
#define atomic_inc(a) ((void)(a)->v++)
#define atomic_dec(a) ((void)(a)->v--)
#define smp_store_release(p, x) (*(p) = (x))
#define smp_load_acquire(p) (*(p))

typedef struct { bool held; } spinlock_t;
#define DEFINE_SPINLOCK(name) spinlock_t name = { false }
#define spin_lock(l) do { assert(!(l)->held); (l)->held = true; } while (0)
#define spin_unlock(l) do { assert((l)->held); (l)->held = false; } while (0)

typedef struct { int wakes; } wait_queue_head_t;
typedef struct { int waits; } poll_table;
#define init_waitqueue_head(w) ((w)->wakes = 0)
extern int wakes;
#define wake_up_all(w) ((void)(w)->wakes++, (void)wakes++)
#define poll_wait(file, w, table) ((void)(file), (void)(w), (void)(table)->waits++)

struct module;
struct inode;
struct file { const void *f_op; void *private_data; int refs; };
struct file_operations {
    struct module *owner;
    int (*open)(struct inode *, struct file *);
    int (*release)(struct inode *, struct file *);
    long (*unlocked_ioctl)(struct file *, unsigned int, unsigned long);
    long (*compat_ioctl)(struct file *, unsigned int, unsigned long);
    __poll_t (*poll)(struct file *, poll_table *);
};
struct cdev { const struct file_operations *ops; struct module *owner; };
void cdev_init(struct cdev *cdev, const struct file_operations *ops);
int cdev_add(struct cdev *cdev, dev_t dev, unsigned int count);
void cdev_del(struct cdev *cdev);
struct file *fget(unsigned int fd);
void fput(struct file *file);

struct page { int pins; };
struct vm_area_struct { unsigned long vm_start, vm_end; bool uvm; };
struct mm_struct { bool locked; };
struct task_struct { struct mm_struct *mm; int pid, tgid; };
extern struct task_struct *current;
#define task_pid_nr(t) ((t)->pid)
#define task_tgid_nr(t) ((t)->tgid)
#define raw_smp_processor_id() 3
#define KSTK_EIP(t) ((void)(t), 0x1234)
#define mmap_read_lock(mm) do { assert(!(mm)->locked); (mm)->locked = true; } while (0)
#define mmap_read_unlock(mm) do { assert((mm)->locked); (mm)->locked = false; } while (0)
struct vm_area_struct *find_vma(struct mm_struct *mm, unsigned long addr);
long pin_user_pages(unsigned long start, unsigned long count, unsigned int flags, struct page **pages);
void unpin_user_pages_dirty_lock(struct page **pages, unsigned long count, bool dirty);
int page_count(struct page *page);
void *vmap(struct page **pages, unsigned int count, unsigned long flags, int prot);
void vunmap(const void *addr);
void *mock_alloc(size_t size);
void mock_free(void *p);
#define kzalloc(size, gfp) mock_alloc(size)
#define kvmalloc_array(n, size, gfp) mock_alloc((n) * (size))
#define kfree(p) mock_free(p)
#define kvfree(p) mock_free(p)
unsigned long copy_from_user(void *to, const void *from, unsigned long n);
unsigned long copy_to_user(void *to, const void *from, unsigned long n);
#endif
"""

HARNESS = r"""
#include "mock.h"
#include "uvm_node.h"
#include "uvm_tools_adapter.h"

enum { INIT = 0x38, ENABLE = 0x3a };
enum { OK = 0, ILLEGAL = 0x16, NO_PERMISSION = 0x1b, BAD_ADDRESS = 0x1e, BAD_ARGUMENT = 0x1f, NO_MEMORY = 0x51 };
#define QUEUE 0x10000UL
#define CONTROL 0x40000UL

int wakes;
static struct mm_struct mm, other_mm;
static struct task_struct task = { &mm, 11, 10 };
struct task_struct *current = &task;
static const struct file_operations *fops;
static dev_t node;
static int fail_alloc, allocs, live, pinned, maps, gates;
static struct page pages[64];
static struct vm_area_struct vmas[] = {
    { QUEUE, QUEUE + 0x2000, false }, { QUEUE + 0x2000, QUEUE + 0x4000, false }, { 0x20000, 0x21000, true },
    { 0x22000, 0x23000, false }, { CONTROL, CONTROL + 0x1000, false },
};
/* fd 0 is no UVM file, 1 an mm file, 2 and 3 VA spaces */
static struct file files[4];
static int va_spaces[4];

void cdev_init(struct cdev *cdev, const struct file_operations *ops) { cdev->ops = ops; }
int cdev_add(struct cdev *cdev, dev_t dev, unsigned int count)
{
    assert(count == 1);
    fops = cdev->ops;
    node = dev;
    return 0;
}
void cdev_del(struct cdev *cdev) { assert(cdev->ops == fops); node = 0; }
int nv_rs_gate_enter(void);
void nv_rs_gate_exit(void);
int nv_rs_gate_enter(void) { gates++; return 0; }
void nv_rs_gate_exit(void) { gates--; }
struct file *fget(unsigned int fd)
{
    if (fd >= 4)
        return NULL;
    files[fd].refs++;
    return &files[fd];
}
void fput(struct file *file) { assert(file->refs > 0); file->refs--; }
bool nv_rs_uvm_file_is_uvm(const struct file *file) { return file != &files[0]; }
const void *nv_rs_uvm_file_va_space(const struct file *file)
{
    return file >= &files[2] ? &va_spaces[file - files] : NULL;
}
bool nv_rs_uvm_file_has_mm(const struct file *file, const struct mm_struct *of)
{
    return of == (file == &files[2] ? &mm : &other_mm);
}
bool nv_rs_uvm_vma_is_managed(struct vm_area_struct *vma) { return vma->uvm; }
u32 nv_rs_uvm_errno_status(int err) { return err == -ENOMEM ? NO_MEMORY : BAD_ADDRESS; }

struct vm_area_struct *find_vma(struct mm_struct *of, unsigned long addr)
{
    assert(of == &mm && mm.locked);
    for (size_t i = 0; i < sizeof(vmas) / sizeof(vmas[0]); i++)
        if (addr < vmas[i].vm_end)
            return &vmas[i];
    return NULL;
}
static long pin_limit;
long pin_user_pages(unsigned long start, unsigned long count, unsigned int flags, struct page **out)
{
    assert(mm.locked && flags == FOLL_WRITE && PAGE_ALIGNED(start));
    if (pin_limit < 0)
        return pin_limit;
    if (count > (unsigned long)pin_limit)
        count = pin_limit;
    for (unsigned long i = 0; i < count; i++)
        out[i] = &pages[pinned++];
    return count;
}
void unpin_user_pages_dirty_lock(struct page **of, unsigned long count, bool dirty)
{
    (void)of;
    assert(dirty);
    pinned -= count;
}
static int refs = 1;
int page_count(struct page *page) { (void)page; return refs; }
static bool fail_vmap;
void *vmap(struct page **of, unsigned int count, unsigned long flags, int prot)
{
    (void)of; (void)prot;
    assert(flags == VM_MAP);
    if (fail_vmap)
        return NULL;
    maps++;
    return calloc(count, PAGE_SIZE);
}
void vunmap(const void *addr) { maps--; free((void *)addr); }
void *mock_alloc(size_t size)
{
    if (++allocs == fail_alloc)
        return NULL;
    live++;
    return calloc(1, size);
}
void mock_free(void *p) { live -= !!p; free(p); }
unsigned long copy_from_user(void *to, const void *from, unsigned long n)
{
    if (!from)
        return n;
    memcpy(to, from, n);
    return 0;
}
unsigned long copy_to_user(void *to, const void *from, unsigned long n) { memcpy(to, from, n); return 0; }

/* Rust: a queue of 64-byte entries; an event is one byte, which the tracker takes when the enabled mask has its bit */
struct state { u64 count, mask; };
bool nv_rs_uvm_tools_route(u32 cmd, u32 *size, u32 *status);
bool nv_rs_uvm_tools_route(u32 cmd, u32 *size, u32 *status)
{
    *size = cmd == INIT ? 0x38 : 0x10;
    *status = cmd == INIT ? 0x30 : 8;
    return cmd == INIT || cmd == ENABLE;
}
u32 nv_rs_uvm_tools_init(void *state, u32 cmd, const u8 *block, u64 *queue_bytes, u64 *control_bytes);
u32 nv_rs_uvm_tools_init(void *state, u32 cmd, const u8 *block, u64 *queue_bytes, u64 *control_bytes)
{
    struct state *s = state;

    assert(cmd == INIT);
    memcpy(&s->count, block + 8, 8);
    if (s->count == 1)
        return BAD_ARGUMENT;
    *queue_bytes = s->count * 64;
    *control_bytes = s->count ? 528 : 80;
    return OK;
}
u32 nv_rs_uvm_tools_command(void *state, u32 cmd, const u8 *block, void *control, bool *wake);
u32 nv_rs_uvm_tools_command(void *state, u32 cmd, const u8 *block, void *control, bool *wake)
{
    assert(cmd == ENABLE && control);
    memcpy(&((struct state *)state)->mask, block, 8);
    *wake = true;
    return OK;
}
bool nv_rs_uvm_tools_poll(void *state, void *control);
bool nv_rs_uvm_tools_poll(void *state, void *control) { (void)state; return *(int *)control != 0; }
bool nv_rs_uvm_tools_deliver(void *state, void *queue, void *control, const void *event);
bool nv_rs_uvm_tools_deliver(void *state, void *queue, void *control, const void *event)
{
    if (!(((struct state *)state)->mask >> *(const u8 *)event & 1))
        return false;
    *(u8 *)queue = *(const u8 *)event;
    ++*(int *)control;
    return true;
}
static int migrations, cpu_faults;
static struct { u64 address, size; int from; u8 cause; } told[8];
void nv_rs_uvm_tools_migration(const struct mm_struct *of, u32 gpu_id, bool to_gpu, int from, u8 cause, u64 address,
                               u64 size, const u64 *cpu_times, const u64 *gpu_times);
void nv_rs_uvm_tools_migration(const struct mm_struct *of, u32 gpu_id, bool to_gpu, int from, u8 cause, u64 address,
                               u64 size, const u64 *cpu_times, const u64 *gpu_times)
{
    assert(of == &mm && gpu_id == 5 && to_gpu && migrations < 8);
    assert(cpu_times[0] < gpu_times[0] && gpu_times[0] < gpu_times[1] && gpu_times[1] < cpu_times[1]);
    told[migrations].address = address;
    told[migrations].size = size;
    told[migrations].from = from;
    told[migrations++].cause = cause;
}
void nv_rs_uvm_tools_cpu_fault_event(const struct mm_struct *of, bool write, u32 cpu, u32 pid, u32 thread, u64 address,
                                     u64 pc);
void nv_rs_uvm_tools_cpu_fault_event(const struct mm_struct *of, bool write, u32 cpu, u32 pid, u32 thread, u64 address,
                                     u64 pc)
{
    assert(of == &mm && write && cpu == 3 && pid == 10 && thread == 11 && address == 0x7000 && pc == 0x1234);
    cpu_faults++;
}
static u64 now;
u64 nv_rs_uvm_tools_gpu_time(u32 gpu_id);
u64 nv_rs_uvm_tools_gpu_time(u32 gpu_id) { assert(gpu_id == 5); return ++now; }
u64 nv_rs_os_cpu_clock(u32 which);
u64 nv_rs_os_cpu_clock(u32 which) { assert(which == 3); return ++now; }
int nv_rs_uvm_hmm_copy(u32 gpu_id, u64 dst, bool dst_video, u64 src, bool src_video, u64 size)
{
    assert(gpu_id == 5 && dst == 1 && dst_video && src == 2 && !src_video && size == PAGE_SIZE);
    ++now;
    return -EIO;
}
int nv_rs_uvm_hmm_copy_pages(u32 gpu_id, u32 count, const u64 *sys, const u64 *vid, bool to_video)
{
    assert(gpu_id == 5 && count == 2 && sys && vid && to_video);
    ++now;
    return 0;
}
void nv_rs_uvm_tools_record(const void *event, const void *va_space, const struct mm_struct *of);

static u32 init(struct file *file, u64 queue, u64 count, u64 control, s32 fd)
{
    u8 block[0x38] = {};
    u32 status = 0xdead;

    memcpy(block, &queue, 8);
    memcpy(block + 8, &count, 8);
    memcpy(block + 0x10, &control, 8);
    memcpy(block + 0x2c, &fd, 4);
    assert(fops->unlocked_ioctl(file, INIT, (unsigned long)block) == 0);
    memcpy(&status, block + 0x30, 4);
    assert(!mm.locked && !gates);
    return status;
}
/* A refused init leaves nothing behind. */
static void refused(u32 want, u64 queue, u64 count, u64 control, s32 fd)
{
    struct file file = {};
    u32 got = init(&file, queue, count, control, fd);

    if (got != want)
        fprintf(stderr, "status %#x, not %#x\n", got, want);
    assert(got == want && !file.private_data && !live && !pinned && !maps && !nv_rs_uvm_tools_active());
    for (int i = 0; i < 4; i++)
        assert(!files[i].refs);
}
static u32 enable(struct file *file, u64 mask)
{
    u64 block[2] = { mask, 0xdead };

    assert(fops->unlocked_ioctl(file, ENABLE, (unsigned long)block) == 0);
    return (u32)block[1];
}

int main(void)
{
    struct nv_rs_uvm_copy_times times = {};
    const u64 pair[2] = { 1, 2 };
    struct file a = { .private_data = &a }, b = {}, counters = {};
    poll_table table = {};
    u8 event = 2;

    assert(nv_rs_uvm_tools_node_add(0x100001) == 0 && node == 0x100001);
    pin_limit = 64;
    /* the checks in stock's order: the file, its VA space, the queue size, the queue, the control data */
    refused(NO_PERMISSION, 0, 1, 0, 9);
    refused(NO_PERMISSION, 0, 1, 0, 0);
    refused(ILLEGAL, 0, 1, 0, 1);
    refused(BAD_ARGUMENT, 0, 1, 0, 2);
    refused(BAD_ADDRESS, 0, 64, 0, 2);
    refused(BAD_ADDRESS, QUEUE + 8, 64, CONTROL, 2);
    refused(BAD_ADDRESS, QUEUE, 64, 0, 2);
    refused(BAD_ADDRESS, ~0UL & ~(PAGE_SIZE - 1), 128, CONTROL, 2);
    /* a range that ends in a hole, one of a UVM mapping, one below any mapping */
    refused(BAD_ARGUMENT, QUEUE + 0x3000, 128, CONTROL, 2);
    refused(BAD_ARGUMENT, 0x20000, 64, CONTROL, 2);
    refused(BAD_ARGUMENT, 0x21000, 64, CONTROL, 2);
    pin_limit = 1;
    refused(BAD_ARGUMENT, QUEUE, 128, CONTROL, 2);
    pin_limit = -EFAULT;
    refused(BAD_ADDRESS, QUEUE, 128, CONTROL, 2);
    pin_limit = 64;
    refs = (1 << 20) + 1;
    refused(BAD_ARGUMENT, QUEUE, 128, CONTROL, 2);
    refs = 1;
    fail_vmap = true;
    refused(NO_MEMORY, QUEUE, 128, CONTROL, 2);
    fail_vmap = false;
    for (int step = 1; step <= 3; step++) {
        allocs = 0;
        fail_alloc = step;
        refused(NO_MEMORY, QUEUE, 128, CONTROL, 2);
    }
    fail_alloc = 0;

    /* no tracker: no commands, no poll, and nothing measured or recorded */
    assert(fops->open(NULL, &a) == 0 && !a.private_data);
    assert(enable(&a, 4) == BAD_ARGUMENT);
    assert(fops->poll(&a, &table) == EPOLLERR && !table.waits);
    assert(fops->unlocked_ioctl(&a, 0x3e, 0) == -EINVAL);
    assert(fops->unlocked_ioctl(&a, ENABLE, 0) == -EFAULT);
    assert(nv_rs_uvm_tools_copy(&times, 5, 1, true, 2, false, PAGE_SIZE) == -EIO && now == 1);
    nv_rs_uvm_tools_migrated(&times, &mm, 5, true, 1, NV_RS_UVM_CAUSE_USER, 0x7000, PAGE_SIZE);
    nv_rs_uvm_tools_cpu_fault(&mm, 0x7000, true);
    assert(!migrations && !cpu_faults);
    assert(fops->release(NULL, &a) == 0);

    /* a queue over two mappings on VA space 2, one on VA space 3, and counters */
    assert(init(&a, QUEUE + 0x1000, 128, CONTROL, 2) == OK && pinned == 3 && maps == 2 && files[2].refs == 1);
    assert(init(&b, QUEUE, 64, CONTROL, 3) == OK && init(&counters, 0, 0, CONTROL, 2) == OK);
    assert(pinned == 6 && maps == 5 && files[2].refs == 2);
    /* a second init of a file is refused after all other checks, and changes nothing */
    assert(init(&a, QUEUE, 64, CONTROL, 9) == NO_PERMISSION && init(&a, QUEUE, 64, CONTROL, 2) == BAD_ARGUMENT);
    assert(pinned == 6 && maps == 5 && files[2].refs == 2);
    assert(enable(&a, 4) == OK && enable(&b, 4) == OK && wakes == 2);
    assert(fops->poll(&a, &table) == 0 && table.waits == 1);
    assert(fops->poll(&counters, &table) == EPOLLERR);

    nv_rs_uvm_tools_record(&event, &va_spaces[2], NULL);
    assert(fops->poll(&a, &table) == (EPOLLIN | EPOLLRDNORM) && fops->poll(&b, &table) == 0 && wakes == 3);
    nv_rs_uvm_tools_record(&event, NULL, &other_mm);
    assert(fops->poll(&b, &table) == (EPOLLIN | EPOLLRDNORM) && wakes == 4);
    nv_rs_uvm_tools_record(&event, NULL, NULL);
    assert(wakes == 6);

    now = 0;
    assert(nv_rs_uvm_tools_copy(&times, 5, 1, true, 2, false, PAGE_SIZE) == -EIO && now == 5);
    nv_rs_uvm_tools_migrated(&times, &mm, 5, true, 1, NV_RS_UVM_CAUSE_USER, 0x7000, PAGE_SIZE);
    nv_rs_uvm_tools_cpu_fault(&mm, 0x7000, true);
    assert(migrations == 1 && cpu_faults == 1);
    assert(told[0].address == 0x7000 && told[0].size == PAGE_SIZE && told[0].from == 1);
    assert(told[0].cause == NV_RS_UVM_CAUSE_USER);

    /* a copy of several pages: neighbours are one event, a gap, another node or another cause begins the next */
    now = migrations = 0;
    memset(&times, 0, sizeof(times));
    assert(nv_rs_uvm_tools_copy_pages(&times, 5, 2, pair, pair, true) == 0 && now == 5);
    nv_rs_uvm_tools_pages_moved(&times, &mm, 5, true);
    assert(!migrations);
    for (int page = 0; page < 6; page++)
        nv_rs_uvm_tools_page_moved(&times, &mm, 5, true, page == 5, page < 4 ? 2 : 3,
                                   0x10000 + (page + (page > 1)) * PAGE_SIZE);
    nv_rs_uvm_tools_pages_moved(&times, &mm, 5, true);
    assert(migrations == 4 && told[0].address == 0x10000 && told[0].size == 2 * PAGE_SIZE && told[0].cause == 2);
    assert(told[1].address == 0x13000 && told[1].size == 2 * PAGE_SIZE && told[1].from == 0);
    assert(told[2].address == 0x15000 && told[2].cause == NV_RS_UVM_CAUSE_PREFETCH && told[2].from == 0);
    assert(told[3].address == 0x16000 && told[3].size == PAGE_SIZE && told[3].from == 1);

    assert(fops->release(NULL, &a) == 0 && nv_rs_uvm_tools_active());
    nv_rs_uvm_tools_record(&event, NULL, NULL);
    assert(wakes == 7);
    assert(fops->release(NULL, &counters) == 0 && fops->release(NULL, &b) == 0);
    assert(!nv_rs_uvm_tools_active() && !live && !pinned && !maps && !files[2].refs && !files[3].refs);
    nv_rs_uvm_tools_node_del();
    assert(!node);
    puts("OK");
    return 0;
}
"""


class UvmToolsAdapter(unittest.TestCase):
    def test_trackers_and_events(self):
        compiler = shutil.which("cc")
        if not compiler:
            raise unittest.SkipTest("requires cc")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "linux").mkdir()
            (tmp / "mock.h").write_text(MOCK_H)
            for name in LINUX_HEADERS:
                (tmp / "linux" / f"{name}.h").write_text('#include "mock.h"\n')
            (tmp / "harness.c").write_text(HARNESS)
            subprocess.run([compiler, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-sign-compare",
                            "-Wno-unused-parameter", "-Wno-missing-field-initializers", "-UNDEBUG",
                            "-I", str(tmp), "-I", str(NVIDIA_DIR), str(NVIDIA_DIR / "uvm_tools_adapter.c"),
                            str(tmp / "harness.c"), "-o", str(tmp / "test")], check=True, timeout=120)
            out = subprocess.run([str(tmp / "test")], check=True, capture_output=True, text=True, timeout=60)
            self.assertEqual(out.stdout.strip(), "OK")


if __name__ == "__main__":
    unittest.main()
