# Duplication audit, 2026-12-07 (branch `series-cleanup`)

Scope set by the user: find unnecessary duplication left by the parallel GSP and Ada merges and merge it
where that is safe; check the rest of the tree for duplication that costs performance. Everything below
is offline analysis. Nothing was run on hardware, and the test suites were left for the user to run.

## Method

- **Token-window clone scan** over `src/nvidia/src`, `src/nvidia/kernel` and `src/common`. Comments are
  dropped. The scan runs in two modes, exact tokens and identifiers normalised (type-2 clones), with
  windows of 40 to 80 tokens. Pairs are ranked by length.
- **Link check.** `nm -S` on `kernel-open/nvidia/nv-rust.o_binary` after `make -C src/nvidia`. It shows
  which modules reach the kernel object at all and how many bytes each one costs. Symbols are grouped by
  crate and module, and monomorphised copies by their name with generics stripped.
- **Stock check** for the parity ledger. Each GSP-RM RPC and event is traced in the open-gpu-kernel-modules
  sources (580.178.04, plus 620.85.02 for the r620 ids): who sends it, under which guard, and who
  receives it.
- **Gate after each change:** `make -C src/nvidia`, `cargo fmt --check`,
  `cargo check -p nv-rs-core --tests`, `cargo clippy -D warnings` and `tools/check_kernel_module.py`.
  - Each run passed every check except `module_present`: there are no kernel headers in this container,
    so `kernel-open` cannot be built here.
  - Largest stack frame: 1016 bytes.
  - `memcpy`/`memset`/`memmove` calls: 0. Unresolved code targets: 0.

## Findings, ranked, and what was done

| # | Finding | Size | Action |
|---|---------|------|--------|
| 1 | Four GSP core modules were never linked into the kernel object (0 symbols in `nv-rust.o_binary`) and were reached only by their own unit tests: `gsp_msgq` (4765 lines), `gsp_hs_falcon` (3695), `gsp_rpc_codec` (2669) and `gsp_live` (289). They were left over from earlier parallel GSP bring-ups. The live paths had replaced them: `ga10x_gsp`/`msgq_gmc`/`gsp_gmc` on the default path, `gsp_transport`/`gsp_boot` on the fallback. | 11 418 lines | **Removed** (a15f496b). |
| 2 | Because of finding 1, the `gsp_rm_rpcs` parity-ledger domain was PORTED for all 282 ids, but only because `gsp_rpc_codec` declared an encoder for each of them. | 282 rows | **Reclassified item by item** (a15f496b). The result is 24 PORTED, 221 INTENTIONALLY_EXCLUDED and 37 MISSING; details below. |
| 3 | Eight GSP/Ada modules each carried their own copy of the same panicking-index LE readers and writers and the `black_box` copy/zero loops: `gsp_rpc`, `gsp_image`, `gsp_transport`, `msgq_gmc`, `nvkv`, `gsp_boot`, `r620_translate` and `kernel/gsp_bringup`. | 28 functions | **Merged** into `nv_rs_core::le::idx` (6fda426a). Semantics are unchanged: direct indexing, so a short buffer still panics, and byte-wise `black_box` loops, so no `memcpy` is emitted. |
| 4 | `firmware_pack`, `gsp_bringup` (fallback) and `ga10x_gsp` (default) each declared `nv_rs_firmware_request` and open-coded the same request, plus the 96-byte NUL-terminated copy of a path. This was the one piece the two GSP stacks shared verbatim. | 3 copies | **Merged** into `firmware_pack::request_cstr` / `request_bytes` (3ee462ac). |

### Ledger reclassification (finding 2)

The decisions are encoded with their evidence in `tools/build_parity_ledger.py`:
`GSP_RPC_NO_SENDER_580`, `GSP_RPC_CONTROL_WRAPPER_ONLY`, `GSP_RPC_EXCLUDED_NOTES` and
`GSP_EVENT_EXCLUDED_NOTES`.

**INTENTIONALLY_EXCLUDED (221).** Each of these is something stock kernel RM never sends, or never acts
on, on a bare-metal GSP client. Every note names the guard.

- 81 ids have no sender at all in 580.178.04; the id appears only in `rpc_global_enums.h`.
- 103 control RPCs are sent only from `rpcDmaControl_wrapper`.
  - That is the `!IS_FW_CLIENT` branch of `NV_RM_RPC_CONTROL`. A GSP client sends `GSP_RM_CONTROL` instead.
  - 3 more r620 controls follow the same pattern in 620.85.02.
- The `ALLOC_*` RPCs are replaced on `IS_FW_CLIENT` by `GSP_RM_ALLOC` through `GPU_GET_PHYSICAL_RMAPI`.
- A further group is vGPU-guest or VF only: `IS_VIRTUAL*`, `GPU_GET_VGPU_RPC`, `_VF` HALs, or the
  `VgpuApi` constructor.
- One is sent only by the DCE (Tegra display) client, and one sender has no caller.
- Events excluded the same way:
  - received only by the DCE client;
  - acted on only under `IS_SIMULATION`;
  - acted on only with vGPU GSP plugin offload;
  - no receiver in either release;
  - enum sentinels.

**MISSING (37).** These are real gaps. Stock kernel RM sends or acts on each of them on bare metal, and
our driver does not.

