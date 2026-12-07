"""Controlled MTEF 5 writer for simple relation-aligned calculation chains.

This module intentionally supports only the narrow structure verified against the
installed MathType SDK: one native PILE, one LINE per chain row, and plain ASCII
variables, digits, ``=``, ``+`` and ``-``. Templates (fractions, scripts, fences,
accents, matrices) and unsupported operators must remain on the TeX/array fallback
path rather than being encoded by hand.
"""
from __future__ import annotations

import struct
from typing import Iterable, Sequence

ALIGN_RELATION = 4
ALIGN_TOP = 1
TYPEFACE_VARIABLE = 131
TYPEFACE_NUMBER = 136
TYPEFACE_OPERATOR = 134
SUPPORTED_OPERATORS = "=+-"
SUPPORTED_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789" + SUPPORTED_OPERATORS)


def _size_dimension(size: float) -> bytes:
    digits = "0123456789.-"
    nibbles = [2] + [digits.index(ch) for ch in str(size)] + [15]
    if len(nibbles) % 2:
        nibbles.append(0)
    return bytes((nibbles[i] << 4) | nibbles[i + 1] for i in range(0, len(nibbles), 2))


def _char_record(ch: str) -> bytes:
    code = ord(ch)
    if ch.isalpha():
        return bytes([2, 0, TYPEFACE_VARIABLE]) + struct.pack("<H", code)
    if ch.isdigit():
        return bytes([2, 0, TYPEFACE_NUMBER]) + struct.pack("<H", code)
    return bytes([2, 4, TYPEFACE_OPERATOR]) + struct.pack("<H", code) + bytes([code])


def _line_record(text: str) -> bytes:
    body = b"".join(_char_record(ch) for ch in text if not ch.isspace())
    return bytes([1, 0]) + body + bytes([0])


def validate_chain_lines(lines: Sequence[str]) -> list[str]:
    if not isinstance(lines, list) or not lines:
        raise ValueError("native chain requires a non-empty list of line strings")
    normalized: list[str] = []
    for index, line in enumerate(lines):
        if not isinstance(line, str) or not line.strip():
            raise ValueError(f"native chain line #{index + 1} must be a non-empty string")
        clean = "".join(ch for ch in line if not ch.isspace())
        if any(ch not in SUPPORTED_CHARS for ch in clean):
            unsupported = sorted({ch for ch in clean if ch not in SUPPORTED_CHARS})
            raise ValueError(f"native chain does not support characters: {', '.join(unsupported)}")
        if "=" not in clean:
            raise ValueError(f"native chain line #{index + 1} must contain a relation '=' for native alignment")
        normalized.append(clean)
    return normalized


def build_chain_mtef(lines: Sequence[str], full_size_pt: float = 10.5) -> bytes:
    """Return MTEF 5 bytes for a relation-aligned simple calculation chain."""
    if isinstance(full_size_pt, bool) or not isinstance(full_size_pt, (int, float)):
        raise ValueError("full_size_pt must be a finite number between 1 and 127")
    if not 1 <= full_size_pt <= 127:
        raise ValueError("full_size_pt must be between 1 and 127")
    clean_lines = validate_chain_lines(lines)

    header = b"\x05\x01\x00\x07\x08DSMT7\x00\x00"
    preferences = b"\x12\x00\x01" + _size_dimension(float(full_size_pt)) + b"\x00\x00"
    pile = bytes([4, 0, ALIGN_RELATION, ALIGN_TOP]) + b"".join(_line_record(line) for line in clean_lines) + bytes([0])
    return header + preferences + pile + bytes([0])


def chain_mathml_rows(mathml: str) -> list[str]:
    """Extract normalized row text from MathML, rejecting matrices with multiple cells."""
    import xml.etree.ElementTree as ET

    root = ET.fromstring(mathml.encode("utf-8"))
    namespace = {"m": "http://www.w3.org/1998/Math/MathML"}
    rows: list[str] = []
    for row in root.findall(".//m:mtr", namespace):
        cells = row.findall("./m:mtd", namespace)
        if len(cells) != 1:
            raise ValueError("native chain MathML must have one inline cell per row, not an array/matrix cell")
        cell = cells[0]
        text = "".join(
            "".join(node.itertext())
            for node in cell.iter()
            if node.tag.split("}", 1)[-1] in {"mi", "mn", "mo", "mtext", "ms"}
        )
        rows.append("".join(text.split()))
    return rows
