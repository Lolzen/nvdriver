# nvdiag runs (AD102, RTX 4090)

Single `nvdiag <n>` cases (`wip/nvdiag.sh` on `wip-tools`), run by the user on the real card, uploaded to a session
and packed here. Unlike `nvsuite`, nvdiag writes no JSON: this index records what each archive shows. The archive is
the evidence; a reading here that disagrees with the archive is wrong.

Stem: `nvrs-diag<n>-<date>_<time>-<driver>-<RM release>-<commit[:8]>[-<variant>]`. `<commit>` is the `repo HEAD`
in `env.txt`: the tools tree the case ran from, and for an `nvdriver` run also the module's source. Variants:
`sam0` = stock `nvidia_uvm` loaded with `uvm_disable_sam_migration=0` (default `Y`); `nomig` = `nvidia_rs` with
`uvm_hmm_migration=N` (its default).

Category: `stock` runs are observed original behaviour (AGENTS.md §1.3 `[O]`); `nvdriver` runs are replacement
hardware execution. The full boot log (`dmesg.txt`, `dmesg-boot.txt`) is left out of every archive: it held MAC
addresses and USB serial numbers and says nothing about the case; `dmesg-nvrs.txt` (the driver's lines) stays, with
the GPU UUID masked as nvdiag writes it.

| Case | Archive | Driver / params | What it shows |
|---|---|---|---|
| 24 | `nvrs-diag24-2026-12-25_2222-stock-615.71.09-64490260` | stock | GPU write to read-only pageable memory: `cudaDeviceSynchronize` 700 (`CUDA_ERROR_ILLEGAL_ADDRESS`), one Xid 31 `FAULT_RO_VIOLATION ACCESS_TYPE_VIRT_WRITE`; a later `cuda_basic` adds no Xid. PASS |
| 25 | `nvrs-diag25-2026-12-14_0142-stock-615.71.09-43ac2d60` | stock | FB heap/region/info controls all status 0; reference `reference-fb-stats.json` for the nvdriver heap comparison. PASS |
| 26 | `nvrs-diag26-2026-12-25_2234-stock-615.71.09-64490260` | stock, `uvm_disable_sam_migration=Y` | 16 MiB of `mmap()` memory written by the GPU: 0 MiB video memory used, `/proc/self/pagemap` 4096 pages in system memory, 0 device-private; CPU read-back 3 ms. PASS |
| 26 | `nvrs-diag26-2026-12-25_2233-stock-615.71.09-64490260-sam0` | stock, `uvm_disable_sam_migration=N` | the same: 128 MiB video memory used, 4096 pages device-private, 0 in system memory; CPU read-back 18 ms. The CPU-fault count reads 0 although the pages migrated: that metric of the script does not see these faults, pagemap is what counts. PASS |
| 26 | `nvrs-diag26-2026-12-15_0018-nvdriver-615.71.09-d6ef6701-nomig` | nvdriver d6ef6701, `uvm_hmm_migration=N` | the same case (before the pagemap metric): 4 MiB video memory used (stock 0, not explained yet), read-back 3 ms, no Xid; 43158 deferred-fault and 43224 replayable-batch log lines. PASS |
| 27 | `nvrs-diag27-2026-12-25_2234-stock-615.71.09-64490260` | stock, `uvm_disable_sam_migration=Y` | `cudaMemPrefetchAsync` of `mmap()` memory to the GPU and to the CPU, and of untouched memory to the GPU: every call status 0; all 4096 pages in system memory after each step (untouched memory too: populated in system memory). PASS |
| 27 | `nvrs-diag27-2026-12-25_2233-stock-615.71.09-64490260-sam0` | stock, `uvm_disable_sam_migration=N` | the same: 4096 pages device-private after the prefetch to the GPU and after the kernel, 4096 in system memory after the prefetch to the CPU, untouched memory 4096 device-private after its prefetch to the GPU. PASS |
| 27 | `nvrs-diag27-2026-12-15_0132-nvdriver-615.71.09-ed320e22-nomig` | nvdriver ed320e22, `uvm_hmm_migration=N` | the same case (before the pagemap metric): every prefetch status 0. PASS |
| 28 | `nvrs-diag28-2026-12-25_2223-stock-615.71.09-64490260` | stock | a kernel reading an unmapped address (0x100000): `cuCtxSynchronize` 700 after 0.01 s, Xid 31 `FAULT_PDE ACCESS_TYPE_VIRT_READ`; a new process afterwards works. PASS |

Stock default for SAM migration: `static bool uvm_disable_sam_migration = true;` (`uvm_va_space.c:50`, open kernel
modules 615.71.09 to 621.73.03; not in 580). With it set `pageable.migrations_enabled` is false, so
`uvm_hmm_must_use_sysmem` keeps every page in system memory and `uvm_api_migrate` to a GPU populates on the CPU
(`uvm_migrate.c:984-995`): the 26/27 default runs show exactly that. nvdriver's counterpart is `uvm_hmm_migration`
(default off); stock divergence SD-172 on the code branches cites these runs.

Open: the same 26/27 cases on nvdriver with the pagemap metric, default and `uvm_hmm_migration=1`.
