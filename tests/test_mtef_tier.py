"""Tier classification: the boundary is the writer surface, not a render report."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import mtef_tier


class ClassifyTests(unittest.TestCase):
    def test_single_row_formula_is_tier_a(self):
        report = mtef_tier.classify(r"\frac{x}{y}")
        self.assertEqual(report["tier"], mtef_tier.TIER_SINGLE)

    def test_aligned_block_is_tier_b_with_its_rows(self):
        report = mtef_tier.classify(r"\begin{aligned} x &= 1 \\ &= 2 \end{aligned}")
        self.assertEqual(report["tier"], mtef_tier.TIER_MULTI)
        self.assertEqual(report["rows"], ["x= 1", "= 2"])

    def test_accent_is_tier_c_and_says_why(self):
        report = mtef_tier.classify(r"\hat{x}=1")
        self.assertEqual(report["tier"], mtef_tier.TIER_DESKTOP)
        self.assertEqual(report["construct"], "accent")
        self.assertIn("EMBELL", report["reason"])
        self.assertTrue(report["desktop"]["needed"])

    def test_matrix_is_tier_c_with_matrix_work(self):
        report = mtef_tier.classify(r"\begin{matrix} a & b \\ c & d \end{matrix}")
        self.assertEqual(report["construct"], "matrix")
        self.assertIn("matrix", report["desktop"]["work"])

    def test_centred_stack_is_tier_b_and_says_it_is_centred(self):
        report = mtef_tier.classify(r"\begin{gathered} a \\ b \end{gathered}")
        self.assertEqual(report["tier"], mtef_tier.TIER_MULTI)
        self.assertEqual(report["align"], "centre")
        self.assertEqual(report["rows"], ["a", "b"])

    def test_several_alignment_points_are_their_own_construct(self):
        self.assertEqual(mtef_tier.classify(r"a & b & c \\ d & e & f")["construct"],
                         "multi-alignment")

    def test_accent_inside_a_row_is_reported_as_the_accent(self):
        report = mtef_tier.classify(r"\begin{aligned} \hat{x} &= 1 \\ &= 2 \end{aligned}")
        self.assertEqual(report["construct"], "accent")
        self.assertIn("row 1", report["reason"])

    def test_source_shape_problems_do_not_demand_the_desktop(self):
        for tex in (r"a=b \\ \\ =c", r"a+b \\ c+d"):
            desktop = mtef_tier.classify(tex)["desktop"]
            self.assertFalse(desktop["needed"], tex)
            self.assertEqual(desktop["cheaper_fix"], "fix the TeX shape in the source")

    def test_every_desktop_report_carries_three_or_more_steps(self):
        report = mtef_tier.classify(r"\hat{x}")
        self.assertGreaterEqual(len(report["desktop"]["steps"]), 3)
        self.assertIn("never press Cancel", " ".join(report["desktop"]["steps"]))

    def test_empty_tex_is_an_error_not_a_tier(self):
        self.assertFalse(mtef_tier.classify("")["ok"])

    def test_classification_needs_no_math_type(self):
        # The whole point: it is a dry run of the writers, so it runs on any machine.
        report = mtef_tier.classify(r"x=1")
        self.assertEqual(report["tier"], mtef_tier.TIER_SINGLE)
        self.assertNotIn("Word", str(report))


class RefusalPayloadTests(unittest.TestCase):
    def test_refusal_carries_tier_construct_and_desktop(self):
        payload = mtef_tier.refusal(r"\hat{x}", "accent \\hat is not decoded yet",
                                    index=3)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["tier"], mtef_tier.TIER_DESKTOP)
        self.assertEqual(payload["construct"], "accent")
        self.assertEqual(payload["index"], 3)
        self.assertEqual(payload["refused"]["construct"], "accent")
        self.assertIn("steps", payload["desktop"])


if __name__ == "__main__":
    unittest.main()