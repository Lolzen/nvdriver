#!/bin/bash
# One-shot trial of nvidia_rs on a single, display-attached Ada GPU (AD10x, e.g. RTX 4090) on a
# machine without a second GPU or a second screen. The GPU's own console disappears once nvidia_rs
# takes the card, so the trial runs unattended, writes everything to disk as it goes, and restarts
# the machine through the kernel's sysrq path at the end (or when a step hangs).
#
#   bash tools/ada_single_gpu_trial.sh prepare      normal boot, as the desktop user (uses sudo for
#                                                   /lib/firmware only); builds, downloads, checks
#   sudo bash tools/ada_single_gpu_trial.sh run     test boot only (see below); asks for "YES"
#   bash tools/ada_single_gpu_trial.sh report       normal boot again; summary + tarball to share
#   sudo bash tools/ada_single_gpu_trial.sh reboot  sysrq restart (for NO_REBOOT=1 runs over SSH)
#
# Test boot: start the machine once with these words added to the kernel command line (GRUB: press
# `e` on the entry, append them to the `linux` line, boot with Ctrl-X; nothing is saved):
#
#   module_blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm,nouveau panic=30 sysrq_always_enabled=1
#
# so that neither the installed NVIDIA driver nor nouveau touches the GPU before nvidia_rs, a kernel
# panic restarts the machine after 30 s instead of freezing a screen nobody can see, and the
# Alt+SysRq keys work. The firmware console (efifb) stays usable until nvidia_rs loads.
#
# What `run` does, in order, each step under its own time budget:
#   insmod nvidia_rs (pci_target=<the GPU> runtime_engines=1 enable_resizable_bar=0)
#   nvidia-smi -L, nvidia-smi -q                       (580.178.04 userspace, extracted, not installed)
#   tools/ioctl_capture/cuda_basic.py and nvidia-smi   under the LD_PRELOAD ioctl recorder
#   tools/cuda_parity_suite.c                          only if cuda_basic.py succeeded
#   tools/perf_bench.py (3 runs, no llama.cpp)         only if the suite ran and SKIP_PERF != 1
# After every step: kernel log snapshot, taint and stuck-task check; a new oops/soft-lockup taint or
# a task stuck in uninterruptible sleep stops the remaining steps. A separate watchdog process
# restarts the machine through sysrq (after saving the kernel log and blocked-task stacks) when a
# step overruns its budget by 60 s. nvidia_rs is never unloaded and the normal `reboot` path is not
# used: both would run the driver's shutdown hooks on a GPU in an unknown state.
#
# enable_resizable_bar=0: with ReBAR on, nvidia_rs releases and re-assigns BAR1 at probe time while
# the firmware framebuffer of this display-attached GPU may still live in it.
#
# The userspace libraries (libcuda, NVML, nvidia-smi) and the GSP firmware come from NVIDIA's
# 580.178.04 .run package, checked against NVIDIA's published SHA-256. The four Ada boot ucode files
# nvidia_rs requests (bootloader, booter_load, booter_unload, scrubber) are extracted from that
# package's open-kernel RM object with tools/extract_gsp_boot_ucode.py. The installed driver stays
# as it is; only files under /lib/firmware/nvidia/580.178.04/ and /lib/firmware/nvidia/ad102/gsp/
# are added (an existing file with different content is never overwritten).
set -u
export PATH="$PATH:/usr/sbin:/sbin"
LC_ALL=C
export LC_ALL

SELF=$(readlink -f "$0")
REPO=$(cd "$(dirname "$SELF")/.." && pwd)

