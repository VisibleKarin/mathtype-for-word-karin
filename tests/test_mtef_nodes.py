from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mtef_nodes
import mtef_read


class WriterBytesTest(unittest.TestCase):
    """Byte layouts pinned to what MathType 7.8.2.441 wrote itself."""

    def test_fraction_prefix(self):
        payload = mtef_nodes.build_equation_mtef(r"\frac{a}{b}")
        self.assertTrue(payload.startswith(bytes.fromhex("0501000708") + b"DSMT7\x00"))
        body = payload[len(mtef_nodes.mtef_prefix()):]
        self.assertTrue(body.startswith(bytes.fromhex("0100") + bytes.fromhex("03000b00")))
        self.assertTrue(body.endswith(b"\x00"))

    def test_root_variation_marks_the_index(self):
        plain = mtef_nodes.build_equation_mtef(r"\sqrt{x}")
        rooted = mtef_nodes.build_equation_mtef(r"\sqrt[3]{x}")
        self.assertIn(bytes.fromhex("03000a00"), plain)
        self.assertIn(bytes.fromhex("03000a01"), rooted)

    def test_nary_variation_bytes(self):
        summed = mtef_nodes.build_equation_mtef(r"\sum_{i=1}^{n} i")
        integrated = mtef_nodes.build_equation_mtef(r"\int_0^1 x dx")
        self.assertIn(bytes.fromhex("03001070"), summed)
        self.assertIn(bytes.fromhex("03000f31"), integrated)

    def test_empty_slot_is_self_terminated(self):
        body = mtef_nodes.build_equation_mtef(r"\sqrt{x}")[len(mtef_nodes.mtef_prefix()):]
        self.assertIn(bytes.fromhex("0101"), body)

    def test_function_names_are_upright(self):
        records = mtef_read.read(mtef_nodes.build_equation_mtef(r"\sin x"))["records"]
        chars = [r for r in records if r["name"] == "CHAR"]
        self.assertEqual((chars[0]["typeface"], chars[0]["options"]), (130, 2))
        self.assertEqual((chars[1]["typeface"], chars[1]["options"]), (130, 0))
        self.assertEqual(chars[-1]["typeface"], 131)

    def test_minus_is_the_mathematical_sign(self):
        records = mtef_read.read(mtef_nodes.build_equation_mtef(r"y=a-b"))["records"]
        operator_codes = [r["code"] for r in records if r["name"] == "CHAR" and r["typeface"] == 134]
        self.assertIn(0x2212, operator_codes)
        self.assertNotIn(0x2D, operator_codes)


