"""The multi-row writer: row parsing and the PILE it emits."""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import mtef_multiline
import mtef_nodes
import mtef_read


class SplitRowsTests(unittest.TestCase):
    def test_readable_rows_omit_nonprinting_alignment_markers(self):
        rows = mtef_multiline.split_rows(
            r"\begin{aligned} x &= 1+2+3 \\ &= 3+3 \\ &= 6 \end{aligned}")
        self.assertEqual(rows, ["x= 1+2+3", "= 3+3", "= 6"])

    def test_bare_rows_need_no_wrapper(self):
        rows = mtef_multiline.split_rows(r"a=b \\ =c")
        self.assertEqual(rows, ["a=b", "=c"])

    def test_split_environment_is_accepted(self):
        self.assertEqual(mtef_multiline.split_rows(r"\begin{split} a &= b \\ &= c \end{split}"),
                         ["a= b", "= c"])

    def test_row_break_inside_a_group_is_not_a_row_break(self):
        # A fraction body never breaks a row even if it carries a line break command pair later.
        rows = mtef_multiline.split_rows(r"S=\frac{1}{2}ab \\ =1")
        self.assertEqual(len(rows), 2)

    def test_trailing_break_does_not_create_an_empty_row(self):
        self.assertEqual(mtef_multiline.split_rows(r"a=b \\ =c \\"), ["a=b", "=c"])

    def test_centred_stack_takes_its_rows_and_asks_for_centre_alignment(self):
        align_a, rows = mtef_multiline.stack_rows(r"\begin{gathered} a+b \\ c \\ d \end{gathered}")
        self.assertEqual(align_a, mtef_multiline.ALIGN_CENTRE)
        self.assertEqual(rows, ["a+b", "c", "d"])

    def test_centred_stack_may_hold_rows_without_any_relation(self):
        # Nothing to align on is exactly what a centred stack means; only the relation
        # shape needs a relation sign.
        self.assertEqual(mtef_multiline.stack_rows(r"\begin{gathered} p \\ q \end{gathered}")[1],
                         ["p", "q"])

    def test_centred_stack_refuses_an_alignment_marker(self):
        with self.assertRaises(mtef_multiline.MtefUnsupported) as caught:
            mtef_multiline.stack_rows(r"\begin{gathered} a &= b \\ c &= d \end{gathered}")
        self.assertIn("one cell per row", str(caught.exception))

    def test_matrix_is_refused_with_its_own_reason(self):
        with self.assertRaises(mtef_multiline.MtefUnsupported) as caught:
            mtef_multiline.split_rows(r"\begin{array}{l} a \\ b \end{array}")
        self.assertIn("MATRIX", str(caught.exception))

    def test_several_alignment_points_are_refused(self):
        with self.assertRaises(mtef_multiline.MtefUnsupported) as caught:
            mtef_multiline.split_rows(r"a & b & c \\ d & e & f")
        self.assertIn("single alignment point", str(caught.exception))

    def test_mixed_explicit_and_automatic_alignment_is_refused(self):
        with self.assertRaisesRegex(mtef_multiline.MtefUnsupported, "every row"):
            mtef_multiline.build_multiline_mtef(r"x=1&=y \\ p+q=z")

    def test_nested_or_escaped_ampersand_is_never_silently_removed(self):
        for tex in (r"x=\frac{a&b}{c} \\ &=z", r"x_{a&b}=1 \\ &=z",
                    r"x=1\&=y \\ p+q&=z", r"x=\sqrt[2&3]{a} \\ &=z"):
            with self.subTest(tex=tex), self.assertRaises(mtef_multiline.MtefUnsupported):
                mtef_multiline.build_multiline_mtef(tex)

    def test_mark_cannot_replace_an_argument_or_attach_a_script(self):
        for tex in (r"\frac a&b \\ x&=y", r"x^&a \\ y&=z", r"x&^2=1 \\ y&=z",
                    r"\sum_{i=1}^{n}&a \\ x&=y", r"{}& \\ x&=y"):
            with self.subTest(tex=tex), self.assertRaises(mtef_multiline.MtefUnsupported):
                mtef_multiline.build_multiline_mtef(tex)

    def test_single_row_belongs_to_the_single_row_writer(self):
        with self.assertRaises(mtef_multiline.MtefUnsupported) as caught:
            mtef_multiline.split_rows(r"x=1")
        self.assertIn("at least two rows", str(caught.exception))

    def test_block_without_a_relation_is_refused(self):
        with self.assertRaises(mtef_multiline.MtefUnsupported) as caught:
            mtef_multiline.split_rows(r"a+b \\ c+d")
        self.assertIn("nothing to align", str(caught.exception))

    def test_empty_row_in_the_middle_is_refused(self):
        with self.assertRaises(mtef_multiline.MtefUnsupported):
            mtef_multiline.split_rows(r"a=b \\ \\ =c")


