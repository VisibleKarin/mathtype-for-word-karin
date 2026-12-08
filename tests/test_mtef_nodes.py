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


class WriterRefusalTest(unittest.TestCase):

    def test_accents_are_refused(self):
        for tex in (r"\hat{x}", r"\bar{y}", r"\vec{v}"):
            with self.assertRaises(mtef_nodes.MtefUnsupported):
                mtef_nodes.build_equation_mtef(tex)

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

    def test_missing_slot_separator_is_normalized(self):
        with_separator = mtef_nodes.build_equation_mtef(r"\sum_{i=1}^{n} i")
        without = bytearray(with_separator)
        # the body LINE ends, then SUB, then the lower-limit LINE
        marker = without.index(bytes.fromhex("00") + b"\x0b" + bytes.fromhex("0100"))
        del without[marker + 1]
        diff = mtef_read.compare(with_separator, bytes(without))
        self.assertTrue(diff["same"])
        self.assertEqual(diff["normalized"], "slot-separators (SUB)")

    def test_real_difference_is_reported(self):
        left = mtef_nodes.build_equation_mtef(r"\frac{a}{b}")
        right = mtef_nodes.build_equation_mtef(r"\frac{a}{c}")
        diff = mtef_read.compare(left, right)
        self.assertFalse(diff["same"])
        self.assertIsNotNone(diff["first_difference"])


if __name__ == "__main__":
    unittest.main()