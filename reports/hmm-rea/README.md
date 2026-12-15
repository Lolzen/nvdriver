# HMM for the 6xx driver profiles: architecture map (step 1 of the REA loop)

Status: **analysis only, no code yet.** Written 2026-12-09 for the AD10x (RTX 4090) path under the 615.71.09 profile.

Evidence classes, as AGENTS.md §1.3 asks:

- **[OGKM]**: the open kernel modules source of the release, here `open-gpu-kernel-modules` 615.71.09
  (`kernel-open/nvidia-uvm/`, `src/nvidia/src/kernel/gpu/mmu/`, `src/nvidia/src/kernel/rmapi/nv_gpu_ops.c`). Stock 615
  on the user's machine *is* this open module, so its source is the behaviour to match. The REA MCP tools were not
  available in the session that wrote this; every function named below still needs the REA pass against the
  615.71.09 `nvidia-uvm.ko`/`nv-kernel.o_binary` before its port (step 2).
- **[HW]**: trial `run-20261209-135225` on the 4090 (stock 615 reference and nvidia_rs, same userspace).
- **[CODE]**: the nvidia_rs tree at `upstream/master` `980e5454`.

## 1. What differs today

[HW] Stock 615 answers `UVM_PAGEABLE_MEM_ACCESS` with 1 and `UVM_MM_INITIALIZE` with `NV_OK`. nvidia_rs answers 0 and
`NV_WARN_NOTHING_TO_DO` (0x10006).

[CODE] `kernel/uvm_node.rs` passes `Environment::PROPRIETARY_BUILD` (`va_space_mm: false`, `pageable_memory: false`)
to every ioctl and mmap (`uvm/va_space.rs`), i.e. the closed 580 package's `nvidia-uvm.ko`, whose `uvm_linux.h` has
`UVM_CAN_USE_MMU_NOTIFIERS() == 0`.

## 2. When stock enables HMM [OGKM 615]

| Function | Condition |
|---|---|
| `UVM_IS_CONFIG_HMM()` (`uvm_linux.h:90`) | `CONFIG_HMM_MIRROR && CONFIG_DEVICE_PRIVATE && NV_MIGRATE_DEVICE_RANGE_PRESENT` |
| `UVM_CAN_USE_MMU_NOTIFIERS()` (`uvm_linux.h:121-125`) | `CONFIG_MMU_NOTIFIER` (`CONFIG_HMM_MIRROR && NV_MMU_INTERVAL_NOTIFIER` is `UVM_HMM_RANGE_FAULT_SUPPORTED()`, lines 100-104; this row said so before 2026-12-12) |
| `uvm_va_space_mm_enabled_system()` (`uvm_va_space_mm.c:167`) | `UVM_CAN_USE_MMU_NOTIFIERS() && uvm_enable_va_space_mm` (module parameter, default 1) |
| `uvm_va_space_mm_enabled(va_space)` | the above, and not `UVM_INIT_FLAGS_MULTI_PROCESS_SHARING_MODE` |
| `uvm_hmm_is_enabled_system_wide()` (`uvm_hmm.c:130`) | not `uvm_disable_hmm` (module parameter, default false), not Confidential Computing, `uvm_va_space_mm_enabled_system()` |
| `uvm_va_space_init_pageable_access` (`uvm_va_space.c:201`) | `pageable.access_enabled` = ATS enabled **or** `uvm_hmm_is_enabled_system_wide()` |
| `uvm_hmm_is_enabled(va_space)` (`uvm_hmm.c:147`) | system-wide, `va_space_mm` enabled, `pageable.access_enabled`, `pageable.cdmm_enabled` |
| `uvm_api_pageable_mem_access` (`uvm.c:989`) | returns `pageable.access_enabled` |

The user's kernel (Void 7.3.1) has `CONFIG_MMU_NOTIFIER=y`, `CONFIG_HMM_MIRROR=y`, `CONFIG_DEVICE_PRIVATE=y`.

Which GPUs: NVIDIA documents HMM for Turing and newer with the open module [ANN]. That has to be found in the code
(fault-buffer and devmem support per `parent_gpu`), not copied from the documentation.

## 3. What HMM is built on [OGKM 615]

`uvm_hmm.c` (4045 lines) does not stand alone. It works on the same `uvm_va_block_t` as managed memory:

- **Populate on GPU fault.** A kernel touching `malloc()` memory raises a replayable GPU fault. The fault service
  (`uvm_gpu_replayable_faults.c` → `uvm_hmm_va_block_service_locked`) makes the pages CPU-resident with
  `hmm_range_fault()` (`uvm_hmm.c:2477-2540`) and maps them into the GPU page tables of the VA space.
- **Invalidation.** Every HMM `va_block` has an `mmu_interval_notifier` (`mmu_interval_notifier_insert`,
  `uvm_hmm.c:663`). A CPU-side unmap, `munmap`, `fork` COW etc. invalidates the GPU mappings.
- **Migration to vidmem.** Device-private pages (`uvm_devmem.c`, `memremap_pages`) and `migrate_vma_setup()`
  (`uvm_hmm.c:557`), with copy-engine pushes, for `cudaMemPrefetchAsync`/`UVM_MIGRATE` and access-counter or
  fault-driven migration.
- **The mm.** `UVM_MM_INITIALIZE` and `uvm_va_space_mm_register` (`uvm_va_space_mm.c:182`) bind the VA space to
  `current->mm` (`mmgrab`) and tear it down on close.

There is no ioctl that announces a `malloc()` range in advance. **Without GPU fault servicing, HMM cannot work.**

## 4. What nvidia_rs has on AD10x [CODE]

- **No UVM GPU fault servicing on the GA10x/AD10x path.**
  - `uvm/replayable_faults.rs` and `kernel/fault_ring.rs` / `fault_owner.rs` drive the GV100 replayable fault buffer
    directly (`NV_PFB_PRI_MMU_FAULT_BUFFER_*(1)`, `0x100e38..`), polled by `nv_rs_uvm_fault_work_fn`
    (`kernel-open/nvidia/uvm_node.c`). That is the pre-GSP path.
  - On the GSP path `ga10x_gsp.rs` logs `MMU_FAULT_QUEUED` and does nothing: "nvidia_rs registers no UVM interrupt
    callback on this path; the fault stays in GSP-RM's buffer".
  - The `nvUvmInterfaceInitFaultInfo` export (`uvm_interface_ffi.rs` / `interface_dispatch.rs::init_fault_info`) hands
    out the GV100 ring; on AD10x there is none.
- **Managed memory is populated eagerly, not on fault.** `va_space.rs` "Not modelled: … managed memory (a range created
  by `mmap` is tracked but never populated)"; the backend hooks `managed_map_cpu_gpu` / `managed_prefetch_gpu` /
  `managed_unmap_gpu` map whole ranges up front. That is probably why the CUDA parity suite's managed-memory key
  passes without faults (not checked).
- `uvm/hmm.rs` (192 lines) is a state skeleton with no kernel side.

## 5. How stock gets replayable faults on a GSP client [OGKM 615]

1. UVM's `nvUvmInterfaceInitFaultInfo` → `nvGpuOpsInitFaultInfo` (`nv_gpu_ops.c:~9420`):
   - allocates the `MMU_FAULT_BUFFER` class (`NVB069_ALLOCATION_PARAMETERS`);
   - `NVB069_CTRL_CMD_FAULTBUFFER_GET_SIZE`, maps the buffer to the CPU;
   - `NVB069_CTRL_CMD_FAULTBUFFER_GET_REGISTER_MAPPINGS` for GET/PUT/INFO and the hub interrupt registers.
   - With Hopper CC and GSP-owned fault buffers a shadow buffer is used instead; not on AD10x.
2. The class constructor → `kgmmuFaultBufferReplayableAllocate` (`kern_gmmu.c:~1225`):
   - allocates `replayableFaultBufferSize` (from `NV2080_CTRL_INTERNAL_GMMU_GET_STATIC_INFO`) in CPU-RM;
   - as a GSP client, sends `NV2080_CTRL_CMD_INTERNAL_GMMU_REGISTER_FAULT_BUFFER` with the buffer's PTE array
     (`faultBufferPteArray`, `faultBufferSize`, `hClient`, `hObject`) to GSP-RM, which programs the HW buffer.
3. `kgmmuGetFaultRegisterMappings_TU102` (`arch/turing/kern_gmmu_tu102.c:~190`): GET/PUT/INFO are
   `NV_VIRTUAL_FUNCTION_PRIV_MMU_FAULT_BUFFER_{GET,PUT,INFO}(index)` in the BAR0 VF window; the interrupt is the
   `MC_ENGINE_IDX_REPLAYABLE_FAULT` vector. UVM then reads and replays the buffer itself (Ampere/Ada fault buffer
   HALs), as on Volta.

