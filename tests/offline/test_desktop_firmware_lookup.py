"""fw_file_exists in tools/desktop_release.sh: the directories request_firmware searches, firmware_class.path first
(drivers/base/firmware_loader/main.c, fw_path). Reads only files, so no sandbox is needed."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
KVER = "6.11.0-9-generic"
NAME = "nvidia/ad102/gsp/scrubber-580.bin"


def found(files, custom=None, config=""):
    """Whether fw_file_exists finds NAME with FILES (paths relative to the firmware root) installed and, with
    CUSTOM, firmware_class.path set to a directory holding CUSTOM (a name relative to it, e.g. NAME or NAME.zst).
    CONFIG is the target kernel's configuration text (NV_RS_KERNEL_CONFIG)."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        root = work / "firmware"
        root.mkdir()
        for relative in files:
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).touch()
        param = work / "path"
        param.write_text("")
        if custom is not None:
            (work / "custom" / custom).parent.mkdir(parents=True)
            (work / "custom" / custom).touch()
            param.write_text(str(work / "custom") + "\n")
        (work / "config").write_text("# kernel configuration\n" + config)
        result = subprocess.run(
            ["bash", "-c", '. "$1"; NV_RS_FIRMWARE_DIR="$2" NV_RS_FW_PATH_PARAM="$3" NV_RS_KERNEL_CONFIG="$4" '
             'fw_file_exists "$5" "$6"',
             "found", str(ROOT / "tools/desktop_release.sh"), str(root), str(param), str(work / "config"), KVER, NAME],
            capture_output=True, text=True, timeout=10)
        if result.returncode not in (0, 1):
            raise AssertionError(result.stderr)
        return result.returncode == 0


class FirmwareLookupTests(unittest.TestCase):
    def test_the_standard_tree(self):
        for relative in (f"updates/{KVER}/{NAME}", f"updates/{NAME}", f"{KVER}/{NAME}", NAME):
            with self.subTest(relative=relative):
                self.assertTrue(found([relative]))
        self.assertFalse(found([]))
        self.assertFalse(found([f"6.8.0-45-generic/{NAME}"]))

    def test_firmware_class_path_is_searched_too(self):
        # A firmware set only in the kernel's configured custom directory is found; the standard tree still counts.
        self.assertTrue(found([], custom=NAME))
        self.assertTrue(found([NAME], custom=None))

    def test_a_compressed_file_counts_only_when_the_kernel_decompresses_it(self):
        # As nv_rs_firmware_installed in kernel-open/nvidia/ga10x_adapter.c: .zst with FW_LOADER_COMPRESS_ZSTD, .xz
        # with FW_LOADER_COMPRESS_XZ (or FW_LOADER_COMPRESS before 5.19); without the option only the file itself.
        zstd = "CONFIG_FW_LOADER_COMPRESS=y\nCONFIG_FW_LOADER_COMPRESS_ZSTD=y\n"
        xz = "CONFIG_FW_LOADER_COMPRESS=y\nCONFIG_FW_LOADER_COMPRESS_XZ=y\n"
        for directory in (f"updates/{KVER}/", "updates/", f"{KVER}/", ""):
            with self.subTest(directory=directory):
                self.assertFalse(found([directory + NAME + ".zst"]))
                self.assertFalse(found([directory + NAME + ".zst"], config=xz))
                self.assertTrue(found([directory + NAME + ".zst"], config=zstd))
                self.assertFalse(found([directory + NAME + ".xz"], config=zstd))
                self.assertTrue(found([directory + NAME + ".xz"], config=xz))
        # the custom directory follows the same rule
        self.assertFalse(found([], custom=NAME + ".zst"))
        self.assertTrue(found([], custom=NAME + ".zst", config=zstd))
        # an uncompressed file needs no option
        self.assertTrue(found([NAME], config=""))


if __name__ == "__main__":
    unittest.main()
