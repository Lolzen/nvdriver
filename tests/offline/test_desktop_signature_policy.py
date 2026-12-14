"""Signature policy of the desktop scripts (tools/desktop_release.sh): signing is required unless the operator sets
NV_RS_ALLOW_UNSIGNED=1 on a running kernel that loads unsigned modules and no boot entry that loads them enforces
signatures on its command line."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_uninstall_unbind_order import sandbox_works

ROOT = Path(__file__).resolve().parents[2]


def run_policy(function, lockdown=None, allow_unsigned=None, securityfs_mounted=False, files=None):
    """Runs FUNCTION from tools/desktop_release.sh in a sandbox whose /sys/kernel/security/lockdown holds LOCKDOWN
    (absent when None), with no sig_enforce parameter and no Secure Boot (mokutil fails, no EFI variables).
    SECURITYFS_MOUNTED lists securityfs at /sys/kernel/security in /proc/mounts; the sandbox cannot mount one.
    FILES maps absolute sandbox paths to their contents."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "hooks.sh").write_text("mokutil() { return 1; }\n")
        mounts = "securityfs /sys/kernel/security securityfs rw 0 0\n" if securityfs_mounted else ""
        (work / "mounts").write_text(mounts)
        args = [shutil.which("bwrap"), "--unshare-all", "--die-with-parent",
                "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
                "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                "--dev", "/dev", "--dir", "/sys/kernel/security", "--dir", "/proc",
                "--ro-bind", str(work / "mounts"), "/proc/mounts"]
        if lockdown is not None:
            (work / "lockdown").write_text(lockdown + "\n")
            args += ["--ro-bind", str(work / "lockdown"), "/sys/kernel/security/lockdown"]
        for index, (path, text) in enumerate((files or {}).items()):
            (work / f"file{index}").write_text(text)
            args += ["--ro-bind", str(work / f"file{index}"), path]
        args += ["--ro-bind", str(ROOT / "tools/desktop_release.sh"), "/work/desktop_release.sh",
                 "--ro-bind", str(work / "hooks.sh"), "/work/hooks.sh",
                 "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "BASH_ENV", "/work/hooks.sh"]
        if allow_unsigned is not None:
            args += ["--setenv", "NV_RS_ALLOW_UNSIGNED", allow_unsigned]
        args += ["/bin/bash", "-c", f". /work/desktop_release.sh; {function}"]
        return subprocess.run(args, capture_output=True, timeout=10).returncode == 0


def enforcing_argument(cmdline):
    """What nv_rs_cmdline_enforces_signatures prints for CMDLINE, None when it finds nothing (a pure function: no
    sandbox needed)."""
    result = subprocess.run(["bash", "-c", '. "$1"; nv_rs_cmdline_enforces_signatures "$2"', "policy",
                             str(ROOT / "tools/desktop_release.sh"), cmdline],
                            capture_output=True, text=True, timeout=10)
    return result.stdout.strip() if result.returncode == 0 else None


class CommandLinePolicyTests(unittest.TestCase):
    def test_module_sig_enforce(self):
        # A bare bool parameter is true (param_set_bool); values as kstrtobool reads them; - and _ are alike.
        for cmdline in ("ro module.sig_enforce", "ro module.sig_enforce=1", "module.sig_enforce=Y quiet",
                        "module.sig-enforce=on", 'module.sig_enforce="y"', "module.sig_enforce=true"):
            with self.subTest(cmdline=cmdline):
                self.assertIsNotNone(enforcing_argument(cmdline))
        for cmdline in ("ro quiet", "module.sig_enforce=0", "module.sig_enforce=n", "module.sig_enforce=off",
                        "module.sig_enforce=", "xmodule.sig_enforce=1", "*"):
            with self.subTest(cmdline=cmdline):
                self.assertIsNone(enforcing_argument(cmdline))

    def test_enforcement_cannot_be_cleared_later_on_the_line(self):
        # sig_enforce is bool_enable_only: a later false is refused (-EROFS), the first true stays.
        self.assertEqual(enforcing_argument("module.sig_enforce=1 module.sig_enforce=0"), "module.sig_enforce=1")
        self.assertEqual(enforcing_argument("module.sig_enforce=0 module.sig_enforce=1"), "module.sig_enforce=1")

    def test_lockdown(self):
        self.assertEqual(enforcing_argument("ro lockdown=integrity"), "lockdown=integrity")
        self.assertEqual(enforcing_argument("lockdown=confidentiality"), "lockdown=confidentiality")
        self.assertIsNone(enforcing_argument("lockdown=none"))
        self.assertIsNone(enforcing_argument("lockdown"))


@unittest.skipUnless(sandbox_works(), "requires bubblewrap and a usable namespace")
class RunningKernelPolicyTests(unittest.TestCase):
    def test_active_lockdown_level(self):
        # securityfs brackets the active level (security/lockdown/lockdown.c).
        self.assertTrue(run_policy("nv_rs_signature_required", "none [integrity] confidentiality"))
        self.assertTrue(run_policy("nv_rs_signature_required", "none integrity [confidentiality]"))
        self.assertFalse(run_policy("nv_rs_signature_required", "[none] integrity confidentiality"))

    def test_unreadable_lockdown_counts_as_enforcing(self):
        # securityfs neither mounted nor mountable (the sandbox has no /run for the private mount): fail safe.
        self.assertTrue(run_policy("nv_rs_signature_required", None))
        self.assertFalse(run_policy("nv_rs_unsigned_allowed", None, allow_unsigned="1"))

    def test_securityfs_without_lockdown_lsm(self):
        self.assertFalse(run_policy("nv_rs_signature_required", None, securityfs_mounted=True))
        self.assertTrue(run_policy("nv_rs_unsigned_allowed", None, allow_unsigned="1", securityfs_mounted=True))


@unittest.skipUnless(sandbox_works(), "requires bubblewrap and a usable namespace")
class UnsignedOptOutTests(unittest.TestCase):
    def test_signing_is_required_without_the_opt_out(self):
        self.assertFalse(run_policy("nv_rs_unsigned_allowed", "[none] integrity confidentiality"))
        self.assertFalse(run_policy("nv_rs_unsigned_allowed", "[none] integrity confidentiality", allow_unsigned="0"))

    def test_opt_out_on_a_permissive_kernel(self):
        self.assertTrue(run_policy("nv_rs_unsigned_allowed", "[none] integrity confidentiality", allow_unsigned="1"))

    def test_opt_out_refused_on_an_enforcing_kernel(self):
        self.assertFalse(run_policy("nv_rs_unsigned_allowed", "none [integrity] confidentiality", allow_unsigned="1"))

    def test_opt_out_refused_for_an_enforcing_boot_entry(self):
        # The running kernel is permissive, an entry that loads the modules is not.
        permissive = "[none] integrity confidentiality"
        self.assertFalse(run_policy('NV_RS_ENTRY_CMDLINES=("ro quiet" "ro module.sig_enforce=1"); '
                                    "nv_rs_unsigned_allowed", permissive, allow_unsigned="1"))
        self.assertTrue(run_policy('NV_RS_ENTRY_CMDLINES=("ro quiet" "ro module.sig_enforce=0"); '
                                   "nv_rs_unsigned_allowed", permissive, allow_unsigned="1"))


# The scripts read the list with mapfile from a process substitution; this sandbox has no /proc (its /proc/mounts is
# a file), so no /dev/fd either: the same list through a here-string.
PUBLISHED = ("while IFS= read -r line; do NV_RS_ENTRY_CMDLINES+=(\"$line\"); done "
             "<<< \"$(nv_rs_published_cmdlines)\"; ")
STAGE1_ENTRY = ("menuentry 'Ubuntu — nvidia_rs Desktop (Stage 1)' {\n"
                "\tlinux\t/vmlinuz-6.8 root=UUID=r ro lockdown=integrity nv_rs_desktop=stage1\n}\n")
STOCK_ENTRY = "menuentry 'Ubuntu' {\n\tlinux\t/vmlinuz-6.8 root=UUID=r ro module.sig_enforce=1\n}\n"


@unittest.skipUnless(sandbox_works(), "requires bubblewrap and a usable namespace")
class PublishedEntryTests(unittest.TestCase):
    def test_published_menu_and_source_entries(self):
        # Only nvidia_rs entries (nv_rs_desktop=) count: the stock entry loads none of these modules.
        permissive = "[none] integrity confidentiality"
        for path in ("/boot/grub/grub.cfg", "/boot/grub2/grub.cfg", "/etc/grub.d/42_nvidia_rs"):
            with self.subTest(path=path):
                self.assertFalse(run_policy(PUBLISHED +
                                            "nv_rs_unsigned_allowed", permissive, allow_unsigned="1",
                                            files={path: STOCK_ENTRY + STAGE1_ENTRY}))
        self.assertTrue(run_policy(PUBLISHED +
                                   "nv_rs_unsigned_allowed", permissive, allow_unsigned="1",
                                   files={"/boot/grub/grub.cfg": STOCK_ENTRY}))


if __name__ == "__main__":
    unittest.main()