class WriterAccentTest(unittest.TestCase):
    """EMBELL layout and type codes, both read off objects MathType wrote itself."""

    def test_hat_layout_matches_the_harvested_object(self):
        # MathType wrote: CHAR(0x02, options 0x01, typeface 0x83, code 0x0078), then the
        # three-byte EMBELL record 0x06 0x00 0x09, then the END that closes the CHAR.
        body = mtef_nodes.build_equation_mtef(r"\hat{x}")[len(mtef_nodes.mtef_prefix()):]
        self.assertTrue(body.startswith(bytes.fromhex("0100")))
        self.assertIn(bytes.fromhex("0201837800060009"), body)
        self.assertTrue(body.endswith(bytes.fromhex("060009000000")))

    def test_embellishment_turns_the_char_into_a_container(self):
        records = mtef_read.read(mtef_nodes.build_equation_mtef(r"\vec{v}"))["records"]
        char = [r for r in records if r["name"] == "CHAR"][0]
        embell = [r for r in records if r["name"] == "EMBELL"][0]
        self.assertEqual(char["options"], 1)
        self.assertEqual((embell["embell_option"], embell["depth"]), (0x0B, 3))
        self.assertEqual(char["depth"] + 1, embell["depth"])

    def test_type_codes(self):
        expected = {
            "dot": 0x02, "ddot": 0x03, "tilde": 0x08, "hat": 0x09,
            "vec": 0x0B, "bar": 0x11, "breve": 0x14,
        }
        self.assertEqual(mtef_nodes.ACCENT_CODES, expected)
        for name, code in expected.items():
            records = mtef_read.read(mtef_nodes.build_equation_mtef(rf"\{name}{{x}}"))["records"]
            types = [r["embell_option"] for r in records if r["name"] == "EMBELL"]
            self.assertEqual(types, [code], name)

    def test_accent_keeps_its_scripts(self):
        records = mtef_read.read(mtef_nodes.build_equation_mtef(r"\hat{x}^2"))["records"]
        order = [r["name"] for r in records
                 if r["name"] in ("CHAR", "EMBELL", "TMPL")
                 and (r["depth"] == 2 or r["name"] == "EMBELL")]
        self.assertEqual(order, ["CHAR", "EMBELL", "TMPL"])

    def test_accent_wider_than_one_character_is_refused(self):
        for tex in (r"\hat{xy}", r"\vec{F x}", r"\bar{\alpha\beta}"):
            with self.assertRaises(mtef_nodes.MtefUnsupported) as caught:
                mtef_nodes.build_equation_mtef(tex)
            self.assertIn("single", str(caught.exception).lower())

    def test_accents_mathType_stores_elsewhere_are_still_refused(self):
        for tex in (r"\acute{x}", r"\grave{x}", r"\check{x}", r"\overline{x}", r"\underline{x}"):
            with self.assertRaises(mtef_nodes.MtefUnsupported) as caught:
                mtef_nodes.build_equation_mtef(tex)
            self.assertIn("EMBELL", str(caught.exception))