- 9 functions:
  - `SET_GUEST_SYSTEM_INFO` (`kgspInitRm`), and the `LOG` sent on its version-mismatch path;
  - `IDLE_CHANNELS`, `UPDATE_BAR_PDE`, `GPU_EXEC_REG_OPS`, `DUMP_PROTOBUF_COMPONENT`;
  - `ECC_NOTIFIER_WRITE_ACK`, `INIT_GSP_TRACE_CRASH_BUFFER`;
  - `SWITCH_TO_VGA` (control `0x800290`).
- 28 events that stock dispatches from `_kgspProcessRpcEvent` (580.178.04) or from the 620.85.02
  additions, and that our driver does not dispatch: NVLink, perf/boost, semaphores, MIG, FECS errors,
  recovery and others.
- `tests/parity-ledger/test_ledger_integrity.py` now reports these 37 entries by design. This is the
  user's decision: real gaps stay MISSING rather than being hidden.

## Kept on purpose

- **The `ga10x_gsp=0` fallback stack** (`kernel/gsp_bringup.rs`, about 5 200 lines, plus `gsp_transport`
  and `gsp_pointer_controls`). The user decided to keep it as an alternative path.
  - It already shares `gsp_rpc`, `gsp_boot`, `gsp_ucode` and the `ga10x_gsp` core with the default path.
  - Beyond finding 4, what remains differs in protocol, not by copy: the R620 transport (its own queue
    framing) and the upstream boot order.
  - About 48 KB of the kernel object's text is `gsp_bringup`.
- **Helpers with different semantics:**
  - zero-fill `crate::le` (for untrusted data);
  - the `Result`-returning `ga10x_gsp::fw` accessors, and `gsp_route`'s wrappers over them;
  - `gsp_transport::zero_words` (u64 chunks);
  - `r620_translate::wr32` (`black_box` per byte);
  - `nvkv::copy_cstr_novec`;
  - `gsp_gmc::string_copy`.
- **Recorded oracle data that looks like clones but is per-chip trace data.**
  - Examples: `gp106_pf_metadata.rs` vs `pf_constructor_metadata.rs` (same layout, different values), the
    generated `clock_level_program.rs` and `clock_owned_templates.rs`, and `legacy_hal_data.rs`.
  - Rule: generated and `*_vectors.rs` files are regenerated by their tools, never hand-merged.

## Remaining duplication outside GSP/Ada (not changed; candidates for separate PRs)

| Clone pair | Tokens | Note |
|------------|--------|------|
| `mmu/rm_tlb.rs:55-101` ↔ `kernel/shared_bar2.rs:66-112` | 362 | Same TLB-invalidate sequence in core and kernel. Each copy needs a REA check of its own caller before sharing. |
| `mmu/v2_map.rs` (3758-3834 ↔ 4488-4566 and 4 more pairs) | 340-594 | Map/unmap walkers in one file. A shared walker is possible but sits on a hot path, so it needs a codegen comparison first. |
| `rmapi/channel.rs` (4714-4772 ↔ 5022-5080, 5689-5733 ↔ 6057-6101, …) | 345-501 | Repeated per-class allocation branches. |
| `rmapi/nvml_ctrl.rs:1289-1362` ↔ `:1842-1916`, and `nvml_ctrl.rs:2044` ↔ `gpu/clock_gating.rs:463` | 430-440 | Clock/VBIOS readers. |
| `gpu/gsp_image.rs:246-333` ↔ `:394-481` | 344 | Two image-section parsers with the same shape. |
| `pmu_bringup` / `acr_bringup` / `gr_bringup` | various < 300 | Similar falcon load/poll sequences for different engines and register bases. |

## Performance notes

- **Removing the four dead modules does not change the kernel object.** They contributed 0 symbols. The
  gain is build and test time: about 11 400 fewer lines, and their unit tests are gone.
- **The shared helpers in findings 3 and 4 are `#[inline]` and lower to the same code.** Kernel object
  text stays at about 1.655 MB (`nm -S`, text symbols). Largest stack frame: 1016 bytes.
- **Monomorphised copies: about 87 KB of the 1.655 MB text** is extra generic instantiations. All of the
  largest ones are cold paths:
  - `nvml_ctrl::read_prom_vbios_p0_clocks` (3 copies, about 12.6 KB extra);
  - `RmapiVec::push_val` / `reserve_one` and `KernelVec::grow_to` / `push`;
  - `Slab::ensure_slot` and `acr_unload::launch`.
  - Folding them behind `dyn` or a non-generic inner function would save size but not time. That is only
    worth doing if module size matters.
- **The biggest single functions are dispatch tables, not loops:**
  - `gsp_route::pre` is about 15 KB. It runs once per routed RM call; a branch tree that size is not a
    measurable cost next to the GSP RPC round trip.
  - `rmapi::gpu::Bound<…>::serve` (several 8-19 KB bodies).
- **The fallback GSP stack's per-RPC staging** (`rpc_call_with_abi_staged`, about 7 KB) runs only with
  `ga10x_gsp=0`.

## Commits

- `a15f496b` Remove dead GSP core modules; reclassify gsp_rm_rpcs ledger per item
- `6fda426a` Share panicking-index LE byte helpers across the GSP/Ada modules
- `3ee462ac` Share the firmware-loader request between the GSP stacks and firmware_pack