## 6. Plan (replaces H1–H5 in `WIP_STUFF_HANDOFF.md`)

Each step is a PR from `upstream/master`, REA-first (AGENTS.md §1), and only enabled when the step before it works.

| Step | Content | Depends on |
|---|---|---|
| **H0** | **Replayable GPU faults on AD10x.** Allocate the replayable buffer in the kernel side, `INTERNAL_GMMU_REGISTER_FAULT_BUFFER` to GSP-RM (615 and 580 layouts), read/replay through the VF window, AD10x fault-packet format, poll (as today on GV100) before an interrupt path; `nvUvmInterfaceInitFaultInfo` hands it to a stock `nvidia-uvm.ko` too. Test: a fault on an unmapped managed page is serviced instead of hanging. | — |
| **H1** | `Environment` from profile and kernel: 580 keeps the closed module's behaviour, a 6xx profile on a kernel with HMM support behaves like the open module (`uvm_disable_hmm`, `uvm_enable_va_space_mm`). Lands together with H2/H3, never alone. | H0 |
| **H2** | `va_space_mm`: `UVM_MM_INITIALIZE`, `mmgrab`, teardown, `mmu_interval_notifier` in a new `hmm_adapter.c` + Rust module + `tests/hmm-mock/`. | H1 |
| **H3** | Fault service for pageable addresses: `hmm_range_fault()`, GPU PTEs to the system pages, invalidation from the notifier. **First point at which `malloc()` memory works on the GPU.** | H0, H2 |
| **H4** | Migration: device-private pages, `migrate_vma_*`, `UVM_MIGRATE` on HMM ranges. | H3 |
| **H5** | Tests: mocks, QEMU guest, then a trial with a CUDA kernel on `malloc()` memory, against stock 615. | each step |

H0 also lets managed memory work on demand (faults) instead of only through eager population, which is how stock runs
it on Pascal and newer. Whether the 615 libcuda changes behaviour when `concurrentManagedAccess` changes has to be
checked in a capture before H0 is enabled.

## 7. Open questions

- The exact `NV2080_CTRL_INTERNAL_GMMU_REGISTER_FAULT_BUFFER` params layout in 580.178.04 and 615.71.09 (REA, and the
  profile tables).
- The AD10x fault packet (`clc369.h`): same 32-byte `NVC369_BUF_ENTRY` as Volta?
- Whether GSP-RM forwards the replayable-fault interrupt vector to CPU-RM on AD10x, or CPU-RM owns it (`intrGetVectorFromEngineId`).
- What the 615 libcuda queries additionally once `pageableMemAccess` is 1 (stock 615 capture with an HMM workload).

## 8. H0 notes (step 2 groundwork, [OGKM 615] unless marked)

- **Registration control.** `NV2080_CTRL_CMD_INTERNAL_GMMU_REGISTER_FAULT_BUFFER` = `0x20800a9b`, params
  `{ NvHandle hClient; NvHandle hObject; NvU32 faultBufferSize; NvU64 faultBufferPteArray[256] (8-aligned) }`, the same
  in the 580.178.04 and 615.71.09 headers. The control tables decoded from the binaries agree on 2064 bytes
  (`profile/v615_71_09/tables.rs:745`, flags `0x400c0`). Unregister is `0x20800a9c`. CPU-RM sends one PTE per 4 KiB
  page (`memdescGetPtePhysAddrs(..., AT_GPU, ...)`), at most 256 pages, size from `replayableFaultBufferSize` of
  `NV2080_CTRL_INTERNAL_GMMU_GET_STATIC_INFO`.
- **Registers.** `NV_VIRTUAL_FUNCTION_PRIV_MMU_FAULT_BUFFER_{LO,HI,GET,PUT,SIZE}(i)` at `0x3000 + i*32` (+0, +4, +8,
  +0xC, +0x10) in the VF window; the replayable buffer is index 1 (`NV_VIRTUAL_FUNCTION_PRIV_MMU_REPLAY_FAULT_BUFFER`).
  On a PF the window starts at BAR0 `0xB80000` (`gpuGetVirtRegPhysOffset_TU102`: `DRF_BASE(NV_VIRTUAL_FUNCTION_FULL_PHYS_OFFSET)`).
  GET: `PTR` 19:0, `GETPTR_CORRUPTED` 30 (write 1 to clear), `OVERFLOW` 31 (write 1 to clear); PUT: `PTR` 19:0 and the
  same two flags read-only. Source: `turing/tu102/dev_vm.h`. nvidia_rs already drives this window for TLB invalidates
  (`ga10x_mem.rs::tlb_invalidate`, `VfTlbInvalidate`).
- **Packet format.** Ada's UVM fault-buffer HAL is Ampere's (`uvm_hal.c`: AD100 → parent GA100, no own ops), which
  parses the Volta/Turing `NVC369_BUF_ENTRY`. So `uvm/fault_packet.rs` should apply unchanged; the Ampere
  `get_mmu_engine_type` override is the one difference to check.
- **Replay.** Stock UVM replays with a host method push on one of its own channels (`uvm_hal_turing_replay_faults`:
  `MEM_OP_A..D`, `TLB_INVALIDATE_REPLAY_START`/`START_ACK_ALL`, `MMU_TLB_INVALIDATE_TARGETED` on a dummy PDB). The VF
  register `NV_VIRTUAL_FUNCTION_PRIV_MMU_INVALIDATE` (`0x30B0`) also has a `REPLAY` field (5:3: `START` 1,
  `START_ACK_ALL` 2, `CANCEL_TARGETED` 3, `CANCEL_GLOBAL` 4, `CANCEL_VA_GLOBAL` 5). Using the register would avoid a
  kernel-owned channel on AD10x, but it is not what stock UVM does; decide after the REA pass whether the difference is
  observable (it is not visible to userspace, only in timing and in which engine carries the replay).
- **Interrupt.** Stock maps the `MC_ENGINE_IDX_REPLAYABLE_FAULT` vector (`intrGetVectorFromEngineId`); H0 can poll first,
  as `nv_rs_uvm_fault_work_fn` does on GV100.

### 8.1 H0 implementation state (offline; first hardware trial in 8.2)

- Core: `uvm/replayable_faults.rs` consumes a GSP-RM-owned buffer (`RingRegs::Vf`, `attach_gsp_owned`,
  `issue_vf_replay`). Unit tests 15/15 on the user's machine. Since the re-cut onto `master` the VF `GET`/`PUT`
  registers come from `uvm/r620_faults.rs` (#1231, derived from `FaultBufferRegMap::gh100`), the invalidate register
  from `gpu/ga10x_gsp.rs` (`VF_MMU_INVALIDATE`), and the kernel takes the control numbers, parameter sizes and the
  buffer geometry (`GmmuStaticInfo::replayable`) from `r620_faults` too; H0 adds no second copy of them.
- Kernel: `src/nvidia/kernel/ga10x_faults.rs`, behind `ga10x_replayable_faults=1` (default 0), Ampere GA10x and Ada
  only (`!mem.v3`).
  - `link` (from `ga10x::publish_facts`, after `rusd_link`): `0x20800a59` -> size; coherent sysmem buffer
    (`nv_rs_uvm_alloc_fault_buffer`); `0x20800a9b` with GSP-RM's internal client/subdevice and one address per 4 KiB
    page; ring attached to the VF window; poll worker started. A lost register answer leaves the buffer to GSP-RM.
  - `unlink` (in `Ga10xGpu::teardown`, before `gsp.fini`): stop consuming, `0x20800a9c`. `release` after `gsp.fini`:
    free only when GSP-RM's DMA is confirmed stopped; a quarantined GPU keeps the buffer.
  - Service: the GV100 poll worker (`nv_rs_uvm_fault_work_fn`) now also walks the GA10x buffers
    (`rmapi_node::service_replayable_faults`), with the existing `ManagedFaultMapper`.
- Deviations from stock, all on purpose: registration at GSP-RM boot instead of at UVM's first GPU retain, internal
  handles instead of the `MMU_FAULT_BUFFER` object's, polling instead of the replayable-fault interrupt, replay by
  register instead of a host push.
- Open for the trial: whether CUDA's VA spaces on AD10x fault replayably at all (the faulting flag of the VA space
  UVM registers); what GSP-RM logs on register/unregister; the Xid 31 print for a cancelled fault shows channel 0
  on GA10x (`nv_rs_rmapi_rc_recover_fault` knows only native GPUs).

