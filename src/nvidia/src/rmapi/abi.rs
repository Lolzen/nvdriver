//! The userspace RM API the driver presents: 580.178.04 (default) or 615.71.09 (module parameter
//! `ga10x_gsp_rm=615`, where GSP-RM 615.71.09 runs and the installed userspace is 615.71.09).
//!
//! What differs between the two, as far as the RM API escape surface goes:
//!
//! * the control tables (`tables_615`: exported methods, NVOC ancestry, resource list), decoded from the
//!   615.71.09 `nv-kernel.o_binary` by `tools/decode_rmapi_tables.py`, the decoder that reproduces the
//!   580.178.04 dossier exactly;
//! * the build identity strings and changelists (`.rodata` of the 615 objects). The stock 615 driver on the
//!   RTX 4090 is the open-kernel flavor, whose `cliresCtrlCmdSystemGetBuildVersionV2_IMPL` stores
//!   `changelistNumber` 0 and `officialChangelistNumber` 0x025164fa (one 64-bit store of 0x025164fa00000000;
//!   a non-buildmeister build, `NV_BUILD_CHANGELIST_NUM` = `NV_BUILD_CL` = 0), and the captured `0x101` reply
//!   carries exactly that [O]; the proprietary flavor (`_nv020310rm`) stores 0x025164fa in both, as 580's
//!   `_nv019691rm` does 0x024ae753.
//!
//! The escape parameter blocks (`NVOS*`, `nv_ioctl_*`) are identical in both trees
//! (`tools/diff_rm_layouts_615.py --set userspace`).

use core::sync::atomic::{AtomicU32, Ordering};

use crate::resources::{self, ResourceDescriptor};
use crate::rmapi::control_table::{ControlMethod, ANCESTORS, METHODS};
use crate::rmapi::tables_615::{ANCESTORS_615, METHODS_615, RESOURCES_615};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Abi {
    R580,
    R615,
}

static ACTIVE: AtomicU32 = AtomicU32::new(580);

/// Selects the interface; called once at module load, before the device nodes exist.
pub fn set(abi: Abi) {
    ACTIVE.store(
        match abi {
            Abi::R580 => 580,
            Abi::R615 => 615,
        },
        Ordering::Release,
    );
}

pub fn current() -> Abi {
    if ACTIVE.load(Ordering::Acquire) == 615 {
        Abi::R615
    } else {
        Abi::R580
    }
}

/// The build identity `0x101` and `0x13e` report.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Identity {
    pub driver_version: &'static [u8],
    pub driver_version_z: &'static [u8],
    pub version: &'static [u8],
    pub version_z: &'static [u8],
    pub branch: &'static [u8],
    pub title: &'static [u8],
    pub title_z: &'static [u8],
    /// `changelistNumber` and `officialChangelistNumber`.
    pub changelist: u32,
    pub official_changelist: u32,
}

pub const IDENTITY_615: Identity = Identity {
    driver_version: b"615.71.09",
    driver_version_z: b"615.71.09\0",
    version: b"rel/gpu_drv/r615/r616_69-202",
    version_z: b"rel/gpu_drv/r615/r616_69-202\0",
    branch: b"r616_69",
    title: b"Private r616_69 rel/gpu_drv/r615/r616_69-202 unknown",
    title_z: b"Private r616_69 rel/gpu_drv/r615/r616_69-202 unknown\0",
    changelist: 0,
    official_changelist: 0x0251_64fa,
};

pub const IDENTITY_580: Identity = Identity {
    driver_version: crate::rmapi::client::DRIVER_VERSION,
    driver_version_z: crate::rmapi::client::DRIVER_VERSION_Z,
    version: crate::rmapi::client::VERSION,
    version_z: crate::rmapi::client::VERSION_Z,
    branch: crate::rmapi::client::DRIVER_BRANCH,
    title: crate::rmapi::client::TITLE,
    title_z: crate::rmapi::client::TITLE_Z,
    changelist: crate::rmapi::client::CHANGELIST,
    official_changelist: crate::rmapi::client::CHANGELIST,
};

pub fn identity(abi: Abi) -> &'static Identity {
    match abi {
        Abi::R580 => &IDENTITY_580,
        Abi::R615 => &IDENTITY_615,
    }
}

/// The tables of one interface.
pub struct Tables {
    pub methods: &'static [ControlMethod],
    pub ancestors: &'static [(u32, &'static [u32])],
    pub resources: &'static [ResourceDescriptor],
}

pub fn tables(abi: Abi) -> Tables {
    match abi {
        Abi::R580 => Tables {
            methods: &METHODS,
            ancestors: &ANCESTORS,
            resources: &resources::RESOURCES,
        },
        Abi::R615 => Tables {
            methods: &METHODS_615,
            ancestors: &ANCESTORS_615,
            resources: &RESOURCES_615,
        },
    }
}

/// The resource descriptor of an external class in the active interface.
pub fn resource(class: u32) -> Option<&'static ResourceDescriptor> {
    resource_in(current(), class)
}

pub fn resource_in(abi: Abi, class: u32) -> Option<&'static ResourceDescriptor> {
    tables(abi).resources.iter().find(|r| r.class == class)
}

/// Whether nvdriver's own control body for `cmd` may run on a `size`-byte block. The bodies are
/// 580.178.04 implementations: under the 615 interface one runs only when 580 has the command with
/// exactly this parameter size (a control whose block changed or that 580 lacks is answered
/// NOT_SUPPORTED instead of being read or written with the 580 layout). Equal size is the guard
/// here, not a proof of an equal layout.
pub fn native_body_applies(abi: Abi, cmd: u32, size: u32) -> bool {
    match abi {
        Abi::R580 => true,
        Abi::R615 => crate::rmapi::server::control_info_in(Abi::R580, cmd)
            .is_some_and(|m| m.param_size == size),
    }
}

#[cfg(test)]
#[path = "abi_tests.rs"]
mod tests;
