"""MTEF 5 writer for multi-row equations with native alignment marks.

One native ``PILE`` and one ``LINE`` per row, with two PILE alignment values and
optional nonprinting marks at the requested positions:

- ``align_a = 4`` for ``aligned``/``split`` and bare rows: an explicit ``&`` becomes
  MathType's nonprinting alignment mark (CHAR, typeface 151, MTCode EF00); without
  markers, MathType aligns on a relation glyph.
- ``align_a = 2`` (centre) for ``gathered``: every row is centred, with no alignment point.

Each row is parsed by the same verified TeX subset the single-row writer uses, so a row may
carry a fraction, a radical, scripts, an n-ary operator or ``\\lim`` -- the multi-row
structure is the only thing added here.

The row split is TeX-shaped on purpose: ``\\\\`` separates rows, a surrounding
``\\begin{aligned}``/``\\begin{split}``/``\\begin{gathered}`` is accepted and stripped, and
one top-level ``&`` per row is preserved as a native mark. Environments whose meaning is neither shape --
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
    "alignat": "several alignment points, which this writer has not verified",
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


def _stack(source: str) -> tuple[int, list[str]]:
    """Validated source rows, retaining the positions of explicit alignment marks."""
    if not isinstance(source, str) or not source.strip():
        raise MtefUnsupported("multi-row TeX must be a non-empty string")
    name, body = _strip_wrapper(source)
    centred = name in CENTRED_ENVIRONMENTS
    raw_rows = _split_on_row_breaks(body)
    rows: list[str] = []
    for position, raw in enumerate(raw_rows, start=1):
        row = raw.strip()
        if not row:
            # A trailing \\ leaves one empty tail; anything else is a real gap in the block.
            if position == len(raw_rows):
                continue
            raise MtefUnsupported(f"row {position} of the multi-row block is empty")
        depth = 0
        index = 0
        markers = 0
        while index < len(row):
            ch = row[index]
            if ch == "\\":
                # An escaped ampersand is content, never an alignment point. Its
                # visible-glyph command is outside the single-row writer surface.
                if index + 1 < len(row) and row[index + 1] == "&":
                    raise MtefUnsupported(f"row {position}: escaped ampersand \\& is not supported")
                index += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif ch == "&":
                if depth:
                    raise MtefUnsupported(
                        f"row {position}: alignment marker inside a group or template is not supported")
                markers += 1
            index += 1
        if centred:
            if markers:
                raise MtefUnsupported(
                    f"row {position} carries an '&', but a gathered block holds one cell per row; "
                    "use \\begin{aligned} when a relation should line up")
        else:
            if markers > 1:
                raise MtefUnsupported(
                    f"row {position} has {markers} alignment markers; this writer supports a single "
                    "alignment point, so a row with several '&' cannot be expressed")
        if not row.replace("&", "").strip():
            raise MtefUnsupported(f"row {position} of the multi-row block is empty")
        rows.append(row)
    if len(rows) < 2:
        raise MtefUnsupported(
            "a multi-row block needs at least two rows; a single row belongs to the single-row writer")
    marked = any("&" in row for row in rows)
    if marked and not all("&" in row for row in rows):
        raise MtefUnsupported(
            "an explicit alignment marker requires exactly one '&' in every row; mixed explicit and "
            "automatic alignment is not supported")
    if not centred and not marked and not any(ch in RELATIONS for row in rows for ch in row):
        raise MtefUnsupported(
            "no relation sign (=, <, >) in any row, so there is nothing to align on; "
            "a block whose rows have no relation belongs in \\begin{gathered}")
    return (ALIGN_CENTRE if centred else ALIGN_RELATION), rows


def stack_rows(source: str) -> tuple[int, list[str]]:
    """PILE alignment and readable rows, with the nonprinting marks removed."""
    align_a, rows = _stack(source)
    readable = []
    for row in rows:
        cells = [cell.strip() for cell in row.split("&")]
        # Removing a mark must not turn \\alpha&x into the unrelated command \\alphax
        # in diagnostic evidence. The actual writer parses the original marked row.
        separator = " " if (len(cells) == 2 and re.search(r"\\[A-Za-z]+$", cells[0])
                            and cells[1][:1].isalpha()) else ""
        readable.append(separator.join(cells))
    return align_a, readable


def alignment_kind(source: str) -> str:
    """User-facing alignment evidence; explicit marks still use PILE align_a=4."""
    align_a, rows = _stack(source)
    if align_a == ALIGN_CENTRE:
        return "centre"
    return "marker" if any("&" in row for row in rows) else "relation"


def split_rows(source: str) -> list[str]:
    """Rows of a multi-row equation, without the alignment markers."""
    return stack_rows(source)[1]


def build_multiline_mtef(source: str, full_size_pt: float = 10.5, *,
                         style_font: str = mtef_nodes.DEFAULT_STYLE_FONT) -> bytes:
    """Return MTEF 5 bytes for a marked, relation-aligned or centred multi-row equation."""
    align_a, rows = _stack(source)
    lines = []
    for position, row in enumerate(rows, start=1):
        try:
            nodes = mtef_nodes.parse_tex(row, alignment_marks=True)
            if all(node == mtef_nodes.alignment_mark() for node in nodes):
                raise MtefUnsupported("empty row with only an alignment marker")
        except MtefUnsupported as exc:
            raise MtefUnsupported(f"row {position} ({row}) is outside the writer surface: {exc}") from exc
        lines.append(mtef_nodes.line(nodes))
    root = mtef_nodes.scope_sizes(mtef_nodes.pile(align_a, ALIGN_TOP, lines))
    return mtef_nodes.wrap_mtef(mtef_nodes.emit(root), full_size_pt,
                               style_font=style_font if mtef_nodes.uses_explicit_styles(root) else None)


def row_texts(source: str) -> Sequence[str]:
    """The rows as they will be laid out, for evidence and for the readback comparison."""
    return tuple(stack_rows(source)[1])
