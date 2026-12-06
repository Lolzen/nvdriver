# Track A: desktop picture and gaming on the RTX 4090 (580 mode)

Trial log of track A of the post-upstream plan (2026-12-06): desktop picture (A1 Stage 1, A3 Stage 2), 3D and
gaming (A2), everyday use (A4), on the RTX 4090 (AD102, `0000:0d:00.0`) of the user's Void Linux machine. It is
the user's only GPU and drives their screens. Evidence categories are kept apart, as in AGENTS.md section 1.3:
**[O]** observed on the stock driver, **[A]** offline analysis, **[R]** runs of the replacement driver.

## Machine and constraints

- Void Linux (runit, dracut), kernel 7.3.1_1, X11 desktop, Secure Boot off.
- The installed stock driver is 615.71.09 and stays the default boot. Track A runs in 580 mode, so the 580.178.04
  userspace the display stack needs is never installed: it is staged privately (below).
- No second machine for SSH. Every run therefore writes all results to disk as it goes. It asks for an on-screen
  confirmation and otherwise ends by itself through the compute trial's watchdog and sysrq restart.

## A1: desktop picture, Stage 1 (X11)

Stack: `nvidia_rs.ko` (580 mode, `compat_chardev_major=1`) + `nvidia_rs_modeset_bridge.ko`, then the unmodified
stock 580.178.04 `nvidia-modeset.ko` and `nvidia-drm.ko modeset=1 fbdev=0`, built from the 580 package for the
running kernel. On top, a private X server (`:8` on `vt8`) with the 580 `nvidia_drv.so` and
`libglxserver_nvidia.so`, and the 580 GL/EGL/GBM/Vulkan libraries. The X server takes them from a private
`ModulePath`, its clients from `LD_LIBRARY_PATH`, `__EGL_VENDOR_LIBRARY_FILENAMES`, `VK_ICD_FILENAMES` and
`GBM_BACKENDS_PATH`. Under X11 the NVIDIA X driver uses NVKMS (`/dev/nvidia-modeset`) directly. That is the path
Stage 1 provides through the bridge.

Tool: `tools/ada_desktop_trial.sh` (it sources `tools/ada_single_gpu_trial.sh` for its checks, watchdog, health
gate and restart).

1. Normal boot: `bash tools/ada_single_gpu_trial.sh prepare`, then `bash tools/ada_desktop_trial.sh prepare`. The
   desktop `prepare` does the following:
   - builds the bridge and checks that `nvidia_rs.ko` stayed the trial's build;
   - builds the stock 580 kernel modules for the running kernel and checks the stock modules' symbols and CRCs
     against the bridge (`tools/check_modeset_symbol_conformance.py`);
   - builds `tools/desktop_drm_smoke.c` and stages the 580 X userspace.

   Nothing here touches the GPU.
2. Test boot with this kernel command line (not the compute trial's: `module_blacklist=` would make the kernel
   refuse the stock `nvidia_modeset` / `nvidia_drm` even from `insmod`):
   `module_blacklist=nvidia,nvidia_uvm,nouveau modprobe.blacklist=nvidia_drm,nvidia_modeset panic=30
   sysrq_always_enabled=1`, without a display manager (e.g. the `nvtest` runlevel).
   Then: `sudo bash tools/ada_desktop_trial.sh run`. The steps are:
   - insmod and first open (580 `nvidia-smi`, GSP-RM boot);
   - the bridge and the stock modeset/drm modules;
   - connector states and EDID from sysfs, `desktop-drm-smoke` and `modetest`;
   - the X session: type `JA` within 3 minutes. Then `glxinfo -B`, `xrandr --verbose`, `vulkaninfo --summary`,
     `glxgears` and `vkcube` run on the screen, followed by a hotplug check and a last yes/no.
   - `UNLOAD=1` adds the clean-unload check.
3. Normal boot: `bash tools/ada_desktop_trial.sh report`.

`tools/verify_desktop_acceptance.sh` and `tools/install_desktop_boot.sh` are written for Ubuntu, systemd, GNOME
Wayland and an RTX 3080 Ti. On this machine the X session's checks stand in for them.

**Expected work** (REA-first for every divergence): the Ada display classes `0xc770`–`0xc77e` on silicon, the
4090's VBIOS DCB connectors, DP/HDMI link training, EDID/HPD, vblank and flip.

