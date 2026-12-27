from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mathtype_local as local
import mcp_server
import mtef_nodes
import mtef_read
from mtef_chain import build_chain_mtef, validate_chain_lines


def compound(payload: bytes) -> bytes:
    """Small synthetic CFB mini-stream, independent of any private manuscript/vendor file."""
    native = struct.pack("<I", 28) + bytes(24) + b"\x05" + payload + bytes(6)
    sectors = (len(native) + 63) // 64
    if sectors > 8:
        raise ValueError("Fixture too large")
    header = bytearray(512)
    header[:8] = bytes.fromhex("d0cf11e0a1b11ae1")
    struct.pack_into("<HHHH", header, 24, 0x3e, 3, 0xfffe, 9)
    struct.pack_into("<H", header, 32, 6)
    for offset, value in ((44, 1), (48, 1), (56, 4096), (60, 3), (64, 1), (68, 0xfffffffe)):
        struct.pack_into("<I", header, offset, value)
    struct.pack_into("<109I", header, 76, 0, *([0xffffffff] * 108))
    fat = struct.pack("<128I", 0xfffffffd, 0xfffffffe, 0xfffffffe, 0xfffffffe, *([0xffffffff] * 124))

    def entry(name, kind, start, size):
        value = bytearray(128)
        encoded = (name + "\0").encode("utf-16le")
        value[:len(encoded)] = encoded
        struct.pack_into("<H", value, 64, len(encoded))
        value[66], value[67] = kind, 1
        struct.pack_into("<III", value, 68, 0xffffffff, 0xffffffff, 1 if kind == 5 else 0xffffffff)
        struct.pack_into("<IQ", value, 116, start, size)
        return value
    directory = entry("Root Entry", 5, 2, sectors * 64) + entry("Equation Native", 2, 0, len(native)) + bytes(256)
    mini_fat = struct.pack("<128I", *list(range(1, sectors)), 0xfffffffe, *([0xffffffff] * (128 - sectors)))
    return header + fat + directory + native.ljust(512, b"\0") + mini_fat


def pref_payload(token=b"", full=12, script=58):
    # Independent test writer for the documented nibble dimension encoding.
    digits = "0123456789.-"
    nibbles = []
    for unit, value in [(2, full), (4, script)]:
        nibbles += [unit] + [digits.index(c) for c in str(value)] + [15]
    if len(nibbles) % 2:
        nibbles.append(0)
    sizes = bytes((a << 4) | b for a, b in zip(nibbles[::2], nibbles[1::2]))
    return b"\x01\x00\x07\x08DSMT7\0\0\x12\0\x02" + sizes + b"\0\0\x0a\x01\0" + token


