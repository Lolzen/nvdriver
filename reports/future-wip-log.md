# future-wip: running log (offline work, 2026-12-06 UTC)

Branch `future-wip` (based on `trial-docs`). No hardware, no test suites in this session: every test named below is
written for the user to run. Evidence categories as in AGENTS.md 1.3: [A] static analysis of the open-gpu-kernel-modules
sources (ogkm 580.178.04, 615.71.09, 620.73.04, 620.85.02, 621.73.03), [O] only where an earlier recorded capture says so.
"needs REA" marks what only the closed binaries can answer.

## Checks run in this session

- `cargo fmt --all -- --check`, `cargo clippy --workspace --all-targets -- -D warnings`: clean before each commit.
- `make -C src/nvidia` + `python3 tools/check_kernel_module.py kernel-open/nvidia/nv-rust.o_binary`: every check
  passes except `module_present` (no `make modules` here); largest stack 1016 bytes.
- `python3 tools/driver_profile.py generate --check`: up to date.
- `bash -n` of the changed shell scripts; the boot script heredoc of `install_desktop_boot.sh` rendered and `bash -n`'d.
- `select_release` of the trial harness, copied into a scratch script with stubbed `ldconfig`/`modinfo`: 15 cases
  (580, 615, 615.71.09, 620, 621.73.03, 620.73.04, 580.196.07, 999.1.2, abc, auto with 615 / 580.95.05 / mismatch /
  nothing / 575.1.1, EXTRA_INSMOD). The insmod arguments for 580.178.04 and 615.71.09 are byte-identical to the
  earlier hard-coded ones.

## Task 1: free choice of the installed release (580 to 621)

### Inventory of hard-coded releases (before)

- `tools/ada_single_gpu_trial.sh`: `GSP_RM=580|615`, 580.178.04 package digests, `FW615_*`, `SMI615`,
  `check_userspace615`, file names `r615.txt`, `capture-615-*`.
- `tools/install_desktop_boot.sh`: `kernel/nvidia-580-open`, `-580.bin` boot ucode warnings, `gsp_abi=580`.
- `tools/verify_desktop_acceptance.sh`: RTX 3080 Ti name, 3840x2160 mode.
- Kernel: AD102 boot ucode names fixed to `-580.bin` in GMC mode; `driver_version` and `ga10x_gsp_rm` independent
  without a consistency warning; non-strict version check adopting any client version with a profile active.
- `kernel-open/modeset_bridge` (`MODULE_VERSION("580.178.04")`), `nvidia_rs_modeset` (580.178.04 NVKMS), see B2.

### Commits

| commit | what |
|---|---|
| 44d244a9 | `extract_gsp_boot_ucode.py --ogkm`: boot ucode from an ogkm tree's bindata (NvU8 and NvU64 arrays) |
| db6fe461 | release table (`releases.json`, `driver_profile.py list`, generated `tools/nvrs_releases.sh`), per-profile AD102 boot ucode (`boot-ucode.json`, `Firmware::ad102_*`), kernel loads them, `driver_version_fit` warning |
| b3f136aa | trial harness release-generic (`GSP_RM=auto` default) |
| 3bb74724 | desktop boot tooling release-generic |
| 0dd6e016 | strict client version check while a profile is selected |
| 3aeff931 | 620.85.02 `gpuSendGmcRpc_KERNEL` `max_response_size` bound |
| 9eec0ab9 | seven 620.85.02 report items closed in `reviewed.json` |

[A] AD102 boot ucode digests (from the ogkm bindata): 580.178.04 = 615.71.09 for all four parts; 620.85.02 =
621.73.03 with `booter_load` ec5bcd117e18166c (58488 bytes) and `booter_unload` 0745087776b7548e (42872 bytes),
bootloader and scrubber equal to 580.178.04's. 580.196.07 not compared (no ogkm tree here): not trial-ready.

### 620.85.02 report items

Closed here (7): `vectors:gmcapi.rs`, `function:gmcapiDispatch`, `gmcapi:0x30002`, `gmcapi:0x30003`,
`gmcapi:0x50001`, `gmcapi:0x50002`, `function:translateAllocFlagsToVASpaceFlags`. Open (17, inherited by 621.73.03):