class WriterStyleTest(unittest.TestCase):
    """Explicit bold/italic bindings must survive independently of user role settings."""

    def test_bold_is_bound_to_an_explicit_upright_style_without_a_slot(self):
        body = mtef_nodes.build_equation_mtef(r"\mathbf{x}")[len(mtef_nodes.mtef_prefix()):]
        self.assertIn(bytes.fromhex("02007f7800"), body)
        char = [r for r in mtef_read.read(mtef_nodes.build_equation_mtef(r"\mathbf{x}"))["records"]
                if r["name"] == "CHAR"][0]
        self.assertEqual((char["typeface"], char["options"]), (127, 0))
        self.assertEqual(mtef_read.glyph_styles(mtef_read.read(
            mtef_nodes.build_equation_mtef(r"\mathbf{x}"))["records"]), [("Times New Roman", 1)])

    def test_roman_is_typeface_129(self):
        char = [r for r in mtef_read.read(mtef_nodes.build_equation_mtef(r"\mathrm{d}"))["records"]
                if r["name"] == "CHAR"][0]
        self.assertEqual((char["typeface"], char["code"]), (129, 100))

    def test_bm_matches_boldsymbol_byte_for_byte(self):
        # \bm is not translated by Toggle TeX, but it means the same bold italic form, and that
        # form is measured from \boldsymbol.
        self.assertEqual(mtef_nodes.build_equation_mtef(r"\bm{x}=1"),
                         mtef_nodes.build_equation_mtef(r"\boldsymbol{x}=1"))
        self.assertNotEqual(mtef_nodes.build_equation_mtef(r"\bm{x}"),
                            mtef_nodes.build_equation_mtef(r"\mathbf{x}"))

    def test_bold_greek_keeps_the_code_and_drops_the_slot(self):
        char = [r for r in mtef_read.read(mtef_nodes.build_equation_mtef(r"\bm{\alpha}"))["records"]
                if r["name"] == "CHAR"][0]
        self.assertEqual((char["typeface"], char["code"], char["options"]), (126, 0x03B1, 0))
        self.assertNotIn("slot", char)

    def test_bold_survives_under_an_accent(self):
        # The explicit upright-bold base retains its original accent structure.
        body = mtef_nodes.build_equation_mtef(r"\mathbf{\hat{x}}")[len(mtef_nodes.mtef_prefix()):]
        self.assertIn(bytes.fromhex("02017f7800060009"), body)

    def test_bold_leaves_operators_alone(self):
        records = mtef_read.read(mtef_nodes.build_equation_mtef(r"\mathbf{x+1}"))["records"]
        faces = [(r["typeface"], r["code"]) for r in records if r["name"] == "CHAR"]
        self.assertEqual(faces, [(127, 120), (134, 43), (127, 49)])

    def test_mixed_weight_and_slant_and_font_family_are_explicit(self):
        records = mtef_read.read(mtef_nodes.build_equation_mtef(
            r"\mathbf{x}+\bm{y}", style_font="Arial"))["records"]
        self.assertEqual(mtef_read.glyph_styles(records), [("Arial", 1), None, ("Arial", 3)])

    def test_bold_math_does_not_italicize_numbers_or_upper_greek(self):
        records = mtef_read.read(mtef_nodes.build_equation_mtef(r"\bm{\alpha\Delta1}"))["records"]
        self.assertEqual(mtef_read.glyph_styles(records),
                         [("Times New Roman", 3), ("Times New Roman", 1), ("Times New Roman", 1)])

    def test_unverified_bold_math_operator_and_font_names_are_refused(self):
        for tex in (r"\bm{+}", r"\boldsymbol{x+y}"):
            with self.assertRaises(mtef_nodes.MtefUnsupported):
                mtef_nodes.build_equation_mtef(tex)
        for font in ("", "宋体", "Times\0New Roman"):
            with self.assertRaises(mtef_nodes.MtefUnsupported):
                mtef_nodes.build_equation_mtef(r"\bm{x}", style_font=font)

    def test_bold_around_a_template_is_refused(self):
        with self.assertRaises(mtef_nodes.MtefUnsupported) as caught:
            mtef_nodes.build_equation_mtef(r"\bm{\frac{a}{b}}")
        self.assertIn("template", str(caught.exception))

    def test_unmeasured_style_combinations_are_refused(self):
        for tex in (r"\mathrm{\alpha}", r"\mathrm{+}"):
            with self.assertRaises(mtef_nodes.MtefUnsupported):
                mtef_nodes.build_equation_mtef(tex)


class WriterRefusalTest(unittest.TestCase):

    def test_nary_needs_both_limits(self):
        with self.assertRaises(mtef_nodes.MtefUnsupported):
            mtef_nodes.build_equation_mtef(r"\sum_{i=1} i")

    def test_scripts_need_a_single_character_base(self):
        with self.assertRaises(mtef_nodes.MtefUnsupported):
            mtef_nodes.build_equation_mtef(r"\sin^2 x")

    def test_multi_row_is_out_of_scope(self):
        with self.assertRaises(mtef_nodes.MtefUnsupported):
            mtef_nodes.build_equation_mtef("x=1\\\\=2")

    def test_unknown_character_is_refused(self):
        with self.assertRaises(mtef_nodes.MtefUnsupported):
            mtef_nodes.build_equation_mtef("y=\u2202x")

    def test_invalid_size_is_refused(self):
        for size in (0, 128, "10.5", True):
            with self.assertRaises(mtef_nodes.MtefUnsupported):
                mtef_nodes.wrap_mtef(b"\x01\x01", size)


