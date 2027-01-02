#!/bin/bash
# Aufruf: sudo bash /home/gee/nvdriver/wip/nvdiag.sh <Fall>|tty <Fall> [hmm|hmmmig|r620]|rest|tempo|neu|s3|help   (Fälle 1-42, Kommentare je Fall)
# Gepflegt auf dem Branch wip-tools (nur wip/), nach wip-stuff2 gemergt; der Nutzer macht nur git pull. Nie in einen
# Upstream-PR. Aliase: wip/aliases; Übersicht: nvhelp. Hilfsskripte (*.py) liegen in wip/, sonst unter /home/gee.

. "$(dirname "$(readlink -f "$0")")/nvlib.sh"

case "$1" in
1)
    NV_RS_PCI_TARGET=0000:0d:00.0 NV_RS_ALLOW_UNSIGNED=1 bash /home/gee/nvdriver/tools/reload_stage1.sh
    sv stop sddm
    ;;
2)
    {
        echo "== tainted"; cat /proc/sys/kernel/tainted
        echo "== D"; ps -eo stat,comm | grep -E '^D'
        echo "== dev"; ls -l /dev/nvidia* /dev/dri/
        echo "== proc"; cat /proc/driver/nvidia/version; ls /proc/driver/nvidia/gpus/
        echo "== nvidia-smi"; timeout 30 nvidia-smi; echo "rc=$?"
        echo "== dmesg"; dmesg | grep -iE 'nvidia|nvkms|NVRM|drm|oops|BUG' | tail -250
    } > /home/gee/nvrs-stage1-diag.txt 2>&1
    chown gee: /home/gee/nvrs-stage1-diag.txt
    echo fertig
    ;;
3)
    timeout 20 strace -f -tt -e trace=openat,ioctl,mknod,execve -o /home/gee/xorg-strace.txt \
        Xorg :1 -verbose 6 -logfile /home/gee/xorg-test.log
    chown gee: /home/gee/xorg-strace.txt /home/gee/xorg-test.log
    echo fertig
    ;;
4)
    nv_trace 1
    timeout 20 Xorg :1 -verbose 6 -logfile /home/gee/xorg-test.log
    sleep 1
    dmesg | grep -iE 'nvidia|ga10x|rt RM_' | tail -600 > /home/gee/nvrs-x-trace.txt
    nv_trace 0
    chown gee: /home/gee/nvrs-x-trace.txt /home/gee/xorg-test.log
    echo fertig
    ;;
5)
    nv_trace 1
    Xorg :1 -noreset -logfile /home/gee/xorg-red.log &
    XPID=$!
    sleep 10
    DISPLAY=:1 xsetroot -solid red
    echo "Jetzt sollten alle drei Monitore rot sein (15 s)"
    DISPLAY=:1 glxinfo -B > /home/gee/glxinfo.txt 2>&1
    sleep 15
    kill $XPID
    sleep 2
    dmesg | grep -iE 'nvidia|ga10x|rt RM_' | tail -800 > /home/gee/nvrs-red-dmesg.txt
    nv_trace 0
    chown gee: /home/gee/xorg-red.log /home/gee/glxinfo.txt /home/gee/nvrs-red-dmesg.txt
    echo fertig
    ;;
6)
    # sddm mit Trace, nach 30 s Logs sichern
    nv_trace 1
    sv start sddm
    sleep 30
    mkdir -p /home/gee/nvrs-sddm
    ps -eo pid,stat,wchan:32,args | grep -iE 'sddm|Xorg|greeter|startplasma|kwin' | grep -v grep > /home/gee/nvrs-sddm/ps.txt
    cp /var/log/Xorg.0.log /home/gee/nvrs-sddm/
    tail -200 /var/log/sddm.log > /home/gee/nvrs-sddm/sddm.log
    dmesg | grep -iE 'nvidia|ga10x|rt RM_|drm' | tail -800 > /home/gee/nvrs-sddm/dmesg.txt
    nv_trace 0
    cp /var/lib/sddm/.local/share/sddm/*.log /home/gee/nvrs-sddm/ 2>/dev/null
    chown -R gee: /home/gee/nvrs-sddm
    echo fertig
    ;;
7)
    nv_trace 1
    Xorg :1 -noreset -logfile /home/gee/xorg-g.log &
    XPID=$!
    sleep 10
    D=/home/gee/nvrs-greeter; mkdir -p $D
    DISPLAY=:1 glxinfo -B > $D/glx-root.txt 2>&1; echo "rc=$?" >> $D/glx-root.txt
    sudo -u sddm env DISPLAY=:1 glxinfo -B > $D/glx-sddm.txt 2>&1; echo "rc=$?" >> $D/glx-sddm.txt
    sudo -u gee env DISPLAY=:1 QSG_INFO=1 timeout 15 sddm-greeter-qt6 --test-mode > $D/greeter-gee.txt 2>&1; echo "rc=$?" >> $D/greeter-gee.txt
    sudo -u sddm env DISPLAY=:1 HOME=/var/lib/sddm QSG_INFO=1 timeout 15 sddm-greeter-qt6 --test-mode > $D/greeter-sddm.txt 2>&1; echo "rc=$?" >> $D/greeter-sddm.txt
    kill $XPID
    sleep 2
    dmesg | grep -iE 'nvidia|ga10x|rt RM_' | tail -1500 > $D/dmesg.txt
    nv_trace 0
    cp /home/gee/xorg-g.log $D/
    cp /var/lib/sddm/.local/share/sddm/*.log $D/ 2>/dev/null
    chown -R gee: $D
    echo fertig
    ;;
8)
    D=/home/gee/nvrs-strace; rm -rf $D; mkdir -p $D; chown gee: $D
    (ls -l /dev/dri/ /dev/nvidia*; id gee; id sddm) > $D/perms.txt 2>&1
    nv_trace 1
    Xorg :1 -noreset -logfile $D/xorg.log &
    XPID=$!
    sleep 10
    DISPLAY=:1 strace -f -tt -s 96 -o $D/glx-root.strace glxinfo -B > $D/glx-root.txt 2>&1
    sudo -u gee env DISPLAY=:1 strace -f -tt -s 96 -o $D/glx-gee.strace glxinfo -B > $D/glx-gee.txt 2>&1
    kill $XPID
    sleep 2
    dmesg | grep -iE 'nvidia|ga10x|rt RM_' | tail -1500 > $D/dmesg.txt
    nv_trace 0
    chown -R gee: $D
    echo fertig
    ;;
9)
    D=/home/gee/nvrs-disp; rm -rf $D; mkdir -p $D; chown gee: $D
    sed -e 's/"ForceFullCompositionPipeline" *"on"/"ForceFullCompositionPipeline" "off"/' \
        -e 's/ *{ForceCompositionPipeline=On}//g' /etc/X11/xorg.conf > $D/xorg-nocomp.conf
    nv_trace 1
    Xorg :1 -config $D/xorg-nocomp.conf -logfile $D/xorg-nocomp.log &
    XPID=$!
    sleep 10
    DISPLAY=:1 xsetroot -solid red
    echo "Rot? (10 s)"
    sleep 10
    sudo -u gee env DISPLAY=:1 __GL_SYNC_TO_VBLANK=0 timeout 15 glxgears > $D/gears-novsync.txt 2>&1
    sudo -u gee env DISPLAY=:1 timeout 15 glxgears > $D/gears-vsync.txt 2>&1
    kill $XPID
    sleep 2
    dmesg | grep -iE 'nvidia|ga10x|rt RM_' | tail -3000 > $D/dmesg.txt
    nv_trace 0
    chown -R gee: $D
    echo fertig
    ;;
10)
    # Stresstest fuer den Field Report: glmark2 (mit/ohne Vsync), vkcube, mpv/VDPAU, 10 X-Neustarts.
    D=/home/gee/nvrs-diag10; rm -rf $D; mkdir -p $D; chown gee: $D
    nv_env $D
    log() { echo "[$(date +%T)] $*" | tee -a $D/steps.txt; }
    as_gee() { sudo -u gee env DISPLAY=:1 "$@"; }
    start_x() { Xorg :1 -logfile $D/xorg-$1.log & XPID=$!; sleep 8; }
    P=/home/gee/nvdriver-baseline/nvrs-ada
    R=/home/gee/nvdriver
    if [ -x $P/cuda-parity-suite ]; then
        CU12=$(ls -d $P/cu12libs/nvidia/*/lib 2>/dev/null | paste -sd: -)
        log "cuda_basic"; sudo -u gee timeout 180 python3 $R/tools/ioctl_capture/cuda_basic.py > $D/cuda-basic.txt 2>&1; log "rc=$?"
        log "fb_stats"; sudo -u gee timeout 60 python3 $R/tools/probe_fb_stats.py > $D/fb-stats.txt 2>&1; log "rc=$?"
        log "parity suite"
        sudo -u gee env LD_LIBRARY_PATH=$CU12 timeout 900 $P/cuda-parity-suite $P/native_hello.ptx 0000:0d:00.0 > $D/parity.json 2> $D/parity.err; log "rc=$?"
        if sudo -u gee python3 -c 'import torch' 2>/dev/null; then
            log "perf (torch)"
            sudo -u gee env LD_LIBRARY_PATH=$CU12 timeout 600 python3 "$(nv_helper nvrs-perf.py)" $R > $D/perf.json 2> $D/perf.err
            log "rc=$?"
        else log "kein torch, perf uebersprungen"; fi
        cp $P/reference-parity.json $P/reference-perf.jsonl $P/reference-fb-stats.json $D/ 2>/dev/null
    else log "keine Trial-Vorbereitung in $P, CUDA uebersprungen"; fi
    stop_x() { kill $XPID 2>/dev/null; wait $XPID 2>/dev/null; sleep 2; }
    (cat /proc/sys/kernel/tainted; uname -r; git -C /home/gee/nvdriver log --oneline -1) > $D/start.txt 2>&1
    nvidia-smi --query-gpu=timestamp,temperature.gpu,fan.speed,clocks.gr,clocks.mem,power.draw,memory.used,utilization.gpu,pstate --format=csv -l 5 > $D/smi.csv 2>&1 &
    SMI=$!
    start_x main
    log "glxinfo"; as_gee timeout 30 glxinfo -B > $D/glxinfo.txt 2>&1; log "rc=$?"
    # CUDA and GL at the same time: needs the X server, so it runs after start_x (it ran before X until 2026-12-14,
    # glmark2 then failed with "Could not initialize canvas" and only the parity suite ran)
    if [ -x $P/cuda-parity-suite ]; then
        log "parity suite parallel zu glmark2"
        as_gee env __GL_SYNC_TO_VBLANK=0 timeout 900 glmark2 > $D/glmark2-parallel.txt 2>&1 &
        GM=$!
        sudo -u gee env LD_LIBRARY_PATH=$CU12 timeout 900 $P/cuda-parity-suite $P/native_hello.ptx 0000:0d:00.0 > $D/parity-parallel.json 2> $D/parity-parallel.err; log "parity rc=$?"
        wait $GM; log "glmark2 rc=$?"
    fi
    log "glmark2 vsync";    as_gee env __GL_SYNC_TO_VBLANK=1 timeout 900 glmark2 > $D/glmark2-vsync.txt 2>&1;   log "rc=$?"
    log "glmark2 no vsync"; as_gee env __GL_SYNC_TO_VBLANK=0 timeout 900 glmark2 > $D/glmark2-novsync.txt 2>&1; log "rc=$?"
    if command -v vkcube >/dev/null; then
        log "vulkaninfo"; as_gee timeout 30 vulkaninfo --summary > $D/vulkaninfo.txt 2>&1; log "rc=$?"
        log "vkcube";     as_gee timeout 20 vkcube > $D/vkcube.txt 2>&1;                    log "rc=$? (124 = lief 20 s durch)"
    else log "vkcube fehlt, uebersprungen"; fi
    VIDEO=/home/gee/nvrs-test.mp4
    if [ ! -f $VIDEO ] && command -v ffmpeg >/dev/null; then
        log "Testvideo erzeugen"; as_gee ffmpeg -loglevel error -f lavfi -i testsrc2=size=1920x1080:rate=60 -t 30 -c:v libx264 -pix_fmt yuv420p $VIDEO
    fi
    if [ -f $VIDEO ]; then
        # vdpau-copy: the Void mpv has no VDPAU-GL interop (zero-copy --hwdec=vdpau falls back to software)
        log "mpv vdpau-copy"; as_gee timeout 40 mpv --hwdec=vdpau-copy --vo=gpu --msg-level=vd=v,vo=v --end=25 $VIDEO > $D/mpv-vdpau.txt 2>&1; log "rc=$?"
    else log "kein Testvideo, mpv uebersprungen"; fi
    stop_x
    for i in 1 2 3 4 5 6 7 8 9 10; do
        start_x r$i
        as_gee timeout 30 glxinfo -B > $D/restart-$i.txt 2>&1; log "X-Neustart $i: glxinfo rc=$?"
        stop_x
    done
    kill $SMI 2>/dev/null
    (cat /proc/sys/kernel/tainted; ps -eo stat,comm | grep -E '^D') > $D/end.txt 2>&1
    timeout 30 nvidia-smi -q > $D/smi-q.txt 2>&1
    dmesg | grep -iE 'nvidia|ga10x|NVRM|drm|oops|BUG|WARN|Xid|fault' | tail -800 > $D/dmesg.txt
    chown -R gee: $D
    log "fertig"
    ;;
11)
    # CUDA (cuInit 999), VDPAU and mpv/Vulkan with strace and trace. Needs the Stage 1 stack loaded (nv1) and sddm
    # stopped (starts its own X on :1).
    if [ ! -d /sys/module/nvidia_rs ] || [ ! -e /dev/nvidia-uvm ]; then
        echo "nvidia_rs ist nicht geladen: erst nv1 ausfuehren"; exit 1
    fi
    D=/home/gee/nvrs-diag11; rm -rf $D; mkdir -p $D; chown gee: $D
    R=/home/gee/nvdriver
    X=/tmp/xdg-gee; mkdir -p $X; chown gee: $X; chmod 700 $X
    as_gee() { sudo -u gee env DISPLAY=:1 XDG_RUNTIME_DIR=$X "$@"; }
    {
        ls -l /dev/nvidia* /dev/dri
        ls -d /sys/module/nvidia /sys/module/nvidia_uvm
        cat /sys/module/nvidia_rs/parameters/uvm_sysfs_compat
        cat /proc/driver/nvidia/version
    } > $D/env.txt 2>&1
    echo "nvdiag11 start" > /dev/kmsg
    nv_trace 1
    sudo -u gee timeout 120 strace -f -s 160 -o $D/cuda.strace python3 $R/tools/ioctl_capture/cuda_basic.py > $D/cuda.txt 2>&1
    echo "cuda rc=$?" >> $D/rc.txt
    Xorg :1 -logfile $D/xorg.log & XPID=$!; sleep 8
    if command -v vdpauinfo >/dev/null; then as_gee timeout 30 vdpauinfo > $D/vdpauinfo.txt 2>&1; echo "vdpauinfo rc=$?" >> $D/rc.txt; fi
    as_gee timeout 30 strace -f -s 160 -o $D/mpv-vdpau.strace mpv --hwdec=vdpau --vo=gpu --gpu-api=opengl --msg-level=all=v --end=10 /home/gee/nvrs-test.mp4 > $D/mpv-vdpau.txt 2>&1
    echo "mpv vdpau rc=$?" >> $D/rc.txt
    as_gee timeout 30 strace -f -s 160 -o $D/mpv-vulkan.strace mpv --vo=gpu-next --gpu-api=vulkan --msg-level=all=v --end=10 /home/gee/nvrs-test.mp4 > $D/mpv-vulkan.txt 2>&1
    echo "mpv vulkan rc=$?" >> $D/rc.txt
    kill $XPID; wait $XPID 2>/dev/null; sleep 2
    nv_trace 0
    dmesg | sed -n '/nvdiag11 start/,$p' > $D/dmesg.txt
    chown -R gee: $D
    cat $D/rc.txt
    echo fertig
    ;;

12)
    # HMM H2 (VA space mm) and CUDA on wip-stuff2: UVM ioctls directly, then cuda_basic once with
    # strace + trace, 5 times in a row, 3 in parallel. Needs the Stage 1 stack loaded (nv1); X not needed.
    if [ ! -d /sys/module/nvidia_rs ] || [ ! -e /dev/nvidia-uvm ]; then
        echo "nvidia_rs ist nicht geladen: erst nv1 ausfuehren"; exit 1
    fi
    D=/home/gee/nvrs-diag12; rm -rf $D; mkdir -p $D; chown gee: $D
    R=/home/gee/nvdriver
    health() {
        echo "== $1: taint $(cat /proc/sys/kernel/tainted)"
        ps -eo stat,pid,comm | awk '$1 ~ /^D/'
    }
    nv_env $D
    {
        ls -l /dev/nvidia*
        cat /sys/module/nvidia_rs/parameters/driver_version 2>/dev/null
    } >> $D/env.txt 2>&1
    health before > $D/health.txt
    echo "nvdiag12 start" > /dev/kmsg

    # 1. UVM_INITIALIZE / UVM_MM_INITIALIZE / UVM_PAGEABLE_MEM_ACCESS directly (no CUDA), /home/gee/uvm_mm_check.py
    sudo -u gee timeout 60 python3 "$(nv_helper uvm_mm_check.py)" > $D/uvm_mm_check.txt 2>&1
    echo "uvm_mm_check rc=$?" >> $D/rc.txt
    health "after uvm_mm_check" >> $D/health.txt

    # 2. cuda_basic once with strace and the GSP route trace
    nv_trace 1
    sudo -u gee timeout 120 strace -f -s 160 -o $D/cuda.strace python3 $R/tools/ioctl_capture/cuda_basic.py > $D/cuda.txt 2>&1
    echo "cuda strace rc=$?" >> $D/rc.txt
    nv_trace 0
    health "after cuda strace" >> $D/health.txt

    # 3. five in a row, then three in parallel (process exit closes the mm file each time)
    for i in 1 2 3 4 5; do
        sudo -u gee timeout 90 python3 $R/tools/ioctl_capture/cuda_basic.py > $D/cuda-seq$i.txt 2>&1
        echo "cuda seq$i rc=$?" >> $D/rc.txt
    done
    for i in 1 2 3; do
        ( sudo -u gee timeout 120 python3 $R/tools/ioctl_capture/cuda_basic.py > $D/cuda-par$i.txt 2>&1
          echo "cuda par$i rc=$?" >> $D/rc.txt ) &
    done
    wait
    health after >> $D/health.txt

    dmesg | sed -n '/nvdiag12 start/,$p' > $D/dmesg.txt
    grep -E 'rt UVM|Oops|BUG|WARNING|Call Trace' $D/dmesg.txt > $D/dmesg-uvm.txt
    chown -R gee: $D
    cat $D/rc.txt; grep -E 'OK|FAIL|INFO|RESULT' $D/uvm_mm_check.txt
    nv_pack 12
    echo "fertig: /home/gee/nvrs-diag12.tar.gz"
    ;;
