"""Expected logical sizes, independent of template serialization or glyph appearance."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mtef_nodes as nodes
import mtef_multiline as multiline
import mtef_read as reader


def glyph_sizes(payload):
    return [(chr(item[2]), item[3][1]) for item in reader.sized_skeleton(reader.read(payload)["records"])
            if item[0] == "CHAR"]


class SizeScopeTests(unittest.TestCase):
    def test_fraction_slots_restore_their_own_context(self):
        self.assertEqual(glyph_sizes(nodes.build_equation_mtef(r"\frac{x^2+a}{b_1+c}+z")),
            [("x", 0), ("2", 1), ("+", 0), ("a", 0), ("b", 0), ("1", 1),
             ("+", 0), ("c", 0), ("+", 0), ("z", 0)])

    def test_a_script_inside_a_script_uses_script_script_then_restores_script(self):
        self.assertEqual(glyph_sizes(nodes.build_equation_mtef(r"x^{a_1+b}+z")),
            [("x", 0), ("a", 1), ("1", 2), ("+", 1), ("b", 1), ("+", 0), ("z", 0)])

    def test_fraction_in_a_script_does_not_expand_its_contents_to_full(self):
        self.assertEqual(glyph_sizes(nodes.build_equation_mtef(r"x^{\frac{a_1+b}{c}+d}+z")),
            [("x", 0), ("a", 1), ("1", 2), ("+", 1), ("b", 1),
             ("c", 1), ("+", 1), ("d", 1), ("+", 0), ("z", 0)])

    def test_indexed_root_and_its_scripts_do_not_shrink_following_content(self):
        self.assertEqual(glyph_sizes(nodes.build_equation_mtef(r"\sqrt[3]{x^2+a}+z")),
            [("x", 0), ("2", 1), ("+", 0), ("a", 0), ("3", 1), ("+", 0), ("z", 0)])

    def test_next_row_restores_full_after_a_final_script(self):
        self.assertEqual(glyph_sizes(multiline.build_multiline_mtef(r"y=x_1 \\ =a+z")),
            [("y", 0), ("=", 0), ("x", 0), ("1", 1), ("=", 0), ("a", 0), ("+", 0), ("z", 0)])

    def test_next_row_restores_full_after_a_large_operator(self):
        self.assertEqual(glyph_sizes(multiline.build_multiline_mtef(r"S=\sum_{i=1}^{n}x \\ =z")),
            [("S", 0), ("=", 0), ("x", 0), ("i", 1), ("=", 1), ("1", 1),
             ("n", 1), ("∑", 3), ("=", 0), ("z", 0)])

    def test_nary_in_a_script_keeps_limits_small_and_uses_subsymbol(self):
        self.assertEqual(glyph_sizes(nodes.build_equation_mtef(r"x^{\sum_{i=1}^{n}a}+z")),
            [("x", 0), ("a", 1), ("i", 2), ("=", 2), ("1", 2), ("n", 2),
             ("∑", 4), ("+", 0), ("z", 0)])

    def test_centred_stack_has_the_same_scope_rule(self):
        self.assertEqual(glyph_sizes(multiline.build_multiline_mtef(r"\begin{gathered}x_1\\y\end{gathered}")),
            [("x", 0), ("1", 1), ("y", 0)])

    def test_empty_root_index_does_not_shrink_the_next_row(self):
        self.assertEqual(glyph_sizes(multiline.build_multiline_mtef(r"y=\sqrt{x} \\ =z")),
            [("y", 0), ("=", 0), ("x", 0), ("=", 0), ("z", 0)])

    def test_limit_condition_restores_the_enclosing_script(self):
        self.assertEqual(glyph_sizes(nodes.build_equation_mtef(r"x^{\lim_{t\to0}a+b}+z")),
            [("x", 0), ("l", 1), ("i", 1), ("m", 1), ("t", 2), ("→", 2), ("0", 2),
             ("a", 1), ("+", 1), ("b", 1), ("+", 0), ("z", 0)])


if __name__ == "__main__":
    unittest.main()