**Open before the first run:**
- Whether the stock 580.178.04 kernel modules build for kernel 7.3.1 (the user builds and checks this; `prepare`
  stops with the log if not). [A] An offline build against linux 7.3.1 with Void's 7.3 configuration stopped only
  because that tree had no `Module.symvers`: `nv-timer.h` then takes its fallback `del_timer_sync`, which 7.x
  removed. With a real header tree the conftest finds `timer_delete_sync` and uses it. Void's 7.3 configuration
  has `CONFIG_MODVERSIONS` off, so only symbol names, not CRCs, link the stock modules to the bridge. If the build
  fails, A3 (Stage 2) does not need the stock modules.
- The file names of the 580 X userspace in the package (`nvidia_drv.so`, `libglxserver_nvidia.so.580.178.04`,
  `10_nvidia.json`, `nvidia_icd.json[.template]`) are taken from the installer's layout. `prepare` names any it
  does not find.

**Acceptance:** a picture on all outputs, hotplug works, clean unload (`UNLOAD=1`).

### Runs

(none yet)

## A3: desktop picture, Stage 2 (X11)

Same tool and procedure with `STAGE=2`: nvidia_rs's own `nvidia_rs_modeset.ko` (it registers `/dev/nvidia-modeset`
itself) and `nvidia_rs_drm.ko modeset=1 fbdev=0 compat_drm_name=1` (DRM driver name `nvidia-drm`). No bridge, no
stock module. Both come from the trial build of `nvidia_rs.ko`, so Stage 2 does not depend on the stock 580 modules
building for the running kernel. `STAGE=2 bash tools/ada_desktop_trial.sh prepare` skips the Stage 1 files. The
test boot may use either command line; `nvidia_modeset` / `nvidia_drm` only need to be on one of the two lists.
Run it with `sudo STAGE=2 bash tools/ada_desktop_trial.sh run`.

**Acceptance:** as A1 and A2, without stock modules.

### Runs

(none yet)

## A2: 3D and gaming

Runs on the desktop of A1 or A3: `sudo [STAGE=2] MODE=session bash tools/ada_desktop_trial.sh run`.

- After the KMS checks, the private X server comes up and an xterm asks for `JA`.
- Then the user's own X session starts, as the user (`SESSION_CMD`, default `~/.xinitrc`, else an xterm; with
  `dbus-run-session` when installed). Its environment points GL, EGL, GBM and Vulkan at the staged 580 libraries,
  64-bit and 32-bit, for the Steam client and 32-bit games.
- The Vulkan and EGL vendor files carry absolute library paths, so the Steam runtime container imports the 580
  driver, never the system's own release. `x580.env` holds the same assignments for a shell.
- The session lasts at most `SESSION_MINUTES` (default 120, cap 150 under the watchdog's 3 h). Logging out ends
  the run, and the machine restarts.

In the session:
- OpenGL with Xonotic, Vulkan with sparse resources in CS2, Steam/Proton (DXVK, VKD3D). The checks cover ADA_A, GR
  context and context switches, TSG and semaphores, sparse memory and VMM, PRIME/dma-buf and flip timing.
- `tools/gpu_fault_probe.py`: a deliberate MMU fault and the recovery of a fresh context (the acceptance's "GPU
  error caught, system recovers"), under its own `timeout`.
- `tools/ada_gaming_bench.py`:
  - `run --label ... --out DIR`: glmark2, vkmark and the Xonotic timedemo, each when installed, with the
    renderer strings.
  - `soak --minutes 60`: sustained glmark2/vkmark load, then the Xid lines the kernel log gained.
  - `mangohud`: FPS, 1 % low and p99 frame times of the MangoHud CSVs of Steam/Proton games.
  - `compare STOCK RS`: side by side, with the change in %.

  The stock reference is recorded the same way in a normal boot on the stock driver.

**Acceptance:** FPS and frame times against the stock driver; one hour of sustained load without an Xid; the
deliberate fault is caught and the system recovers. The machine's stock driver is 615.71.09, not 580: the stock
reference is recorded on it and noted as such.

### Runs

(none yet)

## A4

Parts in the desktop trial's default mode:
- `SUSPEND=1`: after the on-screen checks, a 20 s suspend to RAM with the picture up (`rtcwake -m mem -s 20`).
  Then `glxinfo` and `xrandr` again, and an on-screen question whether every monitor came back. A "no" fails the
  run.
- `FBDEV=1`: the drm module with `fbdev=1`, so the text console is handed over to DRM and should come back on
  screen after the X session.
- The last question asks for a picture on **all** connected monitors.

Still open: DKMS across kernel updates (`dkms.conf` exists; not tried on Void) and MOK signing (Secure Boot is off
on this machine). `./install.sh` as the normal boot only on the user's decision.
