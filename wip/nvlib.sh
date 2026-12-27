# Shared helpers of wip/nvdiag.sh and wip/nvsuite.sh (sourced, not run). Branch wip-tools, never upstream.
# Paths and the GPU are those of the user's machine (RTX 4090 at 0000:0d:00.0, repository in /home/gee/nvdriver).

NVR=/home/gee/nvdriver
NVW="$NVR/wip"
NV_DRV=none
NV_SFX=
# nv_helper NAME: the helper script from wip/, else the old copy under /home/gee.
nv_helper() {
    if [ -f "$NVW/$1" ]; then echo "$NVW/$1"; else echo "/home/gee/$1"; fi
}
# The switches for faults on pageable memory (HMM): uvm_kchan=1 uvm_r620_faults=3; builds before that service took
# ga10x_replayable_faults=1.
# nv_hmm_args: the words for the module in the repository, which is the one a reload loads.
nv_hmm_args() {
    if modinfo -F parm "$NVR/kernel-open/nvidia_rs.ko" 2>/dev/null | grep -q '^ga10x_replayable_faults:'; then
        echo "ga10x_replayable_faults=1"
    else
        echo "uvm_kchan=1 uvm_r620_faults=3"
    fi
}
# nv_hmm_on: whether the loaded nvidia_rs services them.
nv_hmm_on() {
    local p=/sys/module/nvidia_rs/parameters
    [ "$(cat $p/ga10x_replayable_faults 2>/dev/null)" = Y ] ||
        { [ "$(cat $p/uvm_kchan 2>/dev/null)" = Y ] && [ "$(cat $p/uvm_r620_faults 2>/dev/null)" = 3 ]; }
}
# nv_trace 0|1: GSP route trace of nvidia_rs (no-op under the stock driver).
nv_trace() {
    [ -w /sys/module/nvidia_rs/parameters/gsp_route_trace ] && echo "$1" > /sys/module/nvidia_rs/parameters/gsp_route_trace
    true
}
# nv_driver: which kernel driver runs the GPU: nvdriver (nvidia_rs), stock (nvidia) or none.
nv_driver() {
    if [ -d /sys/module/nvidia_rs ]; then echo nvdriver
    elif [ -d /sys/module/nvidia ]; then echo stock
    else echo none; fi
}

