/* SPDX-License-Identifier: MIT */
#ifndef NV_RS_UVM_TOOLS_ADAPTER_H
#define NV_RS_UVM_TOOLS_ADAPTER_H
#include <linux/types.h>

struct mm_struct;

/* /dev/nvidia-uvm-tools: minor 1 of the nvidia-uvm major */
int nv_rs_uvm_tools_node_add(dev_t devno);
void nv_rs_uvm_tools_node_del(void);

/* Whether an event tracker exists. An event recorded without one is dropped, so callers ask first. */
bool nv_rs_uvm_tools_active(void);

/* One copy of HMM pages between system and video memory, with the times its migration events carry, and the run of
 * pages that nv_rs_uvm_tools_page_moved collects for the next event. */
struct nv_rs_uvm_copy_times {
    bool taken;
    u8 cause;
    int node;
    u64 cpu[2];
    u64 gpu[2];
    u64 address, size;
};
/* UvmEventMigrationCause */
#define NV_RS_UVM_CAUSE_USER      1
#define NV_RS_UVM_CAUSE_COHERENCE 2
#define NV_RS_UVM_CAUSE_PREFETCH  3
/* nv_rs_uvm_hmm_copy, timed while a tracker exists; under the RM API node lock as that. */
int nv_rs_uvm_tools_copy(struct nv_rs_uvm_copy_times *times, u32 gpu_id, u64 dst, bool dst_video, u64 src,
                         bool src_video, u64 size);
/* nv_rs_uvm_hmm_copy_pages, likewise. */
int nv_rs_uvm_tools_copy_pages(struct nv_rs_uvm_copy_times *times, u32 gpu_id, u32 count, const u64 *sys,
                               const u64 *vid, bool to_video);
/* The copied page moved: to video memory (`to_gpu`), or back to it from system memory of node `node`. */
void nv_rs_uvm_tools_migrated(const struct nv_rs_uvm_copy_times *times, const struct mm_struct *mm, u32 gpu_id,
                              bool to_gpu, int node, u8 cause, u64 address, u64 size);
/* A page of a copy of several moved, in the order of the addresses: neighbours with the same node and cause are one
 * event, told with the next page that is none, or by nv_rs_uvm_tools_pages_moved after the last one. */
void nv_rs_uvm_tools_page_moved(struct nv_rs_uvm_copy_times *times, const struct mm_struct *mm, u32 gpu_id, bool to_gpu,
                                int node, u8 cause, u64 address);
void nv_rs_uvm_tools_pages_moved(struct nv_rs_uvm_copy_times *times, const struct mm_struct *mm, u32 gpu_id,
                                 bool to_gpu);
/* The current task touched the page at `address` of `mm`, which is in video memory. */
void nv_rs_uvm_tools_cpu_fault(const struct mm_struct *mm, u64 address, bool write);
#endif
