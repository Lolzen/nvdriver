#!/bin/bash
# Desktop trial of nvidia_rs on a single, display-attached Ada GPU (AD10x, e.g. RTX 4090), 580 mode, X11.
# STAGE=1 (A1, default): nvidia_rs.ko + nvidia_rs_modeset_bridge.ko, the UNMODIFIED stock 580.178.04
# nvidia-modeset.ko and nvidia-drm.ko (modeset=1) on top. STAGE=2 (A3): nvidia_rs's own nvidia_rs_modeset.ko and
# nvidia_rs_drm.ko (modeset=1 compat_drm_name=1) instead, no stock module. Both with a private X server with the
# 580.178.04 X driver and GL/Vulkan libraries. Nothing is installed: the system's own driver (any release) and its
# userspace stay as they are.
#
#   bash tools/ada_desktop_trial.sh prepare      normal boot, as the desktop user, after
#                                                `bash tools/ada_single_gpu_trial.sh prepare` (the same build,
#                                                firmware, 580 package and offline gate): takes nvidia_rs's own
#                                                modeset/drm modules of that build (Stage 2); builds the modeset
#                                                bridge, the stock 580 nvidia-modeset.ko / nvidia-drm.ko for the
#                                                running kernel from the 580 package and checks their symbols and
#                                                CRCs against the bridge (Stage 1; STAGE=2 prepare skips this);
#                                                builds tools/desktop_drm_smoke.c and stages
#                                                the 580 X driver and GL/EGL/Vulkan libraries under
#                                                $NVRS_BASE/nvrs-ada/desktop/
#   sudo [STAGE=2] bash tools/ada_desktop_trial.sh run
#                                                test boot only (below); asks for "YES"
#   bash tools/ada_desktop_trial.sh report       normal boot again; summary + tarball (the run-* directories are
#                                                shared with ada_single_gpu_trial.sh)
#
# Test boot: as for the compute trial (no display manager, e.g. the `nvtest` runlevel), but with these words on the
# kernel command line instead of the trial's:
#
#   module_blacklist=nvidia,nvidia_uvm,nouveau modprobe.blacklist=nvidia_drm,nvidia_modeset panic=30 sysrq_always_enabled=1
#
# module_blacklist= makes the kernel refuse a module of that name even from insmod, so for Stage 1 nvidia_modeset
# and nvidia_drm must not be on it (the run loads the stock 580 ones by path); modprobe.blacklist= keeps udev and
# modprobe from loading the installed driver's modules of those names. Stage 2's modules have names of their own:
# there either list may block nvidia_modeset / nvidia_drm (the compute trial's command line works too).
#
# What `run` does, in order, each step under its own time budget and the trial's health gate (taint, tasks in
# uninterruptible sleep, timeouts), with the trial's watchdog and sysrq restart at the end:
#   the trial's test-boot checks, firmware console unbound (the screen goes dark)
#   insmod nvidia_rs ... compat_chardev_major=1 (the /dev/nvidia* nodes the stock modules and libraries open)
#   580 nvidia-smi                       first open: boots GSP-RM
#   Stage 1: insmod nvidia_rs_modeset_bridge.ko, stock nvidia-modeset.ko, stock nvidia-drm.ko modeset=1 fbdev=0;
#   Stage 2: insmod nvidia_rs_modeset.ko, nvidia_rs_drm.ko modeset=1 fbdev=0 compat_drm_name=1
#   connector states and EDID sizes from sysfs, desktop-drm-smoke on the nvidia-drm card, modetest when installed
#   a private X server (:8 on vt8) with the 580 nvidia_drv.so: an xterm asks you to type JA within 3 minutes. Then
#   glxinfo, glxgears, vulkaninfo, vkcube and xrandr run on the screen, a hotplug check (unplug and replug a
#   monitor) and a last question whether everything looked right. Without the JA the X server is stopped and the
#   run ends: you need no second machine; if the screen stays dark, wait for the restart.
#   MODE=session (A2): after the KMS checks the X server comes up, an xterm asks for JA, then YOUR X session runs
#   as your user with the 580 libraries in its environment (SESSION_CMD, default ~/.xinitrc, else an xterm),
#   SESSION_MINUTES long at most (default 120, cap 150). Use it for games, Steam/Proton, tools/ada_gaming_bench.sh
#   and tools/gpu_fault_probe.py; log out to end the run (the machine then restarts). The on-screen checks of the
#   default mode are skipped.
#   SUSPEND=1 (A4, default mode): after the on-screen checks, a suspend to RAM of 20 s with the picture up (rtcwake
#   wakes it), then the checks again and a question whether the picture came back.
#   FBDEV=1 (A4): the drm module with fbdev=1, the text console handed over to DRM (after the X session the
#   console should come back on screen).
#   UNLOAD=1: rmmod the drm and modeset modules (and the bridge) and nvidia_rs before the restart (the clean-unload
#   check; off by default, as the compute trial never unloads nvidia_rs)
# There is no SSH rescue path in this design: every result is on disk before the restart.
set -u