### 8.2 H0 hardware trial (2026-12-09, RTX 4090 AD102, 615.71.09 GSP-RM, [HW])

Run `run-20261209-155907` of `tools/ada_single_gpu_trial.sh` with `ga10x_replayable_faults=1` on `342ceb62`
(through `wip-stuff`).

- Registration: `fault buffer registered (DMA address, bytes, status) … 54000 0 0`. GSP-RM reported 0x54000 bytes
  (84 pages, 10 752 packets of 32 bytes), `0x20800a9b` returned `NV_OK`.
- Service: one pass during the parity suite, `UVM replayable fault batch serviced: raw=128 mapped=1 replays=1`. The
  open question from 8.1 is answered: CUDA's VA spaces on AD10x do fault replayably, packets arrive in the VF-window
  ring, and a replay through `PRIV_MMU_INVALIDATE` lets the faulting work continue.
- Result: `uvm_managed_ok` true, `uvm_managed_digest` `0x5050221f` equal to stock 615, `concurrent_managed_access` 1
  as in stock. All other parity digests equal stock. No `TLB invalidate timed out`, no `service pass failed`, no Xid,
  taint unchanged, no stuck task.
- Not covered by this run: teardown (`0x20800a9c` and `release`); the trial leaves `nvidia_rs` loaded. The cancel
  path (non-replayable outcome) did not occur.
- Still open: the REA pass against the closed 615 binaries; whether the 128 raw packets for a single mapped page are
  duplicates of one fault (the coalescing count is not logged).

## 9. H1: the environment from profile and kernel (offline, inert)

Code on `pr/uvm-hmm-h1` (stacked on `pr/uvm-hmm-v2`). Evidence [OGKM 615]; the REA pass against the closed
615.71.09 `nvidia-uvm.ko` is still owed, as for every step here.

- Core `uvm/va_space.rs`:
  - `Environment::stock(ModuleConfig)` gives what the stock module has at load. Without a driver profile it is
    `PROPRIETARY_BUILD`. With a 6xx profile:
    - `va_space_mm` = `CONFIG_MMU_NOTIFIER && uvm_enable_va_space_mm`
    - `pageable_memory` = `UVM_IS_CONFIG_HMM() && !uvm_disable_hmm && va_space_mm`
    - ATS and Confidential Computing are false: neither is supported.
  - `Environment::limited_to(HmmSupport)` keeps only what the kernel side implements. An mm needs H2; pageable
    memory needs H2 and H3.
  - Tests: `environment_follows_the_stock_module_at_load`, `module_config_bits_name_each_input`,
    `environment_is_limited_to_the_implemented_hmm_steps`.
- Kernel:
  - `uvm_node.c` reports `CONFIG_MMU_NOTIFIER`, `UVM_IS_CONFIG_HMM()` and the stock parameters
    `uvm_enable_va_space_mm` (int, default 1) and `uvm_disable_hmm` (bool, default false) once at load
    (`nv_rs_uvm_set_module_config`).
  - `migrate_device_range()` is probed in `kernel-open/compat_probes.mk` (`NV_RS_HAVE_MIGRATE_DEVICE_RANGE`).
  - `uvm_node.rs` builds every request's environment from that word and the active profile, limited to
    `HMM_SUPPORT`.
- **`HMM_SUPPORT` is `HmmSupport::NONE`**, so H1 changes no reply yet: `UVM_PAGEABLE_MEM_ACCESS` stays 0 and
  `UVM_MM_INITIALIZE` stays `NV_WARN_NOTHING_TO_DO` until H2 sets `va_space_mm` and H3 sets `pageable_faults`. This is
  the "never alone" rule of §6 in code.
- Not modelled yet (H2/H3): the per-VA-space `pageable.cdmm_enabled` (set at `UVM_REGISTER_GPU` from the GPU's NUMA
  mode, `uvm_va_space.c:845-850`) that `uvm_hmm_is_enabled(va_space)` also needs, and `migrations_enabled`
  (`uvm_disable_sam_migration`, `UVM_INIT_FLAGS_DISABLE_PAGEABLE_MIGRATIONS`, the `!UVM_CAN_USE_DEVICE_PRIVATE_MEMREMAP_PAGES()` hack).


## 10. H2: the VA space's mm (offline)

Code on `pr/uvm-hmm-h2` (stacked on `pr/uvm-hmm-h1`). Evidence [OGKM 615] (`kernel-open/nvidia-uvm/uvm.c`,
`uvm_va_space_mm.c`, `uvm_va_space.c`, `uvm_user_channel.c`); the REA pass against the closed 615.71.09
`nvidia-uvm.ko` is still owed.

- `HMM_SUPPORT` (`kernel/uvm_node.rs`) now has `va_space_mm: true`, `pageable_faults: false`. Under a 6xx profile on a
  kernel with `CONFIG_MMU_NOTIFIER` and `uvm_enable_va_space_mm` (default 1), a VA space outside multi-process sharing
  mode has an mm association, as in stock. Under 580.178.04 (no profile) nothing changes.
- **References** (`kernel-open/nvidia/uvm_node.c`, per file handle):
  - `UVM_INITIALIZE` keeps the creating mm with `mmgrab` (`uvm_va_space_mm_register`, `uvm_va_space_mm.c:182-216`).
    Stock does this under the mmap write lock together with the VA space's creation; here it follows the core's
    `UVM_INITIALIZE` under the UVM lock, which is what serializes concurrent initializers. The
    `__mmu_notifier_register` stock adds for pageable access belongs to H3.
  - `UVM_MM_INITIALIZE` takes `mmget_not_zero` on that mm, and the call binds it only with that reference
    (`!mm || !mmget_not_zero(mm)` is `NV_ERR_PAGE_TABLE_NOT_AVAIL`, `uvm.c:110-114`). A bound mm file keeps the user
    reference and the VA-space file (`fget`); otherwise both are dropped after the locks.
  - Closing the mm file (`uvm_release_mm`, `uvm.c:231-247`): `nv_rs_uvm_file_mm_shutdown`, then `mmdrop`, `mmput` and
    `fput`, in stock's order and with no lock held (`mmput` can tear the mm down, which closes this module's VMAs).
  - Closing a VA-space file whose mm was never bound drops the `mmgrab` (`uvm_va_space_destroy`, `uvm_va_space.c:648-649`).
- **Core** (`uvm/va_space.rs`):
  - `VaSpace::bind_mm` is the one `uvm_api_mm_initialize` decision for the host model (`File`) and the kernel's
    `KernelFile` (the two copies of it are gone); `NV_ERR_IN_USE` is now `status::IN_USE`.
  - `VaSpace::mm_shutdown` (`uvm_va_space_mm_shutdown`, `uvm_va_space_mm.c:328-427`): `disallow_new_registers`, every
    user channel stopped and then detached, `user_channels_stopped`, the mm `RELEASED`. A GPU VA space with an
    unconfirmed stop keeps its channels mapped, as in `remove_gpu_va_space`.
  - After it, `UVM_REGISTER_GPU` answers `NV_ERR_PAGE_TABLE_NOT_AVAIL` (`uvm_va_space.c:892-896`, after the
    duplicate check, the GPU released again) and `UVM_REGISTER_CHANNEL` `NV_ERR_INVALID_STATE` (`uvm_user_channel.c:557-558`,
    before the duplicate check). `UVM_REGISTER_GPU_VASPACE` already needed an alive mm.
- **Not done in H2, and why:** the replayable fault buffers are not flushed and nothing waits for retainers, because
  no fault or worker path takes the mm before H3; `nvUvmInterfaceUnsetPageDirectory` stays with the GPU VA space's
  destruction (it has no effect on accesses outside MPS, and these VA spaces are not MPS servers). Both come with H3.
- **What changes on the card:** `UVM_MM_INITIALIZE` answers `NV_OK` as stock 615 (was `NV_WARN_NOTHING_TO_DO`), and
  `UVM_REGISTER_GPU_VASPACE` before it answers `NV_ERR_PAGE_TABLE_NOT_AVAIL`, as stock. `UVM_PAGEABLE_MEM_ACCESS`
  stays 0 until H3.
- Tests (core): `kernel_mm_initialize_needs_a_live_mm`, `mm_shutdown_stops_and_detaches_the_channels_and_closes_registration`.

## 11. H3: GPU faults on pageable addresses (plan, step 1 of the REA loop)

Status: **analysis and plan, no code yet** (2026-12-13). Evidence [OGKM 615] (`kernel-open/nvidia-uvm/uvm_hmm.c`,
`uvm_gpu_replayable_faults.c`, `uvm_va_space_mm.h`); [HW] from the nvdiag runs of 2026-12-13; [CODE] the tree at
`pr/uvm-hmm-h2`. The REA pass against the closed 615.71.09 `nvidia-uvm.ko` is still owed.

