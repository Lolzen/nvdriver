"""The GPU the desktop scripts work on without NV_RS_PCI_TARGET: the reload keeps the one nvidia_rs drives, and without
one it and the install keep the installed boot hook's, instead of moving to 0000:01:00.0 on a machine set up for
another."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ReloadTargetTests(unittest.TestCase):
    def target(self, bound=(), hook=None, given="", function="nv_rs_reload_target"):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            driver = work / "nvidia_rs"
            driver.mkdir()
            for name in (*bound, "module", "bind", "new_id"):
                (driver / name).touch()
            if hook is not None:
                (work / "hook.sh").write_text(hook)
            script = (f"set -euo pipefail\n. {ROOT / 'tools/desktop_release.sh'}\nNV_RS_BOOT_HOOK={work}/hook.sh\n"
                      f'target="$({function})" || exit 1\nprintf "%s" "$target"\n')
            return subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False, timeout=10,
                                  env={"PATH": "/usr/bin:/bin", "NV_RS_PCI_DRIVER": str(driver),
                                       "NV_RS_PCI_TARGET": given})

    def test_order(self):
        hook = "#!/usr/bin/env bash\nPCI_BDF=0000:0d:00.0\nFORM=615\n"
        for expected, options in (
            ("0000:02:00.0", {"given": "0000:02:00.0", "bound": ("0000:0a:00.0", "0000:0b:00.0"), "hook": hook}),
            ("0000:0a:00.0", {"bound": ("0000:0a:00.0",), "hook": hook}),
            ("0000:0d:00.0", {"hook": hook}),
            ("0000:01:00.0", {"hook": "#!/usr/bin/env bash\nFORM=580\n"}),
            ("0000:01:00.0", {}),
        ):
            with self.subTest(expected=expected, options=options):
                result = self.target(**options)
                self.assertEqual((result.returncode, result.stdout), (0, expected), result.stderr)

    def test_several_gpus_are_refused(self):
        result = self.target(bound=("0000:0a:00.0", "0000:0b:00.0"))
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertIn("nvidia_rs drives 0000:0a:00.0 0000:0b:00.0", result.stderr)
        self.assertIn("NV_RS_PCI_TARGET", result.stderr)

    def test_the_scripts_ask_before_they_use_the_target(self):
        for script, call in (("reload_stage1.sh", 'PCI_BDF="$(nv_rs_reload_target)" || exit 1\n'),
                             ("install_desktop_boot.sh", 'PCI_BDF="${NV_RS_PCI_TARGET:-$(nv_rs_saved_target)}"\n')):
            source = (ROOT / "tools" / script).read_text()
            with self.subTest(script=script):
                self.assertEqual(source.count("\nPCI_BDF="), 1)
                self.assertLess(source.index(call), source.index("${PCI_BDF}"))


if __name__ == "__main__":
    unittest.main()
