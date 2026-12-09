"""Mapping must be independent of manifest order, with ambiguous identity left unbound."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import mathtype_local as local
import mcp_server
import mtef_nodes
import mtef_read
from test_local import document, compound


def annotated(tex, annotations):
    data = mtef_nodes.build_equation_mtef(tex)
    for annotation in annotations:
        value = b"TeX Input Language\0" + annotation.encode("ascii") + b"\0"
        data = data[:-1] + bytes([102, len(value)]) + value + b"\0"
    return data


class DiagnosisMappingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name)/"source.docx"
        self.manifest = Path(self.tmp.name)/"diagnosis.json"
        self.fixture()

    def fixture(self, annotations=(("x=1",), ("y=2",))):
        document(self.source)
        with zipfile.ZipFile(self.source) as archive:
            parts = {n: archive.read(n) for n in archive.namelist()}
        for i, (tex, values) in enumerate(zip(("x=1", "y=2"), annotations), 1):
            parts[f"word/embeddings/object{i}.bin"] = compound(annotated(tex, values)[1:])
        with zipfile.ZipFile(self.source, "w") as archive:
            for name, data in parts.items():
                archive.writestr(name, data)
        self.package = local.Package(self.source)

    def entry(self, ident, tex, index=None):
        entry = {"id": ident, "tex": tex}
        if index is not None:
            row = self.package.objects[index-1]
            entry["target"] = {k: row[k] for k in ("part", "index", "native_sha256")}
        return entry

    def diagnose(self, entries, **extra):
        self.manifest.write_text(json.dumps({"schema_version": 1, "equations": entries, **extra}), encoding="utf-8")
        before = self.source.read_bytes()
        result = local.diagnose_document(self.source, self.manifest)
        self.assertEqual(self.source.read_bytes(), before)
        return result

    def test_reversed_manifest_keeps_the_same_formula_ids_and_verdicts(self):
        entries = [self.entry("a", "x=1"), self.entry("b", "y=2")]
        ordered, reversed_ = self.diagnose(entries), self.diagnose(entries[::-1])
        for report in (ordered, reversed_):
            self.assertEqual(report["manifest_mapping"], "tex-annotation")
            self.assertTrue(report["mapping_coverage"]["complete"])
            self.assertEqual([(r["index"], r["manifest_id"], r["verdict"])
                              for r in report["equations"]], [(1, "a", "ok"), (2, "b", "ok")])

    def test_partial_manifest_maps_without_a_total_count_assumption(self):
        result = self.diagnose([self.entry("b", "y=2")])
        self.assertEqual(result["mapping_coverage"]["matched_equations"], 1)
        self.assertEqual(result["equations"][0]["mapping_status"], "not-requested")
        self.assertEqual(result["equations"][1]["manifest_id"], "b")

    def test_matching_counts_without_annotations_do_not_prove_an_association(self):
        self.fixture(((), ()))
        result = self.diagnose([self.entry("b", "y=2"), self.entry("a", "x=1")])
        self.assertFalse(result["summary"]["ready"])
        self.assertFalse(result["summary"]["manifest_mapping_complete"])
        self.assertEqual(result["mapping_coverage"]["matched_equations"], 0)
        for report in result["equations"]:
            self.assertEqual(report["mapping_status"], "unmatched")
            self.assertFalse(report["tex_compared"])
            self.assertEqual(report["verdict"], "ok")  # readable, not source-verified
            self.assertEqual(report["suggested_channel"], "supply_tex")

    def test_duplicate_saved_annotations_require_explicit_targets(self):
        self.fixture((("x=1",), ("x=1",)))
        result = self.diagnose([self.entry("a", "x=1"), self.entry("b", "x=1")])
        self.assertEqual(result["mapping_coverage"]["matched_equations"], 0)
        self.assertFalse(result["summary"]["ready"])

    def test_duplicate_requests_cannot_both_claim_one_annotated_object(self):
        result = self.diagnose([self.entry("a", "x=1"), self.entry("b", "x=1")])
        self.assertEqual(result["mapping_coverage"]["matched_equations"], 0)
        self.assertEqual(len(result["mapping_issues"]), 2)

    def test_auto_mapping_does_not_strip_whitespace_or_merge_control_words(self):
        for annotation, requested in ((r"\alpha b", r"\alphab"), (" x=1 ", "x=1")):
            with self.subTest(annotation=annotation):
                self.fixture(((annotation,), ()))
                result = self.diagnose([self.entry("a", requested)])
                self.assertEqual(result["mapping_coverage"]["matched_equations"], 0)
        self.assertEqual(mtef_read.read(annotated("x=1", [" x=1 "]))["tex"], "x=1")

    def test_multiple_saved_tex_annotations_are_ambiguous(self):
        self.fixture((("x=1", "y=2"), ()))
        result = self.diagnose([self.entry("a", "y=2")])
        self.assertEqual(result["mapping_coverage"]["matched_equations"], 0)

    def test_explicit_snapshot_targets_work_when_no_annotation_survives(self):
        self.fixture(((), ()))
        result = self.diagnose([self.entry("b", "y=2", 2), self.entry("a", "x=1", 1)],
                               source_sha256=self.package.digest)
        self.assertEqual(result["manifest_mapping"], "target")
        self.assertTrue(result["summary"]["ready"])
        self.assertEqual([r["manifest_id"] for r in result["equations"]], ["a", "b"])
        self.assertTrue(all(r["tex_compared"] for r in result["equations"]))

    def test_explicit_target_takes_priority_and_still_detects_wrong_math(self):
        result = self.diagnose([self.entry("changed", "y=2", 1), self.entry("b", "y=2")],
                               source_sha256=self.package.digest)
        first, second = result["equations"]
        self.assertEqual((first["mapping_method"], first["manifest_id"], first["verdict"]),
                         ("target", "changed", "degraded"))
        self.assertEqual((second["mapping_method"], second["verdict"]), ("tex-annotation", "ok"))

    def test_missing_or_stale_hashes_fail_instead_of_falling_back(self):
        entry = self.entry("a", "x=1", 1)
        invalid = [(entry, {}), (entry, {"source_sha256": "0"*64}),
                   ({**entry, "target": {**entry["target"], "native_sha256": "0"*64}},
                    {"source_sha256": self.package.digest})]
        for request, extra in invalid:
            with self.subTest(request=request), patch.object(local.mtef_diagnose, "diagnose",
                    side_effect=AssertionError("invalid mapping reached semantic diagnosis")), self.assertRaises(ValueError):
                self.diagnose([request], **extra)

    def test_duplicate_ids_and_duplicate_targets_are_rejected(self):
        for entries in ([self.entry("same", "x=1"), self.entry("same", "y=2")],
                        [self.entry("a", "x=1", 1), self.entry("b", "y=2", 1)]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.diagnose(entries, source_sha256=self.package.digest)

    def test_mcp_diagnosis_is_office_free_and_keeps_the_document_bytes(self):
        self.diagnose([self.entry("b", "y=2"), self.entry("a", "x=1")])
        before = self.source.read_bytes()
        with patch.object(mcp_server, "_invoke_bridge", side_effect=AssertionError("diagnosis launched Office")), \
             patch.object(mcp_server, "_ensure_powershell", side_effect=AssertionError("diagnosis installed PowerShell")):
            result = mcp_server._call_tool("diagnose_mathtype_equations", {
                "input_path": str(self.source), "manifest_path": str(self.manifest)})
        data = json.loads(result["content"][0]["text"])
        self.assertTrue(data["ok"])
        self.assertTrue(data["mapping_coverage"]["complete"])
        self.assertEqual(self.source.read_bytes(), before)

    def test_a_document_changed_during_diagnosis_does_not_get_a_snapshot_claim(self):
        real = local.mtef_diagnose.diagnose
        def changed(*args):
            report = real(*args)
            with zipfile.ZipFile(self.source, "a") as archive:
                if "changed.txt" not in archive.namelist():
                    archive.writestr("changed.txt", b"changed after the snapshot")
            return report
        with patch.object(local.mtef_diagnose, "diagnose", side_effect=changed), self.assertRaisesRegex(ValueError, "Source changed"):
            self.diagnose([self.entry("a", "x=1")])

    def test_a_null_manifest_is_not_treated_as_no_manifest(self):
        self.manifest.write_text("null", encoding="utf-8")
        with self.assertRaises(ValueError):
            local.diagnose_document(self.source, self.manifest)


if __name__ == "__main__":
    unittest.main()
