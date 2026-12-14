# Hardware evidence for the open PRs, 2026-12-14 (RTX 4090)

Hardware runs of `nvidia_rs.ko` on one RTX 4090 for the open pull requests #1408, #1481, #1482, #1570, #1571,
#1589, #1596 and #1597. The excerpts below are copied from the run archives. GPU UUIDs are replaced by `<uuid>`.
Where `nvidia_rs` differs from stock, or a case failed, it says so under [Gaps](#gaps).

## System and build

| | |
|---|---|
| GPU | NVIDIA GeForce RTX 4090 (AD102, `PMC_BOOT_0` `0x192000a1`), PCI `0000:0d:00.0`, 3 DisplayPort monitors at 1920x1080@144 |
| Host | Void Linux (runit), Linux `7.3.1_1`, X.Org 1.21.1.26, sddm |
| Userspace | stock 615.71.09: `libcuda`, `libnvidia-*`, `nvidia-smi`, stock `nvidia-modeset.ko` and `nvidia-drm.ko` |
| Kernel module | `nvidia_rs.ko`, srcversion `8A6537975B0F1543F286F3F`, built from `Lolzen/nvdriver` branch `wip-stuff2` at `83b9dfe2` |
| Driver profile | `ga10x_gsp_rm=615.71.09` (GSP-RM firmware 615.71.09) |

`83b9dfe2` is an integration branch. It merges `master` with the head of every open PR at the time of the run:

| PR | Branch | Head |
|---|---|---|
| #1408 | `pr/ga10x-gmcapi-boot-v2` | `4e543dee` |
| #1481 | `pr/gmc-vblank-v2` | `6606208c` |
| #1482 | `pr/modeset-bridge-615-v2` | `dd25e196` |
| #1570 | `pr/gmc-hwmon-v2` | `d4265d9f` |
| #1571 | `pr/desktop-boot-615-v2` | `232ac044` |
| #1589 | `pr/gsp-rpc-events-per-release-v2` | `0072fd34` |
| #1596 | `pr/gsp-rpc-events-review-fixups` | `661f313e` |
| #1597 | `pr/gsp-rpc-first-profile-review` | `9876f889` |

The branch also carries unmerged work outside these PRs (HMM, error-notifier changes). These runs therefore show that
the PRs work together on hardware. They are not runs of each PR branch on its own.

Every case was run by the `wip/nvdiag.sh` script on `wip-stuff2`. Run 1 (cases 18, 13, 17, 12, 20, 22) was one boot,
with `nvidia_rs` loaded at 38 s. Cases 24 and 21 each ran in a boot of their own. The loaded module's srcversion was
checked against the built one at the start of every case.

```
NVRM version: NVIDIA UNIX Open Kernel Module for x86_64  615.71.09  Release Build  (nvdriver clean-room Rust)
repo HEAD 83b9dfe2 ga10x_objects: set_error_notifier passes no RC sink (rc_write_notifier takes an Option since #1596)
geladen srcversion: 8A6537975B0F1543F286F3F
Repo-Modul srcversion: 8A6537975B0F1543F286F3F
```

Kernel log counts for the whole run 1 boot up to case 20 (2722 lines) and for the case 24 boot (14770 lines):

| pattern | run 1 | case 24 |
|---|---|---|
| `Xid` | 0 | 0 |
| `WARNING:` / `BUG:` / `Oops` | 0 / 0 / 0 | 0 / 0 / 0 |
| `RC queue`, `FIFO full`, `deferred table full`, `dropped` | 0 | 0 |

The taint value was 12288 (out-of-tree, unsigned module) before and after every case, except case 22 ([suspend](#suspend-nvdiag-21-22)).

## Boot and profile selection

```
[   38.494630] nvidia_rs: ga10x_gsp_rm=615.71.09: driver profile 615.71.09
[   38.499457] nvidia_rs_modeset_bridge: loaded (615.71.09 RM<->Modeset bridge, interface 615)
[   38.537214] nvidia_rs 0000:0d:00.0: ga10x: gmc: GSP-RM of the driver profile (ga10x_gsp_rm) with its RM API 0 0 0 0
[   40.516001] nvidia_rs 0000:0d:00.0: ga10x: gmc: GSP_INIT answered (ms after booter-load, NV_STATUS, static info bytes) 698 0 3e8 0
[   40.537457] nvidia_rs 0000:0d:00.0: ga10x: gmc: GSP-RM and kernel-side RM up; GPU published with the profile's RM API 0 0 0 0
[   40.537750] nvidia_rs 0000:0d:00.0: ga10x: RUSD buffer linked (DMA address, status, default poll interval ms, 620 shadow) cd7ff000 0 1f4 0
```

`GSP_INIT` was answered with NV_STATUS 0, 0x698 = 1688 ms after booter-load.

## Display, OpenGL, Vulkan (nvdiag 18)

```
DP-0 connected 1920x1080+0+0 (0x1bf) normal (normal left inverted right x axis y axis) 527mm x 296mm
DP-2 connected 1920x1080+3840+0 (0x1e0) normal (normal left inverted right x axis y axis) 527mm x 296mm
DP-4 connected primary 1920x1080+1920+0 (0x1bf) normal (normal left inverted right x axis y axis) 527mm x 296mm
direct rendering: Yes
OpenGL renderer string: NVIDIA GeForce RTX 4090/PCIe/SSE2
OpenGL version string: 4.6.0 NVIDIA 615.71.09
```

- `glxgears` with vsync: `721 frames in 5.0 seconds = 144.156 FPS`, `720 frames in 5.0 seconds = 143.811 FPS`.
- `glxgears` without vsync: 6327 / 6337 FPS.
- `vulkaninfo` exited 0, and `vkcube` ran for 10 s.
- The NV9010 vblank callbacks run on CPU-RM in the same boot:
  `vblank dispatch (head, count, matched cbs, active cbs) 1 fc00 1 3`.
- Taint was 12288 before and after.

## hwmon from the RUSD buffer (nvdiag 13)

The first read comes right after the module starts. There is no RUSD sample yet, so every attribute returns `-ENODATA`.
From the next read on, the values are valid, with `hwmon_poll_ms` set to 500 and then to 5000:

```
23:54:33 poll_ms=500 temp1_input=47675 power1_average=18357000 power1_cap=500000000 gpc_clock_mhz=450 mem_clock_mhz=405 pstate=P8
23:54:58 poll_ms=5000 temp1_input=47902 power1_average=17668000 power1_cap=500000000 gpc_clock_mhz=435 mem_clock_mhz=405 pstate=P8
23:55:23 poll_ms=5000 temp1_input=48101 power1_average=17274000 power1_cap=500000000 gpc_clock_mhz=450 mem_clock_mhz=405 pstate=P8
```

(The `-ENODATA` columns are removed from these lines.)

| attribute | readings |
|---|---|
| temperature | 47.7–48.1 °C |
| power | 16.3–18.4 W (cap 500 W) |
| GPC clock | 435–510 MHz |
| memory clock | 405 MHz |
| pstate | P8 |

`temp1_max`, `temp1_crit` and `in0_input` always return `-ENODATA`, because the RUSD buffer has no source for them.

## NVDEC, NVENC, UUID (nvdiag 17)

```
OK   NVDEC (-hwaccel cuda): 300 Bilder bitgleich mit Software
OK   h264_cuvid: 300 Bilder bitgleich mit Software
OK   h264_nvenc: 300 Bilder, PSNR 51.577174 dB, 14663907 Bytes
OK   hevc_nvenc: 300 Bilder, PSNR 50.175839 dB, 12875187 Bytes
OK   av1_nvenc: 300 Bilder, PSNR 54.565216 dB, 14806421 Bytes
OK   Transcode NVDEC -> hevc_nvenc: 300 Bilder
RESULT PASS
CUDA   uuid: <uuid>
Vulkan uuid: <uuid>
RESULT MATCH
```

("Bilder bitgleich mit Software" = "frames bit-identical to software decode".)

- The NVDEC frame MD5 list is identical to the software decoder's.
- The NVENC output sizes are byte-identical to the same script under the stock 615.71.09 driver.

## CUDA and UVM (nvdiag 12)

```
OK   UVM_MM_INITIALIZE binds (was 0x10006): 0x0 (want 0x0)
OK   second mm file: INVALID_STATE: 0x40 (want 0x40)
OK   mm init on the VA space fd itself: IN_USE: 0x17 (want 0x17)
OK   after the mm file closed: PAGE_TABLE_NOT_AVAIL: 0x5d (want 0x5d)
OK   200 bind/close cycles with a non-zero status: 0x0 (want 0x0)
RESULT PASS
```

`cuda_basic` ran 9 times: once under strace, 5 times one after another, and 3 times in parallel. Every run exited 0
and reported `roundtrip_match True`.

## Unload and reload of Stage 1 (nvdiag 20)

`reload_stage1.sh` was run on the running desktop and exited 0. Kernel log:

```
[  238.369816] [drm] [nvidia-drm] [GPU ID 0x00000d00] Unloading driver
[  238.715246] nvidia-modeset: Unloading
[  238.738054] nvidia_rs_modeset_bridge: unloaded
[  238.874203] nvidia_rs 0000:0d:00.0: ga10x: gmc: GSP-RM suspended (mailbox0) 80000000 0 0 0
[  238.906701] nvidia_rs 0000:0d:00.0: ga10x: booter-unload: result, WPR2 lo, hi 0 1ffffe00 0 0
[  238.915291] nvidia_rs 0000:0d:00.0: ga10x: gmc: GSP-RM stopped cleanly; the next open boots it again (gpu) d00 0 0 0
[  239.008827] nvidia_rs_modeset_bridge: loaded (615.71.09 RM<->Modeset bridge, interface 615)
[  240.166983] nvidia_rs 0000:0d:00.0: ga10x: gmc: GSP_INIT answered (ms after booter-load, NV_STATUS, static info bytes) 2f2 0 3e8 0
[  240.189100] nvidia_rs 0000:0d:00.0: ga10x: gmc: GSP-RM and kernel-side RM up; GPU published with the profile's RM API 0 0 0 0
```

After the reload:

- Xorg was running again.
- `nvidia-smi` exited 0: `NVIDIA GeForce RTX 4090 ... 48C P8 18W / 500W | 351MiB / 24564MiB`.
- `lsmod` listed the same modules before and after (only their order changed).
- Taint was 12288 before and after.

## Channel error and RC path (nvdiag 24)

`hmm_check` writes from a GPU kernel to memory that the CPU has made read-only:

```
cuCtxSynchronize -> 700
INFO write to read-only memory: status 700 (stock: 700 CUDA_ERROR_ILLEGAL_ADDRESS)
OK   read-only memory unchanged on the CPU: 1 (want 1)
RESULT PASS
```

Kernel log:

```
[   92.523407] nvidia_rs 0000:0d:00.0: ga10x: gmc: GMCAPI event not handled in boot-only mode (command, size) 40001 0 0 0
[   92.524387] nvidia_rs 0000:0d:00.0: ga10x: GSP-RM: RC triggered (engine, chid, type, fault address) 1 8 1f 7fcfda491000
```

- GSP-RM sent `RC_TRIGGERED` for GR on channel 8 with type 0x1f (MMU fault).
- `nvidia_rs` wrote the channel's error notifier, and CUDA returned 700, as on stock.
- A `cuda_basic` run afterwards exited 0.
- Taint was 12288 before and after. Nothing was dropped (see the counts above).

## Suspend (nvdiag 21, 22)

Not covered by any of these PRs. It is listed here because it was run.

- **What works:** In both runs the GPU suspends cleanly. `GSP-RM suspended` is logged, fwsec-sb returns 0, booter-unload
  frees WPR2, and the system enters S3. On resume, GSP-RM is cold-booted and `GSP_INIT` is answered with NV_STATUS 0.
- **What does not:** The objects that clients created before suspend are gone after resume. For case 22 (desktop),
  the resume log shows:

  ```
  nvidia_rs: ga10x: SET_NOTIFICATION not routed (no GSP-RM object): nvdriver's (object, client) 10002 c1d00000 0 0
  nvidia-modeset: WARNING: GPU:0: Failed to disable hotplug notifications (subdevice: 0) (error: 0x1)
  nvidia-modeset: ERROR: GPU:0: Failure reading maximum pixel clock value for display device DP-4.
  nvidia_rs 0000:0d:00.0: [drm] Damage blitter failed: ret=-12
  WARNING: drivers/gpu/drm/drm_fbdev_ttm.c:152 at drm_fbdev_ttm_helper_fb_dirty+0x106/0xa50 [drm_ttm_helper]
  ```

  - The Xorg session ended, and taint went from 12288 to 12800 because of the WARN.
  - sddm then started a new Xorg. It found all 3 monitors, and vblank ran on all 3 heads.
  - `nvidia-smi` exited 0.

## Gaps

- **No Xid line for the channel error (case 24).** Stock 615.71.09 running the same test prints exactly one
  `Xid ... 31 ... MMU Fault ... FAULT_RO_VIOLATION`; `nvidia_rs` prints none. The status that CUDA sees (700) is
  the same. GMCAPI event `0x40001` (`MMU_FAULT_QUEUED`) arrives but is not serviced. Why the Xid line is missing is
  not settled yet.
- **Suspend/resume** does not keep client objects (above). None of the open PRs claims it.
- `temp1_max`, `temp1_crit` and `in0_input` stay `-ENODATA` (no RUSD source).
