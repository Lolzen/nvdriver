#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
OUT="$ROOT/target/vm"
FS="$OUT/root"
mkdir -p "$OUT"
# One build per output directory at a time, from the first change to the staging tree until the archive is
# published: the tree is shared between builds (and links in it are replaced), so an overlapping build could archive
# it half-updated. Every build uses the same lock, a directory made with mkdir (atomic) holding its builder's PID;
# a lock whose builder is gone (killed before its exit trap) is taken over, so a killed build does not refuse every
# later one. A build waits for a live holder up to NV_RS_INITRAMFS_LOCK_WAIT seconds (default 600; tests shorten
# it) and, if it gets no lock, stages and publishes nothing.
lock="$OUT/.build-lock"
lock_held=
release_lock() {
    if [ -n "$lock_held" ] && [ "$(cat "$lock/pid" 2>/dev/null || :)" = "$$" ]; then
        rm -f "$lock/pid"
        rmdir "$lock" 2>/dev/null || :
    fi
}
trap 'release_lock' 0
trap 'exit 1' HUP INT TERM
lock_wait=${NV_RS_INITRAMFS_LOCK_WAIT:-600}
lock_waited=0
lock_no_pid=0
while :; do
    if mkdir "$lock" 2>/dev/null; then
        echo "$$" > "$lock/pid"
        lock_held=1
        break
    fi
    holder=$(cat "$lock/pid" 2>/dev/null || :)
    if [ -n "$holder" ] && [ ! -d "/proc/$holder" ]; then
        # its builder is gone: move the lock away under a name of this build's own (rename is atomic, so only one
        # waiter gets it), drop it if it is still the one read, put it back if a live builder had taken it over
        if mv "$lock" "$lock.stale.$$" 2>/dev/null; then
            if [ "$(cat "$lock.stale.$$/pid" 2>/dev/null || :)" = "$holder" ]; then
                rm -rf "$lock.stale.$$"
            elif [ ! -e "$lock" ]; then
                mv "$lock.stale.$$" "$lock"
            fi
        fi
        continue
    fi
    if [ -z "$holder" ]; then
        # the PID follows mkdir at once: a lock still without one after 10 s lost its builder in between
        lock_no_pid=$((lock_no_pid + 1))
        if [ "$lock_no_pid" -ge 10 ] && rmdir "$lock" 2>/dev/null; then
            lock_no_pid=0
            continue
        fi
    else
        lock_no_pid=0
    fi
    if [ "$lock_waited" -ge "$lock_wait" ]; then
        echo "error: another build_initramfs.sh (PID ${holder:-unknown}) still holds $lock after $lock_waited s" >&2
        exit 1
    fi
    sleep 1
    lock_waited=$((lock_waited + 1))
done
mkdir -p "$FS/bin" "$FS/dev" "$FS/proc" "$FS/sys" "$FS/tmp"

# A static busybox needs nothing else in the initramfs: prefer it when installed (Void: busybox-static installs
# /usr/bin/busybox.static next to the dynamic busybox).
BUSYBOX_BIN=${BUSYBOX:-$(command -v busybox.static 2>/dev/null || command -v busybox 2>/dev/null || echo /usr/bin/busybox)}
if [ ! -f "$BUSYBOX_BIN" ] || [ ! -r "$BUSYBOX_BIN" ]; then
    echo "error: busybox not found at $BUSYBOX_BIN (set BUSYBOX=...)" >&2
    exit 1
fi

