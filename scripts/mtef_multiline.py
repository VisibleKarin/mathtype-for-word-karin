"""MTEF 5 writer for multi-row equations: relation-aligned blocks and centred stacks.

One native ``PILE`` and one ``LINE`` per row. Two alignments are written, and only one
byte differs between them:

- ``align_a = 4`` (relation) for ``aligned``/``split`` and bare rows: the relation glyphs
  line up, which is what makes an ``x = 1 + 2 + 3`` chain read as one derivation.
- ``align_a = 2`` (centre) for ``gathered``: every row is centred, with no alignment point.

Each row is parsed by the same verified TeX subset the single-row writer uses, so a row may
carry a fraction, a radical, scripts, an n-ary operator or ``\\lim`` -- the multi-row
structure is the only thing added here.

The row split is TeX-shaped on purpose: ``\\\\`` separates rows, a surrounding
``\\begin{aligned}``/``\\begin{split}``/``\\begin{gathered}`` is accepted and stripped, and
``&`` is dropped for relation alignment because that alignment anchors on the relation glyph
itself rather than on the marker. Environments whose meaning is neither shape --
``alignat`` (several alignment points), ``array``/``matrix`` (a real grid) -- are refused
rather than approximated, since guessing would produce a document that looks almost right.
"""
from __future__ import annotations

import re
from typing import Sequence

import mtef_nodes
from mtef_nodes import MtefUnsupported

ALIGN_RELATION = 4
ALIGN_CENTRE = 2
ALIGN_TOP = 1
RELATIONS = "=<>"

#: environments whose body is a list of rows aligned on the relation sign
RELATION_ENVIRONMENTS = ("aligned", "split")
#: environments whose body is a centred stack, with no alignment point at all
CENTRED_ENVIRONMENTS = ("gathered",)
ROW_ENVIRONMENTS = RELATION_ENVIRONMENTS + CENTRED_ENVIRONMENTS
#: environments that look similar but mean something else
REFUSED_ENVIRONMENTS = {
    "alignat": "several alignment points, which one PILE cannot hold",
    "array": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "matrix": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "pmatrix": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "bmatrix": "a matrix grid; MathType saves it as MATRIX, not PILE",
    "cases": "a left-braced grid; MathType saves it as MATRIX, not PILE",
}

_WRAPPER = re.compile(r"^\\begin\{([a-zA-Z*]+)\}(.*)\\end\{\1\}$", re.S)


def _strip_wrapper(source: str) -> tuple[str, str]:
    """Return the environment name (empty when the block is bare rows) and its body."""
    match = _WRAPPER.match(source.strip())
    if not match:
        return "", source.strip()
    name = match.group(1)
    if name in REFUSED_ENVIRONMENTS:
        raise MtefUnsupported(
            f"\\begin{{{name}}} is {REFUSED_ENVIRONMENTS[name]}; multi-row writing covers relation "
            "alignment and centred stacks, so this equation stays on the placeholder/desktop path")
    if name not in ROW_ENVIRONMENTS:
        raise MtefUnsupported(f"\\begin{{{name}}} is not a multi-row environment")
    body = match.group(2)
    if re.search(r"\\begin\{", body):
        raise MtefUnsupported("nested environments inside a multi-row block are not supported")
    return name, body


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


def stack_rows(source: str) -> tuple[int, list[str]]:
    """The PILE alignment this block needs, and its rows with any markers already removed.

    Two shapes exist: ``aligned``/``split`` (and bare rows) align on the relation sign, so
    ``align_a = 4`` and at least one ``=``, ``<`` or ``>`` is required; ``gathered`` is a
    centred stack, so ``align_a = 2`` and there is nothing to align on. Both are one PILE --
    the alignment value is the only difference, which is why they share one writer.
    """
    if not isinstance(source, str) or not source.strip():
        raise MtefUnsupported("multi-row TeX must be a non-empty string")
    name, body = _strip_wrapper(source)
    centred = name in CENTRED_ENVIRONMENTS
    raw_rows = _split_on_row_breaks(body)
    rows: list[str] = []
    for position, raw in enumerate(raw_rows, start=1):
        if centred:
            if "&" in raw:
                raise MtefUnsupported(
                    f"row {position} carries an '&', but a gathered block holds one cell per row; "
                    "use \\begin{aligned} when a relation should line up")
            row = raw.strip()
        else:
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
    if not centred and not any(ch in RELATIONS for row in rows for ch in row):
        raise MtefUnsupported(
            "no relation sign (=, <, >) in any row, so there is nothing to align on; "
            "a block whose rows have no relation belongs in \\begin{gathered}")
    return (ALIGN_CENTRE if centred else ALIGN_RELATION), rows


def split_rows(source: str) -> list[str]:
    """Rows of a multi-row equation, without the alignment markers."""
    return stack_rows(source)[1]


def build_multiline_mtef(source: str, full_size_pt: float = 10.5) -> bytes:
    """Return MTEF 5 bytes for a multi-row equation: relation-aligned or centred."""
    align_a, rows = stack_rows(source)
    lines = []
    for position, row in enumerate(rows, start=1):
        try:
            nodes = mtef_nodes.parse_tex(row)
        except MtefUnsupported as exc:
            raise MtefUnsupported(f"row {position} ({row}) is outside the writer surface: {exc}") from exc
        lines.append(mtef_nodes.line(mtef_nodes.add_full_markers(nodes)))
    body = mtef_nodes.emit(mtef_nodes.pile(align_a, ALIGN_TOP, lines))
    return mtef_nodes.wrap_mtef(body, full_size_pt)


def row_texts(source: str) -> Sequence[str]:
    """The rows as they will be laid out, for evidence and for the readback comparison."""
    return tuple(stack_rows(source)[1])