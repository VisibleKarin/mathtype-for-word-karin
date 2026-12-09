"""Diagnosis reports structure, never a success/failure substitution for the renderer."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import mtef_diagnose
import mtef_nodes
import mtef_read


def built(tex):
    return mtef_nodes.build_equation_mtef(tex, 10.5)


def matrix_mtef(rows, columns, cells=1, justification=1):
    """A MATRIX record the way MathType saves one: one justification, row/column line bitmaps.

    Field order in the record is options, valign, justification, h_align, rows, columns;
    only ``justification`` is written by the Change Matrix dialog's 列对齐方式 group.
    """
    body = bytearray(b"\x05\x00" + bytes([1, justification, 1, rows, columns]))
    body += bytes([0, 0])                                    # no partition lines
    body += b"\x01\x01" * cells                              # empty cell lines
    body += b"\x00"                                          # END
    return mtef_nodes.wrap_mtef(bytes(body), 10.5)


class DiagnoseTests(unittest.TestCase):
    def test_wrong_bold_slant_is_degraded_even_when_glyphs_match(self):
        wrong = bytearray(built(r"\bm{x}"))
        definition = next(r for r in mtef_read.read(wrong)["records"]
                          if r["name"] == "FONT_STYLE_DEF" and r["style_bits"] == 3)
        wrong[definition["offset"] + 2] = 1
        report = mtef_diagnose.diagnose(bytes(wrong), r"\bm{x}")
        self.assertEqual(report["verdict"], mtef_diagnose.DEGRADED)
        self.assertEqual(report["suggested_channel"], mtef_diagnose.NATIVE_MATH)

    def test_explicit_nondefault_font_is_checked_without_forcing_times(self):
        payload = mtef_nodes.build_equation_mtef(r"\bm{x}", style_font="Arial")
        report = mtef_diagnose.diagnose(payload, r"\bm{x}")
        self.assertEqual(report["verdict"], mtef_diagnose.OK)
        self.assertTrue(report["tex_compared"])

    def test_matching_tex_is_ok_and_kept(self):
        report = mtef_diagnose.diagnose(built(r"\frac{x}{y}"), r"\frac{x}{y}")
        self.assertEqual(report["verdict"], mtef_diagnose.OK)
        self.assertEqual(report["suggested_channel"], mtef_diagnose.KEEP)
        self.assertTrue(report["tex_compared"])
        self.assertEqual(report["flags"], [])

    def test_different_tex_is_degraded_and_offers_the_writer(self):
        report = mtef_diagnose.diagnose(built(r"x+y"), r"\frac{x}{y}")
        self.assertEqual(report["verdict"], mtef_diagnose.DEGRADED)
        self.assertEqual(report["suggested_channel"], mtef_diagnose.NATIVE_MATH)
        self.assertTrue(report["missing"])

    def test_tex_outside_the_surface_keeps_other_routes_open(self):
        report = mtef_diagnose.diagnose(built(r"x+y"), r"\begin{matrix}a&b\end{matrix}")
        self.assertFalse(report["tex_surface"])
        self.assertEqual(report["suggested_channel"], mtef_diagnose.REVIEW_ROUTES)
        self.assertEqual(report["fallback"]["status"], "unassessed")

    def test_unparsable_stream_is_unreadable_not_an_exception(self):
        report = mtef_diagnose.diagnose(b"\x01\x02\x03", r"x")
        self.assertEqual(report["verdict"], mtef_diagnose.UNREADABLE)
        self.assertEqual(report["suggested_channel"], mtef_diagnose.REVIEW_ROUTES)

    def test_centered_pile_without_source_is_unknown_not_degraded(self):
        centered = mtef_nodes.wrap_mtef(mtef_nodes.build_body(
            [mtef_nodes.pile(2, 0, [mtef_nodes.line([mtef_nodes.char("x")]),
                                    mtef_nodes.line([mtef_nodes.char("y")])])]), 10.5)
        report = mtef_diagnose.diagnose(centered)
        codes = [flag["code"] for flag in report["flags"]]
        self.assertNotIn("pile-centered", codes)
        self.assertEqual(report["verdict"], mtef_diagnose.OK)
        self.assertFalse(report["tex_compared"])
        self.assertEqual(report["notes"][0]["code"], "pile-intent-unknown")
        # Without the requested TeX the surface is unknown, so no channel can be promised.
        self.assertEqual(report["suggested_channel"], mtef_diagnose.SUPPLY_TEX)

    def test_relation_aligned_pile_is_not_flagged(self):
        aligned = mtef_nodes.wrap_mtef(mtef_nodes.build_body(
            [mtef_nodes.pile(mtef_diagnose.ALIGN_RELATION, 0,
                             [mtef_nodes.line([mtef_nodes.char("x")]),
                              mtef_nodes.line([mtef_nodes.char("y")])])]), 10.5)
        report = mtef_diagnose.diagnose(aligned)
        self.assertNotIn("pile-centered", [flag["code"] for flag in report["flags"]])

    def test_without_tex_the_report_says_it_did_not_compare(self):
        report = mtef_diagnose.diagnose(built(r"\sum_{i=1}^{n}i"))
        self.assertFalse(report["tex_compared"])
        self.assertEqual(report["verdict"], mtef_diagnose.OK)

    def test_summary_counts(self):
        reports = [mtef_diagnose.diagnose(built("x"), "x"),
                   mtef_diagnose.diagnose(built("x"), "y"),
                   mtef_diagnose.diagnose(b"\x01")]
        summary = mtef_diagnose.summarize(reports)
        self.assertEqual(summary["verdicts"], {"ok": 1, "degraded": 1, "unreadable": 1})
        self.assertFalse(summary["ready"])

    def test_diagnosis_does_not_touch_the_bytes(self):
        payload = built(r"\frac{a_1}{b}")
        before = bytes(payload)
        mtef_diagnose.diagnose(payload, r"\frac{a_1}{b}")
        self.assertEqual(payload, before)

    # -- matrices: checked against the grid the TeX itself states ---------------

    def test_plain_matrix_matching_its_grid_is_ok(self):
        report = mtef_diagnose.diagnose(matrix_mtef(3, 1, cells=3),
                                        r"\begin{matrix} a \\ b \\ c \end{matrix}")
        self.assertEqual(report["verdict"], mtef_diagnose.OK)
        self.assertEqual(report["tex_compared_via"], "matrix-grid")
        self.assertEqual(report["flags"], [])
        # Missing native-writer coverage is not evidence that the saved grid needs rebuilding.
        self.assertEqual(report["suggested_channel"], mtef_diagnose.REVIEW_ROUTES)

    def test_matrix_grid_mismatch_is_degraded(self):
        report = mtef_diagnose.diagnose(matrix_mtef(2, 2, cells=4),
                                        r"\begin{matrix} a \\ b \\ c \end{matrix}")
        self.assertEqual(report["verdict"], mtef_diagnose.DEGRADED)
        self.assertIn("matrix-grid-mismatch", [flag["code"] for flag in report["flags"]])

    def test_mixed_column_spec_cannot_be_stored(self):
        report = mtef_diagnose.diagnose(matrix_mtef(3, 3, cells=9),
                                        r"\begin{array}{rcl} a & b & c \\ d & e & f \\ g & h & i \end{array}")
        self.assertEqual(report["verdict"], mtef_diagnose.DEGRADED)
        self.assertIn("matrix-column-alignment-unsupported",
                      [flag["code"] for flag in report["flags"]])

    def test_uniform_column_spec_is_expressible(self):
        report = mtef_diagnose.diagnose(matrix_mtef(2, 2, cells=4),
                                        r"\begin{array}{ll} a & b \\ c & d \end{array}")
        self.assertEqual(report["verdict"], mtef_diagnose.OK)
        self.assertEqual(report["flags"], [])

    def test_relation_aligned_matrix_reports_the_measured_value(self):
        # 3 = "在 = 号", measured on MathType 7.8.2.441; the uniform spec is still expressible.
        report = mtef_diagnose.diagnose(matrix_mtef(3, 1, cells=3, justification=3),
                                        r"\begin{array}{l} a \\ b \\ c \end{array}")
        self.assertEqual(report["verdict"], mtef_diagnose.OK)
        self.assertEqual(report["flags"], [])

    def test_mixed_spec_detail_names_the_justification_field(self):
        report = mtef_diagnose.diagnose(matrix_mtef(3, 3, cells=9, justification=0),
                                        r"\begin{array}{rcl} a & b & c \\ d & e & f \\ g & h & i \end{array}")
        detail = [flag["detail"] for flag in report["flags"]
                  if flag["code"] == "matrix-column-alignment-unsupported"][0]
        self.assertIn("justification", detail)
        self.assertIn("left", detail)
        self.assertNotIn("h_align", detail)

    def test_matrix_request_without_a_matrix_is_degraded(self):
        report = mtef_diagnose.diagnose(built("x"),
                                        r"\begin{matrix} a \\ b \end{matrix}")
        self.assertEqual(report["verdict"], mtef_diagnose.DEGRADED)
        self.assertIn("matrix-grid-missing", [flag["code"] for flag in report["flags"]])

    def test_matrix_without_tex_is_ok_but_says_the_intent_is_unknown(self):
        report = mtef_diagnose.diagnose(matrix_mtef(3, 3, cells=9))
        self.assertEqual(report["verdict"], mtef_diagnose.OK)
        self.assertEqual([note["code"] for note in report["notes"]], ["matrix-intent-unknown"])


if __name__ == "__main__":
    unittest.main()