# Library directories that are symlinks on the host are symlinks in the initramfs too. The guest has no
# ld.so.cache, so its dynamic loader looks only in its built-in directories: Void's glibc searches /usr/lib64/,
# which there is a link to /usr/lib, where ldd reports the libraries (with real directories the loader finds
# only itself and /init dies with "error while loading shared libraries"). Merged-/usr systems link /lib and
# /lib64 the same way. Links are made relative, so nothing written below the initramfs root leaves it.
# NV_RS_INITRAMFS_HOST_ROOT (tests only) inspects a fixture tree instead of /.
mirror_lib_dir_links() {
    m_root=$1
    m_host=${NV_RS_INITRAMFS_HOST_ROOT:-}
    for m_dir in lib lib64 lib32 usr/lib64 usr/lib32; do
        [ -L "$m_host/$m_dir" ] || continue
        m_target=$(readlink -f "$m_host/$m_dir") || continue
        m_target=${m_target#"$m_host"}
        case "$m_target" in /*) ;; *) continue ;; esac
        [ "$m_target" != "/$m_dir" ] || continue
        m_parent=$(dirname "/$m_dir")
        if [ "$m_parent" = / ]; then
            m_rel=${m_target#/}
        else
            m_rel=$(printf '%s' "$m_parent" | sed 's|/[^/]*|../|g')${m_target#/}
        fi
        if [ -L "$m_root/$m_dir" ] && [ "$(readlink "$m_root/$m_dir")" = "$m_rel" ]; then
            continue
        fi
        mkdir -p "$m_root$m_target" "$m_root$m_parent"
        rm -rf "$m_root/$m_dir"
        ln -s "$m_rel" "$m_root/$m_dir"
    done
}
# The staging tree outlives a build: a link mirrored by an earlier build whose host path is no longer a link would
# send later library copies through a stale alias. Such links go before anything is staged (only links: real
# directories are left alone), so the layout is the one a clean build of the current host gets.
drop_stale_lib_dir_links() {
    d_root=$1
    d_host=${NV_RS_INITRAMFS_HOST_ROOT:-}
    for d_dir in lib lib64 lib32 usr/lib64 usr/lib32; do
        if [ -L "$d_root/$d_dir" ] && [ ! -L "$d_host/$d_dir" ]; then
            rm -f "$d_root/$d_dir"
        fi
    done
}

# Copy the dynamic loader and shared libraries needed by a dynamically linked
# binary (e.g. distro busybox on Arch/CachyOS/Fedora without busybox-static).
# No-op for statically linked / non-dynamic executables; fails closed on ldd
# errors or missing shared libraries before publishing the archive.
stage_elf_deps() {
    bin=$1
    root=$2
    if ! command -v ldd >/dev/null 2>&1; then
        echo "error: ldd is required to stage executable dependencies" >&2
        return 1
    fi
    ldd_rc=0
    ldd_out=$(LC_ALL=C ldd "$bin" 2>&1) || ldd_rc=$?
    case "$ldd_out" in
        *"not found"*)
            echo "error: missing shared library for $bin:" >&2
            printf '%s\n' "$ldd_out" >&2
            return 1
            ;;
        *"not a dynamic executable"*|*"statically linked"*)
            return 0
            ;;
    esac
    if [ "$ldd_rc" -ne 0 ]; then
        echo "error: ldd failed for $bin (exit $ldd_rc):" >&2
        printf '%s\n' "$ldd_out" >&2
        return 1
    fi
    libs=$(printf '%s\n' "$ldd_out" | awk '{
        for (i = 1; i <= NF; i++) {
            if (substr($i, 1, 1) == "/") print $i;
        }
    }' | sort -u)
    [ -z "$libs" ] || mirror_lib_dir_links "$root"
    printf '%s\n' "$libs" | while IFS= read -r lib; do
        [ -n "$lib" ] || continue
        if [ ! -r "$lib" ]; then
            echo "error: unreadable shared library $lib required by $bin" >&2
            exit 1
        fi
        rel=${lib#/}
        mkdir -p "$root/$(dirname "$rel")"
        if [ -L "$lib" ]; then
            real=$(readlink -f "$lib")
            if [ -z "$real" ] || [ ! -r "$real" ]; then
                echo "error: broken symlink $lib required by $bin" >&2
                exit 1
            fi
            cp -L "$real" "$root/$rel"
        else
            cp "$lib" "$root/$rel"
        fi
    done
}

drop_stale_lib_dir_links "$FS"
cp "$BUSYBOX_BIN" "$FS/bin/busybox"
stage_elf_deps "$BUSYBOX_BIN" "$FS"
cp "$ROOT/target/vm-module/nv_rs_edu_test.ko" "$FS/test.ko"
cp "$ROOT/target/vm-module/rmapi_user_test" "$FS/rmapi_test"
stage_elf_deps "$FS/rmapi_test" "$FS"

# Kernel image: NV_RS_VMLINUZ if set, else the copy next to the modules (Arch family,
# world-readable), else /boot/vmlinuz-<release> directly if readable, else via sudo.
if [ -n "${NV_RS_VMLINUZ:-}" ]; then cat "$NV_RS_VMLINUZ" > "$OUT/vmlinuz"
elif [ -r "/usr/lib/modules/$(uname -r)/vmlinuz" ]; then cat "/usr/lib/modules/$(uname -r)/vmlinuz" > "$OUT/vmlinuz"
elif [ -r "/boot/vmlinuz-$(uname -r)" ]; then cat "/boot/vmlinuz-$(uname -r)" > "$OUT/vmlinuz"
else sudo -n cat "/boot/vmlinuz-$(uname -r)" > "$OUT/vmlinuz"; fi
if [ ! -e "$FS/dev/console" ]; then sudo -n mknod "$FS/dev/console" c 5 1; fi
cat > "$FS/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
echo NV_RS_VM_START
for irq_mode in 2 4; do
    if [ "$irq_mode" -eq 2 ]; then
        set -- NVreg_EnableMSI=0 NVreg_RegistryDwords=EnableMSI=1
    else
        set -- NVreg_EnableMSI=1 'NVreg_RegistryDwordsPerDevice=pci=0000:00:01.0;EnableMSI=0'
    fi
    if insmod /test.ko irq_allowed=$irq_mode "$@"; then
        echo NV_RS_VM_MODULE_LOADED_$irq_mode
        # RM API control and device nodes from userspace (tests/vm/rmapi_user_test.c).
        /rmapi_test || echo NV_RS_VM_RMAPI_FAIL exit $?
        if rmmod nv_rs_edu_test; then echo NV_RS_VM_CLEAN_UNLOAD_$irq_mode; else echo NV_RS_VM_UNLOAD_FAIL_$irq_mode; fi
    else
        echo NV_RS_VM_MODULE_FAIL_$irq_mode
    fi
done
sync
# Some busybox builds (Void Linux's, static and dynamic) have no poweroff applet: power off through the kernel
# instead, and keep init alive while it happens (an exiting init panics the guest, which fails the run). A request
# that cannot be made, or a guest still running 10 s after it, is reported (NV_RS_VM_FAIL fails the run) and init
# exits: the panic ends the guest at once (panic=-1, QEMU -no-reboot) instead of at the launcher's timeout.
if poweroff -f 2>/dev/null || echo o > /proc/sysrq-trigger; then
    i=0
    while [ "$i" -lt 10 ]; do sleep 1; i=$((i + 1)); done
    echo "NV_RS_VM_FAIL_POWEROFF: guest still running 10 s after the power-off request"
else
    echo "NV_RS_VM_FAIL_POWEROFF: no poweroff applet and /proc/sysrq-trigger not writable"
fi
INIT
chmod +x "$FS/init"
# Check each writer before publishing the archive. A POSIX pipeline only
# returns the last command's status, so gzip can hide a failed archive build.
stage=$(mktemp -d "$OUT/.initramfs.XXXXXXXX")
trap 'release_lock; rm -f "$stage/files" "$stage/archive" "$stage/archive.gz"; rmdir "$stage"' 0
(
    cd "$FS"
    find . -print0 > "$stage/files"
    cpio --null -o -H newc < "$stage/files" > "$stage/archive"
)
gzip -n -1 < "$stage/archive" > "$stage/archive.gz"
mv "$stage/archive.gz" "$OUT/initramfs.cpio.gz"
