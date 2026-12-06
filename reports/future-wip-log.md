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