GSP_RM=580   # track A runs in 580 mode
STAGE=${STAGE:-1}
case "$STAGE" in 1|2) ;; *) echo "ABORT: STAGE must be 1 (stock modeset/drm over the bridge) or 2 (nvidia_rs's own)" >&2; exit 1 ;; esac
MODE=${MODE:-checks}
case "$MODE" in checks|session) ;; *) echo "ABORT: MODE must be checks (default) or session" >&2; exit 1 ;; esac
SESSION_MINUTES=${SESSION_MINUTES:-120}
case "$SESSION_MINUTES" in ''|*[!0-9]*) echo "ABORT: SESSION_MINUTES must be a number of minutes" >&2; exit 1 ;; esac
# the trial watchdog ends every run after 3 h; the steps before the session need about 20 min
[ "$SESSION_MINUTES" -le 150 ] || { echo "ABORT: SESSION_MINUTES is at most 150 (the watchdog's 3 h cap)" >&2; exit 1; }
export GSP_RM
# the stock modules and the 580 libraries open the real /dev/nvidia* nodes (no private namespace here)
EXTRA_INSMOD="compat_chardev_major=1${EXTRA_INSMOD:+ $EXTRA_INSMOD}"
export EXTRA_INSMOD
TRIAL=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/ada_single_gpu_trial.sh
# shellcheck source=tools/ada_single_gpu_trial.sh
. "$TRIAL" __lib
SELF=$(readlink -f "${BASH_SOURCE[0]}")   # the watchdog and the X session re-enter this script

# the kernel refuses only these (the stock 580 nvidia_modeset / nvidia_drm are loaded by path; see the header)
BLACKLIST_REQUIRED="nvidia nvidia_uvm nouveau"
MODPROBE_BLACKLIST_REQUIRED="nvidia_drm nvidia_modeset"

DESK=$PREP/desktop
DCONF=$DESK/config
X=$DESK/x580
XDISPLAY=:8
XVT=vt8
# Step budgets in seconds (the watchdog adds 60 s of grace to each).
B_MOD=60 B_SMOKE=120 B_XSESSION=1500 B_UNLOAD=120
[ "$MODE" = checks ] || B_XSESSION=$(( SESSION_MINUTES * 60 + 300 ))
TRIAL_MINUTES=$(( (300 + B_INSMOD + B_NODES + B_FIRST_OPEN + 3 * B_MOD + B_SMOKE + 60 + B_XSESSION + 4 * 70
                   + B_UNLOAD + 240 + 59) / 60 ))

dcfg() { sed -n "s/^$1=//p" "$DCONF" | tail -n 1; }

# The 580 X driver, GLX server module, client libraries and ICD/vendor files, from the extracted package, under $X
# as a private tree (modules/ for the X server, lib/ for LD_LIBRARY_PATH, json files by absolute path).
stage_x580() { # stage_x580 PKG
    local pkg=$1 f n missing=""
    rm -rf "${X:?}" && mkdir -p "$X/modules/drivers" "$X/modules/extensions" "$X/lib" "$X/gbm" || return 1
    for f in nvidia_drv.so "libglxserver_nvidia.so.$NV_VER"; do
        [ -s "$pkg/$f" ] || missing="$missing $f"
    done
    [ -z "$missing" ] || { log "the 580 package lacks:$missing"; return 1; }
    cp -f "$pkg/nvidia_drv.so" "$X/modules/drivers/" || return 1
    cp -f "$pkg/libglxserver_nvidia.so.$NV_VER" "$X/modules/extensions/" || return 1
    ln -sf "libglxserver_nvidia.so.$NV_VER" "$X/modules/extensions/libglxserver_nvidia.so" || return 1
    # every versioned library of the package (GLX/EGL vendor libraries, glcore, tls, glsi, allocator, ...);
    # ldconfig -n makes their soname links (libGLX_nvidia.so.0, libEGL_nvidia.so.0, ...)
    for f in "$pkg"/lib*.so."$NV_VER"; do
        n=${f##*/}
        case "$n" in libglxserver_nvidia.*) continue ;; esac
        cp -f "$f" "$X/lib/" || return 1
    done
    ldconfig -n "$X/lib" || return 1
    for n in libGLX_nvidia.so.0 libnvidia-glcore.so."$NV_VER"; do
        [ -e "$X/lib/$n" ] || missing="$missing $n"
    done
    [ -z "$missing" ] || { log "staged libraries lack:$missing"; return 1; }
    # GBM backend (the installer links nvidia-drm_gbm.so to the allocator library)
    [ ! -e "$X/lib/libnvidia-allocator.so.1" ] || ln -sf "$X/lib/libnvidia-allocator.so.1" "$X/gbm/nvidia-drm_gbm.so"
    # 32-bit libraries (the Steam client and 32-bit games), when the package has them
    if [ -d "$pkg/32" ]; then
        mkdir -p "$X/lib32" || return 1
        for f in "$pkg"/32/lib*.so."$NV_VER"; do
            [ -e "$f" ] && cp -f "$f" "$X/lib32/"
        done
        ldconfig -n "$X/lib32" || return 1
    fi
    # vendor files with ABSOLUTE library paths: the Steam runtime container (pressure-vessel) imports the host's
    # driver by the files these name, and the system's own release must never be picked up. EGL as shipped,
    # Vulkan from the file or the template the installer fills in; one Vulkan file per word size (the loader skips
    # a library of the other one).
    local icd=""
    if [ -s "$pkg/nvidia_icd.json" ]; then
        icd=$pkg/nvidia_icd.json
    elif [ -s "$pkg/nvidia_icd.json.template" ]; then
        icd=$pkg/nvidia_icd.json.template
    fi
    if [ -n "$icd" ]; then
        sed -e "s|__NV_VK_ICD__|$X/lib/libGLX_nvidia.so.0|" -e "s|\"libGLX_nvidia.so.0\"|\"$X/lib/libGLX_nvidia.so.0\"|" \
            "$icd" > "$X/nvidia_icd.json"
        [ ! -e "$X/lib32/libGLX_nvidia.so.0" ] || sed -e "s|__NV_VK_ICD__|$X/lib32/libGLX_nvidia.so.0|" \
            -e "s|\"libGLX_nvidia.so.0\"|\"$X/lib32/libGLX_nvidia.so.0\"|" "$icd" > "$X/nvidia_icd.i686.json"
    fi
    [ ! -s "$pkg/10_nvidia.json" ] \
        || sed "s|\"libEGL_nvidia.so.0\"|\"$X/lib/libEGL_nvidia.so.0\"|" "$pkg/10_nvidia.json" > "$X/10_nvidia.json"
    [ -s "$X/10_nvidia.json" ] || log "WARN: no 10_nvidia.json in the package: EGL clients use the system's vendor files"
    [ -s "$X/nvidia_icd.json" ] || log "WARN: no Vulkan ICD file in the package: the Vulkan checks are skipped"
    [ -d "$X/lib32" ] || log "WARN: no 32-bit libraries in the package: the Steam client and 32-bit games will not run"
    x580_env_file > "$X/x580.env" || return 1
    return 0
}