# Helpers for cases 18-22 (615-4 desktop acceptance: A1, hotplug, unload, suspend).
# nv_health LABEL: taint and every task in uninterruptible sleep (D), with its wait channel.
nv_health() {
    echo "== $1 $(date +%T): taint $(cat /proc/sys/kernel/tainted)"
    ps -eo stat,pid,comm,wchan:32 | awk '$1 ~ /^D/'
}
# nv_stuck: D-state nvidia/Xorg tasks, except the runtime thread parked as usual (as reload_stage1.sh does).
nv_stuck() {
    ps -eo pid,stat,comm,wchan:32 | awk '$2 ~ /^D/ && ($3 ~ /nv_open_q|nvidia|Xorg/) && !($3 ~ /^nvidia_rs_rt/ && $4 == "nv_rs_runtime_park_wait")'
}
# nv_preflight [any]: refuses to start when the driver is not healthy (AGENTS.md section 2). Without "any" only under
# nvidia_rs; with "any" also under the stock driver (then NV_SFX=-stock names the result nvrs-diagNN-stock).
nv_preflight() {
    NV_DRV=$(nv_driver)
    if [ "$NV_DRV" = none ] || { [ "$NV_DRV" = stock ] && [ "${1:-}" != any ]; }; then
        echo "nvidia_rs ist nicht geladen (Treiber: $NV_DRV); dieser Fall läuft nur unter nvdriver"; exit 1
    fi
    [ "$NV_DRV" = stock ] && NV_SFX=-stock
    if [ -n "$(nv_stuck)" ]; then
        echo "Prozess im D-Zustand, Abbruch:"; nv_stuck; exit 1
    fi
}
# nv_env DIR: which build runs (the repository HEAD can be newer than the loaded module).
nv_env() {
    {
        echo "Treiber: $(nv_driver)"
        cat /proc/driver/nvidia/version 2>/dev/null
        git -C /home/gee/nvdriver log -1 --format='repo HEAD %h %s'
        echo "nvidia_rs.ko im Repo: $(stat -c '%y' /home/gee/nvdriver/kernel-open/nvidia_rs.ko 2>/dev/null)"
        echo "geladen srcversion: $(cat /sys/module/nvidia_rs/srcversion 2>/dev/null)"
        echo "Repo-Modul srcversion: $(modinfo -F srcversion /home/gee/nvdriver/kernel-open/nvidia_rs.ko 2>/dev/null)"
        uname -r
        lsmod | grep -E '^(nvidia|drm)'
        cat /sys/power/mem_sleep 2>/dev/null | sed 's/^/mem_sleep: /'
        # stock nvidia-uvm: Y (its default) keeps pageable memory in system memory, N migrates it (uvm_va_space.c:50)
        cat /sys/module/nvidia_uvm/parameters/uvm_disable_sam_migration 2>/dev/null | sed 's/^/uvm_disable_sam_migration: /'
        cat /sys/module/nvidia_rs/parameters/uvm_hmm_migration 2>/dev/null | sed 's/^/uvm_hmm_migration: /'
    } > "$1/env.txt" 2>&1
    # A desktop test checks the module that is loaded, which is the repository build only after a reload.
    local loaded repo
    loaded=$(cat /sys/module/nvidia_rs/srcversion 2>/dev/null)
    repo=$(modinfo -F srcversion /home/gee/nvdriver/kernel-open/nvidia_rs.ko 2>/dev/null)
    if [ -n "$loaded" ] && [ -n "$repo" ] && [ "$loaded" != "$repo" ]; then
        echo "WARNUNG: geladenes nvidia_rs ($loaded) ist nicht der Repo-Build ($repo)." \
             "Für den neuen Build erst auf der TTY 'stage1', dann den Test wiederholen." | tee -a "$1/env.txt"
        sleep 5
    fi
}
# nv_conns: every DRM connector with status, enabled state, EDID size and first mode.
nv_conns() {
    local c
    for c in /sys/class/drm/card*-*; do
        [ -e "$c/status" ] || continue
        printf '%s status=%s enabled=%s edid_bytes=%s mode=%s\n' "${c##*/}" "$(cat "$c/status")" \
            "$(cat "$c/enabled" 2>/dev/null)" "$(wc -c < "$c/edid" 2>/dev/null)" "$(head -n 1 "$c/modes" 2>/dev/null)"
    done
}
# nv_mask DIR: GPU UUIDs out of every text file (txt, log, json, strace, csv, ...; grep -I skips binary files), in
# both forms: with dashes, and as 32 hex digits after "uuid" (CUDA's cuDeviceGetUuid, the parity JSON).
# EDID hex dumps are never written (see nv_xrandr).
# Also, for the public evidence branch: MAC addresses (the kernel log names the NICs), serial numbers (USB devices),
# the home path and the host
# name (only when it is at least 4 characters and not localhost, so ordinary words are not hit).
nv_mask() {
    local host host_expr=()
    host=$(hostname 2>/dev/null || cat /proc/sys/kernel/hostname)
    if [ "${#host}" -ge 4 ] && [ "$host" != localhost ] && [[ "$host" =~ ^[A-Za-z0-9.-]+$ ]]; then
        host_expr=(-e "s/\\b${host//./\\.}\\b/<host>/g")
    fi
    find "$1" -type f -exec grep -lIZ '' {} + 2>/dev/null | xargs -0 -r sed -i -E \
        -e 's/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/<uuid>/g' \
        -e 's/([Uu][Uu][Ii][Dd][^0-9a-fA-F]{0,8})[0-9a-fA-F]{32}/\1<uuid>/g' \
        -e 's/\b([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b/<mac>/g' \
        -e 's#/home/gee\b#~#g' \
        -e 's/([Ss]erial([ _-]?[Nn]umber)?[:=] *)[A-Za-z0-9._-]{4,}/\1<serial>/g' \
        "${host_expr[@]}"
}
# nv_xrandr: xrandr state without the EDID hex lines (they hold the monitors' serial numbers).
nv_xrandr() {
    timeout 20 xrandr --listmonitors
    timeout 20 xrandr --verbose | grep -vE '^[[:space:]]+[0-9a-f]{32}$'
}
# nv_pack N: masks and packs /home/gee/nvrs-diagN into /home/gee/nvrs-diagN.tar.gz for the user.
nv_pack() {
    nv_mask "/home/gee/nvrs-diag$1"
    tar czf "/home/gee/nvrs-diag$1.tar.gz" -C /home/gee "nvrs-diag$1"
    chown -R gee: "/home/gee/nvrs-diag$1" "/home/gee/nvrs-diag$1.tar.gz"
    sync
}
# nv_detach LOG ARGS...: runs this script again with ARGS in a session of its own and shows LOG until it ends. A load of
# Stage 1 ends the desktop and with it a terminal in it, which took the runner along (2026-12-27: nvthmm, nvthmmmig and
# nvt29 loaded the module and then ran nothing). Returns only in the detached run.
nv_detach() {
    [ -z "${NVDIAG_DETACHED:-}" ] || return 0
    local log="$1" pid; shift
    : > "$log"
    NVDIAG_DETACHED=1 setsid bash "$0" "$@" < /dev/null > /dev/null 2>&1 &
    pid=$!
    echo "läuft abgekoppelt weiter, auch wenn dieses Terminal verschwindet; Log: $log"
    tail --pid="$pid" -n +1 -f "$log"
    exit 0
}
# nv_reboot: restart after a console test. Normal reboot when no task hangs in the driver; otherwise the kernel's
# sysrq path (tools/emergency_reboot.sh), as a normal reboot can hang on a stuck driver task (AGENTS.md section 2).
# $1: seconds until then.
nv_reboot() {
    sync
    [ -z "${NVDIAG_KEEP:-}" ] || return 0   # one of several runs (nvdiag rest): the last one restarts
    if [ -n "$(nv_stuck)" ]; then
        echo "Prozess im D-Zustand, Neustart über sysrq:"; nv_stuck
        sh "$NVR/tools/emergency_reboot.sh" --confirm
    else
        echo "Neustart in ${1:-15} s$([ -n "${NVDIAG_DETACHED:-}" ] || echo " (Strg-C bricht ab)")"
        sleep "${1:-15}" || exit 1
        reboot
    fi
}

