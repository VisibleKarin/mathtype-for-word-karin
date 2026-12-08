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


class DiagnoseTests(unittest.TestCase):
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

    def test_tex_outside_the_surface_points_at_the_desktop(self):
        report = mtef_diagnose.diagnose(built(r"x+y"), r"\begin{matrix}a&b\end{matrix}")
        self.assertFalse(report["tex_surface"])
        self.assertEqual(report["suggested_channel"], mtef_diagnose.DESKTOP)

    def test_unparsable_stream_is_unreadable_not_an_exception(self):
        report = mtef_diagnose.diagnose(b"\x01\x02\x03", r"x")
        self.assertEqual(report["verdict"], mtef_diagnose.UNREADABLE)
        self.assertEqual(report["suggested_channel"], mtef_diagnose.DESKTOP)

    def test_centered_pile_is_flagged(self):
        centered = mtef_nodes.wrap_mtef(mtef_nodes.build_body(
            [mtef_nodes.pile(2, 0, [mtef_nodes.line([mtef_nodes.char("x")]),
                                    mtef_nodes.line([mtef_nodes.char("y")])])]), 10.5)
        report = mtef_diagnose.diagnose(centered)
        codes = [flag["code"] for flag in report["flags"]]
        self.assertIn("pile-centered", codes)
        self.assertEqual(report["verdict"], mtef_diagnose.DEGRADED)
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


if __name__ == "__main__":
    unittest.main()