13)
    # hwmon over RUSD (#1244 rounds): a single sensors right after start, then reads every 5 s with
    # hwmon_poll_ms 500 and 5000 (the observer keeps both fresh). Needs the Stage 1 stack loaded (nv1).
    P=/sys/module/nvidia_rs/parameters/hwmon_poll_ms
    H=$(grep -l '^nvdriver$' /sys/class/hwmon/hwmon*/name | head -1); H=${H%/name}
    if [ ! -e "$P" ] || [ -z "$H" ]; then
        echo "nvidia_rs oder sein hwmon fehlt: erst nv1 ausfuehren"; exit 1
    fi
    D=/home/gee/nvrs-diag13; rm -rf $D; mkdir -p $D; chown gee: $D
    echo "nvdiag13 start" > /dev/kmsg
    nv_env $D
    {
        echo "hwmon dir: $H"; echo "hwmon_poll_ms: $(cat $P)"
        ls "$H"
    } >> $D/env.txt 2>&1
    readall() {
        for f in temp1_input temp1_max temp1_crit power1_average power1_cap in0_input gpc_clock_mhz mem_clock_mhz pstate; do
            printf '%s=%s ' $f "$(cat $H/$f 2>&1 | tr '\n' ' ')"
        done
        echo
    }
    sensors > $D/sensors-once.txt 2>&1
    for ms in 500 5000; do
        echo $ms > $P
        for i in 1 2 3 4 5 6; do
            echo "$(date +%T) poll_ms=$ms $(readall)" >> $D/reads.txt
            sleep 5
        done
    done
    echo 500 > $P
    sensors > $D/sensors-end.txt 2>&1
    dmesg | sed -n '/nvdiag13 start/,$p' > $D/dmesg.txt
    chown -R gee: $D
    cat $D/sensors-once.txt; tail -4 $D/reads.txt
    nv_pack 13
    echo "fertig: /home/gee/nvrs-diag13.tar.gz"
    ;;
14)
    # Hardware video decoding without mpv's EGL/VDPAU interop question: VDPAU with copy-back, NVDEC over CUDA, and
    # VDPAU through a GLX context. Needs the Stage 1 stack loaded (nv1) and sddm stopped (own X on :1).
    if [ ! -d /sys/module/nvidia_rs ] || [ ! -e /dev/nvidia-uvm ]; then
        echo "nvidia_rs ist nicht geladen: erst nv1 ausfuehren"; exit 1
    fi
    D=/home/gee/nvrs-diag14; rm -rf $D; mkdir -p $D; chown gee: $D
    X=/tmp/xdg-gee; mkdir -p $X; chown gee: $X; chmod 700 $X
    as_gee() { sudo -u gee env DISPLAY=:1 XDG_RUNTIME_DIR=$X "$@"; }
    V=/home/gee/nvrs-test.mp4
    echo "nvdiag14 start" > /dev/kmsg
    Xorg :1 -logfile $D/xorg.log & XPID=$!; sleep 8
    if command -v vdpauinfo >/dev/null; then
        as_gee timeout 30 vdpauinfo > $D/vdpauinfo.txt 2>&1; echo "vdpauinfo rc=$?" >> $D/rc.txt
    else
        echo "vdpauinfo fehlt (xbps-install -S vdpauinfo)" >> $D/rc.txt
    fi
    as_gee timeout 30 mpv --hwdec=vdpau-copy --vo=gpu --msg-level=all=v --end=10 $V > $D/mpv-vdpau-copy.txt 2>&1
    echo "mpv vdpau-copy rc=$?" >> $D/rc.txt
    as_gee timeout 30 mpv --hwdec=nvdec --vo=gpu --msg-level=all=v --end=10 $V > $D/mpv-nvdec.txt 2>&1
    echo "mpv nvdec rc=$?" >> $D/rc.txt
    as_gee timeout 30 mpv --hwdec=vdpau --vo=gpu --gpu-context=x11 --msg-level=all=v --end=10 $V > $D/mpv-vdpau-glx.txt 2>&1
    echo "mpv vdpau glx rc=$?" >> $D/rc.txt
    kill $XPID; wait $XPID 2>/dev/null; sleep 2
    dmesg | sed -n '/nvdiag14 start/,$p' > $D/dmesg.txt
    chown -R gee: $D
    cat $D/rc.txt
    grep -h -E "Using hardware decoding|Using software decoding|hwdec" $D/mpv-*.txt | grep -v "Command line\|Setting option"
    echo fertig
    ;;
15)
    # NVDEC: decoding alone (nvdec-copy), CUDA-OpenGL interop, CUDA-Vulkan interop under strace, and the external
    # semaphore capabilities vulkaninfo reports. Needs the Stage 1 stack loaded (nv1) and sddm stopped (own X on :1).
    if [ ! -d /sys/module/nvidia_rs ] || [ ! -e /dev/nvidia-uvm ]; then
        echo "nvidia_rs ist nicht geladen: erst nv1 ausfuehren"; exit 1
    fi
    D=/home/gee/nvrs-diag15; rm -rf $D; mkdir -p $D; chown gee: $D
    X=/tmp/xdg-gee; mkdir -p $X; chown gee: $X; chmod 700 $X
    as_gee() { sudo -u gee env DISPLAY=:1 XDG_RUNTIME_DIR=$X "$@"; }
    V=/home/gee/nvrs-test.mp4
    echo "nvdiag15 start" > /dev/kmsg
    nv_trace 1
    Xorg :1 -logfile $D/xorg.log & XPID=$!; sleep 8
    as_gee timeout 30 vulkaninfo > $D/vulkaninfo.txt 2>&1; echo "vulkaninfo rc=$?" >> $D/rc.txt
    as_gee timeout 30 mpv --hwdec=nvdec-copy --vo=gpu --msg-level=all=v --end=10 $V > $D/mpv-nvdec-copy.txt 2>&1
    echo "mpv nvdec-copy rc=$?" >> $D/rc.txt
    as_gee timeout 30 mpv --hwdec=nvdec --vo=gpu --gpu-api=opengl --msg-level=all=v --end=10 $V > $D/mpv-nvdec-gl.txt 2>&1
    echo "mpv nvdec opengl rc=$?" >> $D/rc.txt
    as_gee timeout 30 strace -f -s 160 -o $D/mpv-nvdec-vk.strace mpv --hwdec=nvdec --vo=gpu --gpu-api=vulkan --msg-level=all=v --end=10 $V > $D/mpv-nvdec-vk.txt 2>&1
    echo "mpv nvdec vulkan rc=$?" >> $D/rc.txt
    kill $XPID; wait $XPID 2>/dev/null; sleep 2
    nv_trace 0
    dmesg | sed -n '/nvdiag15 start/,$p' > $D/dmesg.txt
    grep -A12 -i "externalSemaphore\|VkExternalSemaphoreProperties\|SEMAPHORE_HANDLE_TYPE" $D/vulkaninfo.txt > $D/vulkan-semaphores.txt
    chown -R gee: $D
    cat $D/rc.txt
    grep -h -E "Using hardware decoding|Using software decoding|Could not create device" $D/mpv-*.txt
    echo fertig
    ;;
16)
    # NVDEC zero-copy interop ("Could not create device" with OpenGL and Vulkan): CUDA vs Vulkan GPU UUID, mpv debug
    # logs, and the kernel log streamed while it runs (the trace overflowed the ring buffer in case 15).
    # Needs the Stage 1 stack loaded (nv1), sddm stopped (own X on :1) and /home/gee/uuid_check.py.
    if [ ! -d /sys/module/nvidia_rs ] || [ ! -e /dev/nvidia-uvm ]; then
        echo "nvidia_rs ist nicht geladen: erst nv1 ausfuehren"; exit 1
    fi
    D=/home/gee/nvrs-diag16; rm -rf $D; mkdir -p $D; chown gee: $D
    X=/tmp/xdg-gee; mkdir -p $X; chown gee: $X; chmod 700 $X
    as_gee() { sudo -u gee env DISPLAY=:1 XDG_RUNTIME_DIR=$X "$@"; }
    V=/home/gee/nvrs-test.mp4
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    sleep 1
    echo "nvdiag16 start" > /dev/kmsg
    nv_trace 1
    Xorg :1 -logfile $D/xorg.log & XPID=$!; sleep 8
    as_gee timeout 30 vulkaninfo > $D/vulkaninfo.txt 2>&1
    as_gee timeout 30 python3 "$(nv_helper uuid_check.py)" $D/vulkaninfo.txt > $D/uuid_check.txt 2>&1
    echo "uuid_check rc=$?" >> $D/rc.txt
    echo "nvdiag16 mpv-gl" > /dev/kmsg
    as_gee timeout 30 mpv --hwdec=nvdec --vo=gpu --gpu-api=opengl --msg-level=all=debug --end=5 $V > $D/mpv-nvdec-gl.txt 2>&1
    echo "mpv nvdec opengl rc=$?" >> $D/rc.txt
    echo "nvdiag16 mpv-vk" > /dev/kmsg
    as_gee timeout 30 mpv --hwdec=nvdec --vo=gpu --gpu-api=vulkan --msg-level=all=debug --end=5 $V > $D/mpv-nvdec-vk.txt 2>&1
    echo "mpv nvdec vulkan rc=$?" >> $D/rc.txt
    kill $XPID; wait $XPID 2>/dev/null; sleep 2
    nv_trace 0
    echo "nvdiag16 end" > /dev/kmsg
    sleep 1
    kill $DPID; wait $DPID 2>/dev/null
    chown -R gee: $D
    nv_mask $D   # before anything is printed: the console output gets copied around
    cat $D/rc.txt $D/uuid_check.txt
    grep -h -E "Using hardware decoding|Using software decoding|Could not create device" $D/mpv-*.txt
    echo fertig
    ;;
17)
    # Case 16 on the running desktop (no own X): CUDA vs Vulkan GPU UUID, then video decoding and encoding, kernel
    # log streamed. Arguments: $2 = DISPLAY, $3 = XAUTHORITY of the desktop session (the alias passes them), $4 = "mpv"
    # to run the mpv check as well (nvd17 mpv). Decoding/encoding goes through ffmpeg (ffmpeg_check.sh, no window);
    # without ffmpeg, mpv nvdec with OpenGL and Vulkan is the fallback (a window for about 5 seconds, twice; mpv only
    # shows whether nvdec is used, nothing bit for bit, and a mpv built without CUDA falls back to software).
    nv_preflight any
    if [ -z "$2" ]; then
        echo "DISPLAY fehlt: ueber den Alias nvd17 aus dem Desktop-Terminal starten"; exit 1
    fi
    D=/home/gee/nvrs-diag17$NV_SFX; rm -rf $D; mkdir -p $D; chown gee: $D
    nv_env $D
    DSP="$2"; XA="$3"
    as_gee() { sudo -u gee env DISPLAY="$DSP" XAUTHORITY="$XA" XDG_RUNTIME_DIR="/run/user/$(id -u gee)" "$@"; }
    V=/home/gee/nvrs-test.mp4
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    sleep 1
    echo "nvdiag17 start" > /dev/kmsg
    nv_trace 1
    as_gee timeout 30 vulkaninfo > $D/vulkaninfo.txt 2>&1
    as_gee timeout 30 python3 "$(nv_helper uuid_check_running.py)" $D/vulkaninfo.txt > $D/uuid_check.txt 2>&1
    echo "uuid_check rc=$?" >> $D/rc.txt
    nv_trace 0
    HAVE_FFMPEG=0; command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null && HAVE_FFMPEG=1
    if [ "$HAVE_FFMPEG" = 1 ]; then
        # NVDEC bit for bit against software, NVENC h264/hevc/av1, NVDEC -> NVENC in GPU memory
        echo "nvdiag17 ffmpeg" > /dev/kmsg
        as_gee bash "$(nv_helper ffmpeg_check.sh)" $V $D > /dev/null 2>&1
        echo "ffmpeg_check rc=$?" >> $D/rc.txt
    else
        echo "ffmpeg fehlt: mpv als Ersatz" | tee -a $D/rc.txt
    fi
    if [ "$HAVE_FFMPEG" = 0 ] || [ "${4:-}" = mpv ]; then
        if command -v mpv >/dev/null; then
            echo "nvdiag17 mpv-gl" > /dev/kmsg
            as_gee timeout 30 mpv --hwdec=nvdec --vo=gpu --gpu-api=opengl --msg-level=all=debug --end=5 $V \
                > $D/mpv-nvdec-gl.txt 2>&1
            echo "mpv nvdec opengl rc=$?" >> $D/rc.txt
            echo "nvdiag17 mpv-vk" > /dev/kmsg
            as_gee timeout 30 mpv --hwdec=nvdec --vo=gpu --gpu-api=vulkan --msg-level=all=debug --end=5 $V \
                > $D/mpv-nvdec-vk.txt 2>&1
            echo "mpv nvdec vulkan rc=$?" >> $D/rc.txt
        else
            echo "mpv fehlt auch: kein Video-Test" | tee -a $D/rc.txt
        fi
    fi
    echo "nvdiag17 end" > /dev/kmsg
    sleep 1
    kill $DPID; wait $DPID 2>/dev/null
    chown -R gee: $D
    nv_mask $D   # before anything is printed: the console output gets copied around
    cat $D/rc.txt $D/uuid_check.txt
    grep -h -E "Using hardware decoding|Using software decoding|Could not create device" $D/mpv-*.txt 2>/dev/null
    cat $D/ffmpeg_check.txt 2>/dev/null
    nv_pack 17$NV_SFX
    echo "fertig: /home/gee/nvrs-diag17$NV_SFX.tar.gz"
    ;;

18)
    # 615-4 A1 on the running desktop: connectors, monitors and modes, GL/Vulkan, glxgears with and without vsync,
    # vkcube, two questions. $2 = DISPLAY, $3 = XAUTHORITY (the alias nvd18 passes them). Windows open for ~40 s.
    nv_preflight any
    if [ -z "$2" ]; then echo "DISPLAY fehlt: ueber den Alias nvd18 aus dem Desktop-Terminal starten"; exit 1; fi
    D=/home/gee/nvrs-diag18$NV_SFX; rm -rf $D; mkdir -p $D; chown gee: $D
    DSP="$2"; XA="$3"
    as_gee() { sudo -u gee env DISPLAY="$DSP" XAUTHORITY="$XA" XDG_RUNTIME_DIR="/run/user/$(id -u gee)" "$@"; }
    nv_env $D
    nv_health before > $D/health.txt
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    sleep 1; echo "nvdiag18 start" > /dev/kmsg
    nv_conns > $D/connectors.txt
    as_gee bash -c "$(declare -f nv_xrandr); nv_xrandr" > $D/xrandr.txt 2>&1
    as_gee timeout 30 glxinfo -B > $D/glxinfo.txt 2>&1; echo "glxinfo rc=$?" >> $D/rc.txt
    as_gee timeout 30 vulkaninfo --summary > $D/vulkaninfo.txt 2>&1; echo "vulkaninfo rc=$?" >> $D/rc.txt
    echo "glxgears mit vsync (15 s)"
    as_gee env __GL_SYNC_TO_VBLANK=1 timeout 15 glxgears > $D/gears-vsync.txt 2>&1
    echo "glxgears ohne vsync (15 s)"
    as_gee env __GL_SYNC_TO_VBLANK=0 timeout 15 glxgears > $D/gears-novsync.txt 2>&1
    if command -v vkcube >/dev/null; then
        echo "vkcube (10 s)"
        as_gee timeout 10 vkcube > $D/vkcube.txt 2>&1; echo "vkcube rc=$? (124 = lief 10 s durch)" >> $D/rc.txt
    fi
    read -r -p "Bild auf ALLEN Monitoren, jeweils in nativer Aufloesung und Bildrate? (j/n) " a1
    read -r -p "glxgears und vkcube sichtbar, ohne Flackern/Artefakte? (j/n) " a2
    read -r -p "Anmerkung (Enter = keine): " note
    { echo "alle Monitore korrekt: $a1"; echo "glxgears/vkcube sauber: $a2"; echo "Anmerkung: $note"; } > $D/answers.txt
    echo "nvdiag18 end" > /dev/kmsg; sleep 1; kill $DPID; wait $DPID 2>/dev/null
    nv_health after >> $D/health.txt
    nv_pack 18$NV_SFX
    cat $D/rc.txt $D/connectors.txt; grep -h FPS $D/gears-*.txt | tail -4
    echo "fertig: /home/gee/nvrs-diag18$NV_SFX.tar.gz"
    ;;
