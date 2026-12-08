"""Beside placement: build the replacement first, remove the original only after the readback."""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mathtype_local as local
import mtef_beside
import mtef_multiline
import mtef_nodes
from test_local import document

ANNOTATION_HEAD = b"TeX Input Language\x00"


def saved(body: bytes, tex: str | None = None, full: float = 10.5) -> bytes:
    """An MTEF 5 stream shaped like MathType's own output, optionally with its TeX annotation."""
    if tex is None:
        return mtef_nodes.wrap_mtef(body, full)
    payload = ANNOTATION_HEAD + tex.encode("latin-1")
    record = bytes([100, len(payload)]) + payload
    return mtef_nodes.wrap_mtef(body + record, full)


def text_of(node) -> str:
    return "".join(child.data for child in node.childNodes if child.nodeType == child.TEXT_NODE)


def run_text(run) -> str:
    texts = run.getElementsByTagNameNS(local.W, "t")
    return "".join(text_of(node) for node in texts)


def normalised_manifest(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class MarkerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "sample.docx"
        document(self.path)
        self.package = local.Package(self.path)
        self.first = self.package.objects[0]

    def tearDown(self):
        self.folder.cleanup()

    def test_marker_run_sits_directly_after_the_object_run(self):
        original = self.first["_node"].parentNode
        parent = original.parentNode
        before = [child for child in parent.childNodes]
        created = mtef_beside.mark_after(self.package.docs[local.MAIN], self.first["_node"],
                                        mtef_beside.marker_text(1))
        after = [child for child in parent.childNodes]
        self.assertEqual(len(after), len(before) + 1)
        self.assertIs(after[after.index(original) + 1], created)
        self.assertEqual(run_text(created), "{{MATH:beside_1}}")

    def test_marker_keeps_the_run_properties_but_not_the_old_baseline(self):
        source_run = self.first["_node"].parentNode
        created = mtef_beside.mark_after(self.package.docs[local.MAIN], self.first["_node"],
                                         mtef_beside.marker_text(1))
        cloned = created.getElementsByTagNameNS(local.W, "rPr")
        self.assertEqual(len(cloned), 1)
        # The synthetic run carries <w:i/> and <w:position w:val="-10"/>; only the baseline goes.
        self.assertEqual(len(cloned[0].getElementsByTagNameNS(local.W, "i")), 1)
        self.assertEqual(len(cloned[0].getElementsByTagNameNS(local.W, "position")), 0)
        self.assertEqual(len(source_run.getElementsByTagNameNS(local.W, "position")), 1)

    def test_removing_the_object_takes_the_run_that_only_held_it(self):
        second = self.package.objects[1]
        run = second["_node"].parentNode
        paragraph = run.parentNode
        kids = len(paragraph.childNodes)
        mtef_beside.remove_object(self.package.docs[local.MAIN], second["_node"])
        self.assertEqual(len(paragraph.childNodes), kids - 1)
        self.assertEqual(paragraph.getElementsByTagNameNS(local.O, "OLEObject"), [])

    def test_removal_leaves_the_surrounding_text_and_anchors_alone(self):
        raw_before = self.package.data[local.MAIN].decode("utf-8")
        mtef_beside.remove_object(self.package.docs[local.MAIN], self.first["_node"])
        raw_after = self.package.docs[local.MAIN].toxml()
        for kept in ("说明，x", "remains plain Word text.", "ZEqnNum123", 'commentRangeStart'):
            self.assertIn(kept, raw_before)
            self.assertIn(kept, raw_after)

    def test_a_run_that_also_holds_text_is_refused_by_placement(self):
        run = self.first["_node"].parentNode
        text = self.package.docs[local.MAIN].createElementNS(local.W, "w:t")
        text.appendChild(self.package.docs[local.MAIN].createTextNode("x"))
        run.appendChild(text)
        with self.assertRaises(ValueError):
            mtef_beside.mark_after(self.package.docs[local.MAIN], self.first["_node"], "{{MATH:beside_1}}")


class OrphanTests(unittest.TestCase):
    """The removed object's OLE part and preview leave the package with their relationships."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "sample.docx"
        document(self.path)
        self.package = local.Package(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_the_removed_objects_parts_and_relationships_are_dropped(self):
        row = self.package.objects[0]
        mtef_beside.remove_object(self.package.docs[local.MAIN], row["_node"])
        orphans = mtef_beside.orphan_parts(self.package.docs[local.MAIN].toxml(), self.package.owners,
                                           self.package.data, [row["embedding"], row["preview"]],
                                           local.MAIN)
        self.assertEqual(orphans["parts"], [row["embedding"], row["preview"]])
        self.assertEqual(orphans["relationships"], ["ole1", "image1"])

    def test_a_part_another_object_still_uses_is_kept(self):
        shared = Path(self.folder.name) / "shared.docx"
        document(shared, shared=True)
        package = local.Package(shared)
        row = package.objects[0]
        mtef_beside.remove_object(package.docs[local.MAIN], row["_node"])
        orphans = mtef_beside.orphan_parts(package.docs[local.MAIN].toxml(), package.owners,
                                           package.data, [row["embedding"], row["preview"]],
                                           local.MAIN)
        # media/preview1.wmf has two relationships, so it stays; the OLE part had one and goes.
        self.assertNotIn(row["preview"], orphans["parts"])
        self.assertEqual(orphans["parts"], [row["embedding"]])

    def test_the_kept_object_relationship_is_never_dropped(self):
        row = self.package.objects[0]
        mtef_beside.remove_object(self.package.docs[local.MAIN], row["_node"])
        other = self.package.objects[1]
        orphans = mtef_beside.orphan_parts(self.package.docs[local.MAIN].toxml(), self.package.owners,
                                           self.package.data, [other["embedding"], other["preview"]],
                                           local.MAIN)
        self.assertEqual(orphans, {"relationships": [], "parts": []})


class VerdictTests(unittest.TestCase):
    def test_a_well_formed_object_passes_and_warns_that_tex_is_missing(self):
        outcome = mtef_beside.verdict(mtef_nodes.build_equation_mtef(r"\frac{x}{y}", 10.5), r"\frac{x}{y}")
        self.assertTrue(outcome["ok"], outcome)
        self.assertEqual([check["name"] for check in outcome["checks"] if not check["ok"]], [])
        self.assertTrue(any("no TeX annotation" in warning for warning in outcome["warnings"]))

    def test_untranslated_red_text_blocks_the_removal(self):
        # options 0x80 is how MathType marks a command it could not translate.
        payload = saved(b"\x02\x80\x00" + struct.pack("<H", ord("A")))
        outcome = mtef_beside.verdict(payload, r"\bm{x}")
        self.assertFalse(outcome["ok"])
        failed = [check["check"] for check in outcome["checks"] if check["blocking"] and not check["ok"]]
        self.assertIn("no_untranslated_tex", failed)

    def test_a_replacement_diamond_blocks_the_removal(self):
        payload = saved(b"\x02\x00\x00" + struct.pack("<H", 0xFFFD))
        outcome = mtef_beside.verdict(payload, r"a\iff b")
        self.assertFalse(outcome["ok"])
        failed = [check["check"] for check in outcome["checks"] if check["blocking"] and not check["ok"]]
        self.assertIn("no_replacement_glyph", failed)

    def test_an_unparsable_stream_blocks_and_does_not_raise(self):
        outcome = mtef_beside.verdict(b"\x01\x02\x03", "x")
        self.assertFalse(outcome["ok"])
        self.assertEqual(outcome["checks"][0]["check"], "mtef_parses")

    def test_a_multi_row_object_is_described_without_being_refused(self):
        # A PILE carries alignment bytes, not a template selector; reading one must not raise, so a
        # document that already holds a multi-row equation can still take a beside replacement.
        body = mtef_multiline.build_multiline_mtef(r"x=1 \\ =2", 10.5)
        info = mtef_beside.describe(body)
        self.assertEqual(info["piles"], [(mtef_multiline.ALIGN_RELATION, 1)])
        outcome = mtef_beside.verdict(body, r"x=1 \\ =2")
        self.assertTrue(outcome["ok"], outcome)

    def test_matching_tex_annotation_passes_without_that_warning(self):
        body = mtef_nodes.build_body(mtef_nodes.add_full_markers(mtef_nodes.parse_tex(r"\frac{x}{y}")))
        outcome = mtef_beside.verdict(saved(body, r"\frac{x}{y}"), r"\frac{x}{y}")
        self.assertTrue(outcome["ok"], outcome)
        self.assertFalse(any("no TeX annotation" in warning for warning in outcome["warnings"]))

    def test_rewritten_tex_is_recorded_but_does_not_block(self):
        body = mtef_nodes.build_body(mtef_nodes.add_full_markers(mtef_nodes.parse_tex(r"\frac{1}{2}")))
        outcome = mtef_beside.verdict(saved(body, r"\frac{1}{2}"), r"\frac12")
        self.assertTrue(outcome["ok"], outcome)
        self.assertTrue(any("rewrote the TeX" in warning for warning in outcome["warnings"]))

    def test_a_size_gap_is_a_warning_not_a_refusal(self):
        outcome = mtef_beside.verdict(mtef_nodes.build_equation_mtef("x", 10.5), "x", 12.0, 10.5)
        self.assertTrue(outcome["ok"], outcome)
        self.assertTrue(any("Full size" in warning for warning in outcome["warnings"]))


class BesidePlanTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.source = self.root / "source.docx"
        document(self.source)
        self.package = local.Package(self.source)
        self.row = self.package.objects[0]
        self.output = self.root / "out.docx"

    def tearDown(self):
        self.folder.cleanup()

    def plan(self, **overrides):
        operation = {"target": {"index": 1, "native_sha256": self.row["native_sha256"]},
                     "tex": r"\hat{x}=1", "full_size_pt": "match_context"}
        operation.update(overrides)
        payload = {"schema_version": 1, "source_sha256": self.package.digest,
                   "operations": [operation]}
        path = self.root / "plan.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_a_size_the_paragraph_owns_is_refused_before_office_starts(self):
        with self.assertRaises(ValueError) as caught:
            local.beside_equations(str(self.source), str(self.output), str(self.plan(full_size_pt=12)))
        self.assertIn("match_context", str(caught.exception))

    def test_a_stale_source_hash_is_refused(self):
        path = self.plan()
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["source_sha256"] = "0" * 64
        path.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(ValueError) as caught:
            local.beside_equations(str(self.source), str(self.output), str(path))
        self.assertIn("Source SHA-256 changed", str(caught.exception))

    def test_a_multi_line_tex_is_refused_rather_than_flattened(self):
        with self.assertRaises(ValueError):
            local.beside_equations(str(self.source), str(self.output), str(self.plan(tex="a\nb")))

    def test_a_failed_render_removes_nothing_and_writes_nothing(self):
        before = self.source.read_bytes()
        calls = []

        def bridge(action, arguments, timeout=None):
            if action == "check-manifest":
                return {"ok": True, "action": action,
                        "manifest": normalised_manifest(arguments["manifest_path"])}
            calls.append((action, arguments))
            return {"ok": False, "action": action, "error": "synthetic bridge refusal"}

        result = local.beside_equations(str(self.source), str(self.output), str(self.plan()), bridge=bridge)
        self.assertFalse(result["ok"])
        self.assertTrue(result["source_untouched"])
        self.assertEqual(result["removed_original"], 0)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(calls[0][0], "render")
        # The bridge is handed a working copy, never the source the caller named.
        self.assertTrue(calls[0][1]["input_path"].endswith(".docx"))
        self.assertNotEqual(Path(calls[0][1]["input_path"]).resolve(), self.source)

    def test_the_render_runs_on_a_copy_that_carries_one_marker_per_target(self):
        seen = {}

        def bridge(action, arguments, timeout=None):
            if action == "check-manifest":
                return {"ok": True, "action": action,
                        "manifest": normalised_manifest(arguments["manifest_path"])}
            seen["input"] = arguments["input_path"]
            seen["manifest"] = json.loads(Path(arguments["manifest_path"]).read_text(encoding="utf-8"))
            return {"ok": False, "action": action, "error": "stop here"}

        local.beside_equations(str(self.source), str(self.output), str(self.plan()), bridge=bridge)
        marked = Path(seen["input"])
        self.assertNotEqual(marked, self.source)
        self.assertIn("{{MATH:beside_1}}", local.Package(marked).data[local.MAIN].decode("utf-8"))
        self.assertNotIn("{{MATH:beside_1}}", self.package.data[local.MAIN].decode("utf-8"))
        equation = seen["manifest"]["equations"][0]
        self.assertEqual(equation["layout"], "inline")
        self.assertEqual(equation["marker"], "{{MATH:beside_1}}")
        self.assertEqual(seen["manifest"]["numbering"], "preserve")

    def test_two_targets_get_one_marker_each_and_the_plan_order_does_not_move_them(self):
        seen = {}

        def bridge(action, arguments, timeout=None):
            if action == "check-manifest":
                return {"ok": True, "action": action,
                        "manifest": normalised_manifest(arguments["manifest_path"])}
            seen["input"] = arguments["input_path"]
            seen["manifest"] = json.loads(Path(arguments["manifest_path"]).read_text(encoding="utf-8"))
            return {"ok": False, "action": action, "error": "stop here"}

        second = self.package.objects[1]
        operations = [{"target": {"index": index, "native_sha256": row["native_sha256"]},
                       "tex": tex, "full_size_pt": "match_context"}
                      for index, row, tex in ((2, second, "y=2"), (1, self.row, r"\hat{x}=1"))]
        payload = {"schema_version": 1, "source_sha256": self.package.digest, "operations": operations}
        path = self.root / "two.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        local.beside_equations(str(self.source), str(self.output), str(path), bridge=bridge)

        raw = local.Package(Path(seen["input"])).data[local.MAIN].decode("utf-8")
        self.assertEqual(raw.count("{{MATH:beside_"), 2)
        first_marker = raw.index("{{MATH:beside_1}}")
        second_marker = raw.index("{{MATH:beside_2}}")
        # Target 2 was listed first in the plan; it must still land after object 2, not after object 1.
        self.assertLess(raw.index('ObjectID="identity1"'), first_marker)
        self.assertLess(first_marker, raw.index('ObjectID="identity2"'))
        self.assertLess(raw.index('ObjectID="identity2"'), second_marker)
        self.assertEqual([equation["marker"] for equation in seen["manifest"]["equations"]],
                         ["{{MATH:beside_1}}", "{{MATH:beside_2}}"])


if __name__ == "__main__":
    unittest.main()
