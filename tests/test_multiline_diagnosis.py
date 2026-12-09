"""Positive saved-shape checks and independently corrupted multi-row structures."""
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
import mtef_diagnose as diagnosis
import mtef_multiline as multiline
import mtef_nodes as nodes
import mtef_read as reader
from test_local import document, compound

GATHERED = r"\begin{gathered}x=1+2\\y=3\end{gathered}"
ALIGNED = r"\begin{aligned}a=b&=c\\x&=y=z\end{aligned}"


def mutate(data, name, field_offset, value, predicate=lambda r: True):
    result = bytearray(data)
    record = next(r for r in reader.read(data)["records"] if r["name"] == name and predicate(r))
    result[record["offset"] + field_offset] = value
    return bytes(result)


class MultilineDiagnosisTests(unittest.TestCase):
    def assert_match(self, tex, data=None):
        payload = multiline.build_multiline_mtef(tex) if data is None else data
        report = diagnosis.diagnose(payload, tex)
        self.assertEqual(report["verdict"], "ok", report)
        self.assertEqual(report["suggested_channel"], "keep")
        self.assertTrue(report["tex_compared"])
        self.assertTrue(report["tex_surface"])
        self.assertEqual(report["tex_compared_via"], "native_multiline")
        self.assertEqual(report["flags"], [])
        return report

    def assert_mismatch(self, payload, expected, flag=None):
        before = bytes(payload)
        report = diagnosis.diagnose(payload, expected)
        self.assertEqual(report["verdict"], "degraded", report)
        self.assertTrue(report["tex_compared"])
        self.assertEqual(report["suggested_channel"], "native_multiline")
        self.assertIn("first_difference", report)
        if flag:
            self.assertIn(flag, [f["code"] for f in report["flags"]])
        self.assertEqual(payload, before)
        return report

    def test_gathered_is_compared_and_retained(self):
        report = self.assert_match(GATHERED)
        self.assertEqual(report["request"], {"rows": 2, "align_a": 2, "align_b": 1})

    def test_marked_alignment_can_anchor_at_a_second_relation(self):
        report = self.assert_match(ALIGNED)
        self.assertEqual(report["saved_multiline"]["align_a"], 4)

    def test_unmarked_and_split_alignment_are_compared(self):
        for tex in (r"x=1\\=2", r"\begin{split}x&=1\\&=2\end{split}"):
            with self.subTest(tex=tex):
                self.assert_match(tex)

    def test_nested_template_lines_are_not_counted_as_formula_rows(self):
        tex = r"\begin{gathered}\frac{x_1}{\sqrt[3]{y}}\\\sum_{i=1}^n i\end{gathered}"
        report = self.assert_match(tex)
        self.assertEqual(report["request"]["rows"], 2)
        self.assertEqual(report["saved_multiline"]["rows"], 2)

    def test_explicit_style_uses_saved_nondefault_font_family(self):
        tex = r"\begin{gathered}\mathbf{x}+\bm{y}\\\bm{z}\end{gathered}"
        self.assert_match(tex, multiline.build_multiline_mtef(tex, style_font="Arial"))

    def test_centering_a_relation_aligned_block_is_detected(self):
        wrong = mutate(multiline.build_multiline_mtef(ALIGNED), "PILE", 2, 2)
        self.assert_mismatch(wrong, ALIGNED, "pile-alignment-mismatch")

    def test_relation_aligning_gathered_is_also_detected(self):
        wrong = mutate(multiline.build_multiline_mtef(GATHERED), "PILE", 2, 4)
        self.assert_mismatch(wrong, GATHERED, "pile-alignment-mismatch")

    def test_dropped_row_is_detected(self):
        wrong = multiline.build_multiline_mtef(r"x&=1\\y&=2")
        self.assert_mismatch(wrong, r"x&=1\\y&=2\\z&=3", "pile-row-count-mismatch")

    def test_wrong_row_contents_and_same_flat_text_with_other_row_boundaries(self):
        for actual, expected in ((r"x&=1\\y&=9", r"x&=1\\y&=2"),
                                 (r"\begin{gathered}ab\\cd\end{gathered}",
                                  r"\begin{gathered}abc\\d\end{gathered}")):
            with self.subTest(actual=actual):
                self.assert_mismatch(multiline.build_multiline_mtef(actual), expected, "pile-structure-mismatch")

    def test_missing_or_moved_explicit_marks_are_not_replaced_by_automatic_alignment(self):
        for actual in (r"a=b=c\\x=y=z", r"a&=b=c\\x&=y=z"):
            with self.subTest(actual=actual):
                self.assert_mismatch(multiline.build_multiline_mtef(actual), ALIGNED, "pile-structure-mismatch")

    def test_wrong_nonprinting_marker_typeface_is_detected(self):
        # 152 looks identical in a MathML export, but is not the native 151 alignment mark.
        wrong = mutate(multiline.build_multiline_mtef(ALIGNED), "CHAR", 2, 152,
                       lambda r: r["code"] == 0xef00)
        self.assert_mismatch(wrong, ALIGNED, "pile-structure-mismatch")

    def test_wrong_explicit_bold_slant_is_detected_inside_a_row(self):
        tex = r"\begin{gathered}\bm{x}\\y\end{gathered}"
        wrong = mutate(multiline.build_multiline_mtef(tex), "FONT_STYLE_DEF", 2, 1,
                       lambda r: r["style_bits"] == 3)
        self.assert_mismatch(wrong, tex, "pile-structure-mismatch")

    def test_wrong_effective_size_in_a_later_row_is_detected(self):
        tex = r"x=2^3\\y=4"
        payload = multiline.build_multiline_mtef(tex)
        offset = next(r["offset"] for r in reader.read(payload)["records"]
                      if r["name"] == "CHAR" and r["code"] == ord("y"))
        wrong = payload[:offset] + bytes([11]) + payload[offset:]  # SUB before the second-row base
        self.assert_mismatch(wrong, tex, "pile-structure-mismatch")

    def test_replacing_a_native_stack_with_a_matrix_or_single_row_is_detected(self):
        from test_mtef_diagnose import matrix_mtef
        for payload in (matrix_mtef(2, 1, cells=2), nodes.build_equation_mtef("x=1")):
            self.assert_mismatch(payload, GATHERED, "pile-missing")

    def test_without_expected_tex_centering_is_not_a_mismatch(self):
        report = diagnosis.diagnose(multiline.build_multiline_mtef(GATHERED))
        self.assertEqual(report["verdict"], "ok")
        self.assertFalse(report["tex_compared"])
        self.assertEqual(report["suggested_channel"], "supply_tex")
        self.assertEqual(report["notes"][0]["code"], "pile-intent-unknown")

    def test_unsupported_rows_remain_uncompared_with_unassessed_fallback(self):
        for tex in (r"x&=\acute{y}\\z&=2", r"a&=b&=c\\d&=e&=f"):
            report = diagnosis.diagnose(multiline.build_multiline_mtef(GATHERED), tex)
            self.assertFalse(report["tex_compared"])
            self.assertFalse(report["tex_surface"])
            self.assertEqual(report["verdict"], "ok")  # only intrinsic checks ran
            self.assertEqual(report["suggested_channel"], "review_routes")
            self.assertEqual(report["fallback"]["status"], "unassessed")

    def test_summary_counts_multiline_repair_advice(self):
        report = diagnosis.diagnose(multiline.build_multiline_mtef(GATHERED), ALIGNED)
        summary = diagnosis.summarize([report])
        self.assertFalse(summary["ready"])
        self.assertEqual(summary["suggested_channels"]["native_multiline"], 1)


