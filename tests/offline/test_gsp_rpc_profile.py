"""tools/gsp_rpc_profile.py on synthetic trees: explicit member alignment in the layouts, and a dispatch switch
case the extractor cannot classify."""
from pathlib import Path
import importlib.util
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("gsp_rpc_profile", ROOT / "tools/gsp_rpc_profile.py")
profile = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(profile)


def tree(tmp: Path, structures: str = "", kernel_gsp: str = "") -> Path:
    for relative, text in (("src/nvidia/generated/g_rpc-structures.h", structures),
                           ("src/nvidia/generated/g_sdk-structures.h", ""),
                           ("src/nvidia/inc/kernel/vgpu/rpc_headers.h", ""),
                           ("src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c", kernel_gsp)):
        path = tmp / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp


class LayoutAlignment(unittest.TestCase):
    def test_nv_align_bytes_moves_the_member_and_grows_the_structure(self):
        # As GCC lays out `NvU8 a; NvU32 __attribute__((aligned(8))) b;`: b at 8, sizeof 16 (not 4 and 8).
        with tempfile.TemporaryDirectory() as tmp:
            layouts = profile.Layouts(tree(Path(tmp), structures=(
                "typedef struct rpc_x_v01_00 {\n    NvU8 a;\n    NvU32 NV_ALIGN_BYTES(8) b;\n} rpc_x_v01_00;\n"
                "typedef struct rpc_y_v01_00 {\n    NvU8 a;\n    NvU32 b;\n} rpc_y_v01_00;\n")))
            x = layouts.layout("rpc_x_v01_00")
            self.assertEqual([(f["name"], f["offset"]) for f in x["fields"]], [("a", 0), ("b", 8)])
            self.assertEqual((x["bytes"], x["align"]), (16, 8))
            y = layouts.layout("rpc_y_v01_00")
            self.assertEqual([(f["name"], f["offset"]) for f in y["fields"]], [("a", 0), ("b", 4)])
            self.assertEqual(y["bytes"], 8)

    def test_an_annotation_it_cannot_read_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            layouts = profile.Layouts(tree(Path(tmp), structures=(
                "typedef struct rpc_z_v01_00 {\n    NvU8 a;\n    NvU32 __attribute__((aligned(8))) b;\n"
                "} rpc_z_v01_00;\n")))
            with self.assertRaises(KeyError):
                layouts.layout("rpc_z_v01_00")


HANDLERS = """
static void
_kgspRpcPostEvent(OBJGPU *pGpu, OBJRPC *pRpc)
{
    rpc_post_event_v17_00 *rpc_params = &rpc_message->post_event_v17_00;
}
"""


def switch(case_post_event: str) -> str:
    return HANDLERS + """
static NV_STATUS
_kgspProcessRpcEvent(OBJGPU *pGpu, OBJRPC *pRpc)
{
    NV_STATUS nvStatus = NV_OK;
    switch (event)
    {
""" + case_post_event + """
        case NV_VGPU_MSG_EVENT_GSP_INIT_DONE:   // Handled by _kgspRpcRecvPoll.
        default:
            break;
    }
    return nvStatus;
}
"""


class DispatchCases(unittest.TestCase):
    def test_an_immediate_handler_call_is_extracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, _ = profile.dispatch(tree(Path(tmp), kernel_gsp=switch(
                "        case NV_VGPU_MSG_EVENT_POST_EVENT:\n            _kgspRpcPostEvent(pGpu, pRpc);\n"
                "            break;\n")))
            self.assertEqual([(d["event"], d["handler"], d["structure"]) for d in out],
                             [("POST_EVENT", "_kgspRpcPostEvent", "rpc_post_event_v17_00"),
                              ("GSP_INIT_DONE", None, None)])

    def test_a_case_it_cannot_classify_stops_the_extraction(self):
        # A braced case would otherwise drop POST_EVENT from the profile without a word.
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                profile.dispatch(tree(Path(tmp), kernel_gsp=switch(
                    "        case NV_VGPU_MSG_EVENT_POST_EVENT:\n        {\n            _kgspRpcPostEvent(pGpu, pRpc);\n"
                    "            break;\n        }\n")))


if __name__ == "__main__":
    unittest.main()