19)
    # 615-4 hotplug on the running desktop, interactive: each connected output unplugged and replugged, a cold plug
    # of an output that was dark at the start, and DPMS off/on. Kernel log streamed with the GSP route trace.
    # $2 = DISPLAY, $3 = XAUTHORITY (alias nvd19). Press Enter blind when the terminal's monitor is the one unplugged.
    nv_preflight any
    if [ -z "$2" ]; then echo "DISPLAY fehlt: ueber den Alias nvd19 aus dem Desktop-Terminal starten"; exit 1; fi
    D=/home/gee/nvrs-diag19$NV_SFX; rm -rf $D; mkdir -p $D; chown gee: $D
    DSP="$2"; XA="$3"
    as_gee() { sudo -u gee env DISPLAY="$DSP" XAUTHORITY="$XA" XDG_RUNTIME_DIR="/run/user/$(id -u gee)" "$@"; }
    snap() { # snap LABEL
        { echo "===== $1 $(date +%T)"; nv_conns; as_gee bash -c "$(declare -f nv_xrandr); nv_xrandr" 2>&1; } >> $D/states.txt
        echo "nvdiag19 $1" > /dev/kmsg
    }
    wait_status() { # wait_status CONNECTOR_DIR WANTED: seconds until the status is WANTED (max 20), else "timeout"
        local i
        for i in $(seq 1 20); do
            [ "$(cat "$1/status")" = "$2" ] && { echo "${i}s"; return 0; }
            sleep 1
        done
        echo "timeout ($(cat "$1/status"))"
    }
    nv_env $D
    nv_health before > $D/health.txt
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    # Ctrl-C: trace off, log stream stopped, partial results packed
    trap 'nv_trace 0; kill $DPID 2>/dev/null; echo "abgebrochen" >> $D/results.txt; nv_pack 19$NV_SFX; echo "abgebrochen, Teil in /home/gee/nvrs-diag19$NV_SFX.tar.gz"; exit 130' INT TERM
    sleep 1; echo "nvdiag19 start" > /dev/kmsg
    nv_trace 1
    snap start
    for c in /sys/class/drm/card*-*; do
        [ "$(cat "$c/status" 2>/dev/null)" = connected ] || continue
        n=${c##*/}
        read -r -p "[$n] Kabel ziehen, dann Enter (s = ueberspringen): " a
        [ "$a" = s ] && { echo "$n: uebersprungen" >> $D/results.txt; continue; }
        t_off=$(wait_status "$c" disconnected); sleep 3; snap "$n-ab"
        read -r -p "[$n] wieder einstecken, Bild abwarten, dann Enter: " a
        t_on=$(wait_status "$c" connected); sleep 5; snap "$n-an"
        read -r -p "[$n] Bild wieder da, gleiche Aufloesung/Bildrate, Fenster wieder dort? (j/n) " ok
        echo "$n: ab nach $t_off, an nach $t_on, Bild ok: $ok" >> $D/results.txt
    done
    read -r -p "Cold-Plug: einen Monitor/Anschluss einstecken, der bisher dunkel war, dann Enter (s = keiner): " a
    if [ "$a" != s ]; then
        sleep 5; snap coldplug
        read -r -p "Cold-Plug: Bild auf dem neuen Monitor? (j/n) " ok
        echo "coldplug: Bild ok: $ok" >> $D/results.txt
    fi
    echo "DPMS: Monitore gehen fuer 10 s aus, danach Maus bewegen"
    sleep 2; as_gee xset dpms force off; sleep 10; snap dpms-off
    read -r -p "Maus bewegen, Bild abwarten, dann: alle Monitore wieder an? (j/n) " ok
    snap dpms-on
    echo "dpms: Bild ok: $ok" >> $D/results.txt
    read -r -p "Anmerkung (Enter = keine): " note; echo "Anmerkung: $note" >> $D/results.txt
    nv_trace 0
    echo "nvdiag19 end" > /dev/kmsg; sleep 1; kill $DPID; wait $DPID 2>/dev/null
    nv_health after >> $D/health.txt
    nv_pack 19$NV_SFX
    cat $D/results.txt $D/health.txt
    echo "fertig: /home/gee/nvrs-diag19$NV_SFX.tar.gz"
    ;;
20)
    # 615-4 clean unload: the running Stage 1 stack is unloaded and loaded again by reload_stage1.sh (sddm stop, rmmod
    # of nvidia_drm, nvidia_modeset, the bridge, unbind and rmmod of nvidia_rs, insmod, sddm start), with the kernel
    # log streamed. Runs detached (alias nvd20): the desktop goes away and comes back with the login screen after
    # about a minute. If it stays dark for 5 minutes, the unload hung: logs are on disk, then restart.
    nv_preflight
    D=/home/gee/nvrs-diag20; rm -rf $D; mkdir -p $D; chown gee: $D
    nv_env $D
    nv_health before > $D/health.txt
    lsmod > $D/lsmod-before.txt
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    sleep 1; echo "nvdiag20 start" > /dev/kmsg; sync
    NV_RS_PCI_TARGET=0000:0d:00.0 NV_RS_ALLOW_UNSIGNED=1 timeout 600 bash /home/gee/nvdriver/tools/reload_stage1.sh \
        > $D/reload.txt 2>&1
    echo "reload_stage1 rc=$?" >> $D/rc.txt; sync
    sleep 20
    lsmod > $D/lsmod-after.txt
    pgrep -a Xorg > $D/xorg-after.txt 2>&1; echo "Xorg laeuft: rc=$?" >> $D/rc.txt
    timeout 30 nvidia-smi > $D/smi-after.txt 2>&1; echo "nvidia-smi rc=$?" >> $D/rc.txt
    nv_health after >> $D/health.txt
    echo "nvdiag20 end" > /dev/kmsg; sleep 1; kill $DPID; wait $DPID 2>/dev/null
    grep -E '^===|rollback|failed|error' $D/reload.txt > $D/reload-steps.txt
    nv_pack 20
    ;;
21)
    # 615-4 suspend, stage a: without a desktop. sddm stops, nvidia-smi opens the GPU (GSP-RM up), 20 s suspend to RAM
    # (rtcwake wakes it), then nvidia-smi again (cold boot of GSP-RM after resume) and sddm starts again. Runs detached
    # (alias nvd21); the login screen should come back after about 2 minutes. Dark for 5 minutes: resume hung, restart.
    nv_preflight
    command -v rtcwake >/dev/null || { echo "rtcwake fehlt (util-linux)"; exit 1; }
    D=/home/gee/nvrs-diag21; rm -rf $D; mkdir -p $D; chown gee: $D
    nv_env $D
    nv_health before > $D/health.txt
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    sleep 1; echo "nvdiag21 start" > /dev/kmsg
    sv stop sddm; sleep 8
    pgrep -a Xorg > $D/xorg-before-suspend.txt 2>&1
    timeout 30 nvidia-smi > $D/smi-before.txt 2>&1; echo "nvidia-smi vorher rc=$?" >> $D/rc.txt
    nv_health "vor suspend" >> $D/health.txt
    nv_trace 1
    echo "nvdiag21 suspend" > /dev/kmsg; sync
    rtcwake -m mem -s 20 > $D/rtcwake.txt 2>&1; echo "rtcwake rc=$?" >> $D/rc.txt
    echo "nvdiag21 resumed" > /dev/kmsg; sync
    sleep 5
    nv_health "nach resume" >> $D/health.txt
    timeout 60 nvidia-smi > $D/smi-after.txt 2>&1; echo "nvidia-smi nachher rc=$?" >> $D/rc.txt; sync
    nv_trace 0
    if [ -z "$(nv_stuck)" ]; then
        sv start sddm; sleep 30
        pgrep -a Xorg > $D/xorg-after.txt 2>&1; echo "Xorg nach sddm-Start: rc=$?" >> $D/rc.txt
    else
        echo "D-Zustand nach resume, sddm nicht gestartet" >> $D/rc.txt
    fi
    nv_health end >> $D/health.txt
    echo "nvdiag21 end" > /dev/kmsg; sleep 1; kill $DPID; wait $DPID 2>/dev/null
    nv_pack 21
    ;;
22)
    # 615-4 suspend, stage b: with the desktop running. 20 s suspend to RAM, then: does the same Xorg live, do xrandr
    # and glxinfo still work. If not, sddm is restarted once. $2 = DISPLAY, $3 = XAUTHORITY. Runs detached (alias
    # nvd22). Note afterwards what the screen showed. Dark for 5 minutes and no login screen: restart.
    nv_preflight any
    command -v rtcwake >/dev/null || { echo "rtcwake fehlt (util-linux)"; exit 1; }
    if [ -z "$2" ]; then echo "DISPLAY fehlt: ueber den Alias nvd22 aus dem Desktop-Terminal starten"; exit 1; fi
    D=/home/gee/nvrs-diag22$NV_SFX; rm -rf $D; mkdir -p $D; chown gee: $D
    DSP="$2"; XA="$3"
    as_gee() { sudo -u gee env DISPLAY="$DSP" XAUTHORITY="$XA" XDG_RUNTIME_DIR="/run/user/$(id -u gee)" "$@"; }
    nv_env $D
    nv_health before > $D/health.txt
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    sleep 1; echo "nvdiag22 start" > /dev/kmsg
    XPID=$(pgrep -o Xorg); echo "Xorg vorher: $XPID" >> $D/rc.txt
    # nvdriver: save the whole GPU to system memory, whatever uses it (a build before 2 existed refuses it)
    PARAM=/sys/module/nvidia_rs/parameters/sleep_save_vram
    if [ -w "$PARAM" ]; then
        echo 2 > "$PARAM" 2>/dev/null || echo 1 > "$PARAM"
        echo "sleep_save_vram: $(cat "$PARAM")" >> $D/rc.txt
    fi
    free -m > $D/speicher.txt
    GPID=""
    if command -v glxgears >/dev/null; then   # a program that draws through the sleep
        as_gee glxgears > $D/glxgears.txt 2>&1 & GPID=$!; sleep 6
    fi
    as_gee bash -c "$(declare -f nv_xrandr); nv_xrandr" > $D/xrandr-before.txt 2>&1
    as_gee timeout 30 glxinfo -B > $D/glxinfo-before.txt 2>&1; echo "glxinfo vorher rc=$?" >> $D/rc.txt
    cp /var/log/Xorg.0.log $D/xorg-before.log 2>/dev/null
    nv_trace 1
    echo "nvdiag22 suspend" > /dev/kmsg; sync
    rtcwake -m mem -s 20 > $D/rtcwake.txt 2>&1; echo "rtcwake rc=$?" >> $D/rc.txt
    echo "nvdiag22 resumed" > /dev/kmsg; sync
    sleep 15
    nv_health "nach resume" >> $D/health.txt
    if kill -0 "$XPID" 2>/dev/null; then echo "Xorg $XPID lebt" >> $D/rc.txt; else echo "Xorg $XPID ist weg" >> $D/rc.txt; fi
    if [ -n "$GPID" ]; then
        if kill -0 "$GPID" 2>/dev/null; then echo "glxgears lebt" >> $D/rc.txt; else echo "glxgears ist weg" >> $D/rc.txt; fi
        pkill -u gee -x glxgears; wait "$GPID" 2>/dev/null
    fi
    [ -w "$PARAM" ] && echo 0 > "$PARAM"
    as_gee bash -c "$(declare -f nv_xrandr); nv_xrandr" > $D/xrandr-after.txt 2>&1; echo "xrandr nachher rc=$?" >> $D/rc.txt
    as_gee timeout 30 glxinfo -B > $D/glxinfo-after.txt 2>&1; GRC=$?; echo "glxinfo nachher rc=$GRC" >> $D/rc.txt
    timeout 60 nvidia-smi > $D/smi-after.txt 2>&1; echo "nvidia-smi nachher rc=$?" >> $D/rc.txt
    cp /var/log/Xorg.0.log $D/xorg-after.log 2>/dev/null; sync
    nv_trace 0
    if { ! kill -0 "$XPID" 2>/dev/null || [ $GRC -ne 0 ]; } && [ -z "$(nv_stuck)" ]; then
        echo "Desktop kaputt: sddm wird neu gestartet" >> $D/rc.txt
        sv restart sddm; sleep 30
        pgrep -a Xorg > $D/xorg-restart.txt 2>&1; echo "Xorg nach sddm-Neustart: rc=$?" >> $D/rc.txt
    fi
    nv_health end >> $D/health.txt
    echo "nvdiag22 end" > /dev/kmsg; sleep 1; kill $DPID; wait $DPID 2>/dev/null
    { cat $D/rc.txt; grep -E 'sleep:|RC watchdog|raw compression|sleep_save_vram|GFW boot|video memory not saved|did not get idle' $D/dmesg.txt | cut -c1-200; } > $D/summary.txt
    nv_pack 22$NV_SFX
    ;;

23)
    # A DP output that stays dark after its monitor was off (power cable, power switch or DPMS sleep), with the GSP
    # route trace and the kernel log streamed. First the current state and a re-enable through xrandr, then the
    # power-off repro, then the DPMS repro; after each a re-enable when the picture does not come back.
    # $2 = DISPLAY, $3 = XAUTHORITY (alias nvd23), $4 = X output (default DP-2), $5 = its position (default 3840x0).
    nv_preflight any
    if [ -z "$2" ]; then echo "DISPLAY fehlt: ueber den Alias nvd23 aus dem Desktop-Terminal starten"; exit 1; fi
    D=/home/gee/nvrs-diag23$NV_SFX; rm -rf $D; mkdir -p $D; chown gee: $D
    DSP="$2"; XA="$3"; OUT="${4:-DP-2}"; POS="${5:-3840x0}"
    as_gee() { sudo -u gee env DISPLAY="$DSP" XAUTHORITY="$XA" XDG_RUNTIME_DIR="/run/user/$(id -u gee)" "$@"; }
    snap() { # snap LABEL
        echo "nvdiag23 $1" > /dev/kmsg
        { echo "===== $1 $(date +%T)"; nv_conns; as_gee bash -c "$(declare -f nv_xrandr); nv_xrandr" 2>&1; } >> $D/states.txt
        { echo "== $1"; as_gee timeout 20 xrandr | grep -A1 "^$OUT "; } >> $D/summary.txt 2>&1
    }
    ask() { # ask LABEL QUESTION
        local a; read -r -p "$2 (j/n) " a; echo "$1: $a" >> $D/answers.txt; [ "$a" = j ]
    }
    recover() { # recover LABEL: xrandr off, then on at the old position, then ask
        echo "nvdiag23 $1 xrandr-off" > /dev/kmsg
        as_gee timeout 20 xrandr --output "$OUT" --off; echo "$1 xrandr off rc=$?" >> $D/rc.txt
        sleep 3
        echo "nvdiag23 $1 xrandr-auto" > /dev/kmsg
        as_gee timeout 20 xrandr --output "$OUT" --auto --pos "$POS"; echo "$1 xrandr auto rc=$?" >> $D/rc.txt
        sleep 5; snap "$1-nach-xrandr"
        ask "$1 nach xrandr" "Bild auf $OUT wieder da?"
    }
    nv_env $D
    nv_health before > $D/health.txt
    dmesg -w > $D/dmesg.txt 2>&1 & DPID=$!
    trap 'nv_trace 0; kill $DPID 2>/dev/null; echo "abgebrochen" >> $D/answers.txt; nv_pack 23$NV_SFX; echo "abgebrochen, Teil in /home/gee/nvrs-diag23$NV_SFX.tar.gz"; exit 130' INT TERM
    sleep 1; echo "nvdiag23 start out=$OUT pos=$POS" > /dev/kmsg
    nv_trace 1
    snap jetzt
    if ask jetzt-dunkel "Ist $OUT JETZT dunkel?"; then
        recover jetzt
    fi
    read -r -p "Jetzt den $OUT-Monitor ausschalten (Netzschalter oder Stromkabel), 10 s warten, dann Enter: " _
    snap strom-aus
    read -r -p "Wieder einschalten, 20 s warten (bis er fertig gestartet ist), dann Enter: " _
    sleep 3; snap strom-an
    if ! ask strom-an "Bild auf $OUT wieder da?"; then
        recover strom
    fi
    echo "DPMS: alle Monitore gehen aus. 30 s warten (bis $OUT sicher schlaeft), dann Maus bewegen"
    sleep 2; as_gee xset dpms force off; echo "nvdiag23 dpms-off" > /dev/kmsg; sleep 30; snap dpms-aus
    read -r -p "Maus bewegen, 10 s warten, dann Enter: " _
    sleep 2; snap dpms-an
    if ! ask dpms-an "Bild auf $OUT wieder da?"; then
        recover dpms
    fi
    ask andere "Kamen die anderen Monitore jedes Mal wieder?" || true
    read -r -p "Monitor-Modell von $OUT und der anderen (Enter = weglassen): " model; echo "Modelle: $model" >> $D/answers.txt
    nv_trace 0
    echo "nvdiag23 end" > /dev/kmsg; sleep 1; kill $DPID; wait $DPID 2>/dev/null
    trap - INT TERM
    nv_health after >> $D/health.txt
    nv_pack 23$NV_SFX
    cat $D/answers.txt $D/rc.txt 2>/dev/null
    echo "fertig: /home/gee/nvrs-diag23$NV_SFX.tar.gz"
    ;;
25)
    # 615-2: the FB region, the heap CUDA reports and FB_STATS_GET (probe_fb_stats.py, read-only controls) against
    # stock's reference, 0x90e70113 in a recording of nvidia-smi -q, plus the kernel's console framebuffer (its size goes to GSP-RM). Desktop, no X restart, no reboot;
    # under nvdriver or stock (archive nvrs-diag25-stock).
    nv_preflight any
    D=/home/gee/nvrs-diag25$NV_SFX; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    R=/home/gee/nvdriver
    nv_env "$D"
    sudo -u gee timeout 60 python3 $R/tools/probe_fb_stats.py > "$D/fb-stats.txt" 2> "$D/fb-stats.err"
    echo "probe_fb_stats rc=$?" > "$D/rc.txt"
    cp /home/gee/nvdriver-baseline/nvrs-ada/reference-fb-stats.json "$D/" 2>/dev/null
    CAP=/home/gee/nvdriver-baseline/nvrs-ada/nv_ioctl_capture.so
    if [ -f "$CAP" ]; then
        sudo -u gee env NV_CAPTURE_OUT="$D/smi-q.jsonl" LD_PRELOAD="$CAP" timeout 60 nvidia-smi -q > "$D/smi-q.txt" 2>&1
        echo "nvidia-smi -q rc=$?" >> "$D/rc.txt"
    fi
    {
        echo "== dmesg (heap, console)"
        dmesg | grep -E 'static info: FB length|heap split|user register access map|efifb|simpledrm|vesafb|BOOTFB|fbcon'
        echo "== /proc/iomem (framebuffer)"
        grep -iE 'efifb|vesafb|bootfb|simple' /proc/iomem
        echo "== /sys/class/graphics"
        for f in /sys/class/graphics/fb*; do
            [ -e "$f/name" ] && echo "$f: $(cat "$f/name") $(cat "$f/virtual_size" 2>/dev/null) stride $(cat "$f/stride" 2>/dev/null)"
        done
    } > "$D/console.txt" 2>&1
    python3 -I "$(nv_helper heap_check.py)" "$D/fb-stats.txt" "$D/reference-fb-stats.json" "$D/smi-q.jsonl" \
        > "$D/heap.txt" 2>&1
    rm -f "$D/smi-q.jsonl"   # its replies hold the GPU's UUID and serial number in forms nv_mask does not know
    nv_pack "25$NV_SFX"
    cat "$D/heap.txt"
    echo "Archiv: /home/gee/nvrs-diag25$NV_SFX.tar.gz"
    ;;
24)
    # HMM H3: a CUDA kernel on malloc()/mmap() memory (pageable memory access). Under nvidia_rs it must be loaded
    # with nv_hmm_args (nvt24/nvr24 do that). Under the stock driver (alias nvd24 from a stock desktop)
    # it is the comparison run: same test, kernel log, archive nvrs-diag24-stock. No X needed. xid.txt sums up the
    # Xid lines (the read-only write at the end is a fatal fault).
    nv_preflight any
    if [ "$NV_DRV" = nvdriver ]; then
        [ -e /dev/nvidia-uvm ] || { echo "/dev/nvidia-uvm fehlt"; exit 1; }
        if ! nv_hmm_on; then
            echo "nvidia_rs laeuft ohne $(nv_hmm_args): nvt24 oder nvr24 nehmen"; exit 1
        fi
    fi
    D=/home/gee/nvrs-diag24$NV_SFX; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    { cat /proc/sys/kernel/tainted; ps -eo stat,comm | grep -E '^D' ; } > "$D/health-before.txt" 2>&1
    dmesg -w > "$D/dmesg.txt" 2>&1 & DPID=$!
    sleep 1
    echo "nvdiag24 start" > /dev/kmsg
    sudo -u gee timeout 120 python3 "$(nv_helper hmm_check.py)" > "$D/hmm_check.txt" 2>&1
    echo "hmm_check rc=$?" >> "$D/rc.txt"
    echo "nvdiag24 cuda_basic" > /dev/kmsg
    sudo -u gee timeout 60 python3 /home/gee/nvdriver/tools/ioctl_capture/cuda_basic.py > "$D/cuda_basic.txt" 2>&1
    echo "cuda_basic rc=$?" >> "$D/rc.txt"
    echo "nvdiag24 end" > /dev/kmsg
    sleep 1
    kill "$DPID" 2>/dev/null
    { cat /proc/sys/kernel/tainted; ps -eo stat,comm | grep -E '^D' ; } > "$D/health-after.txt" 2>&1
    grep -E "nvidia_rs|NVRM|nvidia-uvm|Xid|BUG|WARNING|Oops" "$D/dmesg.txt" > "$D/dmesg-nvrs.txt"
    {
        echo "Treiber: $NV_DRV"
        echo "Xid-Zeilen: $(grep -c 'Xid' "$D/dmesg.txt")"
        grep 'Xid' "$D/dmesg.txt" | grep -oE 'Xid \([^)]*\): [0-9]+' | sort | uniq -c
        echo "verschiedene FaultVA: $(grep 'Xid' "$D/dmesg.txt" | grep -oE 'FaultVA 0x[0-9a-f]+' | sort -u | wc -l)"
        echo "Xid nach 'nvdiag24 cuda_basic': $(sed -n '/nvdiag24 cuda_basic/,$p' "$D/dmesg.txt" | grep -c 'Xid')"
        echo "erste/letzte Xid-Zeile:"; grep 'Xid' "$D/dmesg.txt" | sed -n '1p;$p'
    } > "$D/xid.txt" 2>&1
    nv_pack "24$NV_SFX"
    cat "$D/rc.txt"; grep -E "^(OK|FAIL|INFO|RESULT)" "$D/hmm_check.txt"; cat "$D/xid.txt" | head -6
    echo "fertig: /home/gee/nvrs-diag24$NV_SFX.tar.gz"
    ;;