### 11.1 What stock does on a GPU fault at a `malloc()` address [OGKM 615]

1. **Dispatch** (`service_fault_batch_dispatch`, `uvm_gpu_replayable_faults.c:1940-2000`): a fault outside every UVM
   `va_range` goes to `uvm_hmm_va_block_find_create` when the VA space has an mm, else it is `NV_ERR_INVALID_ADDRESS`
   (cancelled).
2. **Locks** (`service_fault_batch`, `:2280-2300`; `uvm_va_space_mm_retain_lock`, `uvm_va_space_mm.h:155-161`): per VA
   space of the batch, the service **retains the mm and takes `mmap_lock` for read before the VA space lock**. Lock
   order: mmap_lock → VA space → VA block. Faults are fetched and translated to a VA space before any of these.
3. **HMM block** (`hmm_va_block_find_create`, `uvm_hmm.c:603-689`): `find_vma`, a `uvm_va_block_t` over the
   `UVM_VA_BLOCK_SIZE` (2 MiB) aligned interval clipped to holes between `va_range`s and other HMM blocks, and an
   `mmu_interval_notifier_insert` over exactly that interval (`uvm_hmm_notifier_ops`).
4. **Service** (`uvm_hmm_va_block_service_locked`, `:3050-3203`): with device-private memory (`gpu->parent->devmem`) the
   pages are migrated to vidmem (`migrate_vma_*`). Making them CPU-resident goes through `hmm_make_resident_cpu`
   (`:2479-2541`): `hmm_range_fault` with `HMM_PFN_REQ_FAULT` (`| HMM_PFN_REQ_WRITE` for a write fault or a writable
   VMA), the VA block lock dropped around it, `mmu_interval_read_begin` before and the block's `changed` counter after
   (retry on `-EBUSY` or a change); `VM_IO | VM_PFNMAP` VMAs go through `uvm_populate_pageable_vma` instead.
5. **Invalidation** (`hmm_invalidate`, `:416-517`): ignores `MMU_NOTIFY_SOFT_DIRTY`/`RELEASE`; returns false when
   `!mmu_notifier_range_blockable` (only the OOM reaper); otherwise takes the VA block lock, bumps `changed`,
   `mmu_interval_set_seq`, unmaps every GPU mapping of the clipped region and waits for it, `munmap` bookkeeping on
   `UNMAP`/`CLEAR`, and drops the stale `struct page` pointers. Linux handles the CPU side.

### 11.2 What nvidia_rs has [CODE]

- H0 (`kernel/ga10x_faults.rs`) fetches replayable faults on AD10x and hands each to `FaultPageMapper::map_fault_page`;
  `uvm_node.rs::ManagedFaultMapper` maps only managed ranges (pages nvidia_rs allocated) into its GPU page trees
  (`PAGE_TREES`) and answers `FaultMapResult::Cancel` for any other address.
- The worker (`nv_rs_uvm_fault_work_fn`, `uvm_node.c`) is a kworker that **trylocks the RM API node lock and then
  `nv_rs_uvm_lock`** and does fetch, map and replay under both. The mmap path takes the same locks with `mmap_lock`
  held (mmap_lock → UVM lock).
- H0 is off by default (`ga10x_replayable_faults=0`); without a registered fault buffer no GPU fault reaches nvidia_rs
  at all.
- H2: the VA-space file holds the creating mm (`mmgrab`), the mm file a user reference (`mmget`); there is no
  retain/release for other users of the mm yet.

### 11.3 The rule that shapes H3

`hmm_range_fault` takes `mmap_lock` and may sleep; the invalidate callback runs with the mm's locks held and needs ours.
So **no `mmap_lock` while holding `nv_rs_uvm_lock` or the RM API node lock**: a pageable fault is found under our
locks, serviced with our locks dropped (mm retained, `mmap_lock` read, `hmm_range_fault`), and mapped after retaking
them, guarded by the interval notifier's sequence number. This is stock's order (11.1 step 2), split in two because
our fetch needs our locks.

### 11.4 Steps (each one PR on top of the last, gate per push)

| Step | Content |
|---|---|
| **H3a** | Kernel facilities, no caller yet: `hmm_adapter.c` (one facility: HMM) with `mmu_interval_notifier_insert/remove` whose invalidate calls into Rust, one-region `hmm_range_fault` (`HMM_PFN_REQ_FAULT`/`WRITE`, `mmu_interval_read_begin`/`retry`), `dma_map_page` for the GPU, `__mmu_notifier_register` at `UVM_INITIALIZE` once pageable access is on (`uvm_va_space_mm_register`). The mm's retainer count with the wait in `mm_shutdown` (`uvm_va_space_mm_retain`/`release`, the part H2 left out). |
| **H3b** | Fault split: `ManagedFaultMapper` answers a new `FaultMapResult::Defer` for an address outside every range of a VA space whose mm is alive; the batch replays only after the deferred faults are serviced. A deferred pass with our locks dropped: retain the mm, `mmap_lock` read, `find_vma` (none or `!uvm_hmm_vma_is_valid` → cancel, as stock), HMM block (2 MiB, clipped to managed/external ranges, notifier inserted), `hmm_range_fault`; then our locks, sequence check (retry on change), PTEs for the system pages in the VA space's GPU page tree, TLB invalidate, replay. |
| **H3c** | Invalidation and teardown: the notifier unmaps the block's GPU PTEs (TLB invalidate), unmaps the DMA addresses and bumps the sequence; `mm_shutdown` and VA-space destroy remove every notifier (with our locks dropped: `mmu_interval_notifier_remove` waits for a running invalidate) and flush the fault buffer (the H2 item). |
| **H3d** | Switch on: `hmm_support().pageable_faults` (was the constant `HMM_SUPPORT`, §11.10), per-VA-space `pageable.cdmm_enabled` (`uvm_va_space.c:845-850`), `UVM_PAGEABLE_MEM_ACCESS` = 1 only on a GPU whose replayable fault buffer is registered (H0), else 0 as today. |
| **H3e** | Tests: core unit tests for the block table and sequence handling; then a trial with a CUDA kernel on `malloc()` memory (nvdiag), against stock 615. |

### 11.5 Deliberate deviation until H4

Stock migrates the pages to vidmem on a GPU fault (device-private pages, `migrate_vma_*`). H3 maps the system pages
into the GPU page table where they are (CPU residency, remote GPU mapping), which stock also does when its policy keeps
pages on the CPU. Migration is H4. Until then a CUDA kernel on `malloc()` memory works but reads system memory over
PCIe.

### 11.6 H3a (code, no caller yet)

- `kernel-open/nvidia/hmm_adapter.c`/`.h` (new; facility: HMM): `nv_rs_hmm_register_mm` (`__mmu_notifier_register(NULL,
  mm)` under the mmap_lock for write), `nv_rs_hmm_notifier_insert`/`_remove` (`mmu_interval_notifier`, cookie for H3c),
  `nv_rs_hmm_vma_check` (`uvm_hmm_vma_is_valid`), `nv_rs_hmm_range_fault` (`mmu_interval_read_begin` + `hmm_range_fault`,
  `HMM_PFN_REQ_FAULT` and `WRITE` on request, no device-private owner until H4), `nv_rs_hmm_read_retry`, `nv_rs_hmm_lock`,
  `nv_rs_hmm_dma_map`/`_unmap` (no page reference: valid until the invalidation). The invalidate callback ignores
  soft-dirty/release, refuses non-blockable ranges and advances the sequence under `nv_rs_hmm_mutex`; unmapping GPU
  PTEs is H3c. Without `CONFIG_HMM_MIRROR` and `CONFIG_MMU_NOTIFIER` every entry point answers `-EOPNOTSUPP`.
- `uvm_node.c`: the mm's retainers (`nv_rs_uvm_mm_retain`/`_release`, `mm_alive` set by the bind, cleared at the mm
  file's shutdown, the release waits for the last retainer before `mmdrop`/`mmput`), `nv_rs_uvm_vma_is_managed`, and
  after `UVM_INITIALIZE`, with no lock held, `nv_rs_hmm_register_mm` when the VA space has pageable access
  (`nv_rs_uvm_file_pageable_access`, false until H3d); a failed registration leaves the VA space out of the
  pageable-fault service.

### 11.7 H3b, part 1 (core, no fault is deferred yet)