class ReadbackTest(unittest.TestCase):

    def test_same_character_and_typeface_with_wrong_slant_is_rejected(self):
        good = mtef_nodes.build_equation_mtef(r"\bm{x}")
        bad = bytearray(good)
        definition = next(r for r in mtef_read.read(good)["records"]
                          if r["name"] == "FONT_STYLE_DEF" and r["style_bits"] == 3)
        bad[definition["offset"] + 2] = 1
        self.assertFalse(mtef_read.compare(good, bytes(bad))["same"])

    def test_same_character_and_typeface_with_wrong_font_is_rejected(self):
        good = mtef_nodes.build_equation_mtef(r"\bm{x}", style_font="Arial")
        bad = mtef_nodes.build_equation_mtef(r"\bm{x}", style_font="Times New Roman")
        self.assertFalse(mtef_read.compare(good, bad)["same"])

    def test_equivalent_explicit_definition_numbers_can_change_on_save(self):
        good = mtef_nodes.build_equation_mtef(r"\bm{x}")
        parsed = mtef_read.read(good)["records"]
        extra = next(r["offset"] for r in parsed if r["name"] == "EQN_PREFS")
        other = good[:extra] + bytes([8, 1, 3]) + good[extra:]
        glyph = next(r for r in mtef_read.read(other)["records"] if r["name"] == "CHAR")
        other = other[:glyph["offset"] + 2] + bytes([125]) + other[glyph["offset"] + 3:]
        self.assertTrue(mtef_read.compare(good, other)["same"])

    def test_walker_round_trips_our_own_bytes(self):
        payload = mtef_nodes.build_equation_mtef(r"\theta=\frac{\pi}{4}")
        walked = mtef_read.read(payload)
        self.assertEqual(walked["application_key"], "DSMT7")
        self.assertEqual(mtef_read.skeleton(walked["records"])[0], ("LINE",))

    def test_identical_payloads_compare_equal(self):
        payload = mtef_nodes.build_equation_mtef(r"x_1^2+y_1^2")
        diff = mtef_read.compare(payload, payload)
        self.assertTrue(diff["same"])
        self.assertIsNone(diff["normalized"])

    def test_missing_effective_script_size_is_rejected(self):
        with_separator = mtef_nodes.build_equation_mtef(r"\sum_{i=1}^{n} i")
        without = bytearray(with_separator)
        # the body LINE ends, then SUB, then the lower-limit LINE
        marker = without.index(bytes.fromhex("00") + b"\x0b" + bytes.fromhex("0100"))
        del without[marker + 1]
        diff = mtef_read.compare(with_separator, bytes(without))
        self.assertFalse(diff["same"])
        self.assertIsNotNone(diff["first_difference"])

    def test_only_redundant_size_records_are_normalized(self):
        # The SUB before this empty root-index slot affects no glyph. MathType
        # can omit it; unlike the lower-limit SUB above it changes no content.
        raw = mtef_nodes.line([mtef_nodes.radical([mtef_nodes.char("x")])])
        with_separator = mtef_nodes.wrap_mtef(mtef_nodes.emit(raw))
        records = mtef_read.read(with_separator)["records"]
        offset = next(r["offset"] for r in records if r["name"] == "SUB")
        without = with_separator[:offset] + with_separator[offset + 1:]
        diff = mtef_read.compare(with_separator, without)
        self.assertTrue(diff["same"])
        self.assertEqual(diff["normalized"], "redundant size records")

    def test_explicit_size_delta_is_part_of_readback(self):
        plain = mtef_nodes.build_equation_mtef("x")
        offset = next(r["offset"] for r in mtef_read.read(plain)["records"] if r["name"] == "CHAR")
        same = plain[:offset] + bytes([9, 0, 128]) + plain[offset:]
        changed = plain[:offset] + bytes([9, 0, 129]) + plain[offset:]
        self.assertTrue(mtef_read.compare(plain, same)["same"])
        self.assertFalse(mtef_read.compare(plain, changed)["same"])

    def test_real_difference_is_reported(self):
        left = mtef_nodes.build_equation_mtef(r"\frac{a}{b}")
        right = mtef_nodes.build_equation_mtef(r"\frac{a}{c}")
        diff = mtef_read.compare(left, right)
        self.assertFalse(diff["same"])
        self.assertIsNotNone(diff["first_difference"])


if __name__ == "__main__":
    unittest.main()
