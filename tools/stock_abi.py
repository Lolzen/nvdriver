"""Target stock-driver ABI selection shared by the bridge conformance checks.

`--target-stock-abi` / `NV_RS_TARGET_STOCK_ABI` accepts a release major (`580`, `620`) or a
full release (`620.73.04`).  580.178.04 stays the parity reference (`version.mk`); 620 is
supported alongside it.  Setting a target makes the exact stock symbol/CRC gate mandatory
(it is never skipped for a release mismatch) and refuses a stock tree of another release.
The modeset check also accepts the majors of the compiled-in driver profiles (`modeset_majors`,
e.g. `615.71.09`); the UVM check keeps `UVM_SYMBOL_COUNT`'s.
"""
from __future__ import annotations

import os
from collections.abc import Iterable
from pathlib import Path

ENV = "NV_RS_TARGET_STOCK_ABI"
# nvUvmInterface* symbols stock nvidia-uvm.ko imports from nvidia.ko, per release major.
UVM_SYMBOL_COUNT = {"580": 76, "620": 79}


def target_abi(arg: str | None, majors: Iterable[str] | None = None) -> str | None:
    """The requested target ('580', '620', '620.73.04', ...), argument first, then environment.

    `majors` is the set of release majors the calling check supports; the default is the UVM bridge's
    (`UVM_SYMBOL_COUNT`), and the modeset check passes its own (`modeset_majors`).
    """
    supported = frozenset(UVM_SYMBOL_COUNT if majors is None else majors)
    value = (arg or os.environ.get(ENV) or "").strip()
    if not value:
        return None
    parts = value.split(".")
    major = parts[0]
    if (
        major not in supported
        or len(parts) not in (1, 3)
        or not all(p.isdigit() for p in parts)
    ):
        raise SystemExit(
            f"ERROR: unsupported target stock ABI {value!r}; expected one of "
            f"{', '.join(sorted(supported))} or a full release such as 620.73.04"
        )
    return value


def modeset_majors(profile_dir: Path) -> frozenset[str]:
    """Release majors the modeset bridge can target: the UVM bridge's, and those of the compiled-in driver profiles
    (`src/nvidia/src/profile/v<major>_<minor>_<patch>.rs`), the releases `kernel-open/modeset_bridge/Kbuild` accepts
    for `NV_RS_MODESET_RELEASE`. The UVM bridge's symbol-count policy (`UVM_SYMBOL_COUNT`) is not widened."""
    majors = set(UVM_SYMBOL_COUNT)
    for profile in profile_dir.glob("v*.rs"):
        major = profile.stem[1:].split("_")[0]
        if major.isdigit():
            majors.add(major)
    return frozenset(majors)


def matches(target: str, stock_version: str) -> bool:
    """True when the stock release is the target release or inside the target major."""
    return stock_version == target or stock_version.startswith(target + ".")


def require_stock_release(target: str | None, stock_version: str) -> None:
    if target is not None and not matches(target, stock_version):
        raise SystemExit(
            f"ERROR: target stock ABI is {target} but the stock nvidia.ko is "
            f"{stock_version or 'of unknown version'}"
        )


def uvm_symbol_count(target: str | None) -> int:
    return UVM_SYMBOL_COUNT[(target or "580").split(".")[0]]