NV_VER=580.178.04
RUN_NAME=NVIDIA-Linux-x86_64-$NV_VER.run
RUN_URL=https://download.nvidia.com/XFree86/Linux-x86_64/$NV_VER/$RUN_NAME
RUN_SHA256=5975a86ee45bffcb626f51ae33d1169b108186a2ea47ad651e72f13fa4b6d6f9
GSP_FW_SHA256=3b89a63f2e7a0b496113d6e727564e902456fd81017b21d35d3eaba76b24dab2
BOOT_FW_NAMES="bootloader-580.bin booter_load-580.bin booter_unload-580.bin scrubber-580.bin"
boot_fw_sha256() {
    case "$1" in
        bootloader-580.bin) echo 65ab2e6b6e0fca95365c4deac79a34582abcfeb15b6ae234138f22e7183118a8 ;;
        booter_load-580.bin) echo 8b293e19b637c5e22c87a2428d1c71bb13e0904e8a88ac6b3c6c1f2679c6e37a ;;
        booter_unload-580.bin) echo 975b85a14ded8e430d30f000c3c1afdd55c15dee04f35ff9dfd876acd7e67186 ;;
        scrubber-580.bin) echo c397358e5c4258dab070966589c7b172eb00771fd15d0bb74b8e22f327c1909b ;;
        *) echo none ;;
    esac
}
FW_ROOT=/lib/firmware
GSP_FW_DST=$FW_ROOT/nvidia/$NV_VER/gsp_ga10x.bin
BOOT_FW_DIR=$FW_ROOT/nvidia/ad102/gsp
USER_LIBS="libcuda libnvidia-ml libnvidia-ptxjitcompiler libnvidia-nvvm libnvidia-gpucomp"
BLACKLIST_REQUIRED="nvidia nvidia_drm nvidia_modeset nvidia_uvm nouveau"
CONFLICTING_MODULES="nvidia nvidia_drm nvidia_modeset nvidia_uvm nouveau nvidia_rs"
TAINT_STOP_MASK=$(( 128 | 16384 ))   # D (oops/die) and L (soft lockup)

OWNER=${SUDO_USER:-$(id -un)}
OWNER_HOME=$(getent passwd "$OWNER" | cut -d: -f6)
[ -n "$OWNER_HOME" ] || { echo "ABORT: no home directory for user $OWNER" >&2; exit 1; }
BASE=${NVRS_BASE:-$OWNER_HOME/nvdriver-baseline}
PREP=$BASE/nvrs-ada
CONF=$PREP/config

log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*"; }
die() { printf 'ABORT: %s\n' "$*" >&2; exit 1; }
sha_of() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
sha_ok() { [ -f "$1" ] && [ "$(sha_of "$1")" = "$2" ]; }
cfg() { sed -n "s/^$1=//p" "$CONF" | tail -n 1; }
write_atomic() { printf '%s\n' "$2" > "$1.tmp" && mv -f "$1.tmp" "$1"; }

# Tasks in uninterruptible sleep, read from /proc only (ps can block on a stuck task).
d_state_pids() {
    local s line pid
    for s in /proc/[0-9]*/stat; do
        read -r line < "$s" 2>/dev/null || continue
        case "$line" in
            *") D "*) pid=${s#/proc/}; echo "${pid%/stat}" ;;
        esac
    done
}
# PIDs that stay in D across two samples 3 s apart (filters short I/O waits).
stuck_pids() {
    local first second p
    first=" $(d_state_pids | tr '\n' ' ') "
    sleep 3
    second=$(d_state_pids)
    for p in $second; do
        case "$first" in *" $p "*) echo "$p" ;; esac
    done
}
describe_pids() {
    local p
    for p in "$@"; do
        echo "--- pid $p: $(cut -c1-120 "/proc/$p/stat" 2>/dev/null)"
        cat "/proc/$p/stack" 2>/dev/null
    done
}

find_gpu() {
    local d found=""
    for d in /sys/bus/pci/devices/*; do
        [ "$(cat "$d/vendor" 2>/dev/null)" = 0x10de ] || continue
        case "$(cat "$d/class" 2>/dev/null)" in
            0x0300*|0x0302*) found="$found ${d##*/}" ;;
        esac
    done
    set -- $found
    [ "$#" -eq 1 ] || die "expected exactly one NVIDIA display/3D controller, found: ${found:- none}"
    echo "$1"
}

