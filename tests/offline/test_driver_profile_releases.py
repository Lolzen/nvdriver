#!/usr/bin/env python3
"""Offline tests for the release table of tools/driver_profile.py (`list`, tools/nvrs_releases.sh)."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import driver_profile as dp  # noqa: E402


def shell_release(release: str) -> "dict | None":
    """The R_* variables `nvrs_release RELEASE` sets in tools/nvrs_releases.sh (None when it returns 1)."""
    names = ("R_RELEASE R_PATH R_GSP_RM R_GA10X_GSP_RM R_DRIVER_VERSION R_GSP_ABI R_USERSPACE R_FW_SOURCE "
             "R_FW_FILES R_FW_SHA256 R_RUN R_RUN_SHA256 R_BOOT_SUFFIX R_BOOT_SHA256 R_OPEN_ITEMS R_TRIAL").split()
    script = '. "$1"; nvrs_release "$2" || exit 3\n' + "".join(f'printf "{n}=%s\\n" "${n}"\n' for n in names)
    r = subprocess.run(["sh", "-c", script, "sh", str(dp.RELEASES_SH), release], capture_output=True, text=True)
    if r.returncode == 3:
        return None
    r.check_returncode()
    return dict(line.split("=", 1) for line in r.stdout.splitlines())


class ReleaseTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with dp.reading_data():
            cls.table = dp.release_table()

    def test_shell_table_is_current(self) -> None:
        self.assertEqual(dp.RELEASES_SH.read_text(), dp.render_releases_sh(self.table))

    def test_every_profile_and_the_native_releases_are_listed(self) -> None:
        listed = [r["release"] for r in self.table]
        self.assertEqual(listed, sorted(listed, key=dp.version_key))
        for version in dp.releases():
            self.assertIn(version, listed)
        for version in json.loads(dp.RELEASES_JSON.read_text())["native"]:
            self.assertIn(version, listed)
        self.assertIn("580.178.04", listed)

    def test_module_parameters_express_each_path(self) -> None:
        for r in self.table:
            with self.subTest(release=r["release"]):
                if r["path"] == "profile":
                    # a profile is selected by its exact release and reports it
                    self.assertEqual((r["ga10x_gsp_rm"], r["driver_version"], r["gsp_rm"]),
                                     (r["release"], r["release"], r["release"]))
                    self.assertEqual(r["firmware_files"], ["gsp_ga10x.bin", "ucodes_ga10x.bin"])
                else:
                    # the 580 interface: no profile, the reported release as given
                    self.assertEqual(r["ga10x_gsp_rm"], "580")
                    self.assertEqual(r["driver_version"], r["release"])
                    self.assertTrue(r["gsp_rm"].startswith("580."))
                self.assertEqual(r["gsp_abi"], 580)
                if r["trial"]:
                    # a trial needs to know which AD102 boot ucode to provide and check
                    self.assertIsNotNone(r["boot_suffix"])
                    self.assertEqual(sorted(r["boot_ucode"]), sorted(dp.BOOT_PARTS))

    def test_boot_suffix_follows_the_bytes(self) -> None:
        base = json.loads(dp.RELEASES_JSON.read_text())["native"][dp.BOOT_BASE]["boot_ucode"]["ad102"]
        for r in self.table:
            if r["path"] != "profile":
                continue
            with self.subTest(release=r["release"]):
                self.assertEqual(r["boot_suffix"] == "580", r["boot_ucode"] == base)
                if r["boot_suffix"] != "580":
                    self.assertEqual(r["boot_suffix"], r["release"])
                    # a release with its own boot ucode must say where it comes from
                    self.assertTrue(r["run"] and r["run_sha256"], "no .run recorded to extract the boot ucode from")

    def test_shell_and_json_agree(self) -> None:
        for r in self.table:
            with self.subTest(release=r["release"]):
                sh = shell_release(r["release"])
                self.assertIsNotNone(sh)
                self.assertEqual(sh["R_PATH"], r["path"])
                self.assertEqual(sh["R_GA10X_GSP_RM"], r["ga10x_gsp_rm"])
                self.assertEqual(sh["R_DRIVER_VERSION"], r["driver_version"])
                self.assertEqual(sh["R_BOOT_SUFFIX"], r["boot_suffix"] or "")
                self.assertEqual(sh["R_TRIAL"], "1" if r["trial"] else "0")
        self.assertIsNone(shell_release("999.1.2"))


if __name__ == "__main__":
    unittest.main()