26)
    # HMM H4: pages of malloc()/mmap() memory move to video memory on a GPU fault and back on the next CPU access
    # (hmm_migrate_check.py). Under nvidia_rs loaded with nv_hmm_args and uvm_hmm_migration=1 (nvt26, nvr26)
    # the migration runs and the kernel channel that copies the pages (hmm-ce) is built on the first one. Loaded with
    # only nv_hmm_args (nvt26n) it is the comparison run without migration, archive nvrs-diag26-nomig;
    # under the stock driver (nvd26 from a stock desktop) the stock comparison, archive nvrs-diag26-stock. The values
    # must agree in all three; the INFO lines (video memory used, read-back time) show whether pages moved. No X needed.
    nv_preflight any
    MIG=-
    if [ "$NV_DRV" = nvdriver ]; then
        [ -e /dev/nvidia-uvm ] || { echo "/dev/nvidia-uvm fehlt"; exit 1; }
        if ! nv_hmm_on; then
            echo "nvidia_rs laeuft ohne $(nv_hmm_args): nvt26 oder nvr26 nehmen"; exit 1
        fi
        MIG=$(cat /sys/module/nvidia_rs/parameters/uvm_hmm_migration 2>/dev/null || echo fehlt)
        [ "$MIG" = fehlt ] && { echo "nvidia_rs ohne Parameter uvm_hmm_migration: Build ohne HMM H4"; exit 1; }
        [ "$MIG" = Y ] || NV_SFX=-nomig
    elif [ "$(cat /sys/module/nvidia_uvm/parameters/uvm_disable_sam_migration 2>/dev/null)" = N ]; then
        NV_SFX=-stock-mig   # loaded by case 26m
    fi
    D=/home/gee/nvrs-diag26$NV_SFX; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    echo "uvm_hmm_migration: $MIG" >> "$D/env.txt"
    nv_health before > "$D/health-before.txt" 2>&1
    timeout 20 nvidia-smi --query-gpu=memory.used,memory.total --format=csv > "$D/smi-before.txt" 2>&1
    dmesg -w > "$D/dmesg.txt" 2>&1 & DPID=$!
    sleep 1
    echo "nvdiag26 start" > /dev/kmsg
    sudo -u gee timeout 300 python3 -I "$(nv_helper hmm_migrate_check.py)" > "$D/hmm_migrate_check.txt" 2>&1
    echo "hmm_migrate_check rc=$?" >> "$D/rc.txt"
    timeout 20 nvidia-smi --query-gpu=memory.used,memory.total --format=csv > "$D/smi-after.txt" 2>&1
    echo "nvdiag26 hmm_check" > /dev/kmsg
    # H3 on top, in the same load: mapping in place, the DONTNEED invalidation, the read-only fault last
    sudo -u gee timeout 120 python3 -I "$(nv_helper hmm_check.py)" > "$D/hmm_check.txt" 2>&1
    echo "hmm_check rc=$?" >> "$D/rc.txt"
    echo "nvdiag26 end" > /dev/kmsg
    sleep 1
    kill "$DPID" 2>/dev/null
    nv_health after > "$D/health-after.txt" 2>&1
    grep -E "nvidia_rs|NVRM|nvidia-uvm|Xid|BUG|WARNING|Oops|hmm-ce" "$D/dmesg.txt" > "$D/dmesg-nvrs.txt"
    {
        echo "Treiber: $NV_DRV, uvm_hmm_migration: $MIG"
        echo "taint vorher/nachher: $(sed -n '1s/.*taint //p' "$D/health-before.txt") / $(sed -n '1s/.*taint //p' "$D/health-after.txt")"
        echo "hmm-ce-Zeilen (Kanalbau): $(grep -c 'hmm-ce' "$D/dmesg.txt")"
        grep 'hmm-ce' "$D/dmesg.txt" | head -12
        echo "UVM deferred faults serviced: $(grep -c 'UVM deferred faults serviced' "$D/dmesg.txt")"
        grep 'UVM deferred faults serviced' "$D/dmesg.txt" | tail -3
        echo "Xid vor 'nvdiag26 hmm_check': $(sed -n '/nvdiag26 start/,/nvdiag26 hmm_check/p' "$D/dmesg.txt" | grep -c 'Xid')"
        echo "Xid danach (read-only-Fault erwartet): $(sed -n '/nvdiag26 hmm_check/,$p' "$D/dmesg.txt" | grep -c 'Xid')"
        echo "WARN/BUG/Oops: $(grep -cE 'WARNING|BUG|Oops' "$D/dmesg.txt")"
        echo "nvidia-smi vorher:"; cat "$D/smi-before.txt"
        echo "nvidia-smi nachher:"; cat "$D/smi-after.txt"
    } > "$D/summary.txt" 2>&1
    nv_pack "26$NV_SFX"
    cat "$D/rc.txt"; grep -E "^(OK|FAIL|INFO|RESULT)|^leave" "$D/hmm_migrate_check.txt"
    grep -E "^RESULT" "$D/hmm_check.txt"; cat "$D/summary.txt" | head -8
    awk -F'[][]' '/nvdiag26 start/ {a=$2} /nvdiag26 hmm_check/ {printf "Dauer Migrationstest: %.2f s\n", $2 - a}' "$D/dmesg.txt"
    echo "fertig: /home/gee/nvrs-diag26$NV_SFX.tar.gz"
    ;;

26m)
    # Case 26 under the stock driver with migration (alias nvd26m), the counterpart of nvt26. Stock keeps pageable memory
    # in system memory by default (uvm_disable_sam_migration, uvm_va_space.c:50, read-only once loaded), so only
    # nvidia-uvm is loaded again with it off, and with its default afterwards. No restart, the desktop stays: it does not
    # use nvidia-uvm. A running CUDA program does; then nothing is changed. Archive nvrs-diag26-stock-mig.
    nv_preflight any
    [ "$NV_DRV" = stock ] || { echo "nur unter dem Stock-Treiber (geladen: $NV_DRV); unter nvdriver: nvt26"; exit 1; }
    uvm_reload() { # uvm_reload [PARAMETER...]
        if [ -d /sys/module/nvidia_uvm ] && ! timeout 30 rmmod nvidia_uvm; then
            echo "nvidia-uvm ist in Benutzung oder lässt sich nicht entladen: CUDA-Programme beenden, dann nochmal"
            return 1
        fi
        timeout 30 modprobe nvidia_uvm "$@" && timeout 30 nvidia-modprobe -u -c 0
    }
    trap 'uvm_reload' EXIT
    uvm_reload uvm_disable_sam_migration=0 || { trap - EXIT; [ -d /sys/module/nvidia_uvm ] || modprobe nvidia_uvm; exit 1; }
    if [ "$(cat /sys/module/nvidia_uvm/parameters/uvm_disable_sam_migration 2>/dev/null)" != N ]; then
        echo "uvm_disable_sam_migration ist nicht aus"; exit 1
    fi
    bash "$0" 26
    ;;

27)
    # HMM step 3: cuMemPrefetchAsync (UVM_MIGRATE) on malloc()/mmap() memory to the GPU and back
    # (hmm_prefetch_check.py). Under the stock driver (nvd27) it shows what stock does on an explicit prefetch; under
    # nvidia_rs loaded with nv_hmm_args (nvt27; nvt27m with uvm_hmm_migration=1 too) whether UVM_MIGRATE
    # takes HMM ranges. Archive nvrs-diag27[-stock|-nomig]. No X needed.
    nv_preflight any
    MIG=-
    if [ "$NV_DRV" = nvdriver ]; then
        [ -e /dev/nvidia-uvm ] || { echo "/dev/nvidia-uvm fehlt"; exit 1; }
        if ! nv_hmm_on; then
            echo "nvidia_rs laeuft ohne $(nv_hmm_args): nvt27 nehmen"; exit 1
        fi
        MIG=$(cat /sys/module/nvidia_rs/parameters/uvm_hmm_migration 2>/dev/null || echo fehlt)
        [ "$MIG" = Y ] || NV_SFX=-nomig
    fi
    D=/home/gee/nvrs-diag27$NV_SFX; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    echo "uvm_hmm_migration: $MIG" >> "$D/env.txt"
    nv_health before > "$D/health-before.txt" 2>&1
    dmesg -w > "$D/dmesg.txt" 2>&1 & DPID=$!
    sleep 1
    echo "nvdiag27 start" > /dev/kmsg
    sudo -u gee timeout 180 python3 -I "$(nv_helper hmm_prefetch_check.py)" > "$D/hmm_prefetch_check.txt" 2>&1
    echo "hmm_prefetch_check rc=$?" >> "$D/rc.txt"
    echo "nvdiag27 end" > /dev/kmsg
    sleep 1
    kill "$DPID" 2>/dev/null
    nv_health after > "$D/health-after.txt" 2>&1
    grep -E "nvidia_rs|NVRM|nvidia-uvm|Xid|BUG|WARNING|Oops|hmm-ce" "$D/dmesg.txt" > "$D/dmesg-nvrs.txt"
    nv_pack "27$NV_SFX"
    cat "$D/rc.txt"; grep -E "^(OK|FAIL|INFO|RESULT)|-> " "$D/hmm_prefetch_check.txt"
    echo "fertig: /home/gee/nvrs-diag27$NV_SFX.tar.gz"
    ;;

28)
    # v3-7a: the UVM kernel channel (uvm_kchan=1) and the replayable fault buffer serviced on it (uvm_r620_faults=2):
    # klog lines of the build, the init push and the registration, then fault_check.py (a valid kernel, a kernel on an
    # invalid address that must end with ILLEGAL_ADDRESS instead of hanging, a fresh context afterwards). Under nvidia_rs
    # it must be loaded with both parameters (nvt28/nvr28 do that); under the stock driver (nvd28) it is the comparison.
    nv_preflight any
    if [ "$NV_DRV" = nvdriver ]; then
        [ -e /dev/nvidia-uvm ] || { echo "/dev/nvidia-uvm fehlt"; exit 1; }
        KC=$(cat /sys/module/nvidia_rs/parameters/uvm_kchan 2>/dev/null || echo fehlt)
        RF=$(cat /sys/module/nvidia_rs/parameters/uvm_r620_faults 2>/dev/null || echo fehlt)
        [ "$KC" = fehlt ] && { echo "nvidia_rs ohne Parameter uvm_kchan: Build ohne v3-7a"; exit 1; }
        if [ "$KC" != Y ] || [ "$RF" != 2 ]; then
            echo "nvidia_rs laeuft mit uvm_kchan=$KC uvm_r620_faults=$RF: nvt28 oder nvr28 nehmen"; exit 1
        fi
    fi
    D=/home/gee/nvrs-diag28$NV_SFX; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    { cat /proc/sys/kernel/tainted; ps -eo stat,comm | grep -E '^D' ; } > "$D/health-before.txt" 2>&1
    dmesg > "$D/dmesg-boot.txt" 2>&1
    dmesg -w > "$D/dmesg.txt" 2>&1 & DPID=$!
    sleep 1
    echo "nvdiag28 start" > /dev/kmsg
    sudo -u gee timeout 120 python3 -I "$(nv_helper fault_check.py)" > "$D/fault_check.txt" 2>&1
    echo "fault_check rc=$?" >> "$D/rc.txt"
    echo "nvdiag28 cuda_basic" > /dev/kmsg
    sudo -u gee timeout 60 python3 /home/gee/nvdriver/tools/ioctl_capture/cuda_basic.py > "$D/cuda_basic.txt" 2>&1
    echo "cuda_basic rc=$?" >> "$D/rc.txt"
    echo "nvdiag28 end" > /dev/kmsg
    sleep 1
    kill "$DPID" 2>/dev/null
    { cat /proc/sys/kernel/tainted; ps -eo stat,comm | grep -E '^D' ; } > "$D/health-after.txt" 2>&1
    cat "$D/dmesg-boot.txt" "$D/dmesg.txt" | grep -E "nvidia_rs|NVRM|nvidia-uvm|Xid|BUG|WARNING|Oops|uvm kchan|uvm r620" \
        > "$D/dmesg-nvrs.txt"
    {
        echo "Treiber: $NV_DRV"
        echo "uvm kchan-Zeilen:"; grep 'uvm kchan' "$D/dmesg-nvrs.txt" | head -12
        echo "uvm r620-Zeilen: $(grep -c 'uvm r620' "$D/dmesg-nvrs.txt")"; grep 'uvm r620' "$D/dmesg-nvrs.txt" | head -12
        echo "Xid-Zeilen nach 'nvdiag28 start': $(sed -n '/nvdiag28 start/,$p' "$D/dmesg.txt" | grep -c 'Xid')"
        grep 'Xid' "$D/dmesg.txt" | head -4
    } > "$D/summary.txt" 2>&1
    nv_pack "28$NV_SFX"
    cat "$D/rc.txt"; grep -E "^(OK|FAIL|RESULT)" "$D/fault_check.txt"; head -20 "$D/summary.txt"
    echo "fertig: /home/gee/nvrs-diag28$NV_SFX.tar.gz"
    ;;