# Helpers of cases 30 and 31 (benchmark and kernel profile, desktop or console).
# nv_console: the number of the virtual console this was called from, nothing in a desktop terminal.
nv_console() {
    local t q=$$
    while [ -n "$q" ] && [ "$q" -gt 1 ]; do
        t=$(ps -o tty= -p "$q" | tr -d ' ')
        case "$t" in tty[0-9]*) echo "${t#tty}"; return ;; esac
        q=$(ps -o ppid= -p "$q" | tr -d ' ')
    done
}
# nv_need_console: exits unless called from a virtual console. sudo (use_pty) gives the script a pty of its own, so
# `tty` says /dev/pts/N on the console too: walk the callers up to the first one on a virtual console; in a desktop
# terminal none is (they are all on a pts).
nv_need_console() {
    [ -z "$(nv_console)" ] || return 0
    echo "tty-Modus nur auf der Konsole (Strg-Alt-F2), nicht im Desktop-Terminal"; exit 1
}
# nv_desk_off MODE DIR: in tty mode stops sddm (not inside case 36, NV_BUNDLE, which stops it once); records the mode and whether Xorg runs in DIR/env.txt.
nv_desk_off() {
    if [ "$1" = tty ] && [ -z "${NV_BUNDLE:-}" ]; then
        sv stop sddm; sleep 5
        { echo "Modus tty"; pgrep -a Xorg || echo "kein Xorg"; } >> "$2/env.txt"
    elif [ "$1" = tty ]; then
        { echo "Modus tty (Sammelfall 36)"; pgrep -a Xorg || echo "kein Xorg"; } >> "$2/env.txt"
    else
        { echo "Modus desk"; pgrep -a Xorg; } >> "$2/env.txt"
    fi
}
# nv_desk_on MODE: in tty mode starts sddm again (not inside case 36).
nv_desk_on() {
    [ "$1" = tty ] && [ -z "${NV_BUNDLE:-}" ] && sv start sddm
    true
}
# nv_bench_begin CASE MODE: result directory and venv of cases 30-37. Sets DRV (stock|nvdriver), OTHER, N
# (CASE-DRV-MODE), D (/home/gee/nvrs-diagN, emptied), PY and CU12; checks the console in tty mode, records the
# environment, stops the desktop in tty mode, writes the first health line.
nv_bench_begin() {
    [ "$2" = tty ] && nv_need_console
    DRV=$NV_DRV; [ "$DRV" = stock ] || DRV=nvdriver
    OTHER=stock; [ "$DRV" = stock ] && OTHER=nvdriver
    N="$1-$DRV-$2"; D=/home/gee/nvrs-diag$N; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    local p=/home/gee/nvdriver-baseline/nvrs-ada
    PY=$p/venv-cu128/bin/python
    CU12=$(ls -d $p/cu12libs/nvidia/*/lib 2>/dev/null | paste -sd: -)
    if [ ! -x "$PY" ]; then echo "kein venv-Python unter $PY"; exit 1; fi
    nv_env "$D"
    nv_desk_off "$2" "$D"
    nv_health start > "$D/health.txt"
}
# nv_bench_end MODE: last health line and the kernel log into $D, the desktop back in tty mode.
nv_bench_end() {
    nv_health ende >> "$D/health.txt"
    dmesg | grep -iE 'nvidia|ga10x|NVRM|drm|oops|BUG|WARN|Xid|fault' | tail -800 > "$D/dmesg.txt"
    nv_desk_on "$1"
}