- 13 controls nvdriver answers itself whose parameter sizes or flags changed (0xa06c0107, 0x20800102, 0x2080012f,
  0x20801112, 0x20801303, 0x20803001, 0x20803002, 0x2080300c, 0x2080300e, 0x20803023, 0x2080303a, 0x20803083,
  0xa06f0109): each needs the new structure from the ogkm headers and a per-profile answer; the flags changes
  (e.g. 0x2080300c 64 -> 0x1000040) need the meaning of the new flag bit. Not started.
- `nvGpuOpsRetainChannel` (Hopper+ work submission token pointer; AD10x takes the NULL branch, but the
  `UvmGpuChannelInstanceInfo` layout must be checked), `nvUvmInterfaceSessionCreate` (`tdispEnabled` and the
  `UvmPlatformInfo` layout of the release), `embeddedParamCopyIn`, `rpcRmApiControl_GSP`: need the per-release
  structure layouts; not started.

## B1: 615 compute parity gaps (review, no code change)

- **MEMACCT_GET_IMPL (0x3d0f)**: already answered on master, `rmapi/server.rs` (client control) with
  `NV0000_CTRL_CMD_OS_UNIX_MEMACCT_IMPL_NONE`; 0x3d0f is in the 615.71.09 table. [A] stock
  (`os.c` `cliresCtrlCmdOsUnixMemacctGetImpl_IMPL`, `osCgroupImplementation`) answers by the kernel's cgroup support
  and `RmMemacctMode`: NONE is what stock answers with `RmMemacctMode=0` or without misc/dmem cgroups. The trial
  machine's stock answered FALLBACK [O]; reporting FALLBACK would promise the misc-cgroup charging of `memacct.c`,
  which nvdriver does not do. Left as NONE on purpose. Validation: the 615 trial's `-q` capture (step `smi_q`).
- **Display class 0x73 (NV04_DISPLAY_COMMON)**: [A] in the AD102 class list of every release
  (`g_gpu_class_list.c`); nvdriver refuses it in GMC mode, so NVML falls back to the 0x2081 BINAPI calls. Needs the
  display RM API under a profile (the GMC kernel side has no display object), part of A1-A4. Not started.
- **CUDA heap 0x5f0000 short**: `gpu/fb_heap_gmc.rs` documents the parts of `memmgrCalcReservedFbSpaceHal_GM107`;
  [A] the remaining candidate, `pGpu->userRegisterAccessMapSize` (`gpu_register_access_map.c:258-269`), is a runtime
  value (from GSP-RM / the GR ucode), not in the sources. Needs `tools/probe_fb_stats.py` on stock 615 (prepare
  records `reference-fb-stats.json`) or REA.
- **hwmon mirror off in GMC mode**: `kernel/gsp_route.rs` `mirror_hwmon = copied_back && !g.gmc()` because the hwmon
  parsers read 580.178.04 layouts (0x2080a613 is 16916 bytes in 580, 79936 in 615). Porting needs the 615 layout of
  the thermal/power replies from the 615 headers; not started.
- **Display instmem, GPU nice, memory mapper 0xfe under GMCAPI**: not reviewed in this session (no time left);
  they are master features from 2026-12-03 on and untested in 615 mode on hardware.
- **Changelist**: the GMCAPI path sends `NVGMC_SI_KERNEL_DRIVER_CHANGELIST` = last official changelist, the RM API
  reports 0; which one stock sends to GSP-RM needs a stock capture (no source can settle it).

## B2: modeset bridge per release (design, no code change)

[A] from the ogkm trees:
- `kernel-open/common/inc/nv-modeset-interface.h`: 615.71.09, 620.85.02 and 621.73.03 are identical; against
  580.178.04 the only change is `open_gpu`/`close_gpu` taking `NvBool reset_aware`. Stock `nvidia_dev_get/put`
  (615 `nv.c:5476-5515`) skip `rm_set_external_kernel_client_count` when `reset_aware` is true.
- stock `nvidia_get_rm_ops` refuses a modeset whose `version_string` differs from `NV_VERSION_STRING`;
  `kernel/modeset_ffi.rs` accepts `580.` versions only (the open_gpu ABI), consistent with the new desktop gate.
