"""Which composition tier a piece of TeX lands in, decided statically.

Three tiers, and the boundary is the writer's own surface rather than what a render
reports afterwards:

``A``  the single-row writer accepts it;
``B``  only the multi-row writer accepts it (rows separated by ``\\\\``);
``C``  neither byte writer accepts it. Established rendering and donor routes are
       unassessed, not ruled out. This is not a request for desktop automation.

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
TIER_UNSUPPORTED = "C"
TIER_DESKTOP = TIER_UNSUPPORTED  # Compatibility alias; C has never tested the other routes.

#: Native-writer limits and conditional source-review/manual-authoring hints.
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
        "why": "a plain stack without relations needs an explicit source layout; gathered is supported",
        "work": "use gathered only when it reproduces the source's centred rows; otherwise preserve a reviewed donor",
    },
    "multi-alignment": {
        "why": "this writer verifies one native alignment mark per row; multiple marks or tab stops are outside its surface",
        "work": "preserve the source layout with a reviewed MathType donor or user-performed manual editing",
    },
    "alignment-marker": {
        "why": "explicit alignment requires one top-level '&' between complete expressions in every row; "
               "mixed modes and marks inside scripts or template arguments are not verified",
        "work": "preserve the source alignment with a reviewed MathType donor or user-performed manual editing",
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
        "work": "review the empty row against the source; correct a transcription error, but preserve intentional spacing",
    },
    "nested-environment": {
        "why": "one row cannot carry a nested environment; that is a grid inside a row",
        "work": "preserve the nesting through a verified existing rendering route or a reviewed donor",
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

#: Inputs needing source review; their layout is not permission to rewrite the source.
SOURCE_SHAPE = {"empty-row", "no-relation", "nested-environment", "malformed", "single-row"}

def fallback_advice() -> dict:
    """Available options, not a claim that any translator accepts the requested TeX."""
    return {
        "status": "unassessed",
        "established_routes": ["render_mathtype_word_document", "replace_mathtype_equation_beside",
                               "replace_mathtype_equations"],
        "choose_by": "Use marker rendering for new/marked content, beside rendering for existing objects, "
                     "or donor replacement when a faithful reviewed MathType donor is available.",
        "validation_required": True,
        "verify": "Keep the source; verify saved content, structure, typography and layout. "
                  "Translator success alone does not establish fidelity.",
        "silent_only": True,
        "on_exhaustion": "Report the limitation or request a user-created MathType donor. "
                         "Visible UI automation is not authorized by a classification or diagnostic result.",
    }

_PATTERNS = (
    ("accent", r"accent \\"),
    ("matrix", r"MATRIX|matrix grid"),
    ("stack", r"centred stack"),
    ("multi-alignment", r"alignment point"),
    ("alignment-marker", r"alignment marker"),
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
    return {"needed": False, "status": "conditional", "construct": construct, "why": reason["why"],
            "work": reason["work"], "steps": [],
            "condition": "Only consider user-performed manual editing when the applicable silent routes "
                         "cannot preserve the source and no faithful donor is available; report the limitation first.",
            "cheaper_fix": "review TeX against the source; correct only transcription errors" if source_shape else None}


def classify(tex: str) -> dict:
    """Classify native-writer coverage only; never infer that other routes failed."""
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
            _, rows = mtef_multiline.stack_rows(tex)
            mtef_multiline.build_multiline_mtef(tex, 10.5)
            align = mtef_multiline.alignment_kind(tex)
            return {"ok": True, "tier": TIER_MULTI, "tex": tex, "rows": rows,
                    "align": align,
                    "detail": "the multi-row writer accepts this block as one PILE (%s)"
                              % {"centre": "centred stack", "marker": "explicit native alignment marks",
                                 "relation": "relation-aligned"}[align]}
        except MtefUnsupported as exc:
            construct = _construct(str(exc))
            if construct == "other":
                construct = _construct(str(single_error))
            reason = str(exc)
    else:
        construct = _construct(str(single_error))
        reason = str(single_error)

    return {"ok": True, "tier": TIER_UNSUPPORTED, "tex": tex, "construct": construct,
            "reason": reason, "single_row_error": str(single_error),
            "fallback": fallback_advice(),
            "desktop": _desktop(construct, construct in SOURCE_SHAPE),
            "detail": "Neither native writer accepts this TeX. Review applicable established routes or a "
                      "faithful donor and verify their output; their capability is not tested by this classification."}


def refusal(tex: str, error, index=None) -> dict:
    """The payload a refusing writer returns, so the caller does not have to guess."""
    report = classify(tex)
    report.pop("ok", None)
    payload = {"ok": False, "error": str(error), "refused": report,
               "tier": report.get("tier"), "construct": report.get("construct"),
               "fallback": report.get("fallback"),
               "desktop": report.get("desktop")}
    if index is not None:
        payload["index"] = report["index"] = index
    return payload
