#!/usr/bin/env bash
# Reversible normal-boot desktop integration for nvidia_rs on Ubuntu (UEFI Secure Boot + MOK).
# - NEVER overwrites the stock NVIDIA modules (wherever modinfo finds them, e.g.
#   /lib/modules/$(uname -r)/kernel/nvidia-<major>-open/ or updates/dkms/); nvidia_rs goes to updates/nvidia-rs/
# - Release-generic: at boot the installed stock release (its nvidia-modeset.ko, checked against the installed
#   libcuda.so.1) is looked up in nvidia_rs's release table (tools/nvrs_releases.sh, installed as
#   /usr/local/lib/nvidia-rs/releases.sh), which gives the module parameters (driver_version, and ga10x_gsp_rm for a
#   driver profile). A 580.x release the table does not list keeps the earlier behaviour (driver_version=<it>).
#   A release nvidia_rs has no path for is refused at boot (nothing loaded). The display stack (Stage 1 bridge,
#   Stage 2 nvidia_rs_modeset/nvidia_rs_drm) presents the 580.178.04 NVKMS interface only, so both stages need a
#   580.x stock release; another release stops the boot script before anything is loaded.
# - Keeps stock Ubuntu + stock nvidia as permanent default GRUB entry 0
# - Adds one-shot selectable GRUB entries for Stage 1 and Stage 2 via `sudo grub-reboot`
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "error: run with sudo: sudo bash $0" >&2
    exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KVER="$(uname -r)"
DEST_DIR="/lib/modules/${KVER}/updates/nvidia-rs"
PCI_BDF="${NV_RS_PCI_TARGET:-0000:01:00.0}"

echo "=== 1. MOK-signing all 5 nvidia_rs modules ==="
bash "${REPO_ROOT}/tools/sign_modules.sh"

echo "=== 2. Installing signed modules to ${DEST_DIR} (stock modules untouched) ==="
install -d -m 0755 "${DEST_DIR}"
case "${DEST_DIR}" in
    */updates/nvidia-rs) ;;
    *) echo "error: ${DEST_DIR} is not an updates/nvidia-rs directory" >&2; exit 1 ;;
esac
install -m 0644 "${REPO_ROOT}/kernel-open/nvidia_rs.ko" "${DEST_DIR}/nvidia_rs.ko"
install -m 0644 "${REPO_ROOT}/kernel-open/nvidia_rs_modeset.ko" "${DEST_DIR}/nvidia_rs_modeset.ko"
install -m 0644 "${REPO_ROOT}/kernel-open/nvidia_rs_drm.ko" "${DEST_DIR}/nvidia_rs_drm.ko"
install -m 0644 "${REPO_ROOT}/kernel-open/nvidia_rs_peermem.ko" "${DEST_DIR}/nvidia_rs_peermem.ko"
install -m 0644 "${REPO_ROOT}/kernel-open/modeset_bridge/nvidia_rs_modeset_bridge.ko" "${DEST_DIR}/nvidia_rs_modeset_bridge.ko"
depmod -a "${KVER}"
# the release table the boot script maps the stock release with (generated with the module from the same tree)
install -d -m 0755 /usr/local/lib/nvidia-rs
install -m 0644 "${REPO_ROOT}/tools/nvrs_releases.sh" /usr/local/lib/nvidia-rs/releases.sh

echo "=== 3. Installing udev rules (/etc/udev/rules.d/72-nvidia-rs.rules) ==="
cat > /etc/udev/rules.d/72-nvidia-rs.rules <<'EOF'
# nvidia_rs desktop device permissions, symlinks, and logind/switcheroo seat tags.
# Matches stock 71-nvidia.rules & 30-discrete-gpu.rules for DRIVERS=="nvidia_rs".
KERNEL=="nvidiactl", MODE="0666"
KERNEL=="nvidia[0-9]*", MODE="0666"
KERNEL=="nvidia-modeset", MODE="0666"
KERNEL=="nvidia-uvm", MODE="0666"
KERNEL=="nvidia-rs-rmapi-ctl", MODE="0666"
KERNEL=="nvidia-rs-rmapi-gpu[0-9]*", MODE="0666"
KERNEL=="nvidia-rs-uvm", MODE="0666", SYMLINK+="nvidia-uvm"
KERNEL=="nvidia-rs-modeset", MODE="0666", SYMLINK+="nvidia-modeset"
SUBSYSTEM=="drm", KERNEL=="card[0-9]*", DRIVERS=="nvidia_rs", TAG+="seat", TAG+="master-of-seat", TAG+="switcheroo-discrete-gpu"
SUBSYSTEM=="drm", KERNEL=="renderD[0-9]*", DRIVERS=="nvidia_rs", TAG+="seat", TAG+="switcheroo-discrete-gpu"
SUBSYSTEM=="pci", DRIVERS=="nvidia_rs", TAG+="seat", TAG+="switcheroo-discrete-gpu"
EOF
chmod 0644 /etc/udev/rules.d/72-nvidia-rs.rules
udevadm control --reload-rules