desktop_prepare() {
    [ "$(id -u)" != 0 ] || die "run prepare as your normal user"
    [ -f "$CONF" ] || die "$CONF missing: run 'bash $TRIAL prepare' first (same normal boot)"
    local krel rev pkg t src jobs
    krel=$(uname -r)
    [ "$(cfg KREL)" = "$krel" ] || die "the trial was prepared for kernel $(cfg KREL), running $krel: rerun 'bash $TRIAL prepare'"
    rev=$(git -C "$REPO" describe --always --dirty --abbrev=12)
    [ "$(cfg GIT_REV)" = "$rev" ] || die "the trial was prepared at $(cfg GIT_REV), the tree is $rev: rerun 'bash $TRIAL prepare'"
    case "$(cfg OFFLINE_GATE)" in "passed $rev") ;; *) die "no passed offline gate for $rev: rerun 'bash $TRIAL prepare'" ;; esac
    sha_ok "$REPO/kernel-open/nvidia_rs.ko" "$(cfg KO_SHA256)" \
        || die "kernel-open/nvidia_rs.ko is not the module the trial prepared: rerun 'bash $TRIAL prepare'"
    pkg=$PREP/pkg
    [ -f "$pkg/.extracted" ] && [ -d "$pkg/kernel-open" ] || die "$pkg is not the extracted 580 package: rerun 'bash $TRIAL prepare'"
    for t in make gcc ldconfig python3 Xorg xterm; do
        command -v "$t" >/dev/null 2>&1 || die "missing tool: $t (Void: xorg-server, xterm)"
    done
    for t in glxinfo glxgears xrandr vulkaninfo vkcube modetest edid-decode; do
        command -v "$t" >/dev/null 2>&1 || log "note: $t not installed; its check is skipped"
    done
    mkdir -p "$DESK" || die "cannot create $DESK"
    jobs=$(nproc 2>/dev/null || echo 4)

    log "== Stage 2 modules of this build (nvidia_rs_modeset.ko, nvidia_rs_drm.ko)"
    mkdir -p "$DESK/rs"
    for t in nvidia_rs_modeset.ko nvidia_rs_drm.ko; do
        [ -s "$REPO/kernel-open/$t" ] || die "kernel-open/$t missing: the trial's 'make modules' builds it"
        cp -f "$REPO/kernel-open/$t" "$DESK/rs/" || die "copy of $t failed"
    done

    local stock=1
    [ "$STAGE" = 2 ] && stock=0
    if [ "$stock" = 1 ]; then
        log "== modeset bridge (log: $DESK/bridge.log)"
        (cd "$REPO" && make modeset-bridge) > "$DESK/bridge.log" 2>&1 || die "bridge build failed, see $DESK/bridge.log"
        # the bridge resolves its nv_rs_modeset_* imports against this build's Module.symvers: the module the run
        # loads must be that build's
        sha_ok "$REPO/kernel-open/nvidia_rs.ko" "$(cfg KO_SHA256)" \
            || die "'make modeset-bridge' rebuilt nvidia_rs.ko (now differs from the trial's): rerun 'bash $TRIAL prepare', then this"
        cp -f "$REPO/kernel-open/modeset_bridge/nvidia_rs_modeset_bridge.ko" "$DESK/" || die "copy of the bridge failed"

        log "== stock 580.178.04 nvidia-modeset.ko / nvidia-drm.ko for $krel (log: $DESK/stock-build.log)"
        src=$DESK/stock-src
        rm -rf "${src:?}" && cp -a "$pkg/kernel-open" "$src" || die "cannot copy $pkg/kernel-open"
        if ! make -C "$src" -j"$jobs" modules SYSSRC="/lib/modules/$krel/build" > "$DESK/stock-build.log" 2>&1; then
            tail -n 25 "$DESK/stock-build.log" >&2
            die "the stock 580 kernel modules do not build for $krel (see $DESK/stock-build.log). Stage 1 needs them; send the log (a kernel too new for 580.178.04 means porting its compat, or going to Stage 2)"
        fi
        for t in nvidia.ko nvidia-modeset.ko nvidia-drm.ko; do
            [ -s "$src/$t" ] || die "the stock build made no $t"
        done
        mkdir -p "$DESK/stock" && cp -f "$src/nvidia-modeset.ko" "$src/nvidia-drm.ko" "$DESK/stock/" || die "copy of the stock modules failed"

        log "== symbol and CRC conformance of the stock modules against the bridge (log: $DESK/conformance.log)"
        python3 "$REPO/tools/check_modeset_symbol_conformance.py" --stock-modeset-ko "$src/nvidia-modeset.ko" \
            --stock-drm-ko "$src/nvidia-drm.ko" --stock-nvidia-ko "$src/nvidia.ko" \
            --report "$DESK/modeset-symbol-conformance.json" > "$DESK/conformance.log" 2>&1 \
            || { tail -n 20 "$DESK/conformance.log" >&2; die "the stock modules would not load against the bridge (see $DESK/conformance.log)"; }
    else
        log "== Stage 1 files (bridge, stock 580 modules) skipped: STAGE=2"
    fi

    log "== desktop-drm-smoke"
    gcc -O2 -Wall -Wextra -o "$DESK/desktop-drm-smoke" "$REPO/tools/desktop_drm_smoke.c" 2> "$DESK/smoke-build.log" \
        || die "desktop_drm_smoke.c build failed, see $DESK/smoke-build.log"

    log "== 580 X driver and GL/EGL/Vulkan libraries (private, under $X)"
    stage_x580 "$pkg" || die "staging the 580 X userspace failed"

    stock_reference

    {
        echo "KREL=$krel"
        echo "GIT_REV=$rev"
        echo "KO_SHA256=$(cfg KO_SHA256)"
        echo "RS_MODESET_SHA256=$(sha_of "$DESK/rs/nvidia_rs_modeset.ko")"
        echo "RS_DRM_SHA256=$(sha_of "$DESK/rs/nvidia_rs_drm.ko")"
        if [ "$stock" = 1 ]; then
            echo "BRIDGE_SHA256=$(sha_of "$DESK/nvidia_rs_modeset_bridge.ko")"
            echo "STOCK_MODESET_SHA256=$(sha_of "$DESK/stock/nvidia-modeset.ko")"
            echo "STOCK_DRM_SHA256=$(sha_of "$DESK/stock/nvidia-drm.ko")"
        fi
        echo "X_DRIVER_SHA256=$(sha_of "$X/modules/drivers/nvidia_drv.so")"
        echo "PREPARED=$(date -Iseconds)"
    } > "$DCONF"
    sync
    if [ "$stock" = 1 ]; then
        log "desktop prepared. Test boot with the command line in this script's header, then: sudo bash $SELF run (Stage 1) or sudo STAGE=2 bash $SELF run (Stage 2)"
    else
        log "desktop prepared for Stage 2. Test boot, then: sudo STAGE=2 bash $SELF run"
    fi
}

