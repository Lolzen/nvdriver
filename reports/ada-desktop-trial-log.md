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
- Whether the stock 580.178.04 kernel modules build for kernel 7.3.1. If not, Stage 1 needs their compat ported,
  or A3 (Stage 2, nvidia_rs's own modules, built with nvidia_rs) comes first.
- The file names of the 580 X userspace in the package (`nvidia_drv.so`, `libglxserver_nvidia.so.580.178.04`,
  `10_nvidia.json`, `nvidia_icd.json[.template]`) are taken from the installer's layout. `prepare` names any it
  does not find.

**Acceptance:** a picture on all outputs, hotplug works, clean unload (`UNLOAD=1`).

### Runs

(none yet)

## A2, A3, A4

Not started. A2 (OpenGL Xonotic, Vulkan + sparse CS2, Steam/Proton) needs A1 or A3 first. A3 replaces the stock
modeset/drm modules with `nvidia_rs_modeset.ko` / `nvidia_rs_drm.ko`. A4 (suspend/resume with a desktop, several
monitors, console hand-over, DKMS, MOK) comes last. `./install.sh` as the normal boot only on the user's decision.
