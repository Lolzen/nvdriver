# Gruppe 1: PR-Titel und -Texte

Basis für alle PRs: `nvdriver/nvdriver` `master`. Head jeweils `Lolzen:pr/<name>-v3`.
Bei allen ist das volle Gate auf `check/<name>-v3` gelaufen (upstream master `5f5be83e` + `review/general` + PR-Kopf).
Die Checkboxen setze ich erst auf [x], wenn das Gate grün ist und der jeweilige Job wirklich gelaufen ist (QEMU-Boxen nur, wenn die QEMU-Jobs grün sind).

Reihenfolge zum Öffnen: zuerst 8 (Test-Fix), dann 1–6 (unabhängig voneinander). 7 baut auf 5 auf: erst einreichen, wenn 5
gemergt ist (oder jetzt als Draft mit „Depends on #<PR von 5>“).

---

## 1. `pr/ga10x-boot-refusals-v3`

**Titel:** `[FIX] ga10x: refuse a non-AD10x GPU for a GMCAPI profile before DMA; patch ucode signatures before launch`

```markdown
## Summary

Two GA10x boot failures were reported too late, or with the wrong state:

- A GMCAPI driver profile (`ga10x_gsp_rm=615`) boots AD10x only. `init()` refused any other family, but only after `boot()` had opened the DMA context and enabled bus mastering. `boot()` now refuses it from `PMC_BOOT_0` before either, with `EOPNOTSUPP` and `launch_reached = false`, so the device is left as it was. The check is one helper, `gmc_family_check()`, used by `boot()` and `init()`.
- `run()` patched an HS ucode's signature right before starting it, after the callers had set `launch_reached`. A missing signature match was therefore reported as a failure after launch. `run_prepare()` now does the patch first (a no-op once patched), and both callers (the FRTS path and the 615 booter) call it before `launch_reached`. `run()` and `run_prepare()` share one predicate, `runs_hs()` (Turing and GA100 `tu_falcons`, and a V2 FWSEC, do not go through `hs_run`).

## Provenance & Clean-Room Parity

- Evidence category: `[x] Static REA / disassembly` | `[x] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[x] Physical silicon (RTX 4090, AD102, GSP-RM 615.71.09)`
- Host fixture `tools/test_ga10x_firmware_request.py`: extracts `gmc_family_check()` with `boot()` and checks that a GMCAPI profile on a non-AD10x GPU fails with `EOPNOTSUPP` before any DMA open, bus-master change or register write.
- Runs on the RTX 4090 (AD102, GSP-RM 615.71.09) as part of the integration branch in daily use (desktop, CUDA).

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

---

## 2. `pr/ga10x-firmware-initfs-v3`

**Titel:** `[FIX] ga10x: look up GSP-RM firmware where the kernel's loader opens it`

```markdown
## Summary

`ga10x_gsp_rm=auto` picks the newest profile whose GSP-RM images are installed. `nv_rs_firmware_installed()` looked them up with `kern_path()` from the root of the process whose open boots the GPU. The firmware loader does not: `kernel_read_file_from_path_initns()` opens the path

- up to 7.2 with `file_open_root()` on `init_task.fs`'s root, which PID 1 shares;
- from 7.3 with `filp_open()` under `scoped_with_init_fs()`, that is with userspace init's fs (`userspace_init_fs`): an absolute path from init's root, a relative `firmware_class.path` from init's working directory. `init_task.fs` then stays on the kernel's own rootfs, which has no `/lib/firmware`.

A caller in another root (container, chroot) or a relative `firmware_class.path` could therefore miss images the loader reads, and `auto` fell back to 580.

The lookup now opens each candidate as the loader does: `filp_open()` under `scoped_with_init_fs()` where the kernel exports `userspace_init_fs` and defines the macro, else `file_open_root()` on `userspace_init_fs`'s root, else on `init_task.fs`'s root (the loader's own calls; `file_open_root()` takes a `struct path` from 5.15 on); a regular file is present. `firmware_class.path` itself is read through the same open, in the loader's view, not through the caller's `/sys`. The compat probe `NV_RS_HAVE_USERSPACE_INIT_FS` checks the declaration in `fs_struct.h` and the export in `Module.symvers`.

`tools/live_control_test.py` predicted the answer from its own root. It now resolves each candidate inside `/proc/1/root` with `openat2(RESOLVE_IN_ROOT)`, reads `firmware_class.path` there, and joins a relative one to init's working directory on 7.3 and later. When it cannot reproduce part of the lookup, an image found elsewhere still decides; otherwise it answers "unknown", and a version check left with more than one candidate is reported as indeterminate (carried apart from a verified pass by `run_live_control.py`).

## Provenance & Clean-Room Parity

- Kernel behaviour only (Linux firmware loader, `fs/kernel_read_file.c` / `fs_struct.h` of 7.2 and 7.3); no NVIDIA logic changed.
- Evidence category: `[ ] Static REA / disassembly` | `[x] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[x] Physical silicon (RTX 4090, kernel 7.3.1, as part of the integration branch in daily use)`

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

---

## 3. `pr/ga10x-hs-binary-deadline-v3`

**Titel:** `[FIX] ga10x: cap EXEC_HS_BINARY waits to the deadline of the drain that took it`

```markdown
## Summary

GSP-RM 615 (GMCAPI) asks the CPU to run an HS binary on its falcon as a status-queue record (`EXEC_HS_BINARY`). nvidia_rs handles it inside the drain that read it, which may be the wait of an RPC under `nv_rs_rmapi_lock`. Each of the binary's waits had its own `GPU_TIMEOUT_US`, so one record could keep that wait, and the lock, several timeouts past the RPC's own deadline.

The drain now passes its absolute deadline to `gmc_event_gmc()` and `GspHs`. Processor suspend, poll and halt wait until `GPU_TIMEOUT_US` from their start, capped to that deadline, as an absolute end (`poll_sleep_until`); past the deadline they still check their condition once. A step that starts something (the GSP reset, the core resume) does not begin after the deadline and fails as `NV_ERR_TIMEOUT` on the existing failure path. Once SEC2 is started, the core-resume handoff wait keeps its own `GPU_TIMEOUT_US`, as stock's: abandoning a started handoff would end the transport though GSP-RM may complete it. The falcon resets keep their fixed HAL waits once started (about 80 ms and 20 ms). The event drain outside an RPC wait and the boot's own CoreResume behave as before.

## Provenance & Clean-Room Parity

- Deviation from stock, stated: `kgspLoadAndExecuteHsBinary_GA102` (`kernel_gsp_falcon_ga102.c:311-414`, identical in 615.71.09 and 620.85.02) gives each wait `GPU_TIMEOUT_DEFAULT` on its own. Stock bounds the whole by its RPC timeout and GPU recovery handling, which nvidia_rs does not have; without the cap a stuck binary would hold the RM API lock for every later request. The started handoff is the exception: it keeps stock's per-step wait.
- Evidence category: `[x] Static REA / disassembly` | `[x] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[x] Physical silicon (RTX 4090, GSP-RM 615: part of the integration branch in daily use)`

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

---

## 4. `pr/gsp-route-binapi-v3`

**Titel:** `[FIX] gsp_route: NV2082_BINAPI_PRIVILEGED lives in GSP-RM; binary-API objects only under the caller's own parent on their GPU`

```markdown
## Summary

`NV2081_BINAPI` and `NV2082_BINAPI_PRIVILEGED` are both `RS_FLAGS_ALLOC_RPC_TO_PHYS_RM` objects below a subdevice with optional parameters (`RS_OPTIONAL`). nvidia_rs made a GSP-RM object only for 0x2081, and only through `NV_ESC_RM_ALLOC` (0x2b).

- 0x2082 is a GSP-RM class (gsp_only, the RM server's placeholder list, `post_alloc`). Its administrator check (`RS_FLAGS_ALLOC_PRIVILEGED`) is done by the server's class flags before `post_alloc`.
- `NV_ESC_RM_ALLOC_OBJECT` (0x28, NVOS05 without parameters) allocates through the same server path. For 0x2081/0x2082 the GSP-RM object is now made there as for 0x2b, with the same rollback (one helper, `post_alloc_or_drop()`, for both escapes).
- `post_alloc` took the parent mirror by (client, parent) alone. A mirror another file left under the same handles, or one on another GPU, could send the allocation to that owner's GPU. `find_parent()` now requires the caller's own mirror on the GPU the RM server put the new object on, the rule `ensure_client()` already applies to roots. A binary-API object without such a parent on a GA10x GPU is refused with `NV_ERR_INVALID_STATE` rather than left as a handle with no GSP-RM object.

## Provenance & Clean-Room Parity

- `resource_list.h:513-536` (615.71.09) / `:523-546` (620.85.02): both classes `RS_FLAGS_ALLOC_RPC_TO_PHYS_RM`, `RS_OPTIONAL` parameters, identical in both releases; the driver profiles 615, 620 and 621 carry the same descriptor (flags 0xa273).
- Evidence category: `[x] Static REA / disassembly` | `[x] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[x] Physical silicon (RTX 4090, GSP-RM 615: part of the integration branch in daily use)`
- Kernel unit test: the existing `post_alloc` test registers the object on its device's GPU (`Kind::BinaryApi`) before `post_alloc`, as the server does.

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

---

## 5. `pr/rmapi-free-no-alloc-v3`

**Titel:** `[FIX] rmapi: a free never needs an allocation and leaves nothing behind`

```markdown
## Summary

Every resource insertion (alloc, dup, import, internal child, GSP-RM mirror) now takes the room the pending-free list needs for as many entries as the resource table has slots (`Server::alloc_resource_slot`), and is refused with `NV_ERR_INSUFFICIENT_RESOURCES` when it cannot, as for a full table. The list holds each live resource at most once, so every later free (a subtree below the client, or the client) builds its whole list without allocating.

A client free also sweeps the resources its listed free left in the table (the walk that builds the list stops 16 levels deep), leaves first, so a later client with the same handle sees none of them.

## Provenance & Clean-Room Parity

- Stock prepends list nodes that already exist (resserv's free list), so its free cannot omit a resource for want of memory either.
- Evidence category: `[x] Static REA / disassembly` | `[x] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[x] Physical silicon (RTX 4090: part of the integration branch in daily use)`
- Test: `frees_need_no_allocation_and_leave_nothing_behind` (list growth limited per thread through a `LimitedAlloc` storage).

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

---

## 6. `pr/stage1-extra-args-v3`

**Titel:** `[TOOLS] desktop: Stage 1 reload takes diagnostic trace switches (NV_RS_EXTRA_ARGS)`

```markdown
## Summary

`tools/reload_stage1.sh` passes the diagnostic switches in `NV_RS_EXTRA_ARGS` (split at blanks and newlines) to the `insmod` of `nvidia_rs.ko`, for example `NV_RS_EXTRA_ARGS="gsp_route_trace=1"` for the GSP route trace from the first open, which a later write to the parameter cannot capture.

Only an allow list is taken (`RS_EXTRA_ALLOWED`: the boolean trace switches `gsp_route_trace` and `open_trace`, each as `name=value` with `0`, `1`, `Y` or `N`), checked before anything is torn down; anything else is refused there. These switches cannot make the load fail and change neither the release, the GPU path nor other hardware, so the load and its rollback stay as they are. A switch a later change needs is added to the list with that change.

## Provenance & Clean-Room Parity

- Tooling only; no driver logic changed.
- Evidence category: `[ ] Static REA / disassembly` | `[ ] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[x] Physical silicon (RTX 4090: every diagnostic reload passes its parameters this way)`

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

---

## 7. `pr/rmapi-internal-children-v3` (nach 5)

**Titel:** `[FIX] rmapi: a constructor's internal children are granted all or nothing`

```markdown
## Summary

Depends on #<PR von 5> (its first commit is that PR).

Before a constructor runs, the server now holds room for every internal child it may ask for (`INTERNAL_PER_REQUEST` empty table slots, and the pending-free list for as many entries as the table then has). With that room the constructor is granted every child it asks for; without it, it is refused at its first request, before it has changed an existing object on the strength of an earlier grant. After a successful constructor every granted child is inserted; a child that cannot be (no class record, no slot) fails the allocation and frees the new object and the children inserted so far, instead of being skipped silently.

When a constructor fails, an internal child it left under an object that outlives it is recorded as on success (`Objects::keeps_internal_child`).

## Provenance & Clean-Room Parity

- Stock 615 `kchangrpapiSetLegacyMode` (`kernel_channel_group_api.c:960-1007`) sets `bLegacyMode` and allocates the SYNC/ASYNC KernelCtxShares through `pRmApi->AllocWithSecInfo` as RM objects of their own under the group; `kchannelConstruct` (`kernel_channel.c:697-711`) then fails later without undoing that, so the group stays legacy with its shares. `GpuClasses` keeps them for the share's class.
- Evidence category: `[x] Static REA / disassembly` | `[x] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[x] Physical silicon (RTX 4090: part of the integration branch in daily use)`
- Tests: `granted_internal_children_are_always_inserted`, `internal_children_are_granted_all_or_nothing`, `a_channel_refused_after_the_legacy_transition_leaves_the_shares_recorded`.

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

---

## 8. `pr/test-install-stage-ad102-stub` (master-Bug, unabhängig; gefunden im Gate von Gruppe 1)

**Titel:** `[TEST] tests: stub the AD102 firmware stager in the pre-GSP install test`

```markdown
## Summary

`install.sh` sources `tools/stage_ad102_firmware.sh` since #502, but the bubblewrap sandbox of `tests/offline/test_install_pre_gsp_firmware.py` holds only `install.sh`. Under `set -euo pipefail` the missing file ends every install there, and 14 cases fail with `tools/stage_ad102_firmware.sh: No such file or directory`. The sandbox now gets a stub of the stager, as it already has one of `extract_gv100_firmware.py`; the stager has its own test (`tests/offline/test_stage_ad102.py`).

## Provenance & Clean-Room Parity

- Test-only change; no driver logic.
- Evidence category: `[ ] Static REA / disassembly` | `[x] Offline unit / oracle tests` | `[ ] QEMU EDU / --iommu` | `[ ] Physical silicon`

## Validation Checklist

- [x] `cargo fmt --all -- --check`
- [x] `cargo clippy --workspace --all-targets -- -D warnings`
- [x] `cargo test --workspace`
- [x] `make modules` + `python3 tools/check_kernel_module.py` (0 GOT, 0 `memcpy`/`memset`/`memmove`, 0 SIMD, stack `<= 1024` B)
- [x] `make -C src/nvidia audit-codegen` + `python3 tools/check_native_codegen.py`
- [x] `python3 tests/kernel-module-gate/test_gate_cases.py` + `test_kernel_archive.py`
- [x] QEMU EDU non-IOMMU & `--iommu` guest tests (required for kernel C/adapter/DMA/lifecycle changes)
- [x] No artificial NVIDIA software locks reintroduced; MIT clean-room only
- [x] All commits are signed off (`git commit -s`, recommended; see CONTRIBUTING.md)

model-family: Claude

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```