# ---------------------------------------------------------------------------------------------
prepare() {
    [ "$(id -u)" != 0 ] || die "run prepare as your normal user; it calls sudo only to add firmware files"
    local t
    for t in git make gcc cc python3 curl sha256sum objdump readelf nm modinfo unshare insmod \
             timeout setsid ldconfig rustup sudo tar; do
        command -v "$t" >/dev/null 2>&1 || die "missing tool: $t"
    done
    mkdir -p "$PREP" || die "cannot create $PREP"

    local krel hdr bdf devid
    krel=$(uname -r)
    hdr="linux$(echo "$krel" | cut -d. -f1-2)-headers"
    [ -e "/lib/modules/$krel/build/Makefile" ] || die "kernel headers for $krel missing (Void: sudo xbps-install -S $hdr)"
    bdf=$(find_gpu) || exit 1
    devid=$(cat "/sys/bus/pci/devices/$bdf/device")
    case "$devid" in
        0x26??|0x27??|0x28??) ;;
        *) die "GPU $bdf has device id $devid, which is not in the Ada (AD10x) range this script is for" ;;
    esac
    log "GPU: $bdf device $devid, kernel $krel"

    log "== build nvidia_rs.ko (log: $PREP/build.log)"
    (cd "$REPO" && rustup toolchain install 1.100.0 --profile minimal --target x86_64-unknown-none) \
        > "$PREP/build.log" 2>&1 || die "rustup toolchain install failed, see $PREP/build.log"
    (cd "$REPO" && rustc --version) 2>&1 | grep -q '^rustc 1\.100\.0 ' \
        || die "rustc in $REPO is not 1.100.0 ($(cd "$REPO" && rustc --version 2>&1)); put ~/.cargo/bin (rustup) before a distribution rustc in PATH"
    (cd "$REPO" && make modules) >> "$PREP/build.log" 2>&1 || die "build failed, see $PREP/build.log"
    cp -f "$REPO/kernel-open/nvidia_rs.ko" "$PREP/nvidia_rs.ko" || die "copy of nvidia_rs.ko failed"
    [ "$(modinfo -F vermagic "$PREP/nvidia_rs.ko" | cut -d' ' -f1)" = "$krel" ] \
        || die "nvidia_rs.ko was not built for the running kernel $krel"

    log "== NVIDIA $NV_VER package"
    local run="$PREP/$RUN_NAME" pkg="$PREP/pkg"
    if ! sha_ok "$run" "$RUN_SHA256"; then
        rm -f "$run" "$run.part"
        curl -fL --proto '=https' --retry 3 -o "$run.part" "$RUN_URL" || die "download failed: $RUN_URL"
        mv -f "$run.part" "$run"
    fi
    sha_ok "$run" "$RUN_SHA256" || die "$run does not match NVIDIA's published SHA-256"
    if [ ! -f "$pkg/.extracted" ]; then
        rm -rf "$pkg"
        sh "$run" --extract-only --target "$pkg" > "$PREP/extract.log" 2>&1 || die "extract failed, see $PREP/extract.log"
        touch "$pkg/.extracted"
    fi

    log "== firmware"
    rm -rf "$PREP/fw"
    python3 -I "$REPO/tools/extract_gsp_boot_ucode.py" --rm-object "$pkg/kernel-open/nvidia/nv-kernel.o_binary" \
        --chip ad102 --out-dir "$PREP/fw" > "$PREP/fw-extract.log" 2>&1 || die "boot ucode extraction failed, see $PREP/fw-extract.log"
    install_fw "$pkg/firmware/gsp_ga10x.bin" "$GSP_FW_DST" "$GSP_FW_SHA256"
    local f
    for f in $BOOT_FW_NAMES; do
        install_fw "$PREP/fw/ad102/gsp/$f" "$BOOT_FW_DIR/$f" "$(boot_fw_sha256 "$f")"
    done

    log "== $NV_VER userspace (private copy, not installed)"
    local lib="$PREP/lib" n
    rm -rf "${lib:?}" "${PREP:?}/bin"
    mkdir -p "$lib" "$PREP/bin"
    for n in $USER_LIBS; do
        cp -f "$pkg/$n.so.$NV_VER" "$lib/" || die "missing $n.so.$NV_VER in the package"
    done
    ldconfig -n "$lib"
    for n in libcuda.so.1 libnvidia-ml.so.1 libnvidia-ptxjitcompiler.so.1; do
        [ -e "$lib/$n" ] || die "ldconfig did not create $lib/$n"
    done
    install -m 0755 "$pkg/nvidia-smi" "$PREP/bin/nvidia-smi"

    log "== test programs"
    cc -O2 -Wall -Wextra "$REPO/tools/cuda_parity_suite.c" -ldl -o "$PREP/cuda-parity-suite" 2> "$PREP/suite-build.log" \
        || die "parity suite build failed, see $PREP/suite-build.log"
    gcc -shared -fPIC -O1 -o "$PREP/nv_ioctl_capture.so" "$REPO/tools/ioctl_capture/nv_ioctl_capture.c" -ldl \
        || die "ioctl recorder build failed"
    write_ptx "$PREP/native_hello.ptx"
    local tools_venv="$PREP/venv-tools"
    if [ ! -d "$PREP/cu12libs/nvidia" ]; then
        [ -x "$tools_venv/bin/pip" ] || python3 -m venv "$tools_venv" || die "python3 -m venv failed"
        PIP_CONFIG_FILE=/dev/null "$tools_venv/bin/pip" install -q --target "$PREP/cu12libs" \
            nvidia-cublas-cu12 nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-cusolver-cu12 \
            nvidia-cusparse-cu12 nvidia-nvjitlink-cu12 nvidia-cuda-nvrtc-cu12 || die "pip install of the CUDA 12 libraries failed"
    fi
    if [ "${SKIP_PERF:-0}" != 1 ] && [ ! -x "$PREP/venv-cu128/bin/python" ]; then
        # 580.178.04 supports CUDA <= 13.0, so the benchmark needs a CUDA 12.8 build of PyTorch.
        python3 -m venv "$PREP/venv-cu128" || die "python3 -m venv failed"
        PIP_CONFIG_FILE=/dev/null "$PREP/venv-cu128/bin/pip" install -q torch \
            --index-url https://download.pytorch.org/whl/cu128 --extra-index-url https://pypi.org/simple \
            || { rm -rf "$PREP/venv-cu128"; die "pip install torch (cu128) failed"; }
    fi

    log "== reference run on the installed driver ($(cat /proc/driver/nvidia/version 2>/dev/null | head -n 1))"
    local cu12
    cu12=$(ls -d "$PREP"/cu12libs/nvidia/*/lib | paste -sd: -)
    LD_LIBRARY_PATH=$cu12 timeout 900 "$PREP/cuda-parity-suite" "$PREP/native_hello.ptx" "$bdf" \
        > "$PREP/reference-parity.json" 2> "$PREP/reference-parity.err" || log "WARN: reference parity run failed (rc $?)"
    if [ "${SKIP_PERF:-0}" != 1 ]; then
        : > "$PREP/reference-perf.jsonl"
        for n in 1 2 3; do
            timeout 900 "$PREP/venv-cu128/bin/python" -c "$(perf_snippet)" >> "$PREP/reference-perf.jsonl" \
                2>> "$PREP/reference-perf.err" || log "WARN: reference perf run $n failed (rc $?)"
        done
    fi

    {
        echo "KREL=$krel"
        echo "BDF=$bdf"
        echo "DEVID=$devid"
        echo "KO_SHA256=$(sha_of "$PREP/nvidia_rs.ko")"
        echo "GIT_REV=$(git -C "$REPO" rev-parse HEAD)"
        echo "PREPARED=$(date -Iseconds)"
    } > "$CONF"
    log "prepared. Reference results: $PREP/reference-parity.json, $PREP/reference-perf.jsonl"
    cat <<EOF

Next: restart, and at the GRUB menu press 'e' on your normal entry, append to the line that
starts with 'linux':

  module_blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm,nouveau panic=30 sysrq_always_enabled=1

boot with Ctrl-X, do not start X, log in on a text console and run:

  sudo bash $SELF run

After the automatic restart (normal boot): bash $SELF report
EOF
}

install_fw() { # install_fw SRC DST SHA256
    sha_ok "$1" "$3" || die "$1 does not have the expected SHA-256"
    if [ -e "$2" ]; then
        sha_ok "$2" "$3" && return 0
        die "$2 exists with different content; not overwriting it"
    fi
    sudo install -D -m 0644 "$1" "$2" || die "could not install $2"
    log "installed $2"
}

# native_hello (tests/hardware/native_hello.cu) as PTX for the sm_70 baseline target, so the driver
# JIT-compiles it for any newer GPU (the suite's default argument is an sm_70-only cubin).
# Generated with clang 18 (CUDA device-only, -O2) and checked with ptxas -arch=sm_89.
write_ptx() {
    cat > "$1" <<'EOF'
.version 6.0
.target sm_70
.address_size 64

.visible .entry native_hello(
	.param .u64 native_hello_param_0,
	.param .u32 native_hello_param_1,
	.param .u32 native_hello_param_2
)
{
	.reg .pred 	%p<2>;
	.reg .b32 	%r<9>;
	.reg .b64 	%rd<5>;

	ld.param.u32 	%r3, [native_hello_param_2];
	mov.u32 	%r4, %ctaid.x;
	mov.u32 	%r5, %ntid.x;
	mov.u32 	%r6, %tid.x;
	mad.lo.s32 	%r7, %r4, %r5, %r6;
	setp.ge.u32 	%p1, %r7, %r3;
	@%p1 bra 	$L__BB0_2;
	ld.param.u64 	%rd2, [native_hello_param_0];
	cvta.to.global.u64 	%rd3, %rd2;
	ld.param.u32 	%r2, [native_hello_param_1];
	mul.wide.u32 	%rd4, %r7, 4;
	add.s64 	%rd1, %rd3, %rd4;
	mul.lo.s32 	%r8, %r7, -1640531527;
	xor.b32  	%r1, %r8, %r2;
	st.global.u32 	[%rd1], %r1;
$L__BB0_2:
	ret;
}
EOF
}

# tools/perf_bench.py without its llama.cpp part (hard-coded to the developers' paths and sm_70).
perf_snippet() {
    cat <<EOF
import sys, json
sys.path.insert(0, "$REPO/tools")
import torch, perf_bench as p
torch.empty(1, device="cuda")
torch.cuda.synchronize()
r = {"device": torch.cuda.get_device_name(0), "torch": torch.__version__}
r.update(p.bench_pcie_and_d2d())
r.update(p.bench_pytorch())
print(json.dumps(r))
EOF
}

# ---------------------------------------------------------------------------------------------
sysrq_reboot() {
    echo s > /proc/sysrq-trigger   # sync
    sleep 5
    echo u > /proc/sysrq-trigger   # remount read-only
    sleep 5
    echo b > /proc/sysrq-trigger   # restart now, without driver shutdown hooks
    sleep 60
}

emergency() { # emergency RUNDIR MESSAGE
    {
        echo "$(date -Iseconds) $2"
        echo "tainted: $(cat /proc/sys/kernel/tainted)"
        echo "--- tasks in uninterruptible sleep"
        # shellcheck disable=SC2046
        describe_pids $(d_state_pids)
    } >> "$1/emergency.txt" 2>&1
    echo w > /proc/sysrq-trigger 2>/dev/null   # blocked-task stacks into the kernel log
    sleep 2
    dmesg > "$1/dmesg-emergency.txt" 2>&1
    sysrq_reboot
}

watchdog() { # runs detached; RUNDIR
    local run=$1 hard dl now
    hard=$(( $(date +%s) + 3 * 3600 ))
    while :; do
        [ -e "$run/finished" ] && exit 0
        now=$(date +%s)
        dl=$(cat "$run/deadline" 2>/dev/null)
        case "$dl" in ''|*[!0-9]*) sleep 5; continue ;; esac
        if [ "$now" -gt "$dl" ] || [ "$now" -gt "$hard" ]; then
            [ -e "$run/finished" ] && exit 0
            emergency "$run" "watchdog: step '$(cat "$run/step" 2>/dev/null)' overran its time budget"
            exit 0
        fi
        sleep 5
    done
}

# Runs inside `unshare --mount --propagation private`: presents nvidia_rs's nodes under the names
# the unmodified libraries open (same layout as tools/vm/run_vfio_guest.py), then execs the command.
ns_child() { # ns_child RUNDIR BDF CMD...
    local run=$1 bdf=$2 st node idx p
    shift 2
    st=$run/ns-stage
    touch /dev/nvidiactl /dev/nvidia-uvm || exit 90
    mount --bind /dev/nvidia-rs-rmapi-ctl /dev/nvidiactl || exit 91
    if [ -c /dev/nvidia-rs-uvm ]; then mount --bind /dev/nvidia-rs-uvm /dev/nvidia-uvm || exit 92; fi
    mkdir -p /dev/char
    ln -sfn ../nvidiactl /dev/char/195:255
    for node in /dev/nvidia-rs-rmapi-gpu[0-9]*; do
        [ -c "$node" ] || continue
        idx=${node#/dev/nvidia-rs-rmapi-gpu}
        touch "/dev/nvidia$idx" || exit 93
        mount --bind "$node" "/dev/nvidia$idx" || exit 94
        ln -sfn "../nvidia$idx" "/dev/char/195:$idx"
    done
    mkdir -p "$st/proc_driver/nvidia/gpus/$bdf" "$st/sys_module/nvidia" "$st/sys_module/nvidia_uvm"
    printf 'ModifyDeviceFiles: 0\nDeviceFileUID: 0\nDeviceFileGID: 0\nDeviceFileMode: 438\n' \
        > "$st/proc_driver/nvidia/params"
    echo live > "$st/sys_module/nvidia/initstate"
    echo live > "$st/sys_module/nvidia_uvm/initstate"
    mount --bind "$st/proc_driver" /proc/driver || exit 95
    mount --bind "$st/sys_module" /sys/module || exit 96
    # libcuda falls back to the setuid nvidia-modprobe to load the original driver; neutralise it.
    for p in /usr/bin/nvidia-modprobe /bin/nvidia-modprobe /usr/local/bin/nvidia-modprobe; do
        if [ -e "$p" ]; then mount --bind /bin/true "$p" || exit 97; fi
    done
    export LD_LIBRARY_PATH="$PREP/lib${NS_EXTRA_LD:+:$NS_EXTRA_LD}"
    exec "$@"
}

STEP_RC=0
step() { # step NAME BUDGET_SECONDS CMD...; output in RUNDIR/NAME.out
    local name=$1 budget=$2
    shift 2
    write_atomic "$RUN/step" "$name"
    write_atomic "$RUN/deadline" "$(( $(date +%s) + budget + 60 ))"
    log "== $name (budget ${budget}s)"
    timeout -k 10 "$budget" "$@" > "$RUN/$name.out" 2>&1
    STEP_RC=$?
    dmesg > "$RUN/dmesg-after-$name.txt" 2>&1
    echo "$name rc=$STEP_RC" >> "$RUN/summary.txt"
    tail -n 5 "$RUN/$name.out"
    log "$name: rc=$STEP_RC"
    sync -f "$RUN/summary.txt" 2>/dev/null
    return "$STEP_RC"
}
# After a step: stop on an unhealthy kernel, and treat a timeout as a stop signal.
gate() { # gate WHAT
    health || finish "unhealthy after $1"
    case "$STEP_RC" in 124|137) finish "$1 timed out" ;; esac
}
ns() { unshare --mount --propagation private bash "$SELF" __ns "$RUN" "$BDF" "$@"; }

# 0 = healthy; 1 = stop the remaining steps
health() {
    local t new stuck
    t=$(cat /proc/sys/kernel/tainted)
    new=$(( t & ~TAINT0 & TAINT_STOP_MASK ))
    stuck=$(stuck_pids | tr '\n' ' ')
    echo "health after $(cat "$RUN/step"): tainted=$t new_stop_bits=$new stuck=[${stuck}]" >> "$RUN/summary.txt"
    if [ "$new" -ne 0 ] || [ -n "${stuck// /}" ]; then
        # shellcheck disable=SC2086
        describe_pids $stuck >> "$RUN/stuck.txt" 2>&1
        log "STOP: kernel taint $t (new bits $new) or stuck tasks [${stuck}]"
        return 1
    fi
    return 0
}

finish() {
    write_atomic "$RUN/step" finish
    write_atomic "$RUN/deadline" "$(( $(date +%s) + 180 ))"
    dmesg > "$RUN/dmesg-final.txt" 2>&1
    cat /proc/modules > "$RUN/modules-final.txt" 2>&1
    cat /proc/sys/kernel/tainted > "$RUN/tainted-final.txt"
    echo "finished $(date -Iseconds) reason=$1" >> "$RUN/summary.txt"
    chown -R "$OWNER": "$RUN" 2>/dev/null
    sync
    touch "$RUN/finished"
    if [ "${NO_REBOOT:-0}" = 1 ]; then
        log "done (NO_REBOOT=1). Do not load the installed NVIDIA driver in this boot; restart with: sudo bash $SELF reboot"
        exit 0
    fi
    log "done ($1). Restarting through sysrq in 15 s."
    sleep 15
    sysrq_reboot
    log "sysrq restart did not happen; press the reset button"
    exit 1
}

run() {
    [ "$(id -u)" = 0 ] || die "run needs root: sudo bash $SELF run"
    [ -f "$CONF" ] || die "$CONF missing; run 'bash $SELF prepare' in a normal boot first (or set NVRS_BASE)"
    local krel ko_sha m tok list b f
    krel=$(cfg KREL); BDF=$(cfg BDF); ko_sha=$(cfg KO_SHA256)
    [ "$(uname -r)" = "$krel" ] || die "running kernel $(uname -r), prepared for $krel"
    sha_ok "$PREP/nvidia_rs.ko" "$ko_sha" || die "$PREP/nvidia_rs.ko changed since prepare"
    list=""
    for tok in $(cat /proc/cmdline); do
        case "$tok" in module_blacklist=*) list="$list,${tok#module_blacklist=}" ;; esac
    done
    for m in $BLACKLIST_REQUIRED; do
        case ",$list," in *",$m,"*) ;; *) die "kernel command line lacks module_blacklist entry '$m' (see the header of this script)" ;; esac
    done
    for m in $CONFLICTING_MODULES; do
        [ ! -e "/sys/module/$m" ] || die "module $m is loaded; this must be a fresh test boot"
    done
    [ -e "/sys/bus/pci/devices/$BDF" ] || die "GPU $BDF not present"
    [ "$(cat "/sys/bus/pci/devices/$BDF/device")" = "$(cfg DEVID)" ] || die "device at $BDF is not the prepared GPU"
    [ ! -e "/sys/bus/pci/devices/$BDF/driver" ] || die "GPU $BDF is bound to $(basename "$(readlink -f "/sys/bus/pci/devices/$BDF/driver")")"
    sha_ok "$GSP_FW_DST" "$GSP_FW_SHA256" || die "$GSP_FW_DST missing or wrong"
    for f in $BOOT_FW_NAMES; do sha_ok "$BOOT_FW_DIR/$f" "$(boot_fw_sha256 "$f")" || die "$BOOT_FW_DIR/$f missing or wrong"; done
    for f in lib/libcuda.so.1 bin/nvidia-smi cuda-parity-suite native_hello.ptx nv_ioctl_capture.so; do
        [ -e "$PREP/$f" ] || die "$PREP/$f missing; rerun prepare"
    done
    [ -z "$(stuck_pids)" ] || die "tasks are already stuck in uninterruptible sleep; not starting"
    case " $(cat /proc/cmdline) " in *" panic="[1-9]*) ;; *) log "WARN: no panic=<seconds> on the kernel command line: a kernel panic would freeze instead of restarting" ;; esac
    if [ -n "$(command -v pgrep)" ] && pgrep -x 'Xorg|X|Xwayland' > /dev/null; then
        log "WARN: an X server is running; switch it off for a cleaner test"
    fi
    TAINT0=$(cat /proc/sys/kernel/tainted)

    cat <<EOF

nvidia_rs trial on $BDF ($(cfg DEVID)), kernel $krel, module $PREP/nvidia_rs.ko (git $(cfg GIT_REV)).
The screen will probably go black once the driver takes the GPU. All results go to
$PREP/run-<time>/; at the end, or when a step hangs, the machine restarts by itself
(sysrq: sync, read-only remount, restart). If nothing has happened after 45 minutes, press the
reset button. Then boot normally and run: bash $SELF report
EOF
    printf 'Type YES to start: '
    read -r b
    [ "$b" = YES ] || die "not started"

    RUN=$PREP/run-$(date +%Y%m%d-%H%M%S)
    mkdir -p "$RUN" || die "cannot create $RUN"
    exec > >(tee -a "$RUN/console.log") 2>&1
    write_atomic "$RUN/step" setup
    write_atomic "$RUN/deadline" "$(( $(date +%s) + 300 ))"
    setsid bash "$SELF" __watchdog "$RUN" < /dev/null > /dev/null 2>&1 &
    trap 'echo "interrupted" >> "$RUN/summary.txt"; touch "$RUN/finished"; exit 130' INT TERM

    {
        echo "git: $(cfg GIT_REV)"; echo "kernel: $(uname -a)"; echo "cmdline: $(cat /proc/cmdline)"
        echo "tainted before: $TAINT0"; echo "device: $BDF $(cfg DEVID)"
        echo "ko sha256: $ko_sha"
    } > "$RUN/info.txt"
    command -v lspci > /dev/null && lspci -vvv -s "$BDF" > "$RUN/lspci-before.txt" 2>&1
    dmesg > "$RUN/dmesg-before.txt" 2>&1
    sync

    step insmod 180 insmod "$PREP/nvidia_rs.ko" "pci_target=$BDF" runtime_engines=1 enable_resizable_bar=0 \
        || { health; finish "insmod failed"; }
    health || finish "unhealthy after insmod"
    for f in /sys/module/nvidia_rs/parameters/*; do echo "${f##*/}=$(cat "$f" 2>/dev/null)"; done > "$RUN/params.txt"
    command -v lspci > /dev/null && lspci -vvv -s "$BDF" > "$RUN/lspci-after-insmod.txt" 2>&1

    step nodes 60 bash -c 'for i in $(seq 60); do [ -c /dev/nvidia-rs-rmapi-ctl ] && ls /dev/nvidia-rs-rmapi-gpu[0-9]* && exit 0; sleep 1; done; ls -l /dev/nvidia-rs-* 2>&1; exit 1' \
        || finish "device nodes did not appear"

    step smi_L 180 ns "$PREP/bin/nvidia-smi" -L
    gate "nvidia-smi -L"
    step smi_q 120 ns "$PREP/bin/nvidia-smi" -q
    gate "nvidia-smi -q"
    step capture_smi 120 ns env "NV_CAPTURE_OUT=$RUN/capture-nvidia-smi.jsonl" "LD_PRELOAD=$PREP/nv_ioctl_capture.so" \
        "$PREP/bin/nvidia-smi"
    gate "the nvidia-smi capture"
    step capture_cuda_basic 180 ns env "NV_CAPTURE_OUT=$RUN/capture-cuda-basic.jsonl" "LD_PRELOAD=$PREP/nv_ioctl_capture.so" \
        python3 "$REPO/tools/ioctl_capture/cuda_basic.py"
    local cuda_rc=$STEP_RC
    gate "cuda_basic.py"
    [ "$cuda_rc" -eq 0 ] || finish "cuda_basic.py failed (rc $cuda_rc); skipping the CUDA suite and benchmark"

    local cu12
    cu12=$(ls -d "$PREP"/cu12libs/nvidia/*/lib 2>/dev/null | paste -sd: -)
    NS_EXTRA_LD=$cu12 step parity 900 ns "$PREP/cuda-parity-suite" "$PREP/native_hello.ptx" "$BDF"
    gate "the parity suite"
    if [ "${SKIP_PERF:-0}" != 1 ] && [ -x "$PREP/venv-cu128/bin/python" ]; then
        local i
        for i in 1 2 3; do
            step "perf$i" 900 ns "$PREP/venv-cu128/bin/python" -c "$(perf_snippet)"
            gate "perf run $i"
        done
    fi
    finish "all steps ran"
}

report() {
    local run
    run=$(ls -d "$PREP"/run-* 2>/dev/null | tail -n 1)
    [ -n "$run" ] || die "no run directory under $PREP"
    echo "run: $run"
    if [ -f "$run/summary.txt" ]; then cat "$run/summary.txt"; else echo "(no summary: the run stopped before its first step finished)"; fi
    [ -e "$run/finished" ] || echo "NOTE: no 'finished' marker: the machine froze, panicked or was reset during step '$(cat "$run/step" 2>/dev/null)'"
    [ -f "$run/emergency.txt" ] && { echo "--- watchdog fired:"; cat "$run/emergency.txt"; }
    local last
    last=$(ls -t "$run"/dmesg-*.txt 2>/dev/null | head -n 1)
    if [ -n "$last" ]; then
        echo "--- kernel messages of interest ($last)"
        grep -iE 'nvidia_rs|nv_rs|gsp|xid|bug|oops|panic|call trace|warning|error|fail' "$last" | tail -n 60
    fi
    for f in parity perf1; do
        [ -f "$run/$f.out" ] && { echo "--- $f"; tail -c 2000 "$run/$f.out"; echo; }
    done
    local tarball
    tarball="$PREP/$(basename "$run").tar.gz"
    tar -czf "$tarball" -C "$PREP" "$(basename "$run")" config reference-parity.json reference-perf.jsonl 2>/dev/null \
        || tar -czf "$tarball" -C "$PREP" "$(basename "$run")" config
    echo "--- everything in one file: $tarball"
    echo "(the capture-*.jsonl files and nvidia-smi output contain the GPU's UUID: share privately)"
}

case "${1:-}" in
    prepare) prepare ;;
    run) run ;;
    report) report ;;
    reboot)
        [ "$(id -u)" = 0 ] || die "needs root"
        printf 'Restart now through sysrq (no clean service shutdown)? Type YES: '
        read -r ans
        [ "$ans" = YES ] && sysrq_reboot
        ;;
    __watchdog) watchdog "$2" ;;
    __ns) RUN=$2; BDF=$3; shift 3; ns_child "$RUN" "$BDF" "$@" ;;
    *) sed -n '2,12p' "$SELF"; exit 2 ;;
esac
