"""Build the replacement beside the original, verify it, and only then remove the original.

Why beside: editing a MathType object in place has no undo at the file level. The acceptance
experiment on 2026-12-08 pressed one stray key inside the editor and overwrote the object with a
character; only closing Word without saving brought the file back. Building the replacement next
to the original keeps the original bytes untouched until the new object has passed a structural
readback, and the removal itself is an XML edit rather than a session inside the equation.

The three steps this module owns:

1. ``mark_after`` puts a render marker in the run right after the object, cloning that run's
   properties so the new object inherits the size and baseline of the one it replaces.
2. The ordinary render route turns the marker into a real ``Equation.DSMT4`` object from TeX.
3. ``verdict`` reads the saved object back. Only a pass there lets the caller call
   ``remove_object``.
"""

from __future__ import annotations

import mtef_read

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"

MARKER = "{{MATH:beside_%d}}"


def marker_text(index: int) -> str:
    """The marker for the object at ``index``; unique per target and never in ordinary text."""
    return MARKER % index


def _elements(node, namespace, local):
    return [n for n in node.childNodes
            if n.nodeType == n.ELEMENT_NODE and n.namespaceURI == namespace and n.localName == local]


def _run_properties(run):
    props = _elements(run, W, "rPr")
    return props[0] if props else None


def mark_after(doc, node, text):
    """Insert a marker run immediately after the run that holds ``node`` and return it.

    The run properties are cloned so the object Word builds in the marker's place inherits the
    formatting of the equation being replaced - size, font and language all come from there.
    ``w:position`` is dropped: it was the old object's own baseline offset, and a fresh object
    computed its own.
    """
    run = node.parentNode
    if run is None or not (run.namespaceURI == W and run.localName == "r"):
        raise ValueError("Beside placement requires an inline object inside a Word run.")
    if _elements(run, W, "t"):
        raise ValueError("The target run also holds text; isolate the object's run first.")
    fresh = doc.createElementNS(W, run.prefix + ":r")
    props = _run_properties(run)
    if props is not None:
        clone = props.cloneNode(True)
        for position in _elements(clone, W, "position"):
            clone.removeChild(position)
        fresh.appendChild(clone)
    text_node = doc.createElementNS(W, run.prefix + ":t")
    text_node.setAttributeNS(XML_NS, "xml:space", "preserve")
    text_node.appendChild(doc.createTextNode(text))
    fresh.appendChild(text_node)
    run.parentNode.insertBefore(fresh, run.nextSibling)
    return fresh


def remove_object(doc, node):
    """Remove one object, and the inline run with it when the run held nothing else."""
    run = node.parentNode
    if run is None:
        raise ValueError("Object has no run to remove it from.")
    run.removeChild(node)
    leftovers = [n for n in run.childNodes
                 if n.nodeType == n.ELEMENT_NODE and not (n.namespaceURI == W and n.localName == "rPr")]
    text = "".join(n.data for n in run.childNodes if n.nodeType == n.TEXT_NODE).strip()
    if not leftovers and not text:
        run.parentNode.removeChild(run)


def orphan_parts(document_xml: str, owners: dict, data: dict, names,
                 owner_part: str = "word/document.xml") -> dict:
    """Relationships and package parts that only the removed objects referenced.

    Removing the ``w:object`` leaves its OLE part and preview behind: nothing in the document
    points at them any more, but the relationship still does, so Word keeps a copy of every
    equation the edit replaced. Both go together - dropping the part alone would leave a
    relationship pointing at a missing file, which is what actually breaks a package.

    A part is dropped only when exactly one relationship points at it and that relationship's id
    no longer appears in the document. A preview shared with another object, or a part some other
    part also references, is left alone: breaking a live object costs more than the kilobytes.
    """
    relationships, parts = [], []
    for name in names:
        if not name or name not in data:
            continue
        references = owners.get(name) or []
        if len(references) != 1:
            continue
        owner, rel_id, _uses = references[0]
        if owner != owner_part or '"' + rel_id + '"' in document_xml:
            continue
        relationships.append(rel_id)
        parts.append(name)
    return {"relationships": relationships, "parts": parts}


def describe(payload: bytes) -> dict:
    """What the saved object says about itself; raises ``mtef_read.MtefError`` if it will not parse."""
    info = mtef_read.read(payload)
    templates = [entry["selector"] for entry in info["records"]
                 if entry["name"] == "TMPL" and "selector" in entry]
    return {"records": len(info["records"]),
            "charts": sum(1 for entry in info["records"] if entry["name"] == "CHAR"),
            "templates": templates,
            "embellishments": sum(1 for entry in info["records"] if entry["name"] == "EMBELL"),
            "matrices": sum(1 for entry in info["records"] if entry["name"] == "MATRIX"),
            "piles": [(entry.get("align_a"), entry.get("align_b")) for entry in info["records"]
                      if entry["name"] == "PILE"],
            "tex": info["tex"],
            "untranslated": info["untranslated"],
            "replacement_chars": info["replacement_chars"]}


def normalise(tex: str) -> str:
    """TeX as MathType stores it in its own annotation, compared without incidental whitespace."""
    return "".join((tex or "").split()).replace("\\$", "").strip("$")


def verdict(payload: bytes, tex: str, expected_size: float | None = None,
            actual_size: float | None = None) -> dict:
    """Decide whether the beside object may take the place of the original.

    A blocking check is something the caller can rely on absolutely: the stream parses, MathType
    kept no untranslated command as red text, drew no replacement diamond, and the object is not
    empty. The TeX annotation and the full-size comparison are recorded but do not block, because
    MathType is free to rewrite a command into an equivalent form, and a size difference is a
    layout question rather than a broken equation.
    """
    checks = []

    def record(name, ok, detail=None, blocking=True):
        checks.append({"check": name, "ok": bool(ok), "blocking": blocking, "detail": detail})

    try:
        info = describe(payload)
    except mtef_read.MtefError as exc:
        record("mtef_parses", False, str(exc))
        return {"ok": False, "checks": checks, "warnings": [], "info": None}

    record("mtef_parses", True, f"{info['records']} records, {info['charts']} characters")
    record("no_untranslated_tex", not info["untranslated"],
           None if not info["untranslated"] else f"kept as red text: {info['untranslated']!r}")
    record("no_replacement_glyph", info["replacement_chars"] == 0,
           None if not info["replacement_chars"] else f"{info['replacement_chars']} diamond(s)")
    record("not_empty", info["charts"] > 0, f"{info['charts']} characters")

    warnings = []
    if info["tex"] is None:
        warnings.append("The saved object carries no TeX annotation; structure and glyphs are what "
                        "was checked.")
    elif normalise(info["tex"]) != normalise(tex):
        warnings.append(f"MathType rewrote the TeX: asked for {tex!r}, object says {info['tex']!r}.")
    if expected_size is not None and actual_size is not None:
        gap = abs(actual_size - expected_size)
        if gap > 0.6:
            warnings.append(f"Full size {actual_size} pt differs from the original {expected_size} pt "
                            f"by {gap:.2f} pt.")

    return {"ok": all(check["ok"] for check in checks if check["blocking"]),
            "checks": checks, "warnings": warnings, "info": info}