29)
    # pr/drm-removal: the native DRM device gives its KMS device back at the GPU's removal, as stock nvidia-drm does,
    # so a DRM client that keeps the card open no longer holds the removal. Console only (nvt29: Stage 1 loaded by the
    # tty runner, sddm stopped, restart afterwards). The stock nvidia-drm/nvidia-modeset and the bridge go, the native
    # nvidia_rs_modeset + nvidia_rs_drm (fbdev=1: the console buffer is page-backed system memory, which the removal
    # disowns) load on the running nvidia_rs: the first run of the native stack under 615 on this card. Then
    # drm_removal_check.py holds a dumb buffer (mapped through the card and through an exported DMA-BUF) while the GPU
    # is unbound from nvidia_rs. Expected: the unbind returns while the client is open, both mappings give SIGBUS, the
    # ioctls ENODEV, no WARN/BUG/Oops, no task in D, and both native modules unload afterwards. An unbind that waits
    # for the client (the old behaviour) is let go after 30 s by closing the client. An unbind that never returns:
    # task stacks into the archive, then restart over sysrq.
    nv_preflight
    BDF=0000:0d:00.0
    D=/home/gee/nvrs-diag29; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    nv_health before > "$D/health.txt"
    for m in nvidia_rs_modeset nvidia_rs_drm; do
        [ -f "$NVR/kernel-open/$m.ko" ] || { echo "$NVR/kernel-open/$m.ko fehlt (nvbuild)"; exit 1; }
        echo "$m.ko srcversion: $(modinfo -F srcversion "$NVR/kernel-open/$m.ko")" >> "$D/env.txt"
    done
    dmesg -w > "$D/dmesg.txt" 2>&1 & DPID=$!
    sleep 1; echo "nvdiag29 start" > /dev/kmsg; sync
    # 1. the stock modeset stack goes, the native one comes
    for m in nvidia_drm nvidia_modeset nvidia_rs_modeset_bridge; do
        if [ -d "/sys/module/$m" ]; then rmmod "$m"; echo "rmmod $m rc=$?" >> "$D/rc.txt"; fi
    done
    insmod "$NVR/kernel-open/nvidia_rs_modeset.ko"; echo "insmod nvidia_rs_modeset rc=$?" >> "$D/rc.txt"
    insmod "$NVR/kernel-open/nvidia_rs_drm.ko" modeset=1 fbdev=1 compat_drm_name=1
    echo "insmod nvidia_rs_drm rc=$?" >> "$D/rc.txt"
    sleep 8; sync
    lsmod | grep -E '^(nvidia|drm)' > "$D/lsmod-native.txt"
    nv_conns > "$D/conns.txt" 2>&1
    ls -l /dev/dri/ /dev/nvidia* > "$D/dev.txt" 2>&1
    CARD=
    for c in /sys/class/drm/card[0-9]*; do
        case "${c##*/}" in *-*) continue ;; esac
        [ "$(basename "$(readlink -f "$c/device")")" = "$BDF" ] && CARD=/dev/dri/${c##*/}
    done
    echo "card: ${CARD:-keine}" >> "$D/rc.txt"
    nv_health "native geladen" >> "$D/health.txt"
    UNBIND_DONE=0
    if [ -z "$CARD" ] || [ -n "$(nv_stuck)" ]; then
        echo "nativer Stack nicht hochgekommen (keine DRM-Karte auf $BDF oder D-Zustand): kein Removal-Test" >> "$D/rc.txt"
    else
        # 2. a client holds the card while the GPU goes
        timeout 400 python3 -I "$(nv_helper drm_removal_check.py)" "$CARD" "$D" > "$D/drm_removal_check.txt" 2>&1 &
        HPID=$!
        for _ in $(seq 1 150); do [ -e "$D/ready" ] || [ ! -d "/proc/$HPID" ] && break; sleep 0.2; done
        if [ ! -e "$D/ready" ]; then
            echo "Client nicht bereit (siehe drm_removal_check.txt)" >> "$D/rc.txt"
            wait "$HPID" 2>/dev/null
        else
            echo "nvdiag29 unbind" > /dev/kmsg; sync
            ( date +%s.%N > "$D/unbind-start"; echo "$BDF" > /sys/bus/pci/drivers/nvidia_rs/unbind
              echo "unbind rc=$?" >> "$D/rc.txt"; date +%s.%N > "$D/unbind-done" ) &
            for _ in $(seq 1 150); do [ -e "$D/unbind-done" ] && break; sleep 0.2; done
            if [ -e "$D/unbind-done" ]; then echo after-unbind > "$D/phase"; else echo timeout > "$D/phase"; fi
            sync
            wait "$HPID"; echo "drm_removal_check rc=$?" >> "$D/rc.txt"
            echo "nvdiag29 client closed" > /dev/kmsg
            for _ in $(seq 1 300); do [ -e "$D/unbind-done" ] && break; sleep 0.2; done
            [ -e "$D/unbind-done" ] && UNBIND_DONE=1
            if [ -e "$D/unbind-done" ]; then
                awk -v s="$(cat "$D/unbind-start")" '{ printf "unbind Dauer: %.2f s\n", $1 - s }' "$D/unbind-done" >> "$D/rc.txt"
                if [ -e "$D/closed" ] && [ "$(cat "$D/phase")" = after-unbind ]; then
                    echo "unbind fertig, während der Client offen war: ja" >> "$D/rc.txt"
                else
                    echo "unbind fertig, während der Client offen war: nein (erst nach dem Schließen)" >> "$D/rc.txt"
                fi
            else
                echo "unbind kehrt nicht zurück, auch nach dem Schließen des Clients" >> "$D/rc.txt"
            fi
        fi
        nv_health "nach unbind" >> "$D/health.txt"
        # 3. nothing holds the native modules any more
        if [ "$UNBIND_DONE" = 1 ] && [ -z "$(nv_stuck)" ]; then
            lsmod | grep -E '^(nvidia|drm)' > "$D/lsmod-after-unbind.txt"
            for m in nvidia_rs_drm nvidia_rs_modeset; do
                timeout 60 rmmod "$m"; echo "rmmod $m rc=$?" >> "$D/rc.txt"
            done
        fi
    fi
    echo "nvdiag29 end" > /dev/kmsg; sleep 1; kill "$DPID" 2>/dev/null; wait "$DPID" 2>/dev/null
    nv_health end >> "$D/health.txt"
    grep -E "nvidia_rs|nvidia-drm|nvidia_rs_drm|nvidia_rs_modeset|NVRM|Xid|BUG|WARNING|Oops|scanout DMA" \
        "$D/dmesg.txt" > "$D/dmesg-nvrs.txt"
    {
        echo "Treiber: $NV_DRV, Karte: ${CARD:-keine}"
        cat "$D/rc.txt"
        grep -E '^(CHECK|FAIL|RESULT)' "$D/drm_removal_check.txt" 2>/dev/null
        echo "WARN/BUG/Oops nach 'nvdiag29 start': $(sed -n '/nvdiag29 start/,$p' "$D/dmesg.txt" | grep -cE 'WARNING|BUG|Oops')"
        echo "behaltene Scanout-DMA-Mappings: $(grep -c 'keeping a scanout DMA mapping' "$D/dmesg.txt")"
        echo "taint: $(cat /proc/sys/kernel/tainted)"
    } > "$D/summary.txt" 2>&1
    if [ "$UNBIND_DONE" = 0 ] && [ -e "$D/unbind-start" ]; then
        # the unbind hangs in the kernel: its stack is the evidence, a normal reboot may hang on it
        sh "$NVR/tools/emergency_reboot.sh" --capture > "$D/capture.txt" 2>&1
        cp -r "$(ls -d "$NVR"/reports/emergency-* 2>/dev/null | tail -1)" "$D/" 2>/dev/null
        nv_pack 29
        cat "$D/summary.txt"
        echo "fertig: /home/gee/nvrs-diag29.tar.gz; unbind hängt, Neustart über sysrq"
        sh "$NVR/tools/emergency_reboot.sh" --confirm
    fi
    nv_pack 29
    cat "$D/summary.txt"
    echo "fertig: /home/gee/nvrs-diag29.tar.gz"
    grep -q '^RESULT PASS' "$D/drm_removal_check.txt" 2>/dev/null
    ;;

tty|reload)
    # tty CASE [hmm|hmmmig]: a console test (no desktop). Loads Stage 1 (with nv_hmm_args for "hmm", and
    # uvm_hmm_migration=1 as well for "hmmmig") and stops
    # sddm, checks the load, runs CASE, packs /home/gee/nvrs-diagCASE.tar.gz (on a failure with the kernel log), then
    # restarts the machine: after the archive is written, whether the test passed or failed.
    # reload CASE [hmm]: the same from a running nvdriver desktop, started detached (alias nvrNN), without a restart:
    # the reload ends the X session, sddm comes back with the login screen, the archive is written meanwhile. Only for
    # cases that need neither their own X nor a stopped sddm (12, 13, 24, 25).
    # CASE may be a list ("12 24"): one load, the cases in order, one archive per case plus
    # /home/gee/nvrs-ttyLIST.tar.gz with all of them and the console log, then one restart.
    KIND="$1"; LIST="${2:-}"; MODE="${3:-}"
    [ -n "$LIST" ] || { echo "Aufruf: nvdiag.sh tty|reload <Fall>|\"<Fall> <Fall>...\" [hmm]"; exit 2; }
    if [ "$KIND" = reload ]; then
        for N in $LIST; do
            case "$N" in 12|13|24|25|26|27|28) ;; *) echo "reload nur für die Fälle 12, 13, 24 bis 28"; exit 2 ;; esac
        done
    fi
    TAG=$(echo $LIST | tr ' ' '-')
    [ "$MODE" = compr ] && TAG="$TAG-compr"
    [ "$MODE" = hmmmig ] && TAG="$TAG-mig"   # keeps the run without migration of the same cases beside it
    # the name a case gives its results: 26 and 27 without migration write nvrs-diagNN-nomig, 41 with it 41-hmm
    arc() { case "$MODE:$1" in hmm:26|hmm:27) echo "$1-nomig" ;; hmm*:41) echo "$1-hmm" ;; compr:41) echo "$1-compr" ;; *) echo "$1" ;; esac; }
    L=/home/gee/nvrs-tty$TAG.log
    nv_detach "$L" "$@"
    exec > >(tee "$L") 2>&1
    FAILED=0
    fail() { echo "FEHLER: $*"; FAILED=1; }
    echo "== $KIND $LIST $MODE $(date)"
    git -C "$NVR" log -1 --format='repo HEAD %h %s'
    if [ -n "$(nv_stuck)" ]; then
        fail "Prozess im D-Zustand schon vor dem Laden"; nv_stuck
    else
        extra=""
        [ "$MODE" = hmm ] && extra="$(nv_hmm_args)"
        [ "$MODE" = hmmmig ] && extra="$(nv_hmm_args) uvm_hmm_migration=1"
        [ "$MODE" = r620 ] && extra="uvm_kchan=1 uvm_r620_faults=2"
        [ "$MODE" = compr ] && extra="ga10x_raw_compr=1"
        echo "== Stage 1 laden (NV_RS_EXTRA_ARGS='$extra')"
        if NV_RS_PCI_TARGET=0000:0d:00.0 NV_RS_ALLOW_UNSIGNED=1 NV_RS_EXTRA_ARGS="$extra" \
            timeout 600 bash "$NVR/tools/reload_stage1.sh"; then
            if [ "$KIND" = tty ]; then sv stop sddm; fi
            sleep 5
        else
            fail "reload_stage1.sh rc=$?"
        fi
    fi
    if [ "$FAILED" = 0 ]; then
        { [ -d /sys/module/nvidia_rs ] && [ -e /dev/nvidia-uvm ]; } || fail "nvidia_rs oder /dev/nvidia-uvm fehlt nach dem Laden"
        if [ "${MODE#hmm}" != "$MODE" ] && ! nv_hmm_on; then
            fail "Fehlerdienst für malloc()-Speicher ist nicht an ($(nv_hmm_args))"
        fi
        if [ "$MODE" = hmmmig ] && [ "$(cat /sys/module/nvidia_rs/parameters/uvm_hmm_migration 2>/dev/null)" != Y ]; then
            fail "uvm_hmm_migration ist nicht Y (Build ohne HMM H4?)"
        fi
        if [ "$MODE" = r620 ] && { [ "$(cat /sys/module/nvidia_rs/parameters/uvm_kchan 2>/dev/null)" != Y ] ||
            [ "$(cat /sys/module/nvidia_rs/parameters/uvm_r620_faults 2>/dev/null)" != 2 ]; }; then
            fail "uvm_kchan/uvm_r620_faults nicht gesetzt (Build ohne v3-7a?)"
        fi
        if [ "$MODE" = compr ] && [ "$(cat /sys/module/nvidia_rs/parameters/ga10x_raw_compr 2>/dev/null)" != Y ]; then
            fail "ga10x_raw_compr ist nicht Y (Build ohne Kompression?)"
        fi
        dmesg | grep -q "lost RPCs" && fail "GSP-RM hat beim Setup RPCs verloren (dmesg: lost RPCs)"
        echo "srcversion: $(cat /sys/module/nvidia_rs/srcversion 2>/dev/null)"
    fi
    LOADFAIL=$FAILED
    for N in $LIST; do
        D=/home/gee/nvrs-diag$(arc "$N")
        if [ "$LOADFAIL" = 0 ] && [ -z "$(nv_stuck)" ]; then
            echo "== Fall $N $(date +%T)"
            bash "$0" "$N"; rc=$?
            echo "Fall $N rc=$rc"
            [ "$rc" = 0 ] || fail "Fall $N rc=$rc"
        else
            echo "== Fall $N übersprungen (Laden gescheitert oder Prozess im D-Zustand)"
            rm -rf "$D"   # never pack the files of an earlier run under this run's name
        fi
        mkdir -p "$D"
        [ "$FAILED" = 0 ] || dmesg > "$D/dmesg-fehler.txt" 2>&1
    done
    echo "== Ergebnis: $([ "$FAILED" = 0 ] && echo OK || echo FEHLER), Archiv /home/gee/nvrs-tty$TAG.tar.gz"
    for N in $LIST; do
        cp "$L" "/home/gee/nvrs-diag$(arc "$N")/tty.log"
        nv_pack "$(arc "$N")"
    done
    ( cd /home/gee && tar czf "nvrs-tty$TAG.tar.gz" $(for N in $LIST; do echo "nvrs-diag$(arc "$N").tar.gz"; done) )
    chown gee: "/home/gee/nvrs-tty$TAG.tar.gz" "$L"
    sync
    if [ "$KIND" = tty ]; then
        nv_reboot
    elif [ -n "$(nv_stuck)" ]; then
        echo "Prozess im D-Zustand: nicht weiterarbeiten, Neustart über sudo sh $NVR/tools/emergency_reboot.sh --confirm"
        nv_stuck
    fi
    [ "$FAILED" = 0 ]
    ;;
rest|tempo|neu|punkte)
    # What the card runs of 2026-12-27 left open, in one go and with one restart at the end: HMM without migration, HMM
    # with migration and the advise captures (40), then the DRM removal (29), whose own archive is written last. A run
    # after which a task hangs in the driver ends the series. /home/gee/nvrs-rest.tar.gz has all of it; it is written
    # again after every run, so a restart in between keeps what was done.
    # tempo: only HMM without and with migration, for the time of the fault service (nvrs-tempo.tar.gz).
    # neu: what the current staging adds to HMM (policy on malloc() memory, migration in blocks): 24, 26, 27 and 40
    # without and with migration, and the compression reader (nvrs-neu.tar.gz). "neu stand": only the result so far.
    # punkte: what the staging of 2027-01 adds: 43 (RC watchdog, cgroup limits, I2C, UVM events) and the sleep with the
    # watchdog on (41), then compressed memory (44) and the sleep with it (41); nvrs-punkte.tar.gz, "punkte stand".
    case "$1:${2:-}" in neu:stand|punkte:stand) cat "/home/gee/nvrs-$1/ergebnis.txt"; exit ;; esac
    N=$1
    L=/home/gee/nvrs-$N.log
    nv_detach "$L" "$@"
    exec > >(tee "$L") 2>&1
    A=/home/gee/nvrs-$N.tar.gz; rm -f "$A"
    FILES=""
    lauf() { # lauf TAG FÄLLE [MODUS]
        local t="$1"; shift
        echo "=== $* $(date +%T)"
        rm -f "/home/gee/nvrs-tty$t.tar.gz"
        NVDIAG_KEEP=1 bash "$0" tty "$@"; echo "=== $* rc=$?"
        FILES="$FILES nvrs-tty$t.log"
        [ -f "/home/gee/nvrs-tty$t.tar.gz" ] && FILES="$FILES nvrs-tty$t.tar.gz"
        tar czf "$A" -C /home/gee $FILES "nvrs-$N.log"; chown gee: "$A" "$L"; sync
        [ -z "$(nv_stuck)" ] || { echo "Prozess im D-Zustand, Ende der Reihe"; nv_reboot; exit 1; }
    }
    if [ "$N" = neu ]; then
        E=/home/gee/nvrs-neu; rm -rf "$E"; mkdir -p "$E"; FILES=nvrs-neu
        ergebnis() { # what each run and each check of it said, from the logs so far
            {
                git -C "$NVR" log -1 --format='Stand: %h %s'
                echo "== Kompression"; cat "$E/kompression.txt" 2>/dev/null
                for f in 24-26-27-40 24-26-27-40-mig; do
                    echo "== $f"
                    if [ -f "$E/$f.fertig" ]; then
                        grep -E '^(Fall [0-9]+ rc=|FEHLER|FAIL|RESULT|(malloc|managed) .* rc=|== Ergebnis)' "/home/gee/nvrs-tty$f.log"
                    else
                        echo "nicht zu Ende gelaufen"
                    fi
                done
                echo "hochladen: $A"
            } > "$E/ergebnis.txt" 2>&1
            chown -R gee: "$E"
            tar czf "$A" -C /home/gee $FILES "nvrs-$N.log"; chown gee: "$A"; sync
        }
        ergebnis
        lauf 24-26-27-40 "24 26 27 40" hmm
        touch "$E/24-26-27-40.fertig"
        if [ "$(nv_driver)" = nvdriver ]; then   # the module is still loaded
            timeout -k 10 60 python3 -B "$NVW/compr_check.py" > "$E/kompression.txt" 2>&1
            echo "rc=$?" >> "$E/kompression.txt"
        fi
        ergebnis
        [ -z "$(nv_stuck)" ] || { echo "Prozess im D-Zustand, Ende der Reihe"; nv_reboot; exit 1; }
        lauf 24-26-27-40-mig "24 26 27 40" hmmmig
        touch "$E/24-26-27-40-mig.fertig"
        dmesg | grep 'uvm r620: fault poll' || echo "keine Zeile 'uvm r620: fault poll'"
        ergebnis; cat "$E/ergebnis.txt"
        nv_reboot
        exit
    fi
    if [ "$N" = punkte ]; then
        E=/home/gee/nvrs-punkte; rm -rf "$E"; mkdir -p "$E"; FILES=nvrs-punkte
        ergebnis() { # what each run and each check of it said, from the logs so far
            {
                git -C "$NVR" log -1 --format='Stand: %h %s'
                for f in 43-41-mig 44-41-compr; do
                    echo "== $f"
                    if [ -f "$E/$f.fertig" ]; then
                        grep -E '^(Fall [0-9]+ rc=|FEHLER|FAIL|OFFEN|RESULT|Ergebnis:|Wachhund|comptag|(probe|s3): |== Ergebnis)' "/home/gee/nvrs-tty$f.log"
                    else
                        echo "nicht zu Ende gelaufen"
                    fi
                done
                echo "hochladen: $A"
            } > "$E/ergebnis.txt" 2>&1
            chown -R gee: "$E"
            tar czf "$A" -C /home/gee $FILES "nvrs-$N.log"; chown gee: "$A"; sync
        }
        ergebnis
        export NV_WACHHUND=1
        lauf 43-41-mig "43 41" hmmmig
        unset NV_WACHHUND
        touch "$E/43-41-mig.fertig"; ergebnis
        lauf 44-41-compr "44 41" compr
        touch "$E/44-41-compr.fertig"; ergebnis
        cat "$E/ergebnis.txt"
        nv_reboot
        exit
    fi
    lauf 24-26-27 "24 26 27" hmm
    if [ "$N" = tempo ]; then
        lauf 24-26-27-mig "24 26 27" hmmmig
        # the fault worker's counts, noted when the module's last fault buffer goes (at the second load)
        dmesg | grep 'uvm r620: fault poll' || echo "keine Zeile 'uvm r620: fault poll'"
        tar czf "$A" -C /home/gee $FILES "nvrs-$N.log"; chown gee: "$A"; sync
    else
        lauf 24-26-27-40-mig "24 26 27 40" hmmmig
        lauf 29 29
    fi
    echo "=== fertig: $A"
    nv_reboot
    ;;
30)
    # Benchmark nvdriver vs. Stock (wip/nvrs-perf.py): N Läufe (Vorgabe 3) mit Taktaufzeichnung (1 s), nvidia-smi -q
    # vor und nach den Läufen, CE-Probe (wip/nvrs-ce-probe.py) vor und nach den Läufen, Kernel-Log. Unter nvdriver oder
    # Stock, kein Neuladen, kein Neustart. "desk" (Vorgabe): im Desktop-Terminal. "tty": auf der Konsole, beendet sddm
    # vor den Läufen und startet es danach wieder. Archiv nvrs-diag30-<treiber>-<desk|tty>.tar.gz; liegt das Gegenstück
    # des anderen Treibers schon vor, auch ein Vergleichsreport (report.html) im Archiv.
    nv_preflight any
    MODE=${2:-desk}; RUNS=${3:-3}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    case "$RUNS" in ''|*[!0-9]*) echo "Läufe: eine Zahl"; exit 1 ;; esac
    nv_bench_begin 30 "$MODE"
    timeout 20 nvidia-smi -q -d POWER,CLOCK,PERFORMANCE > "$D/smi-q-vorher.txt" 2>&1
    sudo -u gee timeout 20 python3 "$NVW/nvrs-ce-probe.py" > "$D/ce-vorher.json" 2> "$D/ce-vorher.err"
    timeout $((RUNS * 600 + 120)) nvidia-smi --query-gpu=timestamp,pstate,clocks.gr,clocks.sm,clocks.mem,power.draw,power.limit,enforced.power.limit,temperature.gpu,clocks_throttle_reasons.active --format=csv -l 1 > "$D/clocks.csv" 2>&1 &
    SMI=$!
    for i in $(seq "$RUNS"); do
        echo "== Lauf $i/$RUNS $(date +%T)"
        sudo -u gee env LD_LIBRARY_PATH="$CU12" timeout 600 "$PY" "$NVW/nvrs-perf.py" "$NVR" --report /dev/null >> "$D/perf.jsonl" 2>> "$D/perf.err"
        rc=$?; echo "Lauf $i rc=$rc" >> "$D/rc.txt"
        if [ "$rc" -ne 0 ]; then echo "Lauf $i rc=$rc, Abbruch der Läufe"; break; fi
    done
    kill "$SMI" 2>/dev/null; wait "$SMI" 2>/dev/null
    timeout 20 nvidia-smi -q -d POWER,CLOCK,PERFORMANCE > "$D/smi-q-nachher.txt" 2>&1
    sudo -u gee timeout 20 python3 "$NVW/nvrs-ce-probe.py" > "$D/ce-nachher.json" 2> "$D/ce-nachher.err"
    nv_bench_end "$MODE"
    O=/home/gee/nvrs-diag30-$OTHER-$MODE/perf.jsonl
    if [ -s "$D/perf.jsonl" ] && [ -s "$O" ]; then
        if [ "$DRV" = stock ]; then NVJ=$O; STJ=$D/perf.jsonl; else NVJ=$D/perf.jsonl; STJ=$O; fi
        python3 -I "$NVW/nvrs-perf.py" --compare "$NVJ" --stock "$STJ" --report "$D/report.html" >> "$D/perf.err" 2>&1
        cp "$STJ" "$D/perf-stock.jsonl"; cp "$NVJ" "$D/perf-nvdriver.jsonl"
    fi
    nv_pack "$N"
    echo "fertig: $(wc -l < "$D/perf.jsonl" 2>/dev/null || echo 0) Läufe; Archiv /home/gee/nvrs-diag$N.tar.gz"
    if [ -f "$D/report.html" ]; then echo "Vergleich: $D/report.html"; fi
    ;;