def document(path: Path, token=b"original", prefix="w", shared=False, full=12, script=58):
    p = prefix
    def obj(i, word):
        return (f'<{p}:r><{p}:rPr><{p}:i/><{p}:position {p}:val="-{i * 10}"/></{p}:rPr>'
                f'<{p}:object {p}:dxaOrig="100" {p}:dyaOrig="100">'
                f'<v:shape id="shape{i}" type="#type75" alt="preserved description" style="width:{word}pt;height:12pt">'
                f'<v:imagedata r:id="image{i}"/></v:shape>'
                f'<o:OLEObject ProgID="Equation.DSMT4" ShapeID="shape{i}" ObjectID="identity{i}" r:id="ole{i}"/>'
                f'</{p}:object></{p}:r>')
    raw = (f'<{p}:document xmlns:{p}="{local.W}" xmlns:r="{local.R}" xmlns:v="{local.V}" xmlns:o="{local.O}">'
           f'<{p}:body><{p}:p><{p}:pPr><{p}:pStyle {p}:val="Body"/></{p}:pPr>'
           f'<{p}:commentRangeStart {p}:id="7"/>{obj(1, 30)}'
           f'<{p}:bookmarkStart {p}:id="2" {p}:name="ZEqnNum123"/>'
           f'<{p}:fldSimple {p}:instr=" SEQ MTEqn "><{p}:r><{p}:t>5</{p}:t></{p}:r></{p}:fldSimple>'
           f'<{p}:bookmarkEnd {p}:id="2"/><{p}:r><{p}:br/><{p}:t>说明，x</{p}:t></{p}:r>'
           f'<{p}:r><{p}:rPr><{p}:vertAlign {p}:val="superscript"/></{p}:rPr><{p}:t>2</{p}:t></{p}:r>'
           f'<{p}:r><{p}:t> remains plain Word text.</{p}:t></{p}:r>'
           f'<{p}:commentRangeEnd {p}:id="7"/></{p}:p><{p}:p>{obj(2, 25)}</{p}:p>'
           f'<{p}:p><{p}:r><{p}:t>Intentional blank follows.</{p}:t></{p}:r></{p}:p><{p}:p/>'
           f'</{p}:body></{p}:document>')
    rels = f'<Relationships xmlns="{local.REL}">'
    for i in (1, 2):
        rels += f'<Relationship Id="ole{i}" Type="{local.R}/oleObject" Target="embeddings/object{i}.bin"/>'
        rels += f'<Relationship Id="image{i}" Type="{local.R}/image" Target="media/preview{i}.wmf"/>'
    if shared:
        rels += f'<Relationship Id="ordinaryImage" Type="{local.R}/image" Target="media/preview1.wmf"/>'
    rels += '</Relationships>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(local.MAIN, raw)
        z.writestr("word/_rels/document.xml.rels", rels)
        z.writestr("word/styles.xml", f'<w:styles xmlns:w="{local.W}"/>')
        z.writestr("word/comments.xml", f'<w:comments xmlns:w="{local.W}"><w:comment w:id="7"><w:p><w:r><w:t>Keep this comment</w:t></w:r></w:p></w:comment></w:comments>')
        z.writestr("docProps/core.xml", b"<metadata>synthetic</metadata>")
        for i in (1, 2):
            z.writestr(f"word/embeddings/object{i}.bin", compound(pref_payload(token + bytes([i]), full, script)))
            z.writestr(f"word/media/preview{i}.wmf", token + b"preview" + bytes([i]))


def mark_online_editor_damage(path: Path):
    """Append the field marker and LarkEquation OMML control seen after an online save."""
    with zipfile.ZipFile(path) as z:
        parts = {info.filename: z.read(info) for info in z.infolist()}
    main = parts[local.MAIN].decode("utf-8")
    extra = (
        '<w:p><w:fldSimple w:instr=" INCLUDEPICTURE \\d &quot;ooxWord://word/media/image1.png&quot; '
        '\\* MERGEFORMATINET "><w:r><w:t>x</w:t></w:r></w:fldSimple></w:p>'
        '<w:sdt><w:sdtPr><w:tag w:val="LarkEquation:test"/></w:sdtPr><w:sdtContent>'
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        '<m:r><m:t>Y</m:t></m:r></m:oMath></w:sdtContent></w:sdt>'
    )
    parts[local.MAIN] = main.replace("</w:body>", extra + "</w:body>").encode("utf-8")
    with zipfile.ZipFile(path, "w") as z:
        for name, data in parts.items():
            z.writestr(name, data)


class LocalEquationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.source, self.donor, self.output = [self.folder / n for n in ("source.docx", "donor.docx", "result.docx")]
        document(self.source)
        document(self.donor, b"new", prefix="q")
        self.src = local.Package(self.source)
        self.dnr = local.Package(self.donor)
        self.plan = self.folder / "plan.json"

    def selector(self, row):
        return {k: row[k] for k in ("part", "index", "native_sha256")}

    def write_plan(self, operation):
        plan = {"schema_version": 1, "source_sha256": self.src.digest, "donor_sha256": self.dnr.digest,
                "operations": [operation]}
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        return plan

    def replacement(self):
        return {"target": self.selector(self.src.objects[0]), "donor": self.selector(self.dnr.objects[1])}

    def test_inventory_follows_relationships_and_native_data(self):
        report = local.inspect_document(self.source)
        self.assertEqual(len(report["equations"]), 2)
        self.assertEqual(report["source_sha256"], self.src.digest)
        self.assertEqual(report["equations"][0]["native_sha256"], local.sha(b"\x05" + pref_payload(b"original\x01") + bytes(6)))
        self.assertEqual(report["fingerprint"]["equation_count"], 2)
        self.assertEqual(len(report["fingerprint"]["native_sha256_sequence"]), 2)
        self.assertEqual(report["fingerprint"]["preview_formats"], ["wmf"])
        self.assertEqual(report["integrity"]["status"], "clean")
        self.assertTrue(report["integrity"]["protected_document"])
        self.assertTrue(report["integrity"]["editable_source_allowed"])
        self.assertEqual(report["structure"]["word_builtin_omath"], 0)
        self.assertEqual(report["structure"]["include_picture_fields"], 0)
        self.assertEqual(report["structure"]["lark_equation_markers"], 0)

    def test_online_editor_damage_is_flagged_and_local_edits_refused(self):
        damaged = self.folder / "damaged.docx"
        document(damaged)
        mark_online_editor_damage(damaged)
        report = local.inspect_document(damaged)
        self.assertEqual(report["integrity"]["status"], "online_editor_damage_suspected")
        self.assertFalse(report["integrity"]["editable_source_allowed"])
        for key in ("include_picture_fields", "ooxword_targets", "lark_equation_markers", "word_builtin_omath"):
            self.assertGreaterEqual(report["structure"][key], 1)
        with self.assertRaisesRegex(ValueError, "online-editor-saved"):
            local.format_equations(damaged, self.output, self.plan)
        self.assertFalse(self.output.exists())

    def test_baseline_comparison_reports_preservation_and_change(self):
        same = local.inspect_document(self.source, baseline_path=self.source)["baseline_comparison"]
        self.assertTrue(same["preserved"])
        self.assertTrue(same["same_native_sha256_sequence"])
        self.assertEqual(same["structure_differences"], {})
        self.write_plan(self.replacement())
        local.replace_equations(self.source, self.output, self.plan, self.donor)
        changed = local.inspect_document(self.output, baseline_path=self.source)["baseline_comparison"]
        self.assertTrue(changed["same_equation_count"])
        self.assertFalse(changed["same_native_sha256_sequence"])
        self.assertFalse(changed["preserved"])
        self.assertEqual(len(changed["missing_native_sha256"]), 1)
        self.assertEqual(len(changed["added_native_sha256"]), 1)

    def test_local_replacement_preserves_every_other_part_and_mixed_paragraph(self):
        self.write_plan(self.replacement())
        before = self.source.read_bytes()
        report = local.replace_equations(self.source, self.output, self.plan, self.donor)
        self.assertTrue(report["validation"]["outside_target_xml_preserved"])
        saved = local.Package(self.output)
        allowed = {local.MAIN, "word/embeddings/object1.bin", "word/media/preview1.wmf"}
        self.assertEqual(set(report["changed_parts"]), allowed)
        for part in self.src.data.keys() - allowed:
            self.assertEqual(self.src.data[part], saved.data[part])
        self.assertEqual(saved.objects[0]["native_sha256"], self.dnr.objects[1]["native_sha256"])
        self.assertEqual(saved.objects[0]["object_id"], "identity1")
        self.assertIn(b'val="-20"', saved.data[local.MAIN])
        self.assertEqual(before, self.source.read_bytes())
        # Namespace inheritance differs between donor/target; resulting XML must be valid.
        ET.fromstring(saved.data[local.MAIN])

    def test_shared_preview_is_refused(self):
        document(self.source, shared=True)
        self.src = local.Package(self.source)
        self.write_plan(self.replacement())
        with self.assertRaisesRegex(ValueError, "Shared"):
            local.replace_equations(self.source, self.output, self.plan, self.donor)
        self.assertFalse(self.output.exists())

    def test_stale_target_or_source_never_publishes(self):
        op = self.replacement()
        op["target"]["native_sha256"] = "0" * 64
        self.write_plan(op)
        with self.assertRaisesRegex(ValueError, "Stale"):
            local.replace_equations(self.source, self.output, self.plan, self.donor)
        plan = self.write_plan(self.replacement())
        plan["source_sha256"] = "0" * 64
        self.plan.write_text(json.dumps(plan))
        with self.assertRaisesRegex(ValueError, "Source SHA"):
            local.replace_equations(self.source, self.output, self.plan, self.donor)
        self.assertFalse(self.output.exists())

    def test_duplicate_targets_and_overwrites_are_refused(self):
        op = self.replacement()
        plan = self.write_plan(op)
        plan["operations"].append(op)
        self.plan.write_text(json.dumps(plan))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            local.replace_equations(self.source, self.output, self.plan, self.donor)
        self.write_plan(op)
        self.output.write_bytes(b"user content")
        with self.assertRaisesRegex(ValueError, "already exists"):
            local.replace_equations(self.source, self.output, self.plan, self.donor)
        self.assertEqual(self.output.read_bytes(), b"user content")
        with self.assertRaisesRegex(ValueError, "distinct"):
            local.replace_equations(self.source, self.source, self.plan, self.donor, True)

    def fake_bridge(self, changed_math=None, size="10.5", extra=""):
        def run(action, args):
            self.assertEqual(action, "format-native")
            job = json.loads(Path(args["manifest_path"]).read_text())
            work = Path(job["work_dir"])
            document(Path(job["output_path"]), b"formatted", full=float(size), script=50 if extra else 58)
            ml = '<math xmlns="http://www.w3.org/1998/Math/MathML"><msup><mi>x</mi><mn>2</mn></msup></math>'
            for op in job["operations"]:
                index = op["index"]
                if op["full_size_pt"] == "match_context":
                    (work / f"{index}-target.json").write_text(json.dumps({
                        "full_size_pt": 10.5, "paragraph": 2, "basis": "actual body characters"
                    }), encoding="utf-8")
                (work / f"{index}-before.mml").write_text(ml, encoding="utf-8")
                (work / f"{index}-saved.mml").write_text(changed_math or ml, encoding="utf-8")
            return {"ok": True}
        return run

    def test_format_requires_saved_size_and_unchanged_structure_preferences(self):
        self.write_plan({"target": self.selector(self.src.objects[0]), "full_size_pt": 10.5})
        report = local.format_equations(self.source, self.output, self.plan, bridge=self.fake_bridge())
        self.assertEqual(report["evidence"][0]["saved_full_size_pt"], 10.5)
        self.assertTrue(report["evidence"][0]["mathml_tree_equal"])
        self.assertEqual(report["evidence"][0]["preferences_readback"], "saved_mtef")
        self.assertFalse(report["evidence"][0]["clipboard_used"])
        self.assertEqual(local.Package(self.output).objects[1]["native_sha256"], self.src.objects[1]["native_sha256"])

    def test_append_and_same_text_different_structure_fail_transaction(self):
        self.write_plan({"target": self.selector(self.src.objects[0]), "full_size_pt": 10.5})
        for body in ('<msub><mi>x</mi><mn>2</mn></msub>',
                     '<msup><mi>x</mi><mn>2</mn></msup><msup><mi>x</mi><mn>2</mn></msup>'):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, "structure"):
                local.format_equations(self.source, self.output, self.plan,
                                       bridge=self.fake_bridge('<math xmlns="http://www.w3.org/1998/Math/MathML">' + body + '</math>'))
            self.assertFalse(self.output.exists())
        for bridge in (self.fake_bridge(size="12"), self.fake_bridge(extra="User1=50 %\n")):
            with self.assertRaisesRegex(ValueError, "readback"):
                local.format_equations(self.source, self.output, self.plan, bridge=bridge)
            self.assertFalse(self.output.exists())

    def test_context_size_uses_worker_evidence_and_saved_readback(self):
        self.write_plan({"target": self.selector(self.src.objects[0]), "full_size_pt": "match_context"})
        result = local.format_equations(self.source, self.output, self.plan, bridge=self.fake_bridge())
        row = result["evidence"][0]
        self.assertEqual(row["target_full_size_pt"], 10.5)
        self.assertEqual(row["saved_full_size_pt"], 10.5)
        self.assertEqual(row["body_size_source"]["paragraph"], 2)

    def test_invalid_size_and_office_failure_do_not_publish(self):
        for size in (True, float("nan"), -1, 0, 128, "10.5"):
            self.write_plan({"target": self.selector(self.src.objects[0]), "full_size_pt": size})
            with self.assertRaisesRegex(ValueError, "full_size_pt"):
                local.format_equations(self.source, self.output, self.plan, bridge=self.fake_bridge())
        self.write_plan({"target": self.selector(self.src.objects[0]), "full_size_pt": 10.5})
        result = local.format_equations(self.source, self.output, self.plan, bridge=lambda *args: {"ok": False, "error": "SDK unavailable"})
        self.assertEqual(result["error"], "SDK unavailable")
        self.assertFalse(self.output.exists())

    def test_chain_mtef_builder_uses_relation_pile_and_validates_rows(self):
        data = build_chain_mtef(["x=1", "=2"], 10.5)
        self.assertTrue(data.startswith(b"\x05\x01\x00\x07\x08"))
        self.assertIn(bytes([4, 0, 4, 1]), data)
        self.assertTrue(data.endswith(b"\x00\x00"))
        with self.assertRaises(ValueError):
            validate_chain_lines(["x+1"])
        with self.assertRaises(ValueError):
            validate_chain_lines(["x=\\frac{1}{2}"])

    @staticmethod
    def chain_mathml(lines):
        def token(ch):
            tag = "mi" if ch.isalpha() else "mn" if ch.isdigit() else "mo"
            return f"<{tag}>{ch}</{tag}>"
        rows = "".join(f"<mtr><mtd>{''.join(token(ch) for ch in line)}</mtd></mtr>" for line in lines)
        return '<math xmlns="http://www.w3.org/1998/Math/MathML"><mtable>' + rows + "</mtable></math>"

    def fake_chain_bridge(self, size="10.5"):
        def run(action, args):
            self.assertEqual(action, "format-native")
            job = json.loads(Path(args["manifest_path"]).read_text())
            work = Path(job["work_dir"])
            document(Path(job["output_path"]), b"chain", full=float(size))
            for op in job["operations"]:
                if op["full_size_pt"] == "match_context":
                    (work / f"{op['index']}-target.json").write_text(json.dumps({
                        "full_size_pt": 10.5, "paragraph": 2, "basis": "actual body characters"
                    }), encoding="utf-8")
                (work / f"{op['index']}-saved.mml").write_text(self.chain_mathml(op["chain"]), encoding="utf-8")
            return {"ok": True}
        return run

    def write_chain_plan(self, chain, size=10.5):
        plan = {"schema_version": 1, "source_sha256": self.src.digest,
                "operations": [{"target": self.selector(self.src.objects[0]), "chain": chain,
                                "full_size_pt": size}]}
        self.plan.write_text(json.dumps(plan), encoding="utf-8")

    def test_unverified_multiline_alignment_never_starts_office_or_writes_output(self):
        for tex in (r"x=1&=y \\ p+q=z", r"x&=y&=z \\ a&=b&=c",
                    r"x=\frac{a&b}{c} \\ y&=z", r"x=1\&=y \\ p+q&=z"):
            plan = {"schema_version": 1, "source_sha256": self.src.digest, "operations": [
                {"target": self.selector(self.src.objects[0]), "tex": tex, "full_size_pt": 12}]}
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
            with self.subTest(tex=tex):
                result = local.native_multiline_equations(
                    self.source, self.output, self.plan,
                    bridge=lambda *args: self.fail("unverified alignment started Office"))
                self.assertFalse(result["ok"])
                self.assertEqual(result["tier"], "C")
                self.assertFalse(self.output.exists())
                self.assertEqual(local.Package(self.source).digest, self.src.digest)

    def test_native_bold_refuses_an_unknown_target_font_before_office(self):
        plan = {"schema_version": 1, "source_sha256": self.src.digest, "operations": [
            {"target": self.selector(self.src.objects[0]), "tex": r"\bm{x}", "full_size_pt": 12}]}
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        result = local.native_math_equations(
            self.source, self.output, self.plan,
            bridge=lambda *args: self.fail("unknown target font started Office"))
        self.assertFalse(result["ok"])
        self.assertIn("font", result["error"])
        self.assertFalse(self.output.exists())

    def test_native_parser_refusal_is_atomic_even_after_a_valid_operation(self):
        for builder, bad in ((local.native_math_equations, r"\frac23^2"),
                             (local.native_math_equations, r"\left(\frac{a}{b}\right)"),
                             (local.native_math_equations, "x'"),
                             (local.native_multiline_equations, r"x&=1\\y&=\frac23^2")):
            good = r"x&=1\\y&=2" if builder is local.native_multiline_equations else "x=1"
            plan = {"schema_version": 1, "source_sha256": self.src.digest, "operations": [
                {"target": self.selector(self.src.objects[0]), "tex": good, "full_size_pt": 12},
                {"target": self.selector(self.src.objects[1]), "tex": bad, "full_size_pt": 12}]}
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
            with self.subTest(bad=bad):
                result = builder(self.source, self.output, self.plan,
                                 bridge=lambda *args: self.fail("refused TeX started Office"))
                self.assertFalse(result["ok"])
                self.assertEqual(result["tier"], "C")
                self.assertFalse(self.output.exists())
                self.assertEqual(local.Package(self.source).digest, self.src.digest)

    def test_native_style_keeps_the_target_role_font_family(self):
        # Independent minimal fixture: one Arial font, and role 7 assigned bold.
        prefix = mtef_nodes.mtef_prefix(12)
        start = mtef_read.read(prefix + b"\x01\x01\x00")["body_offset"]
        raw = (prefix[:start] + b"\x11\x01Arial\x00" + prefix[start:-1] +
               b"\x07\x00\x00\x00\x00\x00\x00\x01\x01\x01\x01\x00")
        source = type("Source", (), {"data": {"native": compound(raw[1:])}})()
        body = local._native_body(mtef_nodes.build_equation_mtef, source,
                                  {"embedding": "native"}, r"\bm{x}", 12)
        self.assertEqual(mtef_read.glyph_styles(mtef_read.read(body)["records"]), [("Arial", 3)])

    def test_native_chain_writes_relation_aligned_pile_and_preserves_rest(self):
        chain = ["x=1+2+3", "=3+3", "=6"]
        self.write_chain_plan(chain)
        report = local.native_chain_equations(self.source, self.output, self.plan, bridge=self.fake_chain_bridge())
        self.assertEqual(report["evidence"][0]["chain"], chain)
        self.assertEqual(report["evidence"][0]["mathml_rows"], chain)
        self.assertEqual(report["evidence"][0]["native_alignment"], "relation")
        self.assertTrue(report["validation"]["outside_target_xml_preserved"])
        saved = local.Package(self.output)
        self.assertEqual(saved.objects[1]["native_sha256"], self.src.objects[1]["native_sha256"])
        self.assertEqual(saved.objects[0]["object_id"], "identity1")
        ET.fromstring(saved.data[local.MAIN])

    def test_native_chain_rejects_unsupported_structure_before_office(self):
        self.write_chain_plan(["x=\\frac{1}{2}"])
        with self.assertRaisesRegex(ValueError, "support characters|relation"):
            local.native_chain_equations(self.source, self.output, self.plan,
                                         bridge=lambda *args: self.fail("unsupported chain launched Office"))
        self.assertFalse(self.output.exists())

    def test_native_chain_empty_or_duplicate_plan_is_refused_before_office(self):
        empty = {"schema_version": 1, "source_sha256": self.src.digest, "operations": []}
        self.plan.write_text(json.dumps(empty), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "nonempty"):
            local.native_chain_equations(self.source, self.output, self.plan,
                                         bridge=lambda *args: self.fail("empty plan launched Office"))
        op = {"target": self.selector(self.src.objects[0]), "chain": ["x=1", "=2"], "full_size_pt": 10.5}
        plan = {"schema_version": 1, "source_sha256": self.src.digest, "operations": [op, op]}
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            local.native_chain_equations(self.source, self.output, self.plan,
                                         bridge=lambda *args: self.fail("duplicate plan launched Office"))
        self.assertFalse(self.output.exists())

    def test_native_chain_context_size_and_matrix_readback_are_refused(self):
        self.write_chain_plan(["x=1", "=2"], "match_context")
        result = local.native_chain_equations(self.source, self.output, self.plan, bridge=self.fake_chain_bridge())
        self.assertEqual(result["evidence"][0]["saved_full_size_pt"], 10.5)
        matrix = '<math xmlns="http://www.w3.org/1998/Math/MathML"><mtable><mtr><mtd><mi>x</mi></mtd><mtd><mn>1</mn></mtd></mtr></mtable></math>'
        def run(action, args):
            job = json.loads(Path(args["manifest_path"]).read_text())
            work = Path(job["work_dir"])
            document(Path(job["output_path"]), b"chain", full=10.5)
            for op in job["operations"]:
                (work / f"{op['index']}-target.json").write_text(json.dumps({"full_size_pt": 10.5}), encoding="utf-8")
                (work / f"{op['index']}-saved.mml").write_text(matrix, encoding="utf-8")
            return {"ok": True}
        self.write_chain_plan(["x=1", "=2"])
        matrix_output = self.folder / "matrix-result.docx"
        with self.assertRaisesRegex(ValueError, "one inline cell"):
            local.native_chain_equations(self.source, matrix_output, self.plan, bridge=run)
        self.assertFalse(matrix_output.exists())

    def test_native_preferences_distinguish_full_other_settings_and_extensions(self):
        for size in (8, 10.5, 12, 127):
            data = b"\x05" + pref_payload(full=size)
            full, other = local.native_preferences(data)
            self.assertEqual(full, size)
            self.assertEqual(other, local.native_preferences(b"\x05" + pref_payload(full=12))[1])
            self.assertNotEqual(other, local.native_preferences(b"\x05" + pref_payload(full=size, script=50))[1])
        data = b"\x05" + pref_payload()
        offset = data.index(b"\x12\0\x02")
        extended = data[:offset] + b"\x66\x03abc" + data[offset:]
        self.assertEqual(local.native_preferences(extended)[0], 12)
        self.assertNotEqual(local.native_preferences(extended)[1], local.native_preferences(data)[1])

    def test_native_worker_patches_only_full_without_loading_sdk(self):
        compiler = Path("C:/Windows/Microsoft.NET/Framework/v4.0.30319/csc.exe")
        if not compiler.exists():
            self.skipTest("Windows .NET Framework compiler unavailable")
        helper = self.folder / "Patch.cs"
        helper.write_text('''using System; using System.IO; using System.Reflection;
class Patch {
static void Main(string[] a) {
var method=typeof(MathTypeNativeWorker).GetMethod("ChangeFull",BindingFlags.Static|BindingFlags.NonPublic);
File.WriteAllBytes(a[1],(byte[])method.Invoke(null,new object[]{File.ReadAllBytes(a[0]),10.5}));
}}''', encoding="utf-8")
        exe = self.folder / "Patch.exe"
        compile_result = subprocess.run([str(compiler), "/nologo", "/platform:x86", "/main:Patch",
            "/out:" + str(exe), "/r:Microsoft.CSharp.dll", "/r:System.Core.dll", "/r:System.Xml.Linq.dll",
            "/r:System.Web.Extensions.dll", str(ROOT / "scripts/MathTypeNativeWorker.cs"), str(helper)],
            capture_output=True)
        self.assertEqual(compile_result.returncode, 0, compile_result.stdout)
        for size in (8, 12, 127):
            data = b"\x05" + pref_payload(b"preserve equation body", full=size, script=42)
            offset = data.index(b"\x12\0\x02")
            data = data[:offset] + b"\x66\x03abc" + data[offset:]
            src, dst = self.folder / "input.bin", self.folder / "output.bin"
            src.write_bytes(data)
            subprocess.run([str(exe), str(src), str(dst)], check=True, capture_output=True)
            patched = dst.read_bytes()
            full, other = local.native_preferences(patched)
            self.assertEqual(full, 10.5)
            self.assertEqual(other, local.native_preferences(data)[1])
            self.assertEqual(patched[:offset], data[:offset])
            self.assertTrue(patched.endswith(b"preserve equation body"))

    def test_unknown_and_truncated_preferences_are_refused_before_office(self):
        data = b"\x05" + pref_payload()
        end = data.index(b"\x0a\x01\0")
        for i in range(end):
            with self.subTest(length=i), self.assertRaises((ValueError, IndexError)):
                local.native_preferences(data[:i])
        offset = data.index(b"\x12\0\x02")
        for broken in (data[:offset] + b"\x63", data[:offset] + b"\x66\xff\xff\xff"):
            with self.assertRaises(ValueError):
                local.native_preferences(broken)
        document(self.source)
        p = local.Package(self.source)
        with zipfile.ZipFile(self.source, "w") as z:
            for name, value in p.data.items():
                z.writestr(name, compound(b"bad") if name.endswith("object1.bin") else value)
        self.src = local.Package(self.source)
        self.write_plan({"target": self.selector(self.src.objects[0]), "full_size_pt": 10.5})
        with self.assertRaises(ValueError):
            local.format_equations(self.source, self.output, self.plan,
                                   bridge=lambda *args: self.fail("Malformed MTEF launched Office"))
        self.assertFalse(self.output.exists())

    def test_malformed_cfb_cycles_and_truncation_fail(self):
        valid = compound(b"test")
        self.assertEqual(local.mtef(valid), b"\x05test" + bytes(6))
        cycle = bytearray(valid)
        struct.pack_into("<I", cycle, 512 + 4, 1)  # directory loops to itself
        for value in (b"x", valid[:900], bytes(cycle)):
            with self.assertRaises((ValueError, struct.error)):
                local.stream(value)

    def test_mathml_namespaces_annotations_and_matrix_dimensions(self):
        a = '<math xmlns="http://www.w3.org/1998/Math/MathML"><mi mathvariant="italic">x</mi></math>'
        b = '<m:math xmlns:m="http://www.w3.org/1998/Math/MathML"><m:mi mathvariant="italic" mathsize="10.5pt">x</m:mi></m:math>'
        self.assertEqual(local.math_tree(a), local.math_tree(b))
        self.assertNotEqual(local.math_tree(a), local.math_tree(a.replace("italic", "bold")))
        a = '<math><mtable><mtr><mtd><mi>x</mi></mtd><mtd><mi>y</mi></mtd></mtr></mtable></math>'
        b = '<math><mtable><mtr><mtd><mi>x</mi></mtd></mtr><mtr><mtd><mi>y</mi></mtd></mtr></mtable></math>'
        self.assertNotEqual(local.math_tree(a), local.math_tree(b))
        with self.assertRaisesRegex(ValueError, "DTD"):
            local.math_tree('<!DOCTYPE math [<!ENTITY x "bad">]><math>&x;</math>')

    def test_mcp_offline_inspect_does_not_install_or_launch_office(self):
        with patch.object(mcp_server, "_ensure_powershell", side_effect=AssertionError("offline inspection installed PowerShell")):
            result = mcp_server._call_tool("inspect_mathtype_equations",
                                           {"document_path": str(self.source), "baseline_path": str(self.source)})
        data = json.loads(result["content"][0]["text"])
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["equations"]), 2)
        self.assertTrue(data["baseline_comparison"]["preserved"])

    def test_native_preflight_is_opt_in_and_connection_failure_is_visible(self):
        with patch.object(mcp_server, "_invoke_bridge", return_value={"ok": True, "word_ready": True}) as invoke:
            self.assertTrue(mcp_server._probe_word({})["ok"])
            self.assertEqual([c.args[0] for c in invoke.call_args_list], ["probe"])
        with patch.object(mcp_server, "_refuse_during_render_job", return_value=None), patch.object(
            mcp_server, "_invoke_bridge", side_effect=[{"ok": True, "word_ready": True},
                {"ok": False, "stage": "connect-sdk", "error": "SDK connect failed", "legacy_vba_format_attempted": False}]
        ) as invoke:
            report = mcp_server._probe_word({"check_native_formatting": True})
            self.assertFalse(report["ok"])
            self.assertTrue(report["word_ready"])
            self.assertEqual(report["native_formatting"]["stage"], "connect-sdk")
            self.assertFalse(report["native_formatting"]["legacy_vba_format_attempted"])
            self.assertEqual([c.args[0] for c in invoke.call_args_list], ["probe", "probe-native-format"])

    def test_failed_word_probe_does_not_attempt_sdk_or_legacy_formatting(self):
        with patch.object(mcp_server, "_refuse_during_render_job", return_value=None), patch.object(
            mcp_server, "_invoke_bridge", return_value={"ok": False, "error": "Word unavailable"}
        ) as invoke:
            self.assertFalse(mcp_server._probe_word({"check_native_formatting": True})["ok"])
            self.assertEqual([c.args[0] for c in invoke.call_args_list], ["probe"])


if __name__ == "__main__":
    unittest.main()
