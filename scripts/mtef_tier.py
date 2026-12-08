"""Which composition tier a piece of TeX lands in, decided statically.

Three tiers, and the boundary is the writer's own surface rather than what a render
reports afterwards:

``A``  the single-row writer accepts it;
``B``  only the multi-row writer accepts it (rows separated by ``\\\\``);
``C``  no byte writer accepts it — the construct is refused with a reason, so the caller
       tells the user and hands the object to a supervised MathType session.

The classification is a dry run of the two writers, so it cannot drift from what they
actually do: success *is* the answer, and the refusal message is the reason. That is why
it needs no MathType, no Word and no document.
"""
from __future__ import annotations

import re

import mtef_multiline
import mtef_nodes
from mtef_nodes import MtefUnsupported

TIER_SINGLE = "A"
TIER_MULTI = "B"
TIER_DESKTOP = "C"

#: constructs no byte route writes, with the hand work that replaces it
DESKTOP_REASONS = {
    "accent": {
        "why": "MathType stores \\acute, \\grave, \\check, \\overline and \\underline with no EMBELL "
               "record at all, so the byte layout for them is still unknown; \\hat, \\bar, \\vec, "
               "\\tilde, \\dot, \\ddot and \\breve are written natively now, and only their "
               "multi-character forms still land here",
        "work": "add the accent from MathType's accent palette, or put the accent over a single "
                "character in the source",
    },
    "matrix": {
        "why": "a matrix is a MATRIX record, a different structure from the PILE these writers emit; "
               "a mixed column spec cannot even be stored by MathType itself",
        "work": "build the grid from MathType's matrix templates; lay the columns out by hand if the "
                "source asks for per-column alignment",
    },
    "stack": {
        "why": "a centred multi-line stack is not relation alignment, so it is a structure these "
               "writers do not emit",
        "work": "use a multi-line template and centre the rows; they will not line up on a relation sign",
    },
    "multi-alignment": {
        "why": "one PILE holds a single alignment point, so a row with several '&' has no byte form",
        "work": "build the columns as a matrix and align by hand, or split the display into separate objects",
    },
    "single-row": {
        "why": "a block with fewer than two rows has no multi-row structure to write",
        "work": "nothing to do by hand: send a single row to the single-row writer instead",
    },
    "no-relation": {
        "why": "no row carries a relation sign, so there is nothing for relation alignment to anchor on",
        "work": "if the source really is a plain stack, wrap its rows in \\begin{gathered} — the "
            "multi-row writer emits that as a centred PILE",
    },
    "empty-row": {
        "why": "an empty row in the middle of the block has no LINE to become",
        "work": "drop the empty row in the source and the byte route can take the block",
    },
    "nested-environment": {
        "why": "one row cannot carry a nested environment; that is a grid inside a row",
        "work": "flatten the nested block in the source, or build it in MathType by hand",
    },
    "malformed": {
        "why": "the TeX is not balanced, so no structure can be built from it",
        "work": "fix the braces in the source first",
    },
    "other": {
        "why": "the construct is outside both writer surfaces",
        "work": "build it from MathType's palettes",
    },
}

#: refusals that are really a source-shape problem, cheaper to fix in TeX than on the desktop
SOURCE_SHAPE = {"empty-row", "no-relation", "nested-environment", "malformed", "single-row"}

STEPS_COMMON = (
    "Open the object: double-click it in Word, or insert one with Insert > Object > MathType 7.0 Equation.",
    "Close MathType, wait about 10 s, then count the embed texts in the document to confirm the object returned.",
    "Check the layout by eye. If Word shows an OLE wait dialog, never press Cancel.",
)

_PATTERNS = (
    ("accent", r"accent \\"),
    ("matrix", r"MATRIX|matrix grid"),
    ("stack", r"centred stack"),
    ("multi-alignment", r"alignment point"),
    ("nested-environment", r"nested environment"),
    ("empty-row", r" is empty|empty row"),
    ("no-relation", r"nothing to align"),
    ("single-row", r"at least two rows"),
    ("malformed", r"unbalanced"),
)


def _construct(message: str) -> str:
    for name, pattern in _PATTERNS:
        if re.search(pattern, message or ""):
            return name
    return "other"


def _looks_multirow(tex: str) -> bool:
    return "\\\\" in (tex or "") or bool(re.match(r"^\s*\\begin\{", tex or ""))


def _desktop(construct: str, source_shape: bool) -> dict:
    reason = DESKTOP_REASONS.get(construct, DESKTOP_REASONS["other"])
    work = reason["work"]
    steps = list(STEPS_COMMON)
    steps.insert(1, work[0].upper() + work[1:] + ".")
    return {"needed": not source_shape, "construct": construct, "why": reason["why"],
            "work": work, "steps": steps,
            "cheaper_fix": "fix the TeX shape in the source" if source_shape else None}


def classify(tex: str) -> dict:
    """What tier this TeX belongs to, and why when it is the desktop tier."""
    if not isinstance(tex, str) or not tex.strip():
        return {"ok": False, "error": "classify needs a non-empty TeX string"}
    single_error = None
    try:
        mtef_nodes.build_equation_mtef(tex, 10.5)
        return {"ok": True, "tier": TIER_SINGLE, "tex": tex,
                "detail": "the single-row writer accepts this TeX unchanged"}
    except MtefUnsupported as exc:
        single_error = exc

    if _looks_multirow(tex):
        try:
            align_a, rows = mtef_multiline.stack_rows(tex)
            mtef_multiline.build_multiline_mtef(tex, 10.5)
            return {"ok": True, "tier": TIER_MULTI, "tex": tex, "rows": rows,
                    "align": "centre" if align_a == mtef_multiline.ALIGN_CENTRE else "relation",
                    "detail": "the multi-row writer accepts this block as one PILE (%s)"
                              % ("centred stack" if align_a == mtef_multiline.ALIGN_CENTRE
                                 else "relation-aligned")}
        except MtefUnsupported as exc:
            construct = _construct(str(exc))
            if construct == "other":
                construct = _construct(str(single_error))
            reason = str(exc)
    else:
        construct = _construct(str(single_error))
        reason = str(single_error)

    return {"ok": True, "tier": TIER_DESKTOP, "tex": tex, "construct": construct,
            "reason": reason, "single_row_error": str(single_error),
            "desktop": _desktop(construct, construct in SOURCE_SHAPE),
            "detail": "no byte writer accepts this TeX; the caller reports the construct and hands the "
                      "object to a supervised MathType session"}


def refusal(tex: str, error, index=None) -> dict:
    """The payload a refusing writer returns, so the caller does not have to guess."""
    report = classify(tex)
    report.pop("ok", None)
    payload = {"ok": False, "error": str(error), "refused": report,
               "tier": report.get("tier"), "construct": report.get("construct"),
               "desktop": report.get("desktop")}
    if index is not None:
        payload["index"] = report["index"] = index
    return payload