31)
    # Welche GPU-Kernels cuBLAS/PyTorch für FP16 GEMM, FP32 GEMM und Transformer fwd+bwd wählen und wie lange jeder
    # läuft (wip/nvrs-kprof.py, torch.profiler; dieselben Formen wie nvrs-perf), mit cuBLAS-Log der gewählten
    # Konfiguration. Unter nvdriver oder Stock, kein Neuladen, kein Neustart; "desk" (Vorgabe) oder "tty" wie Fall 30.
    # Archiv nvrs-diag31-<treiber>-<desk|tty>.tar.gz; liegt das Gegenstück vor, auch der Vergleich (vergleich.md).
    nv_preflight any
    MODE=${2:-desk}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    nv_bench_begin 31 "$MODE"
    sudo -u gee env LD_LIBRARY_PATH="$CU12" CUBLAS_LOGINFO_DBG=1 CUBLAS_LOGDEST_DBG="$D/cublas.log" \
        CUBLASLT_LOG_LEVEL=2 CUBLASLT_LOG_FILE="$D/cublaslt.log" \
        timeout 600 "$PY" "$NVW/nvrs-kprof.py" "$D/prof" > "$D/kprof.out" 2> "$D/kprof.err"
    echo "kprof rc=$?" > "$D/rc.txt"
    nv_bench_end "$MODE"
    O=/home/gee/nvrs-diag31-$OTHER-$MODE/prof/kprof.json
    if [ -s "$D/prof/kprof.json" ] && [ -s "$O" ]; then
        if [ "$DRV" = stock ]; then SJ=$D/prof/kprof.json; NJ=$O; else SJ=$O; NJ=$D/prof/kprof.json; fi
        python3 -I "$NVW/nvrs-kprof.py" --compare "$SJ" "$NJ" > "$D/vergleich.md" 2>&1
        cp "$O" "$D/kprof-$OTHER.json"
    fi
    nv_pack "$N"
    cat "$D/kprof.out" "$D/rc.txt"
    echo "Archiv /home/gee/nvrs-diag$N.tar.gz"
    if [ -f "$D/vergleich.md" ]; then echo "Vergleich: $D/vergleich.md"; fi
    ;;
32)
    # Anhaltende Last (wip/nvrs-sustain.py): FP16-GEMM mit Tensor-Cores und zur Kontrolle FP32-GEMM ohne, je 15 s,
    # Durchsatz je ~100 ms; nvidia-smi tastet alle 100 ms Takt, Leistung, Temperatur und Drosselgründe ab. Klärt, ob
    # nvdriver bei gleichem Takt weniger leistet oder kurz drosselt. Unter nvdriver oder Stock, kein Neuladen, kein
    # Neustart; "desk" (Vorgabe) oder "tty" wie Fall 30. Archiv nvrs-diag32-<treiber>-<desk|tty>.tar.gz; liegt das
    # Gegenstück vor, auch der Vergleich (vergleich.md).
    nv_preflight any
    MODE=${2:-desk}; SECS=${3:-15}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    case "$SECS" in ''|*[!0-9]*) echo "Sekunden: eine Zahl"; exit 1 ;; esac
    nv_bench_begin 32 "$MODE"
    timeout 20 nvidia-smi -q -d POWER,CLOCK,PERFORMANCE > "$D/smi-q-vorher.txt" 2>&1
    timeout $((SECS * 2 + 120)) nvidia-smi --query-gpu=timestamp,pstate,clocks.gr,clocks.sm,clocks.mem,power.draw,power.limit,enforced.power.limit,temperature.gpu,clocks_throttle_reasons.active --format=csv -lms 100 > "$D/clocks.csv" 2>&1 &
    SMI=$!
    sleep 2
    sudo -u gee env LD_LIBRARY_PATH="$CU12" timeout $((SECS * 2 + 100)) "$PY" "$NVW/nvrs-sustain.py" run "$D" "$SECS" > "$D/sustain.out" 2> "$D/sustain.err"
    echo "sustain rc=$?" > "$D/rc.txt"
    sleep 2
    kill "$SMI" 2>/dev/null; wait "$SMI" 2>/dev/null
    timeout 20 nvidia-smi -q -d POWER,CLOCK,PERFORMANCE > "$D/smi-q-nachher.txt" 2>&1
    nv_bench_end "$MODE"
    [ -s "$D/sustain.json" ] && python3 -I "$NVW/nvrs-sustain.py" summary "$D" > "$D/summary.out" 2>&1
    O=/home/gee/nvrs-diag32-$OTHER-$MODE
    if [ -s "$D/summary.json" ] && [ -s "$O/summary.json" ]; then
        if [ "$DRV" = stock ]; then SD=$D; ND=$O; else SD=$O; ND=$D; fi
        python3 -I "$NVW/nvrs-sustain.py" --compare "$SD" "$ND" > "$D/vergleich.md" 2>&1
        cp "$O/summary.json" "$D/summary-$OTHER.json"
    fi
    nv_pack "$N"
    cat "$D/sustain.out" "$D/rc.txt"
    echo "Archiv /home/gee/nvrs-diag$N.tar.gz"
    if [ -f "$D/vergleich.md" ]; then cat "$D/vergleich.md"; fi
    ;;
33)
    # Seitengröße/TLB als Ursache der Tensor-Core-Lücke (wip/nvrs-tlb.py): FP16-GEMM n x n für n = 1024..16384 und
    # zufällige 4-Byte-Zugriffe in Bereichen von 8 MiB bis 8 GiB einer Allokation. Unter nvdriver oder Stock, kein
    # Neuladen, kein Neustart; "desk" (Vorgabe) oder "tty" wie Fall 30. Archiv nvrs-diag33-<treiber>-<desk|tty>.tar.gz;
    # liegt das Gegenstück vor, auch der Vergleich (vergleich.md).
    nv_preflight any
    MODE=${2:-desk}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    nv_bench_begin 33 "$MODE"
    sudo -u gee env LD_LIBRARY_PATH="$CU12" timeout 600 "$PY" "$NVW/nvrs-tlb.py" "$D" > "$D/tlb.out" 2> "$D/tlb.err"
    echo "tlb rc=$?" > "$D/rc.txt"
    nv_bench_end "$MODE"
    O=/home/gee/nvrs-diag33-$OTHER-$MODE/tlb.json
    if [ -s "$D/tlb.json" ] && [ -s "$O" ]; then
        if [ "$DRV" = stock ]; then SJ=$D/tlb.json; NJ=$O; else SJ=$O; NJ=$D/tlb.json; fi
        python3 -I "$NVW/nvrs-tlb.py" --compare "$SJ" "$NJ" > "$D/vergleich.md" 2>&1
        cp "$O" "$D/tlb-$OTHER.json"
    fi
    nv_pack "33-$DRV-$MODE"
    cat "$D/rc.txt"
    echo "Archiv /home/gee/nvrs-diag33-$DRV-$MODE.tar.gz"
    if [ -f "$D/vergleich.md" ]; then cat "$D/vergleich.md"; fi
    ;;
34)
    # Tatsächlicher SM-Takt im Kernel (wip/nvrs-smclk.py, NVRTC-Probe: clock64 gegen %globaltimer) im Leerlauf, unter
    # FP16-Tensor-Last und unter FP32-Last (je 10 s), neben dem von nvidia-smi alle 100 ms gemeldeten Takt. Klärt, ob
    # unter nvdriver unsichtbar gedrosselt wird oder die Tensor-Arbeit selbst begrenzt ist. Unter nvdriver oder Stock,
    # kein Neuladen, kein Neustart; "desk" (Vorgabe) oder "tty" wie Fall 30. Archiv nvrs-diag34-<treiber>-<desk|tty>.tar.gz;
    # liegt das Gegenstück vor, auch der Vergleich (vergleich.md).
    nv_preflight any
    MODE=${2:-desk}; SECS=${3:-10}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    case "$SECS" in ''|*[!0-9]*) echo "Sekunden: eine Zahl"; exit 1 ;; esac
    nv_bench_begin 34 "$MODE"
    timeout $((SECS * 2 + 120)) nvidia-smi --query-gpu=timestamp,pstate,clocks.gr,clocks.sm,clocks.mem,power.draw,power.limit,enforced.power.limit,temperature.gpu,clocks_throttle_reasons.active --format=csv -lms 100 > "$D/clocks.csv" 2>&1 &
    SMI=$!
    sleep 2
    sudo -u gee env LD_LIBRARY_PATH="$CU12" timeout $((SECS * 2 + 100)) "$PY" "$NVW/nvrs-smclk.py" run "$D" "$SECS" > "$D/smclk.out" 2> "$D/smclk.err"
    echo "smclk rc=$?" > "$D/rc.txt"
    sleep 2
    kill "$SMI" 2>/dev/null; wait "$SMI" 2>/dev/null
    nv_bench_end "$MODE"
    [ -s "$D/smclk.json" ] && python3 -I "$NVW/nvrs-smclk.py" summary "$D" > "$D/summary.out" 2>&1
    O=/home/gee/nvrs-diag34-$OTHER-$MODE
    if [ -s "$D/summary.json" ] && [ -s "$O/summary.json" ]; then
        if [ "$DRV" = stock ]; then SD=$D; ND=$O; else SD=$O; ND=$D; fi
        python3 -I "$NVW/nvrs-smclk.py" --compare "$SD" "$ND" > "$D/vergleich.md" 2>&1
        cp "$O/summary.json" "$D/summary-$OTHER.json"
    fi
    nv_pack "$N"
    cat "$D/smclk.out" "$D/rc.txt"
    echo "Archiv /home/gee/nvrs-diag$N.tar.gz"
    if [ -f "$D/vergleich.md" ]; then cat "$D/vergleich.md"; fi
    ;;
35)
    # Tensor-Core-Durchsatz je Präzision (wip/nvrs-prec.py): FP16 mit FP16- bzw. FP32-Reduktion, BF16, TF32, FP32,
    # INT8, FP8, je n = 4096 und 8192. These: die ~160-TFLOPS-Grenze unter nvdriver ist die halbe Rate (FP32-Akkumulation)
    # von GeForce Ada. Unter nvdriver oder Stock, kein Neuladen, kein Neustart; "desk" (Vorgabe) oder "tty" wie Fall 30.
    nv_preflight any
    MODE=${2:-desk}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    nv_bench_begin 35 "$MODE"
    sudo -u gee env LD_LIBRARY_PATH="$CU12" timeout 600 "$PY" "$NVW/nvrs-prec.py" "$D" > "$D/prec.out" 2> "$D/prec.err"
    echo "prec rc=$?" > "$D/rc.txt"
    nv_bench_end "$MODE"
    O=/home/gee/nvrs-diag35-$OTHER-$MODE/prec.json
    if [ -s "$D/prec.json" ] && [ -s "$O" ]; then
        if [ "$DRV" = stock ]; then SJ=$D/prec.json; NJ=$O; else SJ=$O; NJ=$D/prec.json; fi
        python3 -I "$NVW/nvrs-prec.py" --compare "$SJ" "$NJ" > "$D/vergleich.md" 2>&1
        cp "$O" "$D/prec-$OTHER.json"
    fi
    nv_pack "$N"
    cat "$D/prec.out" "$D/rc.txt"
    echo "Archiv /home/gee/nvrs-diag$N.tar.gz"
    if [ -f "$D/vergleich.md" ]; then cat "$D/vergleich.md"; fi
    ;;
36)
    # Alle Leistungs-Thesentests in einem Durchgang: 37 (ioctl-Mitschnitt), 34 (SM-Takt im Kernel), 35 (Präzisionen), 33 (GEMM-Größen, TLB),
    # 31 (Kernel-Profil), 32 (anhaltende Last), 30 (nvrs-perf, 3 Läufe), mit 20 s Abkühlpause dazwischen. Einmal je
    # Treiber; im zweiten Durchgang enthält jedes Teilergebnis den Vergleich, gesammelt in zusammenfassung.md.
    # Unter nvdriver oder Stock, kein Neuladen, kein Neustart; "desk" (Vorgabe) oder "tty" (sddm wird einmal beendet
    # und am Ende wieder gestartet). Archiv nvrs-diag36-<treiber>-<desk|tty>.tar.gz mit allen Teilergebnissen.
    nv_preflight any
    MODE=${2:-desk}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    [ "$MODE" = tty ] && nv_need_console
    DRV=$NV_DRV; [ "$DRV" = stock ] || DRV=nvdriver
    B=/home/gee/nvrs-diag36-$DRV-$MODE; rm -rf "$B"; mkdir -p "$B"; chown gee: "$B"
    if [ "$MODE" = tty ]; then sv stop sddm; sleep 5; fi
    for c in 37 34 35 33 31 32 30; do
        echo "== Fall $c $(date +%T)" | tee -a "$B/ablauf.txt"
        NV_BUNDLE=1 bash "$0" "$c" "$MODE" >> "$B/ablauf.txt" 2>&1
        echo "Fall $c rc=$?" >> "$B/rc.txt"
        cp -r "/home/gee/nvrs-diag$c-$DRV-$MODE" "$B/" 2>/dev/null
        [ -n "$(nv_stuck)" ] && { echo "Prozess im D-Zustand, Abbruch"; nv_stuck; break; }
        [ "$c" = 30 ] || sleep 20
    done
    if [ "$MODE" = tty ]; then sv start sddm; fi
    {
        echo "# Leistungs-Thesentests, $DRV, $MODE, $(date '+%F %T')"
        cat "$B/rc.txt"
        for c in 37 34 35 33 31 32; do
            f=$B/nvrs-diag$c-$DRV-$MODE/vergleich.md
            echo; echo "# Fall $c"
            if [ -s "$f" ]; then cat "$f"; else echo "(kein Vergleich: das Gegenstück des anderen Treibers fehlt noch)"; fi
        done
        echo; echo "# Fall 30"
        [ -s "$B/nvrs-diag30-$DRV-$MODE/report.html" ] && echo "Report: nvrs-diag30-$DRV-$MODE/report.html" \
            || echo "(kein Vergleich: das Gegenstück des anderen Treibers fehlt noch)"
    } > "$B/zusammenfassung.md"
    nv_pack "36-$DRV-$MODE"
    cat "$B/rc.txt"
    echo "Archiv /home/gee/nvrs-diag36-$DRV-$MODE.tar.gz"
    ;;
37)
    # Welche RM-Controls, Allokationen und UVM-ioctls CUDA beim Präzisionstest (wip/nvrs-prec.py) schickt und mit welchem
    # Status sie zurückkommen, unter nvdriver und Stock (tools/ioctl_capture: LD_PRELOAD-Mitschnitt nur im Userspace,
    # liest nur, kein Kernel-Tracing). Gesucht ist eine Einstellung, die CUDA anfragt und nvdriver anders beantwortet.
    # Der Rohmitschnitt (enthält Kennungen der Maschine) bleibt lokal in /home/gee/nvrs-capture37/; ins Archiv kommen
    # nur die handle-freie Schrittfolge, die Control-Tabelle und der Status-Vergleich. Unter nvdriver oder Stock;
    # "desk" (Vorgabe) oder "tty" wie Fall 30. Archiv nvrs-diag37-<treiber>-<desk|tty>.tar.gz.
    C=/home/gee/nvrs-capture37; RD=$NVR/tools/ioctl_capture
    if [ "${2:-}" = vergleich ]; then
        # Without the GPU: compares the two local raw captures again, with the payloads. The text report names each
        # step whose returned parameters differ (command, size), without bytes; the byte offsets stay local.
        V=/home/gee/nvrs-diag37-vergleich; rm -rf "$V"; mkdir -p "$V"; chown gee: "$V"
        for d in stock nvdriver; do
            [ -s "$C/$d/prec.jsonl" ] || { echo "kein Mitschnitt $C/$d/prec.jsonl: erst nvd37 unter $d"; exit 1; }
        done
        python3 -I "$RD/replay_diff.py" diff "$C/stock/prec.jsonl" prec "$C/nvdriver/prec.jsonl" --gold-raw \
            --diff-payload --limit 1000 --json-report "$C/payload-report.json" > "$V/payload-vergleich.txt" 2>&1
        chown gee: "$C/payload-report.json" 2>/dev/null; chmod 600 "$C/payload-report.json" 2>/dev/null
        python3 -I "$NVW/nvrs-capdecode.py" "$C/stock/prec.jsonl" "$C/nvdriver/prec.jsonl" > "$V/decode.md" 2>&1
        nv_pack 37-vergleich
        cat "$V/decode.md"
        cat "$V/payload-vergleich.txt"
        echo "Archiv /home/gee/nvrs-diag37-vergleich.tar.gz (Byte-Stellen lokal: $C/payload-report.json)"
        exit 0
    fi
    nv_preflight any
    MODE=${2:-desk}
    case "$MODE" in desk|tty) ;; *) echo "Modus: desk oder tty"; exit 1 ;; esac
    nv_bench_begin 37 "$MODE"
     mkdir -p "$C/$DRV" "$C/build"; chmod 700 "$C"; chown -R gee: "$C"
    sudo -u gee gcc -shared -fPIC -O1 -pthread -o "$C/build/nv_ioctl_capture.so" "$RD/nv_ioctl_capture.c" -ldl > "$D/build.txt" 2>&1
    echo "build rc=$?" > "$D/rc.txt"
    rm -f "$C/$DRV/prec.jsonl"
    sudo -u gee env LD_LIBRARY_PATH="$CU12" NV_CAPTURE_OUT="$C/$DRV/prec.jsonl" LD_PRELOAD="$C/build/nv_ioctl_capture.so" \
        timeout 600 "$PY" "$NVW/nvrs-prec.py" "$D/prec" > "$D/prec.out" 2> "$D/prec.err"
    echo "capture rc=$?" >> "$D/rc.txt"
    nv_bench_end "$MODE"
    if [ -s "$C/$DRV/prec.jsonl" ]; then
        chmod 600 "$C/$DRV/prec.jsonl"
        python3 -I "$RD/replay_diff.py" golden "$C/$DRV/prec.jsonl" -o "$D/steps.json" --driver "$DRV" > "$D/steps.out" 2>&1
        python3 -I "$RD/replay_diff.py" controls "$D/steps.json" > "$D/controls.tsv" 2>&1
    fi
    O=/home/gee/nvrs-diag37-$OTHER-$MODE
    if [ -s "$D/steps.json" ] && [ -s "$O/steps.json" ]; then
        if [ "$DRV" = stock ]; then SG=$D/steps.json; NR=$C/nvdriver/prec.jsonl; SC=$D/controls.tsv; NC=$O/controls.tsv
        else SG=$O/steps.json; NR=$C/$DRV/prec.jsonl; SC=$O/controls.tsv; NC=$D/controls.tsv; fi
        {
            echo "## Schrittfolge Stock gegen nvdriver (Status, ohne Nutzdaten)"
            python3 -I "$RD/replay_diff.py" diff "$SG" prec "$NR" --limit 200 2>&1
            echo; echo "## Control-Tabelle (Befehl, Größe, Status, Anzahl): Stock -> nvdriver"
            diff "$SC" "$NC"
        } > "$D/vergleich.md"
        cp "$O/controls.tsv" "$D/controls-$OTHER.tsv"
    fi
    nv_pack "$N"
    cat "$D/rc.txt"
    echo "Archiv /home/gee/nvrs-diag$N.tar.gz"
    if [ -f "$D/vergleich.md" ]; then head -60 "$D/vergleich.md"; echo "Mit Nutzdaten, ohne GPU: nvd37v"; fi
    ;;