class BuildTests(unittest.TestCase):
    def test_explicit_mark_is_at_the_second_relation_and_not_the_first(self):
        body = mtef_multiline.build_multiline_mtef(r"x=1&=y \\ p+q&=z")
        records = mtef_read.read(body)["records"]
        glyphs = [(r["typeface"], r["code"]) for r in records if r["name"] == "CHAR"]
        mark = (mtef_nodes.TYPEFACE_MARKER, mtef_nodes.ALIGNMENT_MARK)
        eq = (mtef_nodes.TYPEFACE_OPERATOR, ord("="))
        self.assertEqual([i for i, g in enumerate(glyphs) if g == mark], [3, 9])
        self.assertEqual([i for i, g in enumerate(glyphs) if g == eq], [1, 4, 10])
        self.assertEqual(mtef_read.skeleton(records)[0], ("PILE", 4, 1))
        self.assertEqual(mtef_multiline.alignment_kind(r"x=1&=y \\ p+q&=z"), "marker")

    def test_explicit_marks_need_no_relation_and_may_be_at_row_edges(self):
        for tex in (r"a+b&+c \\ x&+y", r"&x \\ &y", r"abc& \\ x&"):
            records = mtef_read.read(mtef_multiline.build_multiline_mtef(tex))["records"]
            self.assertEqual(sum(r.get("code") == mtef_nodes.ALIGNMENT_MARK for r in records), 2)

    def test_marker_does_not_merge_a_command_name_with_following_letters(self):
        records = mtef_read.read(mtef_multiline.build_multiline_mtef(r"\alpha&x \\ \beta&y"))["records"]
        self.assertEqual([r["code"] for r in records if r["name"] == "CHAR"],
                         [ord("α"), 0xEF00, ord("x"), ord("β"), 0xEF00, ord("y")])
        self.assertEqual(mtef_multiline.row_texts(r"\alpha&x \\ \beta&y"),
                         (r"\alpha x", r"\beta y"))

    def test_mark_after_scripts_and_following_relation_are_full_size(self):
        records = mtef_read.read(mtef_multiline.build_multiline_mtef(r"x^2&=y \\ p_1&=z"))["records"]
        glyphs = [g for g in mtef_read.sized_skeleton(records) if g[0] == "CHAR"]
        checked = [g for g in glyphs if g[2] in (0xEF00, ord("="))]
        self.assertEqual(len(checked), 4)
        self.assertTrue(all(g[3] == ("logical", 0, 0) for g in checked))

    def test_single_row_parser_does_not_accept_a_mark_as_literal_text(self):
        with self.assertRaises(mtef_nodes.MtefUnsupported):
            mtef_nodes.build_equation_mtef("x&=y")

    def test_one_pile_with_relation_alignment_and_one_line_per_row(self):
        body = mtef_multiline.build_multiline_mtef(r"x=1+2+3 \\ =3+3 \\ =6", 10.5)
        parsed = mtef_read.read(body)
        piles = [r for r in parsed["records"] if r["name"] == "PILE"]
        self.assertEqual(len(piles), 1)
        self.assertEqual(piles[0]["align_a"], mtef_multiline.ALIGN_RELATION)
        self.assertEqual(len([r for r in parsed["records"] if r["name"] == "LINE"]), 3)

    def test_rows_may_carry_templates(self):
        body = mtef_multiline.build_multiline_mtef(
            r"y=\frac{1}{2}x^2 \\ =\sqrt{x+1}", 10.5)
        skeleton = mtef_read.skeleton(mtef_read.read(body)["records"])
        self.assertEqual(skeleton[0], ("PILE", 4, 1))
        self.assertIn(("TMPL", mtef_nodes.FRACTION, 0), skeleton)
        self.assertIn(("TMPL", mtef_nodes.RADICAL, 0), skeleton)

    def test_unsupported_row_content_is_refused_with_its_row_number(self):
        with self.assertRaises(mtef_multiline.MtefUnsupported) as caught:
            mtef_multiline.build_multiline_mtef(r"a=b \\ \overline{x}=c", 10.5)
        self.assertIn("row 2", str(caught.exception))

    def test_full_size_must_be_in_range(self):
        with self.assertRaises(mtef_nodes.MtefUnsupported):
            mtef_multiline.build_multiline_mtef(r"a=b \\ =c", 0)

    def test_output_is_deterministic(self):
        first = mtef_multiline.build_multiline_mtef(r"a=b \\ =c", 10.5)
        second = mtef_multiline.build_multiline_mtef(r"a=b \\ =c", 10.5)
        self.assertEqual(first, second)

    def test_a_centred_stack_is_one_pile_with_centre_alignment(self):
        body = mtef_multiline.build_multiline_mtef(
            r"\begin{gathered} a+b+c+d+1 \\ xy \\ p \end{gathered}", 10.5)
        parsed = mtef_read.read(body)
        self.assertEqual(mtef_read.skeleton(parsed["records"])[0], ("PILE", 2, 1))
        self.assertEqual(len([r for r in parsed["records"] if r["name"] == "LINE"]), 3)

    def test_centred_and_relation_blocks_differ_only_in_the_alignment_byte(self):
        # Same rows, same glyphs: the only byte that may move is align_a.
        centred = mtef_multiline.build_multiline_mtef(r"\begin{gathered} x=1 \\ y=1 \end{gathered}", 10.5)
        relation = mtef_multiline.build_multiline_mtef(r"x=1 \\ y=1", 10.5)
        differing = [i for i, (left, right) in enumerate(zip(centred, relation)) if left != right]
        self.assertEqual(len(differing), 1, differing)
        self.assertEqual(centred[differing[0]], mtef_multiline.ALIGN_CENTRE)
        self.assertEqual(relation[differing[0]], mtef_multiline.ALIGN_RELATION)


if __name__ == "__main__":
    unittest.main()
