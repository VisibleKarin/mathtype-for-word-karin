"""Independent regression cases for TeX meaning, not only writer/save self-consistency."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import mtef_nodes as nodes
import mtef_read as reader
import mtef_multiline as multiline
import mtef_tier as tier


class ArgumentBindingTests(unittest.TestCase):
    def test_bare_fraction_still_has_two_unscripted_arguments(self):
        records = reader.read(nodes.build_equation_mtef(r"\frac23"))["records"]
        self.assertEqual([r["selector"] for r in records if r["name"] == "TMPL"], [nodes.FRACTION])
        self.assertEqual([(chr(r["code"]), r["depth"]) for r in records if r["name"] == "CHAR"],
                         [("2", 4), ("3", 4)])

    def test_outer_power_is_never_swallowed_into_a_bare_denominator(self):
        # TeX: \frac23^2 = (2/3)^2, not 2/(3^2). This writer does not
        # support scripts on a whole fraction, so refusal is required.
        for tex in (r"\frac23^2", r"\frac2\alpha^2", r"\sqrt x^2"):
            with self.subTest(tex=tex), self.assertRaises(nodes.MtefUnsupported):
                nodes.build_equation_mtef(tex)
            self.assertEqual(tier.classify(tex)["tier"], "C")

    def test_intentional_braced_denominator_power_remains_supported(self):
        records = reader.read(nodes.build_equation_mtef(r"\frac2{3^2}"))["records"]
        self.assertEqual([r["selector"] for r in records if r["name"] == "TMPL"],
                         [nodes.FRACTION, nodes.SUPERSCRIPT])
        glyphs = [r for r in reader.sized_skeleton(records) if r[0] == "CHAR"]
        self.assertEqual([(chr(r[2]), r[3][1]) for r in glyphs], [("2", 0), ("3", 0), ("2", 1)])

    def test_command_script_does_not_capture_the_other_base_script(self):
        records = reader.read(nodes.build_equation_mtef(r"x^\alpha_1"))["records"]
        self.assertEqual([r["selector"] for r in records if r["name"] == "TMPL"], [nodes.SUB_SUPERSCRIPT])
        self.assertEqual([r["code"] for r in records if r["name"] == "CHAR"], [ord("x"), ord("1"), ord("α")])

    def test_bare_accent_and_style_do_not_capture_the_base_subscript(self):
        for tex in (r"\hat x_1", r"\mathbf x_1"):
            records = reader.read(nodes.build_equation_mtef(tex))["records"]
            self.assertEqual([r["selector"] for r in records if r["name"] == "TMPL"], [nodes.SUBSCRIPT])
            self.assertEqual([r["code"] for r in records if r["name"] == "CHAR"], [ord("x"), ord("1")])

    def test_compound_macro_arguments_require_braces(self):
        for tex in (r"\frac\sqrt{2}3", r"x^\frac{1}{2}", r"\sqrt\frac{a}{b}"):
            with self.subTest(tex=tex), self.assertRaisesRegex(nodes.MtefUnsupported, "braces"):
                nodes.build_equation_mtef(tex)
        # The explicitly grouped versions keep their already-verified structures.
        for tex in (r"\frac{\sqrt{2}}3", r"x^{\frac{1}{2}}", r"\sqrt{\frac{a}{b}}"):
            self.assertEqual(tier.classify(tex)["tier"], "A", tex)

    def test_duplicate_nary_limits_are_not_silently_overwritten(self):
        for tex in (r"\sum_{i=1}^{m}^{n}a", r"\int_0_1^2 x", r"\sum_{}_i^n a"):
            with self.subTest(tex=tex), self.assertRaisesRegex(nodes.MtefUnsupported, "duplicate limit"):
                nodes.build_equation_mtef(tex)


class RejectionTests(unittest.TestCase):
    def test_stretch_delimiters_are_never_dropped(self):
        for tex in (r"\left(\frac{a}{b}\right)", r"\left.\frac{a}{b}\right|", r"x\right)"):
            with self.subTest(tex=tex), self.assertRaisesRegex(nodes.MtefUnsupported, "stretch delimiters"):
                nodes.build_equation_mtef(tex)
            self.assertEqual(tier.classify(tex)["tier"], "C")

    def test_prime_never_becomes_an_ordinary_apostrophe(self):
        for tex in ("x'", "x''", "x′", "x″", "x‴", "x⁗", r"x^\prime"):
            with self.subTest(tex=tex), self.assertRaises(nodes.MtefUnsupported):
                nodes.build_equation_mtef(tex)
            self.assertEqual(tier.classify(tex)["tier"], "C")

    def test_tex_special_tokens_and_unverified_controls_are_not_printed(self):
        for tex in ('x%comment', 'x$y', 'x#y', 'x~y', 'x`y', 'x"y', 'x\ty', 'x\0y', 'x\x7fy', '𝟚'):
            with self.subTest(tex=tex), self.assertRaises(nodes.MtefUnsupported):
                nodes.build_equation_mtef(tex)
            self.assertEqual(tier.classify(tex)["tier"], "C")

    def test_missing_argument_is_reported_as_missing(self):
        for tex in (r"\frac{a}", r"\sqrt", r"x^"):
            with self.subTest(tex=tex), self.assertRaisesRegex(nodes.MtefUnsupported, "missing required TeX argument"):
                nodes.build_equation_mtef(tex)

    def test_multiline_uses_the_same_front_end_and_reports_the_bad_row(self):
        for bad in (r"\frac23^2", r"\left(\frac{a}{b}\right)", "x'"):
            tex = r"\begin{aligned}x&=1\\y&=" + bad + r"\end{aligned}"
            with self.subTest(tex=tex), self.assertRaisesRegex(nodes.MtefUnsupported, "row 2"):
                multiline.build_multiline_mtef(tex)
            self.assertEqual(tier.classify(tex)["tier"], "C")


if __name__ == "__main__":
    unittest.main()