# [O] The stock driver's view of the display in this normal boot, read only: connectors and EDID from sysfs, and,
# when prepare runs inside the X desktop, xrandr / glxinfo / vulkaninfo. Each run copies it next to its own.
stock_reference() {
    local ref=$DESK/reference c
    rm -rf "${ref:?}" && mkdir -p "$ref" || return 0
    head -n 1 /proc/driver/nvidia/version > "$ref/driver.txt" 2>/dev/null
    for c in /sys/class/drm/card*-*; do
        [ -e "$c/status" ] || continue
        echo "${c##*/}: $(cat "$c/status" 2>/dev/null) enabled=$(cat "$c/enabled" 2>/dev/null) edid=$(stat -c %s "$c/edid" 2>/dev/null)"
        [ -s "$c/edid" ] && cp -f "$c/edid" "$ref/${c##*/}.edid" 2>/dev/null
    done > "$ref/connectors.txt"
    if [ -n "${DISPLAY:-}" ]; then
        timeout -k 5 30 xrandr --verbose > "$ref/xrandr.txt" 2>&1
        command -v glxinfo >/dev/null && timeout -k 5 30 glxinfo -B > "$ref/glxinfo.txt" 2>&1
        command -v vulkaninfo >/dev/null && timeout -k 5 30 vulkaninfo --summary > "$ref/vulkaninfo.txt" 2>&1
        log "stock display reference recorded in $ref (driver: $(cat "$ref/driver.txt" 2>/dev/null))"
    else
        log "note: no DISPLAY: the stock reference has the connectors only (run prepare inside the X desktop for xrandr/glxinfo)"
    fi
}

