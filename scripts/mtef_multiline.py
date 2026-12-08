"""MTEF 5 writer for multi-row equations that align on their relation signs.

One native ``PILE`` with ``align_a = 4`` (relation) and one ``LINE`` per row. Each row is
parsed by the same verified TeX subset the single-row writer uses, so a row may carry a
fraction, a radical, scripts, an n-ary operator or ``\\lim`` -- the multi-row structure is
the only thing added here.

The row split is TeX-shaped on purpose: ``\\\\`` separates rows, a surrounding
``\\begin{aligned}``/``\\begin{split}`` is accepted and stripped, and ``&`` is dropped
because relation alignment anchors on the relation glyph itself, not on the alignment
marker. Environments whose meaning is not "align on the relation" -- ``gathered`` (a
centred stack), ``alignat`` (several alignment points), ``array``/``matrix`` (a real
grid) -- are refused rather than approximated, since guessing would produce a document
that looks almost right.
"""
from __future__ import annotations

import re
from typing import Sequence

import mtef_nodes
from mtef_nodes import MtefUnsupported

ALIGN_RELATION = 4
ALIGN_TOP = 1
RELATIONS = "=<>"

#: environments whose body is a list of rows aligned on the relation sign
ROW_ENVIRONMENTS = ("aligned", "split")
#: environments that look similar but mean something else
REFUSED_ENVIRONMENTS = {
    "gathered": "a centred stack, not relation alignment",
    "alignat": "several alignment points, which one PILE cannot hold",
    "array": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "matrix": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "pmatrix": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "bmatrix": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "cases": "a left-braced grid; MathType saves it as MATRIX, not PILE",
}

_WRAPPER = re.compile(r"^\\begin\{([a-zA-Z*]+)\}(.*)\\end\{\1\}$", re.S)


def _strip_wrapper(source: str) -> str:
    match = _WRAPPER.match(source.strip())
    if not match:
        return source.strip()
    name = match.group(1)
    if name in REFUSED_ENVIRONMENTS:
        raise MtefUnsupported(
            f"\\begin{{{name}}} is {REFUSED_ENVIRONMENTS[name]}; multi-row writing only covers "
            "relation alignment, so this equation stays on the placeholder/desktop path")
    if name not in ROW_ENVIRONMENTS:
        raise MtefUnsupported(f"\\begin{{{name}}} is not a row-aligned environment")
    body = match.group(2)
    if re.search(r"\\begin\{", body):
        raise MtefUnsupported("nested environments inside a row-aligned block are not supported")
    return body


def _split_on_row_breaks(text: str) -> list[str]:
    """Split on ``\\\\`` at brace depth 0, so a row may contain groups freely."""
    rows: list[str] = []
    current: list[str] = []
    depth = 0
    index = 0
    while index < len(text):
        ch = text[index]
        if ch == "\\":
            nxt = text[index + 1] if index + 1 < len(text) else ""
            if nxt == "\\" and depth == 0:
                rows.append("".join(current))
                current = []
                index += 2
                continue
            current.append(ch)
            if nxt:
                current.append(nxt)
                index += 2
                continue
            index += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise MtefUnsupported("unbalanced '}' in multi-row TeX")
        current.append(ch)
        index += 1
    if depth:
        raise MtefUnsupported("unbalanced '{' in multi-row TeX")
    rows.append("".join(current))
    return rows


def split_rows(source: str) -> list[str]:
    """Rows of a multi-row equation, with the alignment markers already removed."""
    if not isinstance(source, str) or not source.strip():
        raise MtefUnsupported("multi-row TeX must be a non-empty string")
    body = _strip_wrapper(source)
    raw_rows = _split_on_row_breaks(body)
    rows: list[str] = []
    for position, raw in enumerate(raw_rows, start=1):
        cells = [cell.strip() for cell in raw.split("&")]
        if len(cells) > 2:
            raise MtefUnsupported(
                f"row {position} has {len(cells) - 1} alignment markers; one PILE holds a single "
                "alignment point, so a row with several '&' cannot be expressed")
        row = "".join(cells).strip()
        if not row:
            # A trailing \\ leaves one empty tail; anything else is a real gap in the block.
            if position == len(raw_rows):
                continue
            raise MtefUnsupported(f"row {position} of the multi-row block is empty")
        rows.append(row)
    if len(rows) < 2:
        raise MtefUnsupported(
            "a multi-row block needs at least two rows; a single row belongs to the single-row writer")
    if not any(ch in RELATIONS for row in rows for ch in row):
        raise MtefUnsupported(
            "no relation sign (=, <, >) in any row, so there is nothing to align on")
    return rows


def build_multiline_mtef(source: str, full_size_pt: float = 10.5) -> bytes:
    """Return MTEF 5 bytes for a relation-aligned multi-row equation."""
    rows = split_rows(source)
    lines = []
    for position, row in enumerate(rows, start=1):
        try:
            nodes = mtef_nodes.parse_tex(row)
        except MtefUnsupported as exc:
            raise MtefUnsupported(f"row {position} ({row}) is outside the writer surface: {exc}") from exc
        lines.append(mtef_nodes.line(mtef_nodes.add_full_markers(nodes)))
    body = mtef_nodes.emit(mtef_nodes.pile(ALIGN_RELATION, ALIGN_TOP, lines))
    return mtef_nodes.wrap_mtef(body, full_size_pt)


def row_texts(source: str) -> Sequence[str]:
    """The rows as they will be laid out, for evidence and for the readback comparison."""
    return tuple(split_rows(source))