- `nvkms-api.h` differs in every GMCAPI release (492 diff lines 580 -> 615, 628 -> 620/621), so Stage 2
  (`nvidia_rs_modeset`, 580.178.04 NVKMS) is 580-only regardless of the bridge.

Design: a Kbuild variable `NV_RS_MODESET_RELEASE` selecting a `nv_modeset_abi_<abi>.h` variant (580 / 615 shape),
`MODULE_VERSION` and the version string from it; the modversions CRC of `nvidia_get_rm_ops` is genksyms over the
prototype and the types it reaches, so the CRC input is exactly the release's `nvidia_modeset_rm_ops_t` (with
`nvidia_modeset_callbacks_t`, `nv_gpu_info_t`, `nvidia_modeset_stack_ptr`) as declared in its
`nv-modeset-interface.h`; `tools/check_modeset_symbol_conformance.py` would compare against that release's stock
`Module.symvers`. The Rust side needs a `reset_aware` argument and the release's RM ops (the stock modeset module
of 615+ sends that release's NV0073/NVKMS-facing RM controls through `op`), so the bridge alone does not make a
615+ stock `nvidia-modeset.ko` usable. Not implemented.

## A1-A4: Ada display path (review)

- [A] AD102 display classes in the 580.178.04 class list (`g_gpu_class_list.c:1382-1399`): 0x73, 0xc372, 0xc67a,
  0xc67b, 0xc67e, 0xc770, 0xc771, 0xc773, 0xc77d, 0xc77f. `gpu/display.rs` (Ada: c770/c771/c773/c77d with the
  Ampere window/cursor classes) and `display_channels.rs` (0xc77f) match. No 0xc77e/0xc77b/0xc77a exist for AD102.
- DCB, link training, EDID/HPD: not reviewed in this session. Desktop trial tooling: `install_desktop_boot.sh` and
  `verify_desktop_acceptance.sh` now release-aware (above); the display stack stays 580-only.

## B4: 620.85.02 / 621.73.03

The 17 open items above (621.73.03 inherits them; its own report has no further items).

## Validation for the user, in order (none of it ran here)

1. `cargo test -p nv-rs-core profile` and `cargo test -p nv-rs-core gsp_gmc` (new:
   `max_response_size_bound_follows_the_release`, `profiles_with_own_booters_name_them`,
   `driver_version_fit_follows_the_selected_interface`; changed: `every_profile_is_consistent`).
2. `python3 -m pytest tests/offline/test_driver_profile_releases.py tests/offline/test_extract_gsp_boot_ucode.py`.
3. `python3 tools/driver_profile.py generate --check` and `make check`.
4. `make modules` (C changes in `rmapi_node.c`), then `python3 tests/kernel-module-gate/test_gate_cases.py`.
5. `sh tools/validate_all.sh --offline` (36 steps), then on geodd03 the full gate per AGENTS.md 1.4 (its `live`
   step insmods nvidia_rs: health checks first).
6. QEMU guest: `tools/vm/build_guest_test.sh`, `build_initramfs.sh`, `python3 tools/vm/run_guest.py`.
7. AD10x desktop machine, 580.178.04 stock: `bash tools/ada_single_gpu_trial.sh prepare` (GSP_RM=auto -> 580 mode;
   must give the same insmod line as before), test boot, `sudo bash tools/ada_single_gpu_trial.sh run`, `report`.
8. Same machine with stock 615.71.09 installed: `prepare`, test boot, `sudo GSP_RM=615 bash ... run` (equivalent to
   trial 615-12; now with the strict version check: the installed userspace must be exactly 615.71.09).
9. Only after 7 and 8: a 620.85.02 or 621.73.03 stock install, `prepare` (extracts and installs
   `nvidia/ad102/gsp/*-<release>.bin`), then `run`. Never run on hardware; 17 open report items, which the YES
   prompt shows. Safety: the harness keeps the watchdog, taint stop, stuck-task stop, time budgets and YES prompt;
   the machine restarts through sysrq at the end.
10. Desktop boot (`install_desktop_boot.sh`) only with a 580.x stock release; with another release the boot script
    stops before loading anything (stock remains GRUB entry 0).