# X server for the session: the staged 580 modules first, then the system's (input drivers, glx loader).
write_xorg_conf() { # write_xorg_conf FILE BDF
    local bus dev fn b=${2#*:}
    bus=$((16#${b%%:*})); b=${b#*:}; dev=$((16#${b%%.*})); fn=${b#*.}
    cat > "$1" <<EOF
Section "Files"
    ModulePath "$X/modules"
    ModulePath "/usr/lib/xorg/modules"
    ModulePath "/usr/lib64/xorg/modules"
EndSection
Section "ServerFlags"
    Option "AutoAddGPU" "false"
    Option "AutoBindGPU" "false"
EndSection
Section "Device"
    Identifier "nvidia_rs"
    Driver "nvidia"
    BusID "PCI:$bus:$dev:$fn"
    Option "AllowEmptyInitialConfiguration" "true"
EndSection
Section "Screen"
    Identifier "s0"
    Device "nvidia_rs"
EndSection
Section "ServerLayout"
    Identifier "l0"
    Screen "s0"
EndSection
EOF
}

# The prompts and checks on the screen, run in an xterm of the private X server (as root, its environment set
# by xsession). Each answer and output goes to RUN; the exit status is the verdict (0 good, 1 no JA, 2 bad).
xterm_flow() { # xterm_flow RUNDIR
    local run=$1 a c
    echo "nvidia_rs Desktop-Test (Stage $STAGE, 580)."
    echo
    echo "Wenn du diesen Text lesen kannst: tippe JA und Enter (3 Minuten Zeit)."
    read -r -t 180 a || a=""
    [ "$a" = JA ] || { echo "no confirmation" > "$run/x_verdict.txt"; exit 1; }
    date -Iseconds > "$run/x_confirmed"
    sync
    echo "Danke. Jetzt laufen die Pruefungen auf dem Bildschirm (etwa 1 Minute)."
    for c in "glxinfo -B" "xrandr --verbose" "vulkaninfo --summary"; do
        command -v "${c%% *}" >/dev/null 2>&1 || continue
        echo "== $c" >> "$run/x_checks.txt"
        # shellcheck disable=SC2086  # the command and its arguments
        timeout -k 5 30 $c >> "$run/x_checks.txt" 2>&1
        echo "rc=$?" >> "$run/x_checks.txt"
    done
    if command -v glxgears >/dev/null 2>&1; then
        echo "glxgears (15 s) ..."
        timeout -k 5 15 glxgears -info > "$run/x_glxgears.txt" 2>&1
    fi
    if command -v vkcube >/dev/null 2>&1 && [ -s "$X/nvidia_icd.json" ]; then
        echo "vkcube (15 s) ..."
        timeout -k 5 15 vkcube > "$run/x_vkcube.txt" 2>&1
    fi
    if [ "${SUSPEND:-0}" = 1 ]; then
        echo
        echo "Suspend-Test: der Rechner schlaeft 20 s und wacht von selbst wieder auf."
        echo "Enter zum Start (s + Enter: ueberspringen; 2 Minuten Zeit)."
        read -r -t 120 a || a=s
        if [ "$a" != s ] && command -v rtcwake >/dev/null 2>&1; then
            sync
            timeout -k 10 180 rtcwake -m mem -s 20 > "$run/x_suspend.txt" 2>&1
            echo "rtcwake rc=$?" >> "$run/x_suspend.txt"
            sleep 3
            timeout -k 5 30 glxinfo -B >> "$run/x_suspend.txt" 2>&1
            timeout -k 5 30 xrandr --verbose > "$run/x_xrandr_after_resume.txt" 2>&1
            echo "Wieder wach. Ist das Bild auf allen Monitoren zurueck und reagiert dieses Fenster? j/n und Enter"
            read -r -t 120 a || a=""
            echo "after resume: ${a:-no answer}" >> "$run/x_verdict.txt"
        else
            echo "suspend: skipped${a:+ ($a)}" >> "$run/x_verdict.txt"
        fi
    fi
    echo
    echo "Hotplug: zieh jetzt ein Monitorkabel ab, warte 5 s, steck es wieder ein,"
    echo "warte bis das Bild zurueck ist und druecke dann Enter (s + Enter: ueberspringen; 5 Minuten Zeit)."
    read -r -t 300 a || a=s
    if [ "$a" != s ]; then
        timeout -k 5 30 xrandr --verbose > "$run/x_xrandr_after_hotplug.txt" 2>&1
        echo "hotplug: done" >> "$run/x_verdict.txt"
    else
        echo "hotplug: skipped" >> "$run/x_verdict.txt"
    fi
    echo
    echo "Sah alles richtig aus (Bild auf ALLEN angeschlossenen Monitoren, Zahnraeder, Wuerfel, nach dem Hotplug)?"
    echo "j/n und Enter (2 Minuten Zeit)."
    read -r -t 120 a || a=""
    echo "looked right: ${a:-no answer}" >> "$run/x_verdict.txt"
    sync
    [ "$a" = j ] && exit 0
    exit 2
}

# The environment that points GL, EGL, GBM and Vulkan at the staged 580 libraries, as sh assignments (also written
# to $X/x580.env, for a shell of the session: `. ~/nvdriver-baseline/nvrs-ada/desktop/x580/x580.env`).
x580_env_file() {
    local ld=$X/lib vk=""
    [ ! -d "$X/lib32" ] || ld=$ld:$X/lib32
    [ ! -s "$X/nvidia_icd.json" ] || vk=$X/nvidia_icd.json
    [ ! -s "$X/nvidia_icd.i686.json" ] || vk=${vk:+$vk:}$X/nvidia_icd.i686.json
    echo "export LD_LIBRARY_PATH='$ld'"
    echo "export __GLX_VENDOR_LIBRARY_NAME=nvidia"
    echo "export GBM_BACKENDS_PATH='$X/gbm'"
    [ ! -s "$X/10_nvidia.json" ] || echo "export __EGL_VENDOR_LIBRARY_FILENAMES='$X/10_nvidia.json'"
    [ -z "$vk" ] || echo "export VK_ICD_FILENAMES='$vk'"
}

XPID=""
# The private X server (root, the staged 580 modules first). 0 when its socket is up; 3 otherwise.
start_xorg() { # start_xorg RUNDIR BDF
    local run=$1 i
    write_xorg_conf "$run/xorg.conf" "$2"
    # shellcheck disable=SC1090
    . "$X/x580.env"
    Xorg "$XDISPLAY" "$XVT" -config "$run/xorg.conf" -logfile "$run/Xorg.log" -nolisten tcp -noreset \
        > "$run/Xorg.out" 2>&1 &
    XPID=$!
    for i in $(seq 60); do
        [ -S "/tmp/.X11-unix/X${XDISPLAY#:}" ] && break
        kill -0 "$XPID" 2>/dev/null || break
        sleep 1
    done
    if ! [ -S "/tmp/.X11-unix/X${XDISPLAY#:}" ] || ! kill -0 "$XPID" 2>/dev/null; then
        echo "X server did not come up" >> "$run/x_verdict.txt"
        stop_xorg
        return 3
    fi
    sleep 2
    return 0
}

stop_xorg() {
    local i
    [ -n "$XPID" ] || return 0
    kill "$XPID" 2>/dev/null
    for i in $(seq 15); do kill -0 "$XPID" 2>/dev/null || break; sleep 1; done
    kill -9 "$XPID" 2>/dev/null
    XPID=""
}

# The private X server and its xterm; the step's own timeout ends a hang. Exit status: the xterm flow's verdict,
# 3 when the X server did not come up.
xsession() { # xsession RUNDIR BDF
    local run=$1 rc
    start_xorg "$run" "$2" || return 3
    DISPLAY=$XDISPLAY xterm -fa Monospace -fs 16 -geometry 90x24+40+40 -e bash "$SELF" __xflow "$run" \
        > "$run/xterm.out" 2>&1
    rc=$?
    # xterm passes the flow's status through only on some builds: the verdict file is the record
    grep -q '^looked right: j$' "$run/x_verdict.txt" 2>/dev/null && rc=0
    # a suspend that ran needs its own yes
    if grep -q '^after resume: ' "$run/x_verdict.txt" 2>/dev/null && ! grep -q '^after resume: j$' "$run/x_verdict.txt"; then
        rc=2
    fi
    [ -e "$run/x_confirmed" ] || rc=1
    stop_xorg
    return "$rc"
}

# A2: the user's own X session on the private X server, as the user, after an on-screen JA. Exit status: 0 when the
# session ran and ended, 1 without the JA, 3 when the X server did not come up.
user_session() { # user_session RUNDIR BDF
    local run=$1 a cmd
    start_xorg "$run" "$2" || return 3
    DISPLAY=$XDISPLAY xterm -fa Monospace -fs 16 -geometry 90x12+40+40 -e bash -c '
        echo "nvidia_rs Desktop-Session (Stage '"$STAGE"', 580). Wenn du das lesen kannst: JA und Enter (3 Minuten)."
        echo "Danach startet deine Session; Abmelden beendet den Lauf (der Rechner startet dann neu)."
        read -r -t 180 a && [ "$a" = JA ] && date -Iseconds > "$1/x_confirmed"' _ "$run" > "$run/xterm.out" 2>&1
    if [ ! -e "$run/x_confirmed" ]; then
        echo "no confirmation" > "$run/x_verdict.txt"
        stop_xorg
        return 1
    fi
    cmd=${SESSION_CMD:-}
    if [ -z "$cmd" ]; then
        if [ -f "$OWNER_HOME/.xinitrc" ]; then cmd="sh $OWNER_HOME/.xinitrc"; else cmd=xterm; fi
    fi
    command -v dbus-run-session >/dev/null 2>&1 && cmd="dbus-run-session -- $cmd"
    echo "session: $cmd (user $OWNER, at most $SESSION_MINUTES min)" >> "$run/x_verdict.txt"
    # the user's session with the 580 environment; its output in the run directory
    su -s /bin/sh "$OWNER" -c ". '$X/x580.env'; export DISPLAY=$XDISPLAY; cd; exec $cmd" \
        > "$run/session.out" 2>&1
    echo "session ended: rc $? at $(date -Iseconds)" >> "$run/x_verdict.txt"
    stop_xorg
    return 0
}

desktop_run() {
    [ -f "$DCONF" ] || die "$DCONF missing: run 'bash $SELF prepare' in a normal boot first"
    [ "$(dcfg KO_SHA256)" = "$(cfg KO_SHA256)" ] || die "the desktop files were prepared for another nvidia_rs build: rerun 'bash $SELF prepare'"
    if [ "$STAGE" = 1 ]; then
        [ -n "$(dcfg BRIDGE_SHA256)" ] || die "prepare skipped the Stage 1 files (STAGE=2): rerun 'bash $SELF prepare'"
        sha_ok "$DESK/nvidia_rs_modeset_bridge.ko" "$(dcfg BRIDGE_SHA256)" || die "the bridge changed since prepare"
        sha_ok "$DESK/stock/nvidia-modeset.ko" "$(dcfg STOCK_MODESET_SHA256)" || die "stock nvidia-modeset.ko changed since prepare"
        sha_ok "$DESK/stock/nvidia-drm.ko" "$(dcfg STOCK_DRM_SHA256)" || die "stock nvidia-drm.ko changed since prepare"
    else
        sha_ok "$DESK/rs/nvidia_rs_modeset.ko" "$(dcfg RS_MODESET_SHA256)" || die "nvidia_rs_modeset.ko changed since prepare"
        sha_ok "$DESK/rs/nvidia_rs_drm.ko" "$(dcfg RS_DRM_SHA256)" || die "nvidia_rs_drm.ko changed since prepare"
    fi
    sha_ok "$X/modules/drivers/nvidia_drv.so" "$(dcfg X_DRIVER_SHA256)" || die "the staged X driver changed since prepare"
    [ -s "$X/x580.env" ] || die "$X/x580.env missing (prepared by an older version of this script): rerun 'bash $SELF prepare'"
    command -v Xorg >/dev/null && command -v xterm >/dev/null || die "Xorg and xterm are needed"
    local f card c m tok kernel_list="" modprobe_list="" failed=""
    for tok in $(cat /proc/cmdline); do
        case "$tok" in
            module_blacklist=*) kernel_list=${tok#module_blacklist=} ;;
            modprobe.blacklist=*) modprobe_list=${tok#modprobe.blacklist=} ;;
        esac
    done
    for m in $MODPROBE_BLACKLIST_REQUIRED; do
        if [ "$STAGE" = 1 ]; then
            case ",$kernel_list," in *",$m,"*) die "module_blacklist= names $m: the kernel would refuse the stock 580 $m (see the header for this test boot's command line)" ;; esac
            case ",$modprobe_list," in *",$m,"*) ;; *) die "kernel command line lacks modprobe.blacklist entry '$m' (see the header)" ;; esac
        else
            case ",$kernel_list,$modprobe_list," in *",$m,"*) ;; *) die "neither module_blacklist= nor modprobe.blacklist= names $m: the installed driver's $m could load (see the header)" ;; esac
        fi
    done
    # Stage 2 runs under either command line: the kernel refuses only names on module_blacklist=
    [ "$STAGE" = 1 ] || BLACKLIST_REQUIRED="nvidia nvidia_uvm nouveau"
    run_setup
    echo "mode: $MODE${SESSION_CMD:+ (SESSION_CMD=$SESSION_CMD)} suspend=${SUSPEND:-0} fbdev=${FBDEV:-0} unload=${UNLOAD:-0}" >> "$RUN/info.txt"
    if [ "$STAGE" = 1 ]; then
        echo "kind: desktop A1 (Stage 1, stock 580 nvidia-modeset/nvidia-drm over the bridge, X11)" >> "$RUN/info.txt"
    else
        echo "kind: desktop A3 (Stage 2, nvidia_rs_modeset/nvidia_rs_drm, X11)" >> "$RUN/info.txt"
    fi
    cp -p "$DCONF" "$RUN/desktop-config" || die_disarmed "cannot snapshot $DCONF into $RUN"
    [ ! -d "$DESK/reference" ] || cp -a "$DESK/reference" "$RUN/reference/display" \
        || die_disarmed "cannot snapshot the display reference into $RUN"

    # shellcheck disable=SC2086
    step insmod "$B_INSMOD" insmod "$PREP/nvidia_rs.ko" "pci_target=$BDF" $INSMOD_ARGS
    gate "insmod"
    [ "$STEP_RC" -eq 0 ] || finish "insmod failed (rc $STEP_RC)"
    for f in /sys/module/nvidia_rs/parameters/*; do echo "${f##*/}=$(cat "$f" 2>/dev/null)"; done > "$RUN/params.txt"
    step nodes "$B_NODES" bash -c 'for i in $(seq 60); do [ -c /dev/nvidiactl ] && ls -l /dev/nvidiactl /dev/nvidia[0-9]* && exit 0; sleep 1; done; ls -l /dev/nvidia* 2>&1; exit 1'
    gate "device nodes"
    [ "$STEP_RC" -eq 0 ] || finish "the /dev/nvidia* nodes (compat_chardev_major) did not appear"

    # first open boots GSP-RM, exactly as in the compute trial (580 nvidia-smi in its private namespace)
    step first_open "$B_FIRST_OPEN" "${NS[@]}" "$PREP/bin/nvidia-smi"
    gate "the first open (nvidia-smi)"
    [ "$STEP_RC" -eq 0 ] || finish "first open failed (nvidia-smi rc $STEP_RC)"

    if [ "$STAGE" = 1 ]; then
        step bridge "$B_MOD" insmod "$DESK/nvidia_rs_modeset_bridge.ko"
        gate "the modeset bridge"
        [ "$STEP_RC" -eq 0 ] || finish "the modeset bridge did not load (rc $STEP_RC)"
        step stock_modeset "$B_MOD" insmod "$DESK/stock/nvidia-modeset.ko"
        gate "stock nvidia-modeset"
        [ "$STEP_RC" -eq 0 ] || finish "stock nvidia-modeset.ko did not load (rc $STEP_RC)"
        [ -e /dev/nvidia-modeset ] || mknod -m 0666 /dev/nvidia-modeset c 195 254
        step stock_drm "$B_MOD" insmod "$DESK/stock/nvidia-drm.ko" modeset=1 "fbdev=${FBDEV:-0}"
        gate "stock nvidia-drm"
        [ "$STEP_RC" -eq 0 ] || finish "stock nvidia-drm.ko did not load (rc $STEP_RC)"
    else
        step rs_modeset "$B_MOD" insmod "$DESK/rs/nvidia_rs_modeset.ko"
        gate "nvidia_rs_modeset"
        [ "$STEP_RC" -eq 0 ] || finish "nvidia_rs_modeset.ko did not load (rc $STEP_RC)"
        [ -e /dev/nvidia-modeset ] || finish "nvidia_rs_modeset registered no /dev/nvidia-modeset"
        step rs_drm "$B_MOD" insmod "$DESK/rs/nvidia_rs_drm.ko" modeset=1 "fbdev=${FBDEV:-0}" compat_drm_name=1
        gate "nvidia_rs_drm"
        [ "$STEP_RC" -eq 0 ] || finish "nvidia_rs_drm.ko did not load (rc $STEP_RC)"
    fi

    # the nvidia-drm card, its connectors (status, EDID size) as the kernel sees them
    card=""
    for c in /sys/class/drm/card[0-9]*; do
        case "${c##*/}" in *-*) continue ;; esac
        [ "$(basename "$(readlink -f "$c/device/driver" 2>/dev/null)")" = nvidia_rs ] && card=/dev/dri/${c##*/}
    done
    {
        for c in /sys/class/drm/card*-*; do
            echo "${c##*/}: $(cat "$c/status" 2>/dev/null) enabled=$(cat "$c/enabled" 2>/dev/null) edid=$(stat -c %s "$c/edid" 2>/dev/null)"
            [ -s "$c/edid" ] && command -v edid-decode >/dev/null && timeout 10 edid-decode "$c/edid" 2>&1 | head -n 40
        done
        echo "nvidia-drm card: ${card:-none}"
    } > "$RUN/connectors.txt" 2>&1
    [ -n "$card" ] || finish "no DRM card of nvidia_rs's GPU after the drm module loaded with modeset=1"

    step drm_smoke "$B_SMOKE" "$DESK/desktop-drm-smoke" "$card" /dev/nvidia-modeset
    gate "desktop-drm-smoke"
    required "desktop-drm-smoke"
    if command -v modetest >/dev/null; then
        step modetest 60 modetest -M nvidia-drm -c -e -p
        gate "modetest"
        required "modetest"
    fi

    if [ "$MODE" = session ]; then
        step session "$B_XSESSION" bash "$SELF" __session "$RUN" "$BDF"
    else
        step xsession "$B_XSESSION" bash "$SELF" __xsession "$RUN" "$BDF"
    fi
    gate "the X session"
    case "$STEP_RC" in
        0) ;;
        1) failed="no on-screen confirmation (dark or wrong picture)" ;;
        2) failed="on-screen checks did not look right" ;;
        3) failed="the X server did not come up (see Xorg.log)" ;;
        *) failed="X session rc $STEP_RC" ;;
    esac
    [ -z "$failed" ] || REQUIRED_FAILED="${REQUIRED_FAILED:+$REQUIRED_FAILED; }$failed"

    if [ "${UNLOAD:-0}" = 1 ]; then
        # the A1 clean-unload check: modules in reverse order, each with its own budget; a hang is the watchdog's
        local mods="nvidia_drm nvidia_modeset nvidia_rs_modeset_bridge nvidia_rs"
        [ "$STAGE" = 1 ] || mods="nvidia_rs_drm nvidia_rs_modeset nvidia_rs"
        for m in $mods; do
            step "rmmod_$m" "$B_UNLOAD" rmmod "$m"
            gate "rmmod $m"
            required "rmmod $m"
            [ "$STEP_RC" -eq 0 ] || break
        done
    fi
    finish "desktop $([ "$STAGE" = 1 ] && echo A1 || echo A3) (Stage $STAGE) steps ran${failed:+; $failed}" 1
}

