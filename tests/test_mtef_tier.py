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
        self.assertEqual(report["align"], "marker")

    def test_non_relation_anchor_is_native_and_unmarked_relations_still_work(self):
        self.assertEqual(mtef_tier.classify(r"a+b&+c \\ x&+y")["align"], "marker")
        self.assertEqual(mtef_tier.classify(r"x=1 \\ =2")["align"], "relation")

    def test_unverified_marker_shapes_refuse_with_the_alignment_reason(self):
        for tex in (r"x&=1 \\ y=2", r"x_{a&b}=1 \\ y&=z"):
            report = mtef_tier.classify(tex)
            self.assertEqual(report["tier"], mtef_tier.TIER_DESKTOP)
            self.assertEqual(report["construct"], "alignment-marker")
            self.assertIn("source alignment", report["desktop"]["work"])

    def test_measured_accents_are_tier_a(self):
        for tex in (r"\hat{x}=1", r"\bar{y}", r"\vec{v}", r"\tilde{n}", r"\dot{q}",
                    r"\ddot{x}", r"\breve{a}"):
            report = mtef_tier.classify(tex)
            self.assertEqual(report["tier"], mtef_tier.TIER_SINGLE, tex)

    def test_accent_with_no_known_byte_form_is_tier_c_and_says_why(self):
        report = mtef_tier.classify(r"\acute{x}=1")
        self.assertEqual(report["tier"], mtef_tier.TIER_DESKTOP)
        self.assertEqual(report["construct"], "accent")
        self.assertIn("EMBELL", report["reason"])
        self.assertFalse(report["desktop"]["needed"])
        self.assertEqual(report["fallback"]["status"], "unassessed")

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
        report = mtef_tier.classify(r"\begin{aligned} \acute{x} &= 1 \\ &= 2 \end{aligned}")
        self.assertEqual(report["construct"], "accent")
        self.assertIn("row 1", report["reason"])

    def test_accent_over_a_group_is_the_accent_construct(self):
        report = mtef_tier.classify(r"\hat{x y}")
        self.assertEqual(report["tier"], mtef_tier.TIER_DESKTOP)
        self.assertEqual(report["construct"], "accent")

    def test_source_shape_problems_do_not_demand_the_desktop(self):
        for tex in (r"a=b \\ \\ =c", r"a+b \\ c+d"):
            desktop = mtef_tier.classify(tex)["desktop"]
            self.assertFalse(desktop["needed"], tex)
            self.assertEqual(desktop["cheaper_fix"], "review TeX against the source; correct only transcription errors")

    def test_a_native_refusal_never_prescribes_desktop_steps(self):
        report = mtef_tier.classify(r"\acute{x}")
        self.assertEqual(report["desktop"]["steps"], [])
        self.assertEqual(report["desktop"]["status"], "conditional")
        self.assertTrue(report["fallback"]["silent_only"])
        self.assertTrue(report["fallback"]["validation_required"])

    def test_empty_tex_is_an_error_not_a_tier(self):
        self.assertFalse(mtef_tier.classify("")["ok"])

    def test_classification_needs_no_math_type(self):
        # The whole point: it is a dry run of the writers, so it runs on any machine.
        report = mtef_tier.classify(r"x=1")
        self.assertEqual(report["tier"], mtef_tier.TIER_SINGLE)
        self.assertNotIn("Word", str(report))


class RefusalPayloadTests(unittest.TestCase):
    def test_refusal_carries_tier_construct_and_desktop(self):
        payload = mtef_tier.refusal(r"\acute{x}", "accent \\acute is not decoded", index=3)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["tier"], mtef_tier.TIER_DESKTOP)
        self.assertEqual(payload["construct"], "accent")
        self.assertEqual(payload["index"], 3)
        self.assertEqual(payload["refused"]["construct"], "accent")
        self.assertIn("steps", payload["desktop"])
        self.assertEqual(payload["fallback"], payload["refused"]["fallback"])


if __name__ == "__main__":
    unittest.main()