echo "=== 4. Installing early boot loader (/usr/local/sbin/nvidia-rs-boot.sh & systemd service) ==="
cat > /usr/local/sbin/nvidia-rs-boot.sh <<EOF
#!/usr/bin/env bash
set -euo pipefail

STAGE=""
for tok in \$(cat /proc/cmdline); do
    case "\$tok" in
        nv_rs_desktop=stage1) STAGE="stage1" ;;
        nv_rs_desktop=stage2) STAGE="stage2" ;;
        nv_rs_desktop=*) STAGE="\${tok#nv_rs_desktop=}" ;;
    esac
done

if [ -z "\$STAGE" ]; then
    exit 0
fi

KVER="\$(uname -r)"
MOD_DIR="/lib/modules/\${KVER}/updates/nvidia-rs"
PCI_BDF="${PCI_BDF}"
RELEASES_SH=/usr/local/lib/nvidia-rs/releases.sh
# The stock modules, wherever this kernel's module index has them (kernel/nvidia-<major>-open/, updates/dkms/, ...).
STOCK_MODESET="\$(modinfo -k "\${KVER}" -F filename nvidia-modeset 2>/dev/null | head -n 1 || true)"
case "\${STOCK_MODESET}" in
    /*) STOCK_DIR="\$(dirname "\${STOCK_MODESET}")" ;;
    *) STOCK_DIR="/lib/modules/\${KVER}/kernel/nvidia-580-open" ;;   # the earlier fixed place
esac
case "\${STOCK_DIR}" in
    "\${MOD_DIR}"*) echo "nvidia-rs-boot: the stock nvidia-modeset resolved into \${MOD_DIR}" >&2; exit 1 ;;
esac
DRIVER_VER="\$(modinfo -F version "\${STOCK_DIR}/nvidia-modeset.ko" 2>/dev/null || echo 580.178.04)"

# The installed userspace must be the same release: with a driver profile selected, nvidia_rs presents that
# release's RM API, and a client of another release would not fit it.
USER_VER=""
CUDA_LIB="\$(ldconfig -p 2>/dev/null | sed -n 's/.*libcuda\.so\.1 (libc6,x86-64) => //p' | head -n 1 || true)"
if [ -n "\${CUDA_LIB}" ]; then
    CUDA_LIB="\$(readlink -f "\${CUDA_LIB}")"
    case "\${CUDA_LIB}" in */*.so.[0-9]*.[0-9]*) USER_VER="\${CUDA_LIB##*.so.}" ;; esac
fi
if [ -n "\${USER_VER}" ] && [ "\${USER_VER}" != "\${DRIVER_VER}" ]; then
    echo "nvidia-rs-boot: installed libcuda.so.1 is \${USER_VER}, stock nvidia-modeset.ko is \${DRIVER_VER}; not loading nvidia_rs" >&2
    exit 1
fi

# Module parameters of the release (tools/nvrs_releases.sh). Not listed: a 580.x keeps the earlier
# driver_version=<release>; anything else has no path in nvidia_rs.
GA10X_GSP_RM=580
NV_RS_DRIVER_VERSION="\${DRIVER_VER}"
if [ -r "\${RELEASES_SH}" ]; then
    # shellcheck disable=SC1090
    . "\${RELEASES_SH}"
fi
if command -v nvrs_release >/dev/null 2>&1 && nvrs_release "\${DRIVER_VER}"; then
    GA10X_GSP_RM="\${R_GA10X_GSP_RM}"
    NV_RS_DRIVER_VERSION="\${R_DRIVER_VERSION}"
    if [ "\${R_TRIAL}" != 1 ]; then
        echo "nvidia-rs-boot: note: release \${DRIVER_VER}: \${R_STATUS}" >&2
    fi