# The desktop part of the latest run, then the trial's report (summary, kernel messages, tarball).
desktop_report() {
    local run f
    run=$(ls -d "$PREP"/run-*/ 2>/dev/null | tail -n 1)
    run=${run%/}
    if [ -n "$run" ] && [ -f "$run/desktop-config" ]; then
        echo "=== desktop run $run"
        grep -E '^(kind|mode):' "$run/info.txt" 2>/dev/null
        for f in x_verdict.txt connectors.txt; do
            [ -f "$run/$f" ] && { echo "--- $f"; cat "$run/$f"; }
        done
        for f in drm_smoke modetest; do
            [ -f "$run/$f.out" ] && { echo "--- $f (tail)"; tail -n 15 "$run/$f.out"; }
        done
        [ -f "$run/Xorg.log" ] && { echo "--- Xorg.log (errors and NVIDIA lines)"; grep -E '\((EE|WW)\)|NVIDIA\(' "$run/Xorg.log" | tail -n 40; }
        echo
    fi
    report
}

case "${1:-}" in
    prepare) desktop_prepare ;;
    run) desktop_run ;;
    report) desktop_report ;;
    __watchdog) watchdog "$2" ;;
    __xsession) xsession "$2" "$3" ;;
    __session) user_session "$2" "$3" ;;
    __xflow) xterm_flow "$2" ;;
    __lib) return 0 2>/dev/null || exit 0 ;;   # sourced for its functions (tests)
    *) sed -n '2,35p' "$SELF"; exit 2 ;;
esac
