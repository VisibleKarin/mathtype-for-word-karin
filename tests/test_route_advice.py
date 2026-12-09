"""Writer coverage must not close untested routes or start Office as a fallback."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mathtype_local as local
import mcp_server
import mtef_diagnose as diagnose
import mtef_nodes as nodes
import mtef_tier as tier
from test_local import compound, document


class RouteAdviceTests(unittest.TestCase):
    def assert_unassessed(self, fallback):
        self.assertEqual(fallback["status"], "unassessed")
        self.assertEqual(set(fallback["established_routes"]), {
            "render_mathtype_word_document", "replace_mathtype_equation_beside",
            "replace_mathtype_equations"})
        self.assertTrue(fallback["silent_only"])
        self.assertTrue(fallback["validation_required"])

    def test_native_refusals_leave_translator_and_donor_options_open(self):
        for tex in (r"\acute{x}", r"\begin{matrix}a&b\\c&d\end{matrix}",
                    r"\begin{cases}x&y\\z&w\end{cases}", "x'", r"\left(x\right)",
                    r"a&=b&=c\\d&=e&=f"):
            with self.subTest(tex=tex):
                report = tier.classify(tex)
                self.assertEqual(report["tier"], "C")
                self.assert_unassessed(report["fallback"])
                self.assertFalse(report["desktop"]["needed"])
                self.assertEqual(report["desktop"]["steps"], [])
                self.assertEqual(report["desktop"]["status"], "conditional")

    def test_supported_single_and_multirow_inputs_keep_their_tiers(self):
        for tex, expected in ((r"\frac23", "A"), (r"\bm{x}", "A"),
                              (r"\begin{gathered}x\\y\end{gathered}", "B"),
                              (r"x&=1\\&=2", "B")):
            with self.subTest(tex=tex):
                result = tier.classify(tex)
                self.assertEqual(result["tier"], expected)
                self.assertNotIn("desktop", result)
                self.assertNotIn("fallback", result)

    def test_source_review_does_not_modify_or_accept_unsupported_source(self):
        for tex in (r"a=b\\\\=c", r"a+b\\c+d", r"x={y"):
            report = tier.classify(tex)
            self.assertEqual(report["tex"], tex)
            self.assertEqual(report["tier"], "C")
            self.assertIsNotNone(report["desktop"]["cheaper_fix"])
            self.assertFalse(report["desktop"]["needed"])

    def test_writer_refusal_propagates_the_same_fallback_contract(self):
        payload = tier.refusal(r"\acute{x}", "unsupported accent", 3)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["index"], 3)
        self.assert_unassessed(payload["fallback"])
        self.assertEqual(payload["fallback"], payload["refused"]["fallback"])
        self.assertFalse(payload["desktop"]["needed"])

    def test_unsupported_comparison_does_not_require_desktop_or_claim_tex_verified(self):
        report = diagnose.diagnose(nodes.build_equation_mtef("x"), r"\acute{x}")
        self.assertFalse(report["tex_compared"])
        self.assertFalse(report["tex_surface"])
        self.assertEqual(report["suggested_channel"], diagnose.REVIEW_ROUTES)
        self.assert_unassessed(report["fallback"])

    def test_unreadable_data_needs_source_if_none_was_provided(self):
        self.assertEqual(diagnose.diagnose(b"\x01")["suggested_channel"], diagnose.SUPPLY_TEX)
        report = diagnose.diagnose(b"\x01", "x")
        self.assertEqual(report["verdict"], diagnose.UNREADABLE)
        self.assertEqual(report["suggested_channel"], diagnose.REVIEW_ROUTES)

    def test_summary_exposes_the_new_advisory_channel(self):
        report = diagnose.diagnose(nodes.build_equation_mtef("x"), r"\acute{x}")
        self.assertEqual(diagnose.summarize([report])["suggested_channels"]["review_routes"], 1)


class McpBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "source.docx"
        self.plan = Path(self.tmp.name) / "plan.json"
        self.output = Path(self.tmp.name) / "output.docx"
        document(self.source)
        with zipfile.ZipFile(self.source) as archive:
            parts = {name: archive.read(name) for name in archive.namelist()}
        for i, tex in enumerate(("x", "y"), 1):
            parts[f"word/embeddings/object{i}.bin"] = compound(nodes.build_equation_mtef(tex)[1:])
        with zipfile.ZipFile(self.source, "w") as archive:
            for name, value in parts.items():
                archive.writestr(name, value)
        self.inspection = local.inspect_document(self.source)
        self.target = {key: self.inspection["equations"][0][key]
                       for key in ("part", "index", "native_sha256")}

    def test_mcp_classification_and_diagnosis_are_read_only_and_office_free(self):
        self.plan.write_text(json.dumps({"schema_version": 1,
            "source_sha256": self.inspection["source_sha256"],
            "equations": [{"id": "a", "tex": r"\acute{x}", "target": self.target}]}), encoding="utf-8")
        before = self.source.read_bytes()
        with patch.object(mcp_server, "_ensure_powershell", side_effect=AssertionError("unexpected prerequisite")), \
             patch.object(mcp_server, "_invoke_bridge", side_effect=AssertionError("unexpected Office")):
            classified = mcp_server._call_tool("classify_mathtype_tex", {"tex": r"\acute{x}"})["structuredContent"]
            diagnosed = mcp_server._call_tool("diagnose_mathtype_equations", {
                "input_path": str(self.source), "manifest_path": str(self.plan)})["structuredContent"]
        self.assertFalse(classified["desktop"]["needed"])
        self.assertEqual(diagnosed["equations"][0]["suggested_channel"], "review_routes")
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(self.output.exists())

    def test_native_mcp_refusal_never_automatically_tries_another_route(self):
        self.plan.write_text(json.dumps({"schema_version": 1,
            "source_sha256": self.inspection["source_sha256"],
            "operations": [{"tex": r"\acute{x}", "target": self.target, "full_size_pt": 12}]}), encoding="utf-8")
        before = self.source.read_bytes()
        with patch.object(mcp_server, "_ensure_powershell", return_value=None), \
             patch.object(mcp_server, "_invoke_bridge", side_effect=AssertionError("unexpected Office")), \
             patch.object(mcp_server, "_refuse_during_render_job", return_value=None):
            result = mcp_server._call_tool("replace_mathtype_native_math", {
                "input_path": str(self.source), "output_path": str(self.output),
                "manifest_path": str(self.plan)})
        payload = result["structuredContent"]
        self.assertTrue(result["isError"])
        self.assertEqual(payload["tier"], "C")
        self.assertFalse(payload["desktop"]["needed"])
        self.assertEqual(payload["fallback"]["status"], "unassessed")
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