else
    case "\${DRIVER_VER}" in
        580.*) ;;
        *)
            echo "nvidia-rs-boot: nvidia_rs has no path for the stock release \${DRIVER_VER} (\${RELEASES_SH}); not loading nvidia_rs." >&2
            echo "nvidia-rs-boot: see docs/DRIVER_PROFILES.md (tools/driver_profile.py add), rebuild and rerun tools/install_desktop_boot.sh" >&2
            exit 1
            ;;
    esac
fi
# The display stack presents the 580.178.04 NVKMS interface (nvidia_rs_modeset, the Stage 1 bridge).
case "\${DRIVER_VER}" in
    580.*) ;;
    *)
        echo "nvidia-rs-boot: stock release \${DRIVER_VER}: nvidia_rs's display stack (Stage 1 bridge, Stage 2 nvidia_rs_modeset) speaks the 580.178.04 NVKMS interface only; not loading nvidia_rs" >&2
        exit 1
        ;;
esac
NV_RS_PROFILE_ARGS=""
if [ "\${GA10X_GSP_RM}" != 580 ]; then
    NV_RS_PROFILE_ARGS="ga10x_gsp_rm=\${GA10X_GSP_RM}"
fi

# Prevent nvidia-modprobe / udev from triggering stock nvidia*.ko during desktop startup.
mkdir -p /run/modprobe.d
if [ "\$STAGE" = "stage2" ]; then
    cat > /run/modprobe.d/nvidia-rs-mask.conf <<'MASK'
install nvidia /bin/true
install nvidia_uvm /bin/true
install nvidia_modeset /bin/true
install nvidia_drm /bin/true
MASK
else
    cat > /run/modprobe.d/nvidia-rs-mask.conf <<'MASK'
install nvidia /bin/true
install nvidia_uvm /bin/true
MASK
fi

modprobe drm_ttm_helper || true
modprobe video || true

if [ ! -d /sys/module/nvidia_rs ]; then
    insmod "\${MOD_DIR}/nvidia_rs.ko" \\
        compat_chardev_major=1 \\
        pci_target="\${PCI_BDF}" \\
        runtime_engines=1 \\
        gsp_abi=580 \\
        driver_version="\${NV_RS_DRIVER_VERSION}" \${NV_RS_PROFILE_ARGS}
else
    check_nvidia_rs_param() {
        local param="\$1" expected="\$2" pfile="/sys/module/nvidia_rs/parameters/\$1" actual
        if [ ! -r "\${pfile}" ]; then
            echo "nvidia-rs-boot: cannot read loaded nvidia_rs parameter '\${param}' (\${pfile})" >&2
            exit 1
        fi
        actual="\$(cat "\${pfile}")"
        if [ "\${expected}" = "__BOOL_TRUE__" ]; then
            case "\${actual}" in
                Y|1) return 0 ;;
            esac
            echo "nvidia-rs-boot: loaded nvidia_rs parameter \${param}='\${actual}' does not match expected enabled (Y/1)" >&2
            exit 1
        elif [ "\${actual}" != "\${expected}" ]; then
            echo "nvidia-rs-boot: loaded nvidia_rs parameter \${param}='\${actual}' does not match expected '\${expected}'" >&2
            exit 1
        fi
    }
    check_nvidia_rs_param compat_chardev_major __BOOL_TRUE__
    check_nvidia_rs_param pci_target "\${PCI_BDF}"
    check_nvidia_rs_param runtime_engines __BOOL_TRUE__
    check_nvidia_rs_param gsp_abi 580
    check_nvidia_rs_param driver_version "\${NV_RS_DRIVER_VERSION}"
    check_nvidia_rs_param ga10x_gsp_rm "\${GA10X_GSP_RM}"
fi

if [ ! -e "/sys/bus/pci/drivers/nvidia_rs/\${PCI_BDF}" ]; then
    echo "\${PCI_BDF}" > /sys/bus/pci/drivers/nvidia_rs/bind 2>/dev/null || true
fi
if [ ! -e "/sys/bus/pci/drivers/nvidia_rs/\${PCI_BDF}" ]; then
    echo "nvidia-rs-boot: failed to bind \${PCI_BDF} to nvidia_rs" >&2
    exit 1
fi

# Ensure standard device node permissions and UVM symlink.
chmod 0666 /dev/nvidiactl /dev/nvidia0 2>/dev/null || true
if [ -e /dev/nvidia-rs-uvm ] && [ ! -e /dev/nvidia-uvm ]; then
    ln -sf nvidia-rs-uvm /dev/nvidia-uvm
fi