38)
    # Was nvidia_rs CUDA über die Grafik-Engine meldet (wip/nvrs-ce-probe.py: GR_GET_INFO_V2 mit allen Indizes, darunter
    # TENSOR_CORE_COUNT, GR_GET_CAPS_V2, dazu die Copy-Engines), gegen Stock. Liest nur, Sekunden; kein Neuladen, kein
    # Neustart. Archiv nvrs-diag38-<treiber>.tar.gz; liegt das Gegenstück vor, auch der Vergleich (vergleich.md).
    nv_preflight any
    DRV=$NV_DRV; [ "$DRV" = stock ] || DRV=nvdriver
    OTHER=stock; [ "$DRV" = stock ] && OTHER=nvdriver
    D=/home/gee/nvrs-diag38-$DRV; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    sudo -u gee timeout 20 python3 "$NVW/nvrs-ce-probe.py" > "$D/probe.json" 2> "$D/probe.err"
    echo "probe rc=$?" > "$D/rc.txt"
    O=/home/gee/nvrs-diag38-$OTHER/probe.json
    if [ -s "$D/probe.json" ] && [ -s "$O" ]; then
        if [ "$DRV" = stock ]; then SJ=$D/probe.json; NJ=$O; else SJ=$O; NJ=$D/probe.json; fi
        python3 -I "$NVW/nvrs-ce-probe.py" --compare "$SJ" "$NJ" > "$D/vergleich.md" 2>&1
        cp "$O" "$D/probe-$OTHER.json"
    fi
    nv_pack "38-$DRV"
    cat "$D/rc.txt"
    echo "Archiv /home/gee/nvrs-diag38-$DRV.tar.gz"
    if [ -f "$D/vergleich.md" ]; then cat "$D/vergleich.md"; fi
    ;;
39)
    # Was CUDA außerhalb der ioctls liest (Attribut 113, MIG-Monitor-Allokation 0xc640): /proc/driver/nvidia/params,
    # dazu die RM-Probe mit den Kontextpuffer-Eigenschaften (GR_GET_CTX_BUFFER_SIZE),
    # die Capability-Dateien und -Knoten (nvidia-caps, Major-Nummern), und welche /proc/driver/nvidia- und
    # /dev/nvidia*-Dateien ein CUDA-Start öffnet, mit Ergebnis (strace, nur openat/open/access/stat). Liest nur,
    # Sekunden. Archiv nvrs-diag39-<treiber>.tar.gz; liegt das Gegenstück vor, auch der Vergleich (vergleich.md).
    nv_preflight any
    DRV=$NV_DRV; [ "$DRV" = stock ] || DRV=nvdriver
    OTHER=stock; [ "$DRV" = stock ] && OTHER=nvdriver
    D=/home/gee/nvrs-diag39-$DRV; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    P=/home/gee/nvdriver-baseline/nvrs-ada; PY=$P/venv-cu128/bin/python
    CU12=$(ls -d $P/cu12libs/nvidia/*/lib 2>/dev/null | paste -sd: -)
    cat /proc/driver/nvidia/params > "$D/params.txt" 2>&1
    sudo -u gee timeout 20 python3 "$NVW/nvrs-ce-probe.py" > "$D/probe.json" 2> "$D/probe.err"
    {
        echo "== /proc/driver/nvidia/capabilities"; find /proc/driver/nvidia/capabilities -type f 2>&1 | sort
        for f in $(find /proc/driver/nvidia/capabilities -type f 2>/dev/null | sort); do echo "-- $f"; cat "$f"; done
        echo "== /proc/driver/nvidia-caps"; for f in /proc/driver/nvidia-caps/*; do echo "-- $f"; cat "$f"; done 2>&1
        echo "== /proc/devices"; grep -E 'nvidia' /proc/devices
        echo "== /dev/nvidia-caps"; ls -l /dev/nvidia-caps 2>&1
        echo "== /dev/nvidia*"; ls -l /dev/nvidia* 2>&1 | grep -v '^total'
    } > "$D/caps.txt" 2>&1
    sudo -u gee env LD_LIBRARY_PATH="$CU12" timeout 120 strace -f -e trace=openat,open,access,faccessat,faccessat2,stat,newfstatat,statx \
        -o "$D/strace.raw" "$PY" -c "import torch; torch.zeros(1, device='cuda'); torch.cuda.synchronize(); print(torch.cuda.get_device_properties(0).name)" \
        > "$D/cuda.out" 2>&1
    echo "strace rc=$?" > "$D/rc.txt"
    grep -E '"/(proc/driver/nvidia|dev/nvidia|sys/module/nvidia)' "$D/strace.raw" | sed -E 's/^[0-9]+ +//; s/0x[0-9a-f]{6,}/<addr>/g' \
        | sort | uniq -c | sort -k2 > "$D/opens.txt"
    rm -f "$D/strace.raw"
    O=/home/gee/nvrs-diag39-$OTHER
    if [ -s "$D/opens.txt" ] && [ -s "$O/opens.txt" ]; then
        if [ "$DRV" = stock ]; then SD=$D; ND=$O; else SD=$O; ND=$D; fi
        {
            echo "## /proc/driver/nvidia/params: Stock -> nvdriver"; diff "$SD/params.txt" "$ND/params.txt"
            echo; echo "## Capabilities und Knoten: Stock -> nvdriver"; diff "$SD/caps.txt" "$ND/caps.txt"
            echo; echo "## Datei-Zugriffe beim CUDA-Start (Anzahl, Aufruf, Ergebnis): Stock -> nvdriver"
            diff "$SD/opens.txt" "$ND/opens.txt"
            echo; echo "## RM-Probe (GR-Info, Copy-Engines, Kontextpuffer-Eigenschaften): nur Abweichungen, dann die Tabelle"
            python3 -I "$NVW/nvrs-ce-probe.py" --compare "$SD/probe.json" "$ND/probe.json"
        } > "$D/vergleich.md"
        cp "$O/params.txt" "$D/params-$OTHER.txt"; cp "$O/caps.txt" "$D/caps-$OTHER.txt"; cp "$O/opens.txt" "$D/opens-$OTHER.txt"
    fi
    nv_pack "39-$DRV"
    cat "$D/rc.txt" "$D/cuda.out"
    echo "Archiv /home/gee/nvrs-diag39-$DRV.tar.gz"
    if [ -f "$D/vergleich.md" ]; then cat "$D/vergleich.md"; fi
    ;;
40)
    # E15: Advise und Prefetch auf malloc()- und managed Speicher, vier ioctl-Captures (Stock-Gegenstück: captures/e15-*).
    # Der Test kommt aus wip-tools (--memory, --mode advise-only); ein scheiterndes Advise steht im Ergebnis, statt den
    # Lauf zu beenden. nvrs-diag40[-stock].
    nv_preflight any
    D=/home/gee/nvrs-diag40$NV_SFX; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    nv_health before > "$D/health.txt"
    git -C "$NVR" show origin/wip-tools:tools/uvm_prefetch_advise_test.c | cc -O2 -Wall -Wextra -I "$NVR/tools" -x c - -ldl \
        -o "$D/advise-test" || { echo "advise-test baut nicht"; exit 1; }
    echo "nvdiag40 start" > /dev/kmsg
    BAD=0
    for m in malloc managed; do
        for k in full advise-only; do
            [ -z "$(nv_stuck)" ] || { echo "Prozess im D-Zustand, Abbruch" >> "$D/rc.txt"; BAD=1; break 2; }
            NV_CAPTURE_ROOT="$D/captures" sh "$NVR/tools/ioctl_capture/capture_stock.sh" run "rs-e15-$m-$k" -- \
                "$D/advise-test" 0000:0d:00.0 --memory "$m" --mode "$k"
            rc=$?; echo "$m $k rc=$rc" >> "$D/rc.txt"; [ "$rc" = 0 ] || BAD=1
        done
    done
    echo "nvdiag40 end" > /dev/kmsg
    nv_health after >> "$D/health.txt"
    dmesg > "$D/dmesg.txt"; rm -f "$D/advise-test"
    nv_pack "40$NV_SFX"
    cat "$D/rc.txt" "$D"/captures/*.stdout
    echo "fertig: /home/gee/nvrs-diag40$NV_SFX.tar.gz"
    [ "$BAD" = 0 ]
    ;;
41|42)
    # Suspend to RAM with a CUDA program that goes on afterwards (sleep_survive_check.py), on AD10x with GSP-RM 615.
    # 41: without a desktop, sleep_save_vram=1. Loaded with hmmmig the program also uses memory of mmap() on the GPU
    # (results nvrs-diag41-hmm), loaded with compr compressed video memory (nvrs-diag41-compr). With NV_WACHHUND=1
    # another program keeps the RC watchdog enabled meanwhile. 42: with the X server of the login screen, which it starts, and glxgears beside the CUDA
    # program, sleep_save_vram=2. First the kernel's own rehearsal, if it has one (/sys/power/pm_test = devices): every
    # device suspends and resumes, but the machine stays on. Only when everything survived that, 20 s of real suspend to
    # RAM, where the GPU loses its power. After each a new CUDA program. Needs about 12 GiB of free system memory.
    # Screen dark for 3 minutes: the resume hung, restart with the reset button. All of them in order: "s3".
    FALL=$1
    nv_preflight
    PARAM=/sys/module/nvidia_rs/parameters/sleep_save_vram
    [ -w "$PARAM" ] || { echo "nvidia_rs ohne sleep_save_vram"; exit 1; }
    command -v rtcwake >/dev/null || { echo "rtcwake fehlt (util-linux)"; exit 1; }
    N=$FALL; WERT=1; ART=()
    if [ "$FALL" = 42 ]; then WERT=2; elif nv_hmm_on; then N=41-hmm; ART=(hmm)
    elif [ "$(cat /sys/module/nvidia_rs/parameters/ga10x_raw_compr 2>/dev/null)" = Y ]; then N=41-compr; ART=(compr); fi
    D=/home/gee/nvrs-diag$N; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    nv_health before > "$D/health.txt"
    dmesg -w > "$D/dmesg.txt" 2>&1 & DPID=$!
    # what a crash leaves on the disk: the kernel log up to a second before
    while sleep 1; do sync "$D/dmesg.txt" "$D"/*.txt 2>/dev/null; done & SPID=$!
    CHECK=$(nv_helper sleep_survive_check.py); BAD=0
    XPID=""; XD=(); GPID=""
    x_start() { # sddm, its X server's display and authority file, glxgears
        local a s
        sv start sddm >> "$D/rc.txt" 2>&1
        for _ in $(seq 1 30); do
            sleep 2
            XPID=$(pgrep -o Xorg) || continue
            a=$(tr '\0' '\n' < "/proc/$XPID/cmdline" | grep -A1 -x -- -auth | tail -n 1)
            for s in /tmp/.X11-unix/X*; do
                XD=(env "DISPLAY=:${s##*/X}" "XAUTHORITY=$a")
                timeout 20 "${XD[@]}" glxinfo -B > "$D/glxinfo-vorher.txt" 2>&1 && break 2
            done
            XPID=""
        done
        [ -n "$XPID" ] || { echo "kein X-Server von sddm nach 60 s" >> "$D/rc.txt"; return 1; }
        sleep 8   # the login screen draws
        "${XD[@]}" glxgears > "$D/glxgears.txt" 2>&1 & GPID=$!
        sleep 6
        "${XD[@]}" bash -c "$(declare -f nv_xrandr); nv_xrandr" > "$D/xrandr-vorher.txt" 2>&1
        echo "Xorg $XPID, glxgears $GPID" >> "$D/rc.txt"
    }
    x_check() { # x_check NAME: the same X server and glxgears live, and a new GL program works
        local rc=0 vor
        kill -0 "$XPID" 2>/dev/null || { echo "$1: Xorg ist weg" >> "$D/rc.txt"; rc=1; }
        vor=$(grep -c FPS "$D/glxgears.txt"); sleep 12
        { kill -0 "$GPID" 2>/dev/null && [ "$(grep -c FPS "$D/glxgears.txt")" -gt "$vor" ]; } ||
            { echo "$1: glxgears zeichnet nicht mehr" >> "$D/rc.txt"; rc=1; }
        timeout 30 "${XD[@]}" glxinfo -B > "$D/glxinfo-$1.txt" 2>&1 || { echo "$1: glxinfo gescheitert" >> "$D/rc.txt"; rc=1; }
        timeout 40 "${XD[@]}" bash -c "$(declare -f nv_xrandr); nv_xrandr" > "$D/xrandr-$1.txt" 2>&1
        cp /var/log/Xorg.0.log "$D/xorg-$1.log" 2>/dev/null
        [ "$rc" = 0 ] && echo "$1: Xorg, glxgears und glxinfo in Ordnung" >> "$D/rc.txt"
        return "$rc"
    }
    schlaf() { # schlaf NAME COMMAND...: the program starts, COMMAND sleeps, the program checks its data
        local name="$1" stop="$D/stop-$1" pid rc=0 wpid=""; shift
        echo "nvdiag$N $name start" > /dev/kmsg
        sudo -u gee timeout 400 python3 -I "$CHECK" "$stop" "${ART[@]}" > "$D/programm-$name.txt" 2>&1 & pid=$!
        for _ in $(seq 1 120); do grep -q '^READY\|^RESULT' "$D/programm-$name.txt" && break; sleep 0.5; done
        grep -q '^READY' "$D/programm-$name.txt" || { echo "$name: Programm nicht bereit" >> "$D/rc.txt"; return 1; }
        if [ -n "${NV_WACHHUND:-}" ]; then
            timeout 600 python3 -B "$NVW/rm_points_check.py" watchdog "$stop" > "$D/wachhund-$name.txt" 2>&1 & wpid=$!
            for _ in $(seq 1 60); do grep -q '^READY\|^RESULT' "$D/wachhund-$name.txt" && break; sleep 0.5; done
        fi
        sleep 2; free -m > "$D/speicher-$name.txt"
        echo "nvdiag$N $name suspend" > /dev/kmsg; sync
        "$@" >> "$D/schlaf-$name.txt" 2>&1; echo "$name: Schlaf rc=$?" >> "$D/rc.txt"
        echo "nvdiag$N $name resumed" > /dev/kmsg; sync
        sleep 5; nv_health "nach $name" >> "$D/health.txt"
        touch "$stop"; wait "$pid"; echo "$name: Programm rc=$?" >> "$D/rc.txt"; sync
        if [ -n "$wpid" ]; then
            wait "$wpid" || rc=1
            echo "$name: Wachhund $(tail -n 1 "$D/wachhund-$name.txt")" >> "$D/rc.txt"; sync
        fi
        [ -z "$(nv_stuck)" ] || { echo "$name: Prozess im D-Zustand" >> "$D/rc.txt"; return 1; }
        timeout 60 nvidia-smi > "$D/smi-$name.txt" 2>&1; echo "$name: nvidia-smi rc=$?" >> "$D/rc.txt"
        sudo -u gee timeout 120 python3 -I "$CHECK" once "${ART[@]}" > "$D/neu-$name.txt" 2>&1; echo "$name: neues Programm rc=$?" >> "$D/rc.txt"
        if [ "$FALL" = 42 ]; then x_check "$name" || rc=1; fi
        # a GPU that was torn down instead of saved is a failure, also when everything works again
        if tac "$D/dmesg.txt" | sed "/nvdiag$N $name suspend/q" |
            grep -qE 'video memory not saved|this GPU is not saved|saved GPU state did not return'; then
            echo "$name: die GPU wurde nicht gesichert oder kam nicht zurück" >> "$D/rc.txt"; rc=1
        fi
        sync
        [ "$rc" = 0 ] && grep -q '^RESULT PASS' "$D/programm-$name.txt" && grep -q '^RESULT PASS' "$D/neu-$name.txt"
    }
    if [ "$FALL" = 42 ]; then x_start || BAD=1; fi
    echo "$WERT" > "$PARAM" || BAD=1
    if [ "$BAD" != 0 ]; then
        echo "probe und s3: ausgelassen, die Vorbereitung ist gescheitert" >> "$D/rc.txt"
    elif grep -qw devices /sys/power/pm_test 2>/dev/null; then
        echo devices > /sys/power/pm_test
        schlaf probe sh -c 'echo mem > /sys/power/state' || BAD=1
        echo none > /sys/power/pm_test
        [ "$BAD" = 0 ] || echo "s3: ausgelassen, die Probe ist gescheitert" >> "$D/rc.txt"
    else
        echo "probe: Kernel ohne /sys/power/pm_test, ausgelassen" >> "$D/rc.txt"
    fi
    if [ "$BAD" = 0 ]; then schlaf s3 rtcwake -m mem -s 20 || BAD=1; fi
    echo 0 > "$PARAM"
    if [ -n "$GPID" ]; then kill "$GPID" 2>/dev/null; wait "$GPID" 2>/dev/null; fi
    if [ "$FALL" = 42 ] && [ -z "$(nv_stuck)" ]; then sv stop sddm >> "$D/rc.txt" 2>&1; sleep 3; fi
    echo "nvdiag$N end" > /dev/kmsg; sleep 1
    kill "$DPID" "$SPID" 2>/dev/null; wait "$DPID" "$SPID" 2>/dev/null
    nv_health end >> "$D/health.txt"
    {
        cat "$D/rc.txt"
        grep -HE '^(INFO|RESULT)' "$D"/programm-*.txt "$D"/neu-*.txt | sed 's#.*/##'
        grep -E 'sleep:|RC watchdog|raw compression|sleep_save_vram|GFW boot|ad10x scrubber|uvm r620:|video memory not saved|did not (get idle|return)' "$D/dmesg.txt" | cut -c1-200
        echo "WARN/BUG/Oops: $(tac "$D/dmesg.txt" | sed "/nvdiag$N .* start/q" | grep -cE 'WARNING|BUG|Oops')"
        echo "taint: $(cat /proc/sys/kernel/tainted)"
        echo "Ergebnis: $([ "$BAD" = 0 ] && echo "RESULT PASS" || echo "RESULT FAIL")"
    } > "$D/summary.txt" 2>&1
    nv_pack "$N"
    cat "$D/summary.txt"
    echo "fertig: /home/gee/nvrs-diag$N.tar.gz"
    [ "$BAD" = 0 ]
    ;;
