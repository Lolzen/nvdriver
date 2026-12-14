"""fw_file_exists in tools/desktop_release.sh: the directories request_firmware searches, firmware_class.path first
(drivers/base/firmware_loader/main.c, fw_path). Reads only files, so no sandbox is needed."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
KVER = "6.11.0-9-generic"
NAME = "nvidia/ad102/gsp/scrubber-580.bin"


def found(files, custom=None):
    """Whether fw_file_exists finds NAME with FILES (paths relative to the firmware root) installed and, with
    CUSTOM, firmware_class.path set to a directory holding NAME."""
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
            (work / "custom" / NAME).parent.mkdir(parents=True)
            (work / "custom" / NAME).touch()
            param.write_text(str(work / "custom") + "\n")
        result = subprocess.run(
            ["bash", "-c", '. "$1"; NV_RS_FIRMWARE_DIR="$2" NV_RS_FW_PATH_PARAM="$3" fw_file_exists "$4" "$5"',
             "found", str(ROOT / "tools/desktop_release.sh"), str(root), str(param), KVER, NAME],
            capture_output=True, text=True, timeout=10)
        if result.returncode not in (0, 1):
            raise AssertionError(result.stderr)
        return result.returncode == 0


class FirmwareLookupTests(unittest.TestCase):
    def test_the_standard_tree(self):
        for relative in (f"updates/{KVER}/{NAME}", f"updates/{NAME}", f"{KVER}/{NAME}", NAME, NAME + ".zst"):
            with self.subTest(relative=relative):
                self.assertTrue(found([relative]))
        self.assertFalse(found([]))
        self.assertFalse(found([f"6.8.0-45-generic/{NAME}"]))

    def test_firmware_class_path_is_searched_too(self):
        # A firmware set only in the kernel's configured custom directory is found; the standard tree still counts.
        self.assertTrue(found([], custom=True))
        self.assertTrue(found([NAME], custom=None))


if __name__ == "__main__":
    unittest.main()