if [ "\$STAGE" = "stage1" ]; then
    insmod "\${MOD_DIR}/nvidia_rs_modeset_bridge.ko"
    insmod "\${STOCK_DIR}/nvidia-modeset.ko"
    if [ ! -e /dev/nvidia-modeset ]; then
        mknod -m 0666 /dev/nvidia-modeset c 195 254
    else
        chmod 0666 /dev/nvidia-modeset
    fi
    insmod "\${STOCK_DIR}/nvidia-drm.ko" modeset=1
elif [ "\$STAGE" = "stage2" ]; then
    insmod "\${MOD_DIR}/nvidia_rs_modeset.ko"
    if [ -e /dev/nvidia-rs-modeset ] && [ ! -e /dev/nvidia-modeset ]; then
        ln -sf nvidia-rs-modeset /dev/nvidia-modeset
    fi
    insmod "\${MOD_DIR}/nvidia_rs_drm.ko" modeset=1 compat_drm_name=1
else
    echo "nvidia-rs-boot: unknown stage '\$STAGE'" >&2
    exit 1
fi

udevadm trigger --subsystem-match=drm --action=add || true
udevadm trigger --subsystem-match=misc --action=add || true
udevadm settle --timeout=10 || true
EOF
chmod 0755 /usr/local/sbin/nvidia-rs-boot.sh

cat > /etc/systemd/system/nvidia-rs-boot.service <<'EOF'
[Unit]
Description=Load nvidia_rs desktop driver stack (conditioned on nv_rs_desktop kernel cmdline)
ConditionKernelCommandLine=nv_rs_desktop
DefaultDependencies=no
After=local-fs.target systemd-udev-settle.service
Before=display-manager.service gdm3.service systemd-logind.service multi-user.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/nvidia-rs-boot.sh

[Install]
WantedBy=multi-user.target
EOF
chmod 0644 /etc/systemd/system/nvidia-rs-boot.service
systemctl daemon-reload
systemctl enable nvidia-rs-boot.service

echo "=== 5. Installing GRUB entries (/etc/grub.d/42_nvidia_rs + grub-reboot support) ==="
install -d -m 0755 /etc/default/grub.d
cat > /etc/default/grub.d/42-nvidia-rs-saved.cfg <<'EOF'
# Keep entry 0 (stock Ubuntu + stock nvidia) as permanent default while allowing
# one-shot `sudo grub-reboot "Ubuntu — nvidia_rs Desktop (Stage 1|2)"`.
GRUB_DEFAULT=saved
GRUB_SAVEDEFAULT=false
EOF
chmod 0644 /etc/default/grub.d/42-nvidia-rs-saved.cfg

ROOT_UUID="$(findmnt -no UUID /)"
BOOT_UUID="$(findmnt -no UUID --target /boot)"
BOOT_MNT="$(findmnt -no TARGET --target /boot)"
if [ "${BOOT_MNT}" = "/boot" ]; then
    BOOT_PREFIX=""
else
    BOOT_PREFIX="/boot"
fi
BASE_CMDLINE="$(grep -E '^GRUB_CMDLINE_LINUX_DEFAULT=' /etc/default/grub | head -n 1 | sed -E 's/^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"$/\1/')"
EXTRA_CMDLINE="$(grep -E '^GRUB_CMDLINE_LINUX=' /etc/default/grub | head -n 1 | sed -E 's/^GRUB_CMDLINE_LINUX="(.*)"$/\1/')"

cat > /etc/grub.d/42_nvidia_rs <<EOF
#!/bin/sh
exec tail -n +3 \$0
# Managed by tools/install_desktop_boot.sh — do not edit manually.
menuentry 'Ubuntu — nvidia_rs Desktop (Stage 1)' --class ubuntu --class gnu-linux --class gnu --class os {
	recordfail
	load_video
	set gfxpayload=\$linux_gfx_mode
	insmod gzio
	if [ x\$grub_platform = xxen ]; then insmod xzio; insmod lzopio; fi
	insmod part_gpt
	insmod ext2
	search --no-floppy --fs-uuid --set=root ${BOOT_UUID}
	linux	${BOOT_PREFIX}/vmlinuz-${KVER} root=UUID=${ROOT_UUID} ro ${BASE_CMDLINE} ${EXTRA_CMDLINE} modprobe.blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm nv_rs_desktop=stage1
	initrd	${BOOT_PREFIX}/initrd.img-${KVER}
}