- **Fault to VA space** [S: `uvm_gpu.c:3834` `uvm_parent_gpu_fault_entry_to_va_space`, 615]: the module keys each
  registered user channel by its instance block (`instance_ptr`, address and aperture) and resolves a fault packet's
  `instance_ptr` to the channel's GPU VA space. `ChannelInfo` now carries the instance block (`InstancePtr`), the
  registered channel keeps it, and `VaSpace::fault_gpu_va_space` answers the lookup for its own channels. The GA10x
  retain path reports the video-memory instance block nvdriver allocated for the GSP-RM channel (`Chan::inst`), the
  pre-GSP path the RM channel's `Instance` (aperture mapped by `InstAperture::of_instance_block`, the same encoding
  as the fault packet's `INST_APERTURE`).
- **Deferred faults** [S: `service_fault_batch`, `uvm_gpu_replayable_faults.c`]: the module services every fault of
  a batch, pageable ones included, before `push_replay_on_gpu`. A new `FaultMapResult::Defer` lets the mapper keep a
  fault it cannot service under the fault worker's locks (§11.3). The batch's replay and cancel are then held
  (`ReplayableFaultRing::held_batch`), nothing new is fetched, and `complete_deferred` issues them once the deferred
  faults' results are known. The per-fault accounting is one type, `BatchTally`, for both passes.
- Inert: no mapper returns `Defer` before H3b part 2, which also guarantees that every held batch completes.

### 11.8 H3b, part 2 (kernel: the deferred pass, still inert)

- **Defer** [S: `service_fault_batch_dispatch`, `uvm_gpu_replayable_faults.c:1940-2000`]: a fault outside every managed
  range resolves to its VA space by instance block (§11.7). If that VA space has pageable memory access, the mapper
  queues the fault (`DEFERRED`, at most one batch of 32 per ring) and returns `Defer`; otherwise it cancels, as before.
- **The pass** (`uvm_node.c`, the fault worker): under the UVM lock it retains each deferred fault's mm
  (`nv_rs_uvm_mm_retain`, which also keeps the VA-space file: the mm file's release waits for the last retainer).
  Without our locks, under `mmap_read_lock` (taken first, `uvm_va_space_mm.h:155`), it checks the VMA
  (`uvm_hmm_vma_is_valid`), finds or creates the HMM block and runs `hmm_range_fault` on the page
  (`hmm_make_resident_cpu`, `uvm_hmm.c:2479`). It then retakes the locks (try only, as the worker always does) and
  `nv_rs_hmm_lock`. If any page changed (`mmu_interval_read_retry`, or `-EBUSY`), the batch stays held and the next run
  of the worker starts the pass again. Otherwise each page gets its DMA address for the GPU and its PTE (read-only
  unless `HMM_PFN_WRITE`), and the held batches replay or cancel (`complete_deferred`). A fault whose mm is gone, whose
  VMA is invalid or whose page cannot be had is cancelled.
- **HMM blocks** [S: `hmm_va_block_find_create`, `uvm_hmm.c:603-689`]: per VA space and GPU, the 2 MiB-aligned block
  around the fault clipped to its VMA and to the blocks around it, each with an MMU interval notifier, inserted under
  `mmap_lock` as the module does (the notifier was registered at `UVM_INITIALIZE`; without that registration no block
  is made). They go after the mm file's release saw the last retainer leave, before the mm is dropped
  (`uvm_hmm_va_space_destroy`).
- **Not yet (H3c, done in §11.9)**: an invalidation only advances the notifier sequence. The GPU PTEs of an invalidated range stay
  and its pages are neither unmapped from the GPU nor released from DMA until the VA space goes, so nothing may switch
  pageable access on before H3c. The invalidation will need the GPU page tree under the UVM lock, which ranks above
  `nv_rs_hmm_lock`; H3c has to resolve that ordering (the module takes the block lock inside the notifier).

### 11.9 H3c (invalidation unmaps the GPU side, as stock)

- **Stock** [S: `hmm_invalidate`, `uvm_hmm.c:416-517`, 615]: under the block lock the callback advances the sequence,
  unmaps the range on every GPU that maps it (`uvm_va_block_unmap`), waits for the TLB invalidate (`uvm_tracker_wait`;
  UVM pushes `MEM_OP` TLB invalidates on its own channel, `uvm_hal_ampere_host_tlb_invalidate_va`) and removes the
  CPU chunks. HMM chunks hold no page reference (`uvm_pmm_sysmem.c:507`): safety comes from the synchronous unmap.
- **Here**: the callback (`hmm_adapter.c`, `nv_rs_hmm_lock` held) calls `nv_rs_uvm_hmm_invalidate` (`uvm_node.c`):
  it clears the block's GPU PTEs in the range with CPU stores into the page tables (the worker recorded each PTE's
  place when it mapped the page, `HmmPteSlot`; a table stays until its tree is destroyed), invalidates the GPU's TLB
  and waits for it, then unmaps the pages' DMA. Same order as stock, synchronous, no page reference.
- **TLB invalidate without the RM API lock**: nvdriver has no UVM channel on a GPU run by GSP-RM, so the invalidate
  goes through the VF registers `NV_VIRTUAL_FUNCTION_PRIV_MMU_INVALIDATE(_PDB)` (every PDB), as CPU-RM itself does on
  such a GPU [S: `kgmmuCommitTlbInvalidate_TU102`, `kern_gmmu_tu102.c:95`] and as `ga10x_flush` already did. RM
  serializes that register sequence under its GPU lock; here every issuer (TLB invalidates in `ga10x_mem.rs`, VF fault
  replays through `RegisterIo::begin_mmu_invalidate`) takes one host spinlock (`nv_rs_mmu_invalidate_lock`,
  `pci_adapter.c`), so the callback can issue one while another thread holds the RM API lock. Pageable faults are
  deferred only on GPUs run by GSP-RM; a pre-GSP GPU would need its own path.
- **Trees that go**: `SysmemPageTree::destroy` (UVM lock held) reports `(gpu_id, root_phys)` to
  `nv_rs_uvm_hmm_tree_gone` before freeing the tables; the blocks drop the PTE records and DMA mappings in it.
- **Lock order**: RM API node lock, UVM lock, `nv_rs_hmm_lock`, invalidate spinlock. Nothing allocates under
  `nv_rs_hmm_lock` (reclaim can call the callback): the worker makes the 4 KiB table before it takes the lock
  (`nv_rs_uvm_fault_deferred_prepare`). The callback takes only `nv_rs_hmm_lock` and the spinlock.
- Still off: H3d switches pageable access on.

### 11.10 H3d (switched on with the replayable fault service)

- **Stock** [S: `uvm_va_space_init_pageable_mem_access_enabled`, `uvm_va_space.c:188-202`; `uvm_hmm_is_enabled`,
  `uvm_hmm.c:146-152`, 615]: `pageable.access_enabled` when the VA space has its mm, `UVM_INIT_FLAGS_DISABLE_PAGEABLE_ACCESS`
  is clear and HMM is on system wide (kernel config, `uvm_disable_hmm` false); `UVM_PAGEABLE_MEM_ACCESS` and
  `..._ON_GPU` report it (`uvm.c:993`, `uvm_gpu.c:4247`). `cdmm_enabled` is set at the first GPU registration to
  `!numa.enabled` for a discrete GPU (`uvm_va_space.c:843-851`): true for every GPU nvdriver runs (no NUMA mode, no
  integrated GPU), so it adds no condition here.
- **Here**: the constant `HMM_SUPPORT` became `hmm_support()` (`kernel/uvm_node.rs`). Its `pageable_faults` is true
  while a GPU run by GSP-RM has its replayable fault buffer registered (`ga10x_faults::any_registered`, i.e.
  `ga10x_replayable_faults=1`, MMU v2). The core's `Environment` then gives stock's answer above.
- **Deviation**: stock always services replayable faults; nvdriver's service is opt-in. Without it no pageable
  address could be serviced, so pageable access stays off and libcuda keeps to managed and device memory, as before.
  The answer is taken per request: a VA space made before the buffer was registered has no MMU notifiers on its mm
  (§11.6), makes no HMM block and cancels its pageable faults; the buffer is registered when GSP-RM boots, before a
  client can open the GPU.
- **On the card** (H3e): a CUDA kernel reading and writing `malloc()` memory, then the CPU reading it back; a
  `munmap`/`free` while a kernel runs (invalidation); `mprotect` to read-only (write fault cancelled).

## 12. H4: migration to video memory (`migrate_vma_*`), plan

H3 maps a pageable page where the CPU has it (§11.5). Stock 615 migrates it to the faulting GPU's video memory when its
residency policy says so, through ZONE_DEVICE private pages. Evidence below is [S] OGKM 615.71.09 source; the closed
binaries were not inspected.

### 12.1 What stock does

