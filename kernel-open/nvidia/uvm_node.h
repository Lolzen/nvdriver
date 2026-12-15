/* SPDX-License-Identifier: MIT */
#ifndef NV_RS_UVM_NODE_H
#define NV_RS_UVM_NODE_H
#include <linux/types.h>
struct device;
struct mm_struct;
struct vm_area_struct;
struct nv_rs_uvm_handle;
int nv_rs_uvm_node_init(void);
void nv_rs_uvm_node_exit(void);
void nv_rs_uvm_unmap_gpu_dev(struct device *dev);
void nv_rs_uvm_retire_pci_dma(struct device *dev);
void nv_rs_uvm_schedule_deferred_drain(void);
/* HMM H3a (uvm_node.c): the bound mm of a VA-space file for the pageable-fault service, and whether a VMA is one of
 * this module's mappings (uvm_vma_is_managed) */
struct mm_struct *nv_rs_uvm_mm_retain(struct nv_rs_uvm_handle *va);
void nv_rs_uvm_mm_release(struct nv_rs_uvm_handle *va);
bool nv_rs_uvm_vma_is_managed(struct vm_area_struct *vma);
void nv_rs_uvm_hmm_tree_gone(u32 gpu_id, u64 root_phys);
/* HMM step 3b (uvm_node.c): whether the UVM_MIGRATE call in progress names an HMM span its mm covers */
bool nv_rs_uvm_hmm_migrate_span_valid(void);
#endif