menuentry 'Ubuntu — nvidia_rs Desktop (Stage 2)' --class ubuntu --class gnu-linux --class gnu --class os {
	recordfail
	load_video
	set gfxpayload=\$linux_gfx_mode
	insmod gzio
	if [ x\$grub_platform = xxen ]; then insmod xzio; insmod lzopio; fi
	insmod part_gpt
	insmod ext2
	search --no-floppy --fs-uuid --set=root ${BOOT_UUID}
	linux	${BOOT_PREFIX}/vmlinuz-${KVER} root=UUID=${ROOT_UUID} ro ${BASE_CMDLINE} ${EXTRA_CMDLINE} modprobe.blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm nv_rs_desktop=stage2
	initrd	${BOOT_PREFIX}/initrd.img-${KVER}
}
EOF
chmod 0755 /etc/grub.d/42_nvidia_rs

update-grub
grub-set-default 0

echo "=== 6. Verifying GRUB menu entries (entry 0 must remain stock Ubuntu) ==="
grep -E "^menuentry " /boot/grub/grub.cfg | nl -v 0
fw_file_exists() {
    local rel="$1"
    local dir
    for dir in "/lib/firmware/updates/${KVER}" "/lib/firmware/updates" "/lib/firmware/${KVER}" "/lib/firmware"; do
        if [ -r "${dir}/${rel}" ] || [ -r "${dir}/${rel}.zst" ] || [ -r "${dir}/${rel}.xz" ]; then
            return 0
        fi
    done
    return 1
}
# The stock release the boot script will present, and what nvidia_rs needs for it (same lookup as at boot).
STOCK_VER="$(modinfo -k "${KVER}" -F version nvidia-modeset 2>/dev/null | head -n 1 || true)"
STOCK_VER="${STOCK_VER:-580.178.04}"
BOOT_SUFFIX=580
REL_FW_DIR=""
REL_FW_FILES=""
# shellcheck source=nvrs_releases.sh
. "${REPO_ROOT}/tools/nvrs_releases.sh"
if nvrs_release "${STOCK_VER}"; then
    echo "Stock release ${STOCK_VER}: ${R_INTERFACE}"
    [ -z "${R_BOOT_SUFFIX}" ] || BOOT_SUFFIX="${R_BOOT_SUFFIX}"
    if [ "${R_FW_SOURCE}" = installed ]; then
        REL_FW_DIR="nvidia/${R_GSP_RM}"
        REL_FW_FILES="${R_FW_FILES}"
    fi
    [ "${R_TRIAL}" = 1 ] || echo "NOTE: ${STOCK_VER}: ${R_STATUS}"
    [ "${R_OPEN_ITEMS}" = 0 ] || echo "NOTE: ${STOCK_VER}'s driver profile has ${R_OPEN_ITEMS} open report items (reports/driver-profiles/${STOCK_VER}.md)"
else
    case "${STOCK_VER}" in
        580.*) echo "Stock release ${STOCK_VER}: not in the release table; the boot script passes driver_version=${STOCK_VER} as before" ;;
        *) echo "WARNING: nvidia_rs has no path for the stock release ${STOCK_VER}; the boot script will refuse to load it (tools/driver_profile.py add, docs/DRIVER_PROFILES.md)" ;;
    esac
fi
case "${STOCK_VER}" in
    580.*) ;;
    *) echo "WARNING: the nvidia_rs display stack speaks the 580.178.04 NVKMS interface only; with stock ${STOCK_VER} both desktop stages stop before loading anything" ;;
esac
if [ -r "/sys/bus/pci/devices/${PCI_BDF}/device" ]; then
    PCI_DEV_HEX="$(cat "/sys/bus/pci/devices/${PCI_BDF}/device" 2>/dev/null || echo 0)"
    PCI_DEV_NUM=$((PCI_DEV_HEX))
    if [ "${PCI_DEV_NUM}" -ge $((0x2680)) ] && [ "${PCI_DEV_NUM}" -le $((0x28ff)) ]; then
        MISSING_ADA_FW=""
        for fw in "bootloader-${BOOT_SUFFIX}.bin" "booter_load-${BOOT_SUFFIX}.bin" "booter_unload-${BOOT_SUFFIX}.bin"; do
            if ! fw_file_exists "nvidia/ad102/gsp/${fw}"; then
                MISSING_ADA_FW="${MISSING_ADA_FW} ${fw}"
            fi
        done
        # the sec2 fallback exists for the 580 files only (a driver profile loads nvidia/ad102/gsp/ only)
        if ! fw_file_exists "nvidia/ad102/gsp/scrubber-${BOOT_SUFFIX}.bin" && \
           { [ "${BOOT_SUFFIX}" != 580 ] || ! fw_file_exists "nvidia/ad102/sec2/scrubber-580.bin"; }; then
            MISSING_ADA_FW="${MISSING_ADA_FW} scrubber-${BOOT_SUFFIX}.bin"
        fi
        if [ -n "${MISSING_ADA_FW}" ]; then
            # 580: any 580 DKMS tree as before; a release with its own booters: that release's
            RM_OBJ_HINT="$(find /usr/src -maxdepth 3 -path "/usr/src/nvidia-${BOOT_SUFFIX}*/nvidia/nv-kernel.o_binary" 2>/dev/null | head -n 1 || true)"
            if [ -z "${RM_OBJ_HINT}" ]; then
                if [ "${BOOT_SUFFIX}" = 580 ]; then
                    RM_OBJ_HINT="/usr/src/nvidia-580.178.04/nvidia/nv-kernel.o_binary"
                else
                    RM_OBJ_HINT="<kernel-open/nvidia/nv-kernel.o_binary of NVIDIA-Linux-x86_64-${BOOT_SUFFIX}.run>"
                fi
            fi
            echo ""
            echo "WARNING: Ada Lovelace (RTX 40 series, PCI ${PCI_BDF} dev=${PCI_DEV_HEX}) detected, but"
            echo "         /lib/firmware/nvidia/ad102/gsp/ is missing:${MISSING_ADA_FW}"
            echo "         Extract the ${BOOT_SUFFIX} Ada GSP boot/scrubber ucode before booting"
            echo "         (tools/ada_single_gpu_trial.sh prepare does this and checks the recorded digests):"
            echo "           sudo python3 ${REPO_ROOT}/tools/extract_gsp_boot_ucode.py \\"
            echo "               --rm-object \"${RM_OBJ_HINT}\" \\"
            echo "               --chip ad102 --suffix ${BOOT_SUFFIX} --out-dir /lib/firmware/nvidia"
        fi
        for fw in ${REL_FW_FILES}; do
            if ! fw_file_exists "${REL_FW_DIR}/${fw}"; then
                echo "WARNING: /lib/firmware/${REL_FW_DIR}/${fw} is missing (it comes with the installed ${STOCK_VER} driver)"
            fi
        done
    elif { [ "${PCI_DEV_NUM}" -ge $((0x2b80)) ] && [ "${PCI_DEV_NUM}" -le $((0x2dff)) ]; } || \
         { [ "${PCI_DEV_NUM}" -ge $((0x2f00)) ] && [ "${PCI_DEV_NUM}" -le $((0x2fff)) ]; }; then
        MISSING_BW_FW=""
        for fw in bootloader-580.bin fmc-580.bin; do
            if ! fw_file_exists "nvidia/gb202/gsp/${fw}"; then
                MISSING_BW_FW="${MISSING_BW_FW} ${fw}"
            fi
        done
        if [ -n "${MISSING_BW_FW}" ]; then
            RM_OBJ_HINT="$(find /usr/src -maxdepth 3 -path '/usr/src/nvidia-580*/nvidia/nv-kernel.o_binary' 2>/dev/null | head -n 1 || true)"
            [ -n "${RM_OBJ_HINT}" ] || RM_OBJ_HINT="/usr/src/nvidia-580.178.04/nvidia/nv-kernel.o_binary"
            echo ""
            echo "WARNING: Blackwell (RTX 50 series, PCI ${PCI_BDF} dev=${PCI_DEV_HEX}) detected, but"
            echo "         /lib/firmware/nvidia/gb202/gsp/ is missing:${MISSING_BW_FW}"
            echo "         Extract 580 Blackwell GSP-FMC ucode before booting:"
            echo "           sudo python3 ${REPO_ROOT}/tools/extract_gsp_boot_ucode.py \\"
            echo "               --rm-object \"${RM_OBJ_HINT}\" \\"
            echo "               --chip gb202 --out-dir /lib/firmware/nvidia"
        fi
    fi
fi
echo ""
echo "Installed cleanly. Permanent default remains entry 0 (stock Ubuntu + stock nvidia)."
echo "To boot once into nvidia_rs Stage 1:"
echo "  sudo grub-reboot 'Ubuntu — nvidia_rs Desktop (Stage 1)'"
echo "To boot once into nvidia_rs Stage 2 (zero stock modules):"
echo "  sudo grub-reboot 'Ubuntu — nvidia_rs Desktop (Stage 2)'"