- **Device-private pages per GPU** [S: `uvm_devmem_init`, `uvm_devmem.c:521-546`; `devmem_alloc_pagemap`, `:221-260`]:
  one `MEMORY_DEVICE_PRIVATE` pagemap of `max_allocatable_address` bytes (the GPU's allocatable video memory), from
  `request_free_mem_region` + `memremap_pages`, `owner = &g_uvm_global`. A GPU page's PFN is
  `(pagemap.range.start + chunk->address) >> PAGE_SHIFT` (`uvm_devmem_get_gpu_pfn`, `:262-268`). Ops
  (`uvm_devmem_ops`, `:192-200`): `page_free` frees the GPU chunk (`devmem_page_free`, `:161-168`, lazily through
  `va_block_lazy_free`), `migrate_to_ram` is the CPU fault on such a page (`devmem_fault`, `:176-185` ->
  `uvm_va_space_cpu_fault_hmm`). Skipped without HMM or when `UVM_CAN_USE_DEVICE_PRIVATE_MEMREMAP_PAGES()` is false; the
  range is kept for reuse when the GPU goes (`uvm_devmem_deinit`, `:548-560`).
- **Residency** [S: `uvm_va_block_select_residency`, `uvm_va_block.c:11485`; `block_select_processor_residency`,
  `:11283`]: the faulting processor unless policy (preferred location, accessed-by, read duplication, thrashing) says
  otherwise; a target without memory falls back to the CPU.
- **GPU fault, target a GPU** [S: `uvm_hmm_va_block_service_locked`, `uvm_hmm.c:3050-3200`]: under mmap_lock, the VA
  space lock, the block's `migrate_lock` and block lock: pre-allocate the destination GPU chunks
  (`uvm_va_block_populate_pages_gpu`), `migrate_vma_setup` with `MIGRATE_VMA_SELECT_SYSTEM | DEVICE_PRIVATE |
  DEVICE_COHERENT`, `pgmap_owner = &g_uvm_global`; `uvm_hmm_gpu_fault_alloc_and_copy` (DMA-map the sources, CE copy
  into the chunks, `:2945-2994`); `migrate_vma_pages`; `uvm_hmm_gpu_fault_finalize_and_map` (wait for the copy, map
  the GPU, `:2995-3049`); `migrate_vma_finalize`. Nothing isolated -> make the pages resident on the CPU and retry.
- **CPU fault on a device page** [S: `uvm_hmm.c` `devmem_fault_*`, `:2283-2400`]: migrate back to system memory
  (allocate CPU pages, CE copy, unmap the GPU, finalize).
- **Invalidation** keeps ignoring its own `MMU_NOTIFY_MIGRATE` (owner `&g_uvm_global`, `uvm_hmm.c:446-451`).

### 12.2 What nvdriver has

- Video memory allocation on a GPU run by GSP-RM (`ga10x_mem.rs`), a kernel copy-engine channel constructor with no
  consumer yet (`ga10x_kchan.rs`, `KernelCeChannel`), BAR1 CPU access, and the H3 path (blocks, notifiers, deferred
  pass, PTE slots, VF TLB invalidate).
- No UVM-owned video memory pool, no copy submission/completion API on the kernel CE channel, no ZONE_DEVICE.

### 12.3 Steps (each its own gate; nothing switches migration on before H4e)

| Step | Content |
|---|---|
| H4a | Device-private pagemap per GPU run by GSP-RM, sized to its allocatable video memory (`request_free_mem_region`, `memremap_pages`, owner shared with the notifier filter); `page_free` and `migrate_to_ram` stubs that keep it inert; teardown at GPU removal only with no device page left (else kept, as stock keeps the range). Host fixture. |
| H4b | Video memory chunks for HMM pages from nvdriver's allocator, and a copy path on the kernel CE channel (push + semaphore completion) for system<->video pages; host fixture for the push encoding against the OGKM HAL (`uvm_hal_*_ce_memcopy`). |
| H4c | GPU fault -> migrate: the deferred pass gains the stock order (pre-allocate, `migrate_vma_setup`, copy, `migrate_vma_pages`, map the video page in the tree, `migrate_vma_finalize`), residency = the faulting GPU (stock default without policy ioctls), fallback to H3's remote mapping when nothing isolates. |
| H4d | CPU fault on a device page (`migrate_to_ram`): copy back, unmap the GPU PTE + VF TLB invalidate, finalize. |
| H4e | Invalidation of device pages, VA-space and GPU teardown (evict every device page to system memory first), then switch on; card test (`hmm_check` plus a GPU-first-touch case). |

The abort path for fatal faults (Xid 31) stays as it is until the stock comparison (nvdiag 24) is in.

### 12.4 H4a (code, no caller yet)

`hmm_adapter.c`: `nv_rs_hmm_devmem_get(size)` returns a kept range of that size or makes a new MEMORY_DEVICE_PRIVATE
pagemap (`request_free_mem_region`, `memremap_pages`, owner `nv_rs_hmm_devmem_owner_id()`); `nv_rs_hmm_devmem_put`
keeps it for reuse; `nv_rs_hmm_devmem_pfn(devmem, offset)` is `uvm_devmem_get_gpu_pfn`; `nv_rs_hmm_devmem_exit` frees
the kept ranges at module unload (`nv_rs_uvm_node_exit`), as `uvm_devmem_exit`. The ops are inert until their steps:
`page_free`/`folio_free` warns (no device page is handed out before H4b), `migrate_to_ram` answers SIGBUS (H4d). Built
only with HMM mirror, MMU notifiers and `CONFIG_DEVICE_PRIVATE`, and not on arm64 without `DIRECT_MAP_PHYSMEM_END`
(`UVM_CAN_USE_DEVICE_PRIVATE_MEMREMAP_PAGES()`); `folio_free` (6.19) is probed like stock's conftest. The caller comes
with H4c: the pagemap costs one `struct page` per 4 KiB of video memory, so it is made when migration is first needed
for a GPU, outside every nvidia_rs lock (`memremap_pages` sleeps and allocates).

### 12.5 H4b, what it takes (plan)

nvdriver's kernel CE channel (`ga10x_kchan.rs`, built as `ceutilsConstruct_IMPL`) has no submission or completion path
yet; the copy for H4 is RM's kernel-channel copy, not UVM's pushbuffer manager, since that is the channel nvdriver has.
The stock sequence to derive, all [S] `src/kernel/gpu/mem_mgr/` 615.71.09:

- `ceutilsMemcopy_IMPL` (`ce_utils.c:778`): split into chunks, `channelPushMemoryProperties` (`channel_utils.c:1020`:
  the CE methods for source/destination aperture and physical addressing, line length, `LAUNCH_DMA`), a semaphore
  release, then `_ceutilsSubmitPushBuffer` (`ce_utils.c:559`).
- `channelFillGpFifo` (`channel_utils.c:451`): the GPFIFO entry, GP_PUT in USERD, the work-submit doorbell with the
  channel's token.
- `channelWaitForFinishPayload` (`channel_utils.c:341`): poll the semaphore payload.

Pieces: (1) the push encoding (CE class methods for the GPU's copy class) as a pure function in `nv_rs_core` with
vectors from the OGKM HAL/class headers; (2) submit + wait on `KernelCeChannel` under the RM API node lock; (3) video
memory chunks for HMM from `ga10x_mem`'s client range, freed through the device page's `page_free`. Before (2) runs on
the card, the channel build itself (`ga10x_kchan::build`) has never had a consumer: H4b is the first, so its first
hardware run needs the usual one-GPU, health-checked procedure.

### 12.6 H4c, GPU fault -> migrate (plan; [S] OGKM 615.71.09 `kernel-open/nvidia-uvm/`)

**Where stock decides to migrate.** `block_select_processor_residency` (`uvm_va_block.c:11283-11440`): a GPU fault on
an HMM page goes to the CPU (remote map, H3's path) when `uvm_hmm_must_use_sysmem` holds (`uvm_hmm.c:4015-4040`:
migrations disabled, CoW-shared VMA, not anonymous, `VM_SPECIAL`, DAX, hugetlb) or the page is not migratable;
otherwise, with no policy set (no preferred location, no `accessed_by`, no read duplication, no thrashing pin,
`uvm_perf_map_remote_on_native_atomics_fault = 0`, `uvm_perf_thrashing.c:330`), it becomes resident on the faulting
GPU. `pageable.migrations_enabled` is true whenever pageable access is, unless `uvm_disable_sam_migration` or
`UVM_INIT_FLAGS_DISABLE_PAGEABLE_MIGRATIONS` (`uvm_va_space.c:205-217`).

**The stock order** (`uvm_hmm_va_block_service_locked`, `uvm_hmm.c:3050-3200`), all under `mmap_lock`, the VA space
lock, the block's `migrate_lock` and the block lock:

1. Pre-allocate the destination GPU chunks (`uvm_va_block_populate_pages_gpu`), before any source page is locked.
2. `migrate_vma_setup` with `SELECT_SYSTEM | SELECT_DEVICE_PRIVATE | SELECT_DEVICE_COHERENT` and `pgmap_owner` the
   driver's owner, wrapped so the block's own invalidation is ignored (`migrate_vma_setup_locked`, `:557-570`). The
   invalidation callback also skips `MMU_NOTIFY_MIGRATE`/`MMU_NOTIFY_EXCLUSIVE` ranges carrying the driver's owner
   (`:447-449`).
3. `dmamap_src_sysmem_and_fill_dst` (`:2840-2944`): per page with `MIGRATE_PFN_MIGRATE`: a system page becomes the
   copy source (DMA-mapped, CPU mapping already replaced by a migration PTE); no source page (empty anonymous) is
   fine, the GPU page starts zeroed; a swap-cache page aborts with `NV_WARN_MISMATCHED_TARGET`. `fill_dst_pfn`
   (`:2121-2176`) turns the chunk into its device page (`zone_device_page_init`, chunk as page data) and sets
   `dst_pfns[i] = migrate_pfn(pfn)`; a page already on this GPU is only remapped. Chunks of pages that do not migrate
   are freed.
4. The copy (`uvm_va_block_service_copy`). Nothing migrating: `migrate_vma_finalize` and fall back to
   `hmm_make_resident_cpu` (H3).
5. `migrate_vma_pages`, then `uvm_hmm_gpu_fault_finalize_and_map` (`:2995-3048`): drop pages the kernel did not
   migrate, map the rest on the GPU, `sync_page_and_chunk_state` (`:1927`) waits for the copy before
   `migrate_vma_finalize` releases the source pages.

**In nvdriver.** H3b's deferred pass already runs `hmm_range_fault` outside nvdriver's locks under `mmap_read_lock`;
H4c adds the residency choice above and, for a migrating page, steps 1-5 in that same phase: chunk from H4b part 3b,
the H4a device page and PFN, the copy with `ga10x_kchan::copy_wait` on `HMM_CE` (sys->vid; zero fill for an empty
page), the video PTE in the tree, finalize. The H3 notifier gains stock's owner filter for `MMU_NOTIFY_MIGRATE`.

**Lock order, the open design point.** `copy_wait` (like everything in `ga10x_kchan`) runs under the RM API node lock,
and that lock is held across `pin_user_pages`, i.e. it is taken before `mmap_lock` (`rmapi_node.c:283-286`). Step 4
runs with `mmap_lock` held and the source pages locked by `migrate_vma_setup`, so blocking on the node lock there is
the reverse order (a pending `mmap_lock` writer turns two readers into a deadlock). Stock has no such lock on its
copy path (UVM pushes on its own channels). Plan: take the node lock with `nv_rs_rmapi_node_trylock` in step 4, as
H3b does for its map step; on contention abandon the migration (`migrate_vma_finalize` with nothing committed, free
the chunks) and keep the batch held for the next worker pass. A channel submit path with its own lock would avoid
the retries but needs USERD out of the BAR0 window (system-memory USERD) and is left for later.

**Not in H4c:** CPU faults on device pages (H4d), eviction and teardown of device pages (H4e). The H3 abort path for
fatal faults (Xid 31) stays untouched until the stock comparison (nvdiag 24) is in.

## 13. Step 2b: non-replayable faults on a GSP-RM GPU (`MMU_FAULT_QUEUED`), plan

### 13.1 Finding (card, nvdiag 24 on `83b9dfe2`, and stock nvdiag 24/26)

After the Xid-31 fix (`efca9498`: no own RC/Xid for a cancelled fault on a GSP-RM GPU), nvdriver's read-only write
still gives CUDA 700 and GSP-RM sends exactly one `RC_TRIGGERED` (type 0x1f, as stock), but no Xid line appears;
stock prints one. Right before the RC the kernel log has `gmc: GMCAPI event not handled in boot-only mode (command,
size) 40001 0`: GMCAPI `0x40001` is `MMU_FAULT_QUEUED` ([S] `src/nvidia/interface/gmcapi/gmcapi_table.h:266-276`,
kernel-side, fire and forget).

### 13.2 What stock does ([S] OGKM 615.71.09)

- GSP-RM copies a non-replayable fault it does not service itself (a CE or PBDMA fault with REPLAYABLE_FAULT_EN) into
  the client shadow buffer UVM registered (`_kgmmuFaultEntryRmServiceable_GV100`, `kern_gmmu_gv100.c:622`,
  `kgmmuCopyFaultPacketToClientShadowBuffer_GV100`, `:1247`) and sends `MMU_FAULT_QUEUED`; everything else it services
  (RC) itself.
- CPU-RM: `gmcapiMmuFaultQueued` (`kernel_gsp.c:1172-1182`) queues UVM's non-replayable ISR
  (`osQueueMMUFaultHandler`).
- The buffer: `_kgmmuClientShadowFaultBufferQueueAllocate` (`kern_gmmu.c:1494`), `..._PagesAllocate` (`:1597`),
  `kgmmuClientShadowFaultBufferRegister_IMPL` (`:1715`: `NV2080_CTRL_CMD_INTERNAL_GMMU_REGISTER_CLIENT_SHADOW_FAULT_BUFFER`
  `0x20800a9d` on GSP-RM's internal client/subdevice), `kgmmuClientShadowFaultBufferUnregister_IMPL` (`:1860`,
  `0x20800a9e`). The parameter layout is the same in 615.71.09 and 620 (`ctrl2080internal.h:1861-1868` vs
  `:1886-1893`), so `nv_rs_core::uvm::r620_nonreplay` (#1231: register parameters, queue arithmetic, decode, the
  service of one fault) applies to 615 unchanged.
- UVM: `nvGpuOpsHasPendingNonReplayableFaults` / `nvGpuOpsGetNonReplayableFaults` (`nv_gpu_ops.c:9856`, `:9899`) pop
  the queue; `uvm_parent_gpu_service_non_replayable_fault_buffer` (`uvm_gpu_non_replayable_faults.c:835`) and
  `service_fault_once` (`:683`) service a managed/HMM fault in its block and clear the faulted channel; a fatal one,
  or one outside any block, kills the channel (`schedule_kill_channel`, `:548`): `NV2080_CTRL_CMD_GPU_REPORT_NON_REPLAYABLE_FAULT`
  (`0x20800177`, ROUTE_TO_PHYSICAL) with the packet, on which GSP-RM RCs the channel and logs the Xid 31 line that
  CPU-RM prints from `OS_ERROR_LOG`.

### 13.3 Steps (each its own gate; behind `ga10x_replayable_faults=1`, as H0)

| Step | Content |
|---|---|
| 2b-1 | Allocate the queue and the shadow pages (CPU-cached system memory, as stock) and register them with GSP-RM next to the replayable buffer (`ga10x_faults`), unregister and free at teardown; `r620_nonreplay` register parameters. Host test for the parameter block. |
| 2b-2 | `MMU_FAULT_QUEUED` wakes the fault worker; it pops the queue (`r620_nonreplay` queue pop) and reports every popped fault to GSP-RM (`REPORT_NON_REPLAYABLE_FAULT`), stock's kill path. Card test: nvdiag 24 shows one Xid 31 like stock. |
| 2b-3 | Service a non-replayable fault inside an HMM/managed range in its block before reporting, and clear the faulted channel (`r620_nonreplay` service, CHRAM clear); report only what stock reports. |

Until 2b-1, GSP-RM finds no shadow buffer, so it should service such faults itself; why it still sent
`MMU_FAULT_QUEUED` and no `OS_ERROR_LOG` is not derivable without the closed GSP-RM build (REA not available).

### 13.4 Card result and the open REA point (2026-12-15)

`nvt24` on `wip-stuff2` `d69b9776` (`6b7c5fb1` diagnostics): `shadow buffer registered (cd400000, 0x221000, capacity
0x11061)`, then on the read-only write `gmc: MMU_FAULT_QUEUED (shadow GET, PUT, reported so far) 0 0 0` and 1 ms
later `GSP-RM: RC triggered ... 1f`. GSP-RM announces the fault but queues nothing: the read-only GR fault is one it
services itself (RC), and `MMU_FAULT_QUEUED` is only the notice to UVM. Steps 2b-1/2b-2 are therefore in place for the
CE/PBDMA faults GSP-RM does hand over, but they do not explain the missing Xid line.

**Open, needs REA of the closed GSP-RM 615.71.09 build:** under stock, GSP-RM sends `OS_ERROR_LOG` for this RC (the
one Xid 31 line, text "MMU Fault: ENGINE GRAPHICS GPC.. GPCCLIENT_T1_0 faulted @ ... FAULT_RO_VIOLATION
ACCESS_TYPE_VIRT_WRITE", which no CPU-RM print in the open tree produces); under nvidia_rs it RCs the same channel
(`RC_TRIGGERED` type 0x1f) but sends no `OS_ERROR_LOG`. What makes GSP-RM log the Xid is not in the open sources.
Candidates to check with REA: the condition around GSP-RM's `nvErrorLog`/OS_ERROR_LOG send, and the packed registry
CPU-RM passes at boot (`osPackageRegistry`, `kernel_gsp.c:5284-5292`) against what nvidia_rs passes. Functional parity
holds meanwhile (one RC, CUDA 700, no extra Xid lines).

## 14. Step 3: `UVM_MIGRATE` on HMM ranges, plan

### 14.1 What nvidia_rs does now

`VaSpace::migrate` (`src/nvidia/src/uvm/va_space.rs`) answers `NV_ERR_INVALID_ADDRESS` for any range that is not a
managed range (`is_managed_range`), so `cudaMemPrefetchAsync` on `malloc()` memory fails although the same memory is
GPU-accessible through H3.

### 14.2 What stock does ([S] OGKM 615.71.09 `kernel-open/nvidia-uvm/`)

- `uvm_api_migrate` (`uvm_migrate.c:839`) -> `uvm_migrate_ranges` (`:541-557`): without a managed range at `base`,
  `uvm_hmm_migrate_ranges` (`uvm_hmm.c`), which returns `NV_ERR_INVALID_ADDRESS` only when HMM is off for the VA space.
  It walks the range block by block (`hmm_va_block_find_create`, no VMA: `NV_ERR_INVALID_ADDRESS`), clips each to its
  VMA and calls `hmm_migrate_range` (`:749`) -> `uvm_hmm_va_block_migrate_locked` (`:3319`).
- `uvm_hmm_va_block_migrate_locked`: to a GPU, a VMA that must stay in system memory (`uvm_hmm_must_use_sysmem`) is made
  resident on the CPU and mapped (`hmm_make_resident_cpu`); otherwise the destination chunks are pre-allocated
  (`uvm_va_block_populate_pages_gpu`), `migrate_vma_setup`, copy, `migrate_vma_pages`, mappings, `migrate_vma_finalize`
  (the H4c sequence). To the CPU, device pages are migrated back (the H4d copy). HMM always takes a single pass
  (`uvm_migrate.c:649`).

### 14.3 Steps (each its own gate)

| Step | Content |
|---|---|
| 3a | `VaSpace::migrate`: a range outside the managed ranges goes to a new `Backend::hmm_migrate(base, length, dest)` when the VA space has HMM (`va_space_mm` registered, pageable access on), else `NV_ERR_INVALID_ADDRESS` as now; the semaphore release and flag checks stay as they are. Host test. |
| 3b | Kernel backend, under the same locks as the deferred pass: to a GPU, each page is faulted in and mapped (H3, `hmm_range_fault`) or, with `uvm_hmm_migration=1`, migrated with the H4c helpers; to the CPU, device pages in the range come back (H4e's evict helper). No VMA: `NV_ERR_INVALID_ADDRESS`. |
| 3c | Card test (`wip-tools` case 27): `cuMemPrefetchAsync` on `malloc()` memory to the GPU and back, status and CPU-fault count, against stock first (whether stock migrates on an explicit prefetch here, given it did not on a fault). |

**3a built (2026-12-15).** `VaSpace::migrate` sends a span that no UVM VA range overlaps to `Backend::hmm_migrate(dest_gpu, base, length, cpu_nid)` when the VA space has pageable access (`pageable_access`, the same test `UVM_PAGEABLE_MEM_ACCESS` answers). A span a VA range covers only in part stays `NV_ERR_INVALID_ADDRESS` (`uvm_policy.c:73-100`). The trait default answers `NV_ERR_INVALID_ADDRESS`, so on the card nothing changes until 3b; the host test is `migrate_takes_an_uncovered_span_to_hmm`. Range overlap now has one helper, `range_empty` (`uvm_va_space_range_empty`), which `uvm_api_range_type_check` also uses.

For 3b, from [OGKM 615] `uvm_migrate.c:985-995` [S]: on a CDMM span (a discrete GPU, `uvm_va_space.c:845`) a GPU destination becomes the CPU when `pageable.migrations_enabled` is off (`uvm_va_space.c:205-217`: off with `uvm_disable_sam_migration` or `UVM_INIT_FLAGS_DISABLE_PAGEABLE_MIGRATIONS`; the x86-64 `UVM_CAN_USE_DEVICE_PRIVATE_MEMREMAP_PAGES()` is 1, so the hack at `:855-870` does not apply). In 3b, nvdriver's `uvm_hmm_migration=0` plays that part: with it off, a prefetch to the GPU leaves the pages in system memory and maps them for the GPU (H3) instead of migrating them.

**Stock run (2026-12-15, `nvd27`, `WIP_EVIDENCE.md`):** all three prefetches answer 0, and the pages are not migrated (1 CPU fault reading back after a prefetch to the GPU and a kernel). That is stock's default, `uvm_disable_sam_migration=1` ([OGKM 615] `uvm_va_space.c:50-54`), which also explains why stock does not migrate on a GPU fault (`uvm_hmm.c:4027`).

**3b part 1 built (2026-12-15).** `uvm_node.c` checks the span before the RM API lock and `nv_rs_uvm_lock`, under the bound mm's `mmap_lock`, as stock takes `mmap_lock` before the VA space lock (`uvm_migrate.c:879`). The span is valid when VMAs cover it without a gap and each passes `nv_rs_hmm_vma_check` (`uvm_is_valid_vma_range`, `uvm_policy.c:40-58`; `uvm_hmm_vma_is_valid` via `hmm_va_block_find_create`, `uvm_hmm.c:605-627`). Without a bound mm the span is invalid. `KernelUvmBackend::hmm_migrate` answers from that check: 0, or `NV_ERR_INVALID_ADDRESS`. The pages stay where they are, which is stock's default behaviour. Host fixture: `test_hmm_migrate_span`. Part 2, the eager move with `uvm_hmm_migration=1`, follows the card test of part 1.

## 15. Replayable fault batching on GA10x (2026-12-15)

`nvt27` matched stock but took about 36 s against stock's 3 s, with about 14,200 fault batches in the kernel log (`WIP_EVIDENCE.md` 2026-12-15). Three differences from stock's servicer ([OGKM 615] `uvm_gpu_replayable_faults.c`) [S] explain it:

| | stock | nvidia_rs before |
|---|---|---|
| entries per batch | `uvm_perf_fault_batch_count` 256 (:72-77) | up to 32 distinct faults (`SCRATCH`), the rest left in the buffer |
| after servicing a batch | `BATCH_FLUSH` (:80, :2984-2998): the buffer is flushed (`fault_buffer_flush_locked` :600-658, UPDATE_PUT past 50 % duplicates), then the replay | replay only; the stale duplicates left in the buffer were serviced again in the next batch |
| batches per run | up to `uvm_perf_fault_max_batches_per_service` 20 (:103-108) | one per run of the poll worker, then a jiffy's wait |

Change: `ReplayableFaultRing::batch_flush()` (true for the GSP-owned VF ring, the GA10x path, derived from `regs`; the GV100 path now services its ring in place through `IrqCheckedIo` instead of by-value copies, which the larger flush path had turned into `memcpy` calls) fetches up to `r620_faults::MAX_BATCH` entries and flushes the buffer before the replay of a batch without cancels, through the existing port of stock's flush (`r620_faults::Ring::flush`, `FlushHw` adapter; bounded wait for an entry's VALID bit). The GA10x scratch is `MAX_BATCH`. The fault worker services up to 20 batches per run and runs again at once when it hit the limit. A deferred-queue overflow leaves the fault to the replay instead of cancelling it (a capacity limit, not stock's). The two per-batch `pr_info` lines are rate-limited. The V100 ring keeps its old batching (`batch_flush` off) until it is measured on that card. Host test: `batch_flush_discards_what_the_batch_left_before_the_replay`.

Not ported yet: stock's per-block service of all faults of a 2 MiB block in one `hmm_range_fault` and its prefetch (`uvm_perf_prefetch`, threshold 51 %). Whether they are needed follows from the next `nvt27` run.