class MultilineMcpTests(unittest.TestCase):
    def test_mapped_multiline_objects_are_compared_offline_and_document_is_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            source, manifest = Path(folder) / "source.docx", Path(folder) / "diagnosis.json"
            document(source)
            with zipfile.ZipFile(source) as archive:
                parts = {name: archive.read(name) for name in archive.namelist()}
            for i, tex in enumerate((GATHERED, ALIGNED), 1):
                parts[f"word/embeddings/object{i}.bin"] = compound(multiline.build_multiline_mtef(tex)[1:])
            with zipfile.ZipFile(source, "w") as archive:
                for name, data in parts.items():
                    archive.writestr(name, data)
            snapshot = local.inspect_document(source)
            plan = {"schema_version": 1, "source_sha256": snapshot["source_sha256"], "equations": []}
            for row, tex in zip(snapshot["equations"], (GATHERED, ALIGNED)):
                plan["equations"].append({"id": str(row["index"]), "tex": tex,
                    "target": {k: row[k] for k in ("part", "index", "native_sha256")}})
            plan["equations"].reverse()
            manifest.write_text(json.dumps(plan), encoding="utf-8")
            before = source.read_bytes()
            with patch.object(mcp_server, "_invoke_bridge", side_effect=AssertionError("diagnosis started Office")), \
                 patch.object(mcp_server, "_ensure_powershell", side_effect=AssertionError("offline setup")):
                response = mcp_server._call_tool("diagnose_mathtype_equations", {
                    "input_path": str(source), "manifest_path": str(manifest)})
            result = response["structuredContent"]
            self.assertFalse(response["isError"])
            self.assertTrue(result["summary"]["ready"])
            self.assertEqual([r["manifest_id"] for r in result["equations"]], ["1", "2"])
            self.assertTrue(all(r["tex_compared"] and r["verdict"] == "ok" for r in result["equations"]))
            self.assertEqual(source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