43)
    # What the staging of 2027-01 adds to the RM API and to UVM: RC watchdog, limits on video memory for a cgroup, the
    # I2C object, the caps nodes (rm_points_check.py, as root) and /dev/nvidia-uvm-tools, whose events of a CUDA program
    # on malloc() memory uvm_tools_check.py reads (loaded with hmmmig). Under a minute each.
    nv_preflight
    D=/home/gee/nvrs-diag43; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    nv_health before > "$D/health.txt"
    ls -l /dev/nvidia* /dev/nvidia-caps > "$D/knoten.txt" 2>&1
    echo "nvdiag43 start" > /dev/kmsg
    BAD=0
    timeout -k 10 120 python3 -B "$NVW/rm_points_check.py" > "$D/rm.txt" 2>&1; rc=$?
    echo "rm rc=$rc" >> "$D/rc.txt"; [ "$rc" = 0 ] || BAD=1
    if [ -n "$(nv_stuck)" ]; then
        echo "Prozess im D-Zustand, Abbruch" >> "$D/rc.txt"; BAD=1
    else
        sudo -u gee timeout -k 10 120 python3 -I "$NVW/uvm_tools_check.py" > "$D/uvm-tools.txt" 2>&1; rc=$?
        echo "uvm-tools rc=$rc" >> "$D/rc.txt"; [ "$rc" = 0 ] || BAD=1
    fi
    echo "nvdiag43 end" > /dev/kmsg
    nv_health after >> "$D/health.txt"
    dmesg > "$D/dmesg.txt"
    nv_pack 43
    cat "$D/rm.txt" "$D/uvm-tools.txt" "$D/rc.txt"
    echo "fertig: /home/gee/nvrs-diag43.tar.gz"
    [ "$BAD" = 0 ]
    ;;
44)
    # Compressed video memory (loaded with ga10x_raw_compr=1): the compression mode, then a CUDA program that fills
    # compressible memory and reads it back. The sleep with such memory is case 41, loaded the same way.
    nv_preflight
    D=/home/gee/nvrs-diag44; rm -rf "$D"; mkdir -p "$D"; chown gee: "$D"
    nv_env "$D"
    nv_health before > "$D/health.txt"
    echo "nvdiag44 start" > /dev/kmsg
    BAD=0
    timeout -k 10 60 python3 -B "$NVW/compr_check.py" > "$D/modus.txt" 2>&1; rc=$?
    echo "modus rc=$rc" >> "$D/rc.txt"; [ "$rc" = 0 ] || BAD=1
    if [ -n "$(nv_stuck)" ]; then
        echo "Prozess im D-Zustand, Abbruch" >> "$D/rc.txt"; BAD=1
    else
        sudo -u gee timeout -k 10 120 python3 -I "$(nv_helper sleep_survive_check.py)" once compr > "$D/cuda.txt" 2>&1; rc=$?
        echo "cuda rc=$rc" >> "$D/rc.txt"; [ "$rc" = 0 ] || BAD=1
    fi
    echo "nvdiag44 end" > /dev/kmsg
    nv_health after >> "$D/health.txt"
    dmesg > "$D/dmesg.txt"
    nv_pack 44
    cat "$D/modus.txt" "$D/cuda.txt" "$D/rc.txt"; grep 'raw compression' "$D/dmesg.txt"
    echo "fertig: /home/gee/nvrs-diag44.tar.gz"
    [ "$BAD" = 0 ]
    ;;
s3)
    # Every suspend-to-RAM case in one go, from the console: a CUDA program (41), the same with memory of mmap() on the
    # GPU (41 loaded with hmmmig), the login screen's X server with glxgears and a CUDA program (42). Each case loads the
    # module anew, so a failed one does not spoil the next. The series ends when a task hangs in the driver or the kernel
    # has oopsed. /home/gee/nvrs-s3/stand keeps, per build, which cases passed: the same command after a restart goes on
    # with the others, one during which the machine went down last. One restart at the end.
    # /home/gee/nvrs-s3.tar.gz has the results of every run; it is written again after every case. "s3 neu": from the start.
    # At the end the screen goes back to the console the command was given on, with the result, for 30 s.
    # "s3 stand": only the result so far.
    S=/home/gee/nvrs-s3; mkdir -p "$S"
    BUILD=$(modinfo -F srcversion "$NVR/kernel-open/nvidia_rs.ko" 2>/dev/null)
    [ -n "$BUILD" ] || { echo "kein $NVR/kernel-open/nvidia_rs.ko: erst nvbuild"; exit 1; }
    zustand() { awk -v b="$BUILD" -v f="$1" '$1 == b && $2 == f {r = $3} END {print r}' "$S/stand" 2>/dev/null; }
    ergebnis() {
        local f r
        echo "################ S3-Test, Build $BUILD ################"
        for f in 41 41-hmm 42; do
            case "$(zustand $f)" in
            PASS) r="BESTANDEN" ;; FAIL) r="FEHLER" ;; LAEUFT) r="ABGEBROCHEN (die Maschine ging dabei aus)" ;; *) r="noch nicht gelaufen" ;;
            esac
            case "$f" in 41) f="CUDA-Programm" ;; 41-hmm) f="CUDA mit malloc()-Speicher" ;; 42) f="Login-Bildschirm und CUDA" ;; esac
            printf '  %-28s %s\n' "$f" "$r"
        done
        echo "  hochladen: $S.tar.gz"
    }
    if [ "${2:-}" = stand ]; then ergebnis; exit 0; fi
    [ -n "${NVDIAG_DETACHED:-}" ] || NVS3_CONSOLE=$(nv_console)
    export NVS3_CONSOLE
    L=$S/konsole-$(date +%m%d-%H%M%S).log
    [ -n "${NVDIAG_DETACHED:-}" ] && L=$NVS3_LOG
    export NVS3_LOG=$L
    nv_detach "$L" "$@"
    exec > >(tee "$L") 2>&1
    [ "${2:-}" = neu ] && rm -f "$S/stand"
    touch "$S/stand"
    echo "== S3-Reihe $(date), Build $BUILD"; git -C "$NVR" log -1 --format='repo HEAD %h %s'
    packen() { nv_mask "$S"; tar czf "$S.tar.gz" -C /home/gee nvrs-s3; chown -R gee: "$S" "$S.tar.gz"; sync; }
    [ "$(awk '/^MemAvailable/ {print int($2 / 1048576)}' /proc/meminfo)" -ge 12 ] ||
        { echo "weniger als 12 GiB freier Arbeitsspeicher: erst Programme beenden"; exit 1; }
    REIHE=""; ZULETZT=""
    for F in 41 41-hmm 42; do
        case "$(zustand $F)" in
        PASS) echo "== $F: mit diesem Build schon bestanden, ausgelassen" ;;
        LAEUFT)
            echo "== $F: beim letzten Mal ging die Maschine dabei aus; kommt jetzt zuletzt"
            Z=$S/$F-absturz-$(date +%m%d-%H%M%S)   # what that run had written
            cp -r "/home/gee/nvrs-diag$F" "$Z" 2>/dev/null
            mkdir -p "$Z/pstore"; cp -r /sys/fs/pstore/. "$Z/pstore/" 2>/dev/null
            ZULETZT="$ZULETZT $F" ;;
        *) REIHE="$REIHE $F" ;;
        esac
    done
    if [ -z "$REIHE$ZULETZT" ]; then
        echo "alles bestanden, Archiv: $S.tar.gz; noch einmal von vorn: nvts3 neu"; packen; exit 0
    fi
    for F in $REIHE $ZULETZT; do
        echo "=== Fall $F $(date +%T)"
        echo "$BUILD $F LAEUFT" >> "$S/stand"; packen
        case "$F" in 41-hmm) W=(41 hmmmig) ;; *) W=("$F") ;; esac
        rm -rf "/home/gee/nvrs-diag$F"
        if NVDIAG_KEEP=1 bash "$0" tty "${W[@]}"; then R=PASS; else R=FAIL; fi
        echo "$BUILD $F $R" >> "$S/stand"; echo "=== Fall $F: $R"
        cp -r "/home/gee/nvrs-diag$F" "$S/$F-$(date +%m%d-%H%M%S)" 2>/dev/null; packen
        if [ -n "$(nv_stuck)" ] || [ $(($(cat /proc/sys/kernel/tainted) & 128)) -ne 0 ]; then
            echo "Prozess im D-Zustand oder Kernel-Oops, Ende der Reihe"; break
        fi
    done
    packen
    if [ -n "$NVS3_CONSOLE" ] && [ -z "$(nv_stuck)" ]; then timeout 10 chvt "$NVS3_CONSOLE"; sleep 2; fi
    echo; ergebnis; echo "################ FERTIG ################"
    nv_reboot 30
    ;;
help)
    cat <<'EOF'
nvdriver-Diagnose (wip/nvdiag.sh, Aliase in wip/aliases). Ergebnis jeweils /home/gee/nvrs-diagNN[-stock].tar.gz.
Für die gängigen Tests ohne Nachfragen: nvsuite (wip/nvsuite.py, Liste: nvsuite-liste); nvdiag bleibt für Bring-up.

Auf der Konsole (TTY, Strg-Alt-F2), lädt Stage 1 selbst, startet danach IMMER neu (auch bei Fehler):
  nvt10  Stress: CUDA-Parity, glmark2, vkcube, mpv, 10 X-Neustarts       nur nvdriver
  nvt11  CUDA/VDPAU/mpv-Vulkan mit strace                                nur nvdriver
  nvt12  CUDA und H2 (uvm_mm_check, cuda_basic 9x)                       nur nvdriver
  nvt14  VDPAU/NVDEC-Dekodierung                                          nur nvdriver
  nvt15  NVDEC-Interop                                                    nur nvdriver
  nvt16  NVDEC zero-copy, UUID                                            nur nvdriver
  nvt21  Suspend ohne Desktop (20 s rtcwake)                              nur nvdriver
  nvt24  HMM H3e: CUDA auf malloc()/mmap(), lädt mit Replayable Faults    nur nvdriver
  nvt26  HMM H4: Migration in den Grafikspeicher und zurück, lädt mit
         Replayable Faults und uvm_hmm_migration=1                        nur nvdriver
  nvt26n dasselbe ohne Migration (Gegenprobe, Archiv ...26-nomig)         nur nvdriver
  nvt27  HMM Schritt 3: cuMemPrefetchAsync auf malloc()-Speicher          nur nvdriver
  nvt28  v3-7a: UVM-Kernel-Channel + Replayable Faults (Cancel), lädt mit
         uvm_kchan=1 uvm_r620_faults=2                                     nur nvdriver
  nvt29  DRM-Removal: nativer Stack (nvidia_rs_modeset + nvidia_rs_drm), Client
         hält die Karte, Unbind der GPU muss zurückkehren                  nur nvdriver
  nvtoffen  die am 27.12. offen gebliebenen Läufe: HMM ohne und mit Migration,
         Advise-Captures (40), DRM-Removal (29); ein Neustart am Ende,
         alles in /home/gee/nvrs-rest.tar.gz                               nur nvdriver
  nvts3  Suspend to RAM, alle Fälle: CUDA-Programm, dasselbe mit malloc()-Speicher
         (HMM), Login-Bildschirm mit glxgears und CUDA; nach einem Absturz oder
         Fehler derselbe Befehl noch einmal, er macht mit dem Rest weiter;
         braucht 12 GiB freien RAM; Archiv /home/gee/nvrs-s3.tar.gz         nur nvdriver
  nvttempo  nur HMM ohne und mit Migration (Tempo der Faults), ein Neustart;
         alles in /home/gee/nvrs-tempo.tar.gz                              nur nvdriver
  nvtneu  HMM des aktuellen staging: 24, 26, 27 und Advise auf malloc() (40), ohne und
         mit Migration, dazu nvkompr; ein Neustart; danach nvtneustand; alles
         in /home/gee/nvrs-neu.tar.gz                                      nur nvdriver
  nvtpunkte  Neues vom Januar: RC-Watchdog, Speichergrenzen je cgroup, I2C, UVM-Ereignisse,
         Suspend mit laufendem Watchdog; dann komprimierter Grafikspeicher und
         Suspend damit; ein Neustart; danach nvtpunktestand; 12 GiB freier RAM;
         alles in /home/gee/nvrs-punkte.tar.gz                             nur nvdriver
  nvtall 12 und 24 nacheinander, ein Laden (mit Replayable Faults), ein Neustart;
         alles in /home/gee/nvrs-tty12-24.tar.gz                           nur nvdriver
  nvthmm  24, 26, 27 ohne Migration (uvm_r620_faults=3), ein Laden, ein Neustart;
         alles in /home/gee/nvrs-tty24-26-27.tar.gz                        nur nvdriver
  nvthmmmig  dasselbe mit uvm_hmm_migration=1; nvrs-tty24-26-27-mig.tar.gz  nur nvdriver
  nvtrest 11, 14 und 10 nacheinander (mpv-Vulkan, VDPAU, Stress), ein Neustart;
         alles in /home/gee/nvrs-tty11-14-10.tar.gz                        nur nvdriver

Aus der laufenden nvdriver-Sitzung, lädt Stage 1 neu (X-Sitzung endet, Login kommt nach ~1 min wieder), kein Neustart:
  nv615  holt den aktuellen staging, baut, lädt neu und prüft Heap, FB-Region,
         FB_STATS_GET und 0x90e70113 gegen Stock; danach nv615stand zeigt das
         Ergebnis; Archiv /home/gee/nvrs-tty25.tar.gz                      nur nvdriver
  nvr25  dieselbe Prüfung ohne Holen und Bauen                            nur nvdriver
  nvr12  CUDA und H2 auf dem neu gebauten Modul                           nur nvdriver
  nvr13  hwmon auf dem neu gebauten Modul                                 nur nvdriver
  nvr24  HMM H3e, lädt mit Replayable Faults                              nur nvdriver
  nvr26  HMM H4 (Migration), lädt mit Replayable Faults und Migration     nur nvdriver
  nvr28  v3-7a: UVM-Kernel-Channel + Replayable Faults, lädt mit
         uvm_kchan=1 uvm_r620_faults=2                                     nur nvdriver
  Konsolen-Log /home/gee/nvrs-ttyNN.log, Archiv wie unten.

In der laufenden X11-Sitzung (Terminal im Desktop), kein Neustart, testet das geladene Modul:
  nvd12  CUDA und H2                                                      nur nvdriver
  nvd13  hwmon (sensors)                                                  nur nvdriver
  nvd17  UUID CUDA = Vulkan, ffmpeg NVDEC/NVENC (ohne ffmpeg: mpv;         nvdriver oder Stock
         "nvd17 mpv" prüft mpv zusätzlich)
  nvd18  A1: Monitore, Modi, GL/Vulkan, Vsync (fragt nach)                nvdriver oder Stock
  nvd24  HMM-Test ohne Neuladen; unter Stock der Vergleichslauf (Xid-Zahl) nvdriver (mit Replayable Faults) oder Stock
  nvd26  HMM H4 ohne Neuladen; unter Stock der Vergleichslauf              nvdriver (mit Replayable Faults) oder Stock
  nvd27  HMM Schritt 3 (Prefetch); unter Stock der Vergleichslauf          nvdriver (mit Replayable Faults) oder Stock
  nvd28  v3-7a: Fault auf ungültiger Adresse muss enden; Vergleichslauf    nvdriver (mit uvm_kchan/r620) oder Stock
  nvd25  Heap, FB-Region, FB_STATS_GET, 0x90e70113 gegen Stock (Sekunden)  nvdriver oder Stock
  nvd19  Hotplug je Ausgang, Cold-Plug, DPMS (fragt nach)                 nvdriver oder Stock
  nvd20  Entladen und Neuladen (Desktop geht weg, Login kommt wieder)     nur nvdriver
  nvd22  Suspend mit Desktop (nvdriver: sleep_save_vram=2, ~24 GiB RAM)   nvdriver oder Stock
  nvd23  DP-Ausgang dunkel nach Monitor-aus (fragt nach)                  nvdriver oder Stock
  nvd30  Benchmark (nvrs-perf, 3 Läufe; "nvd30 5": 5 Läufe) mit Takten,   nvdriver oder Stock
         smi -q und CE-Probe; mit beiden Treibern gelaufen: Vergleichsreport
  nvt30  dasselbe auf der Konsole ohne Desktop (beendet sddm, startet es   nvdriver oder Stock
         danach wieder; kein Laden, kein Neustart)
  nvd31  Kernel-Profil: welche cuBLAS/PyTorch-Kernels FP16/FP32 GEMM und  nvdriver oder Stock
         Transformer wählen, mit Zeiten; mit beiden Treibern: vergleich.md
  nvt31  dasselbe auf der Konsole ohne Desktop                             nvdriver oder Stock
  nvd32  Anhaltende Last: FP16 (Tensor-Cores) und FP32 je 15 s, Takt,      nvdriver oder Stock
         Leistung, Drosselgründe alle 100 ms; mit beiden Treibern: vergleich.md
  nvt32  dasselbe auf der Konsole ohne Desktop                             nvdriver oder Stock
  nvd33  Seitengröße/TLB: FP16-GEMM 1024..16384 und Zufallszugriffe in      nvdriver oder Stock
         8 MiB..8 GiB; mit beiden Treibern: vergleich.md
  nvt33  dasselbe auf der Konsole ohne Desktop                             nvdriver oder Stock
  nvd34  SM-Takt im Kernel gemessen (Leerlauf, FP16-, FP32-Last) gegen den   nvdriver oder Stock
         gemeldeten Takt; mit beiden Treibern: vergleich.md
  nvt34  dasselbe auf der Konsole ohne Desktop                             nvdriver oder Stock
  nvd35  Tensor-Core-Durchsatz je Präzision (FP16, BF16, TF32, INT8, FP8)  nvdriver oder Stock
  nvt35  dasselbe auf der Konsole ohne Desktop                             nvdriver oder Stock
  nvd37  ioctl-Mitschnitt des Präzisionstests (Userspace, LD_PRELOAD):    nvdriver oder Stock
         welche RM-Controls CUDA schickt, Status-Vergleich
  nvd37v Vergleich der beiden lokalen Mitschnitte mit Nutzdaten (welche    ohne GPU
         Antwort sich unterscheidet); braucht nvd37 unter beiden Treibern
  nvkompr  Kompressionsmodus und -speicher der Karte, nur lesend (Sekunden) nvdriver oder Stock
  nvd38  GR-Info (alle Indizes, Tensor-Core-Zahl), GR-Caps, Copy-Engines   nvdriver oder Stock
         gegen Stock; Sekunden
  nvd39  params, Capability-Dateien/-Knoten und Datei-Zugriffe beim     nvdriver oder Stock
         CUDA-Start gegen Stock (Attribut 113, MIG-Monitor); Sekunden
  nvd36  ALLE Leistungstests (37, 34, 35, 33, 31, 32, 30) in einem Durchgang, nvdriver oder Stock
         ~5 min; im zweiten Durchgang mit zusammenfassung.md des Vergleichs
  nvt36  dasselbe auf der Konsole ohne Desktop                             nvdriver oder Stock
Unter Stock heißt das Archiv nvrs-diagNN-stock.tar.gz (Vergleichsbasis), Trace-Schalter entfallen.

nvboot: installiert den gebauten Stand für den Start aus dem GRUB-Menü (Stage 1/2), danach Neustart und nvd39.
Bauen: nvbuild (nvidia_rs + Bridge 615.71.09). Laden ohne Test: stage1, nv1hmm.
EOF
    ;;
*)
    echo "Aufruf: sudo bash /home/gee/nvdriver/wip/nvdiag.sh <Fall>|tty <Fall> [hmm]|rest|tempo|neu|punkte|s3|help (Fälle 1-44)"
    ;;
esac
