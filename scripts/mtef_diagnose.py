"""Report-only structural diagnosis for saved MathType objects.

Nothing here writes, converts or repairs. It answers one question per object: did the
route that produced it keep the structure it was asked for? The caller chooses the
next channel from the answer, which is why this is a separate step instead of a gate
inside the renderer -- a stricter renderer would start refusing manifests it accepts
today.

Three verdicts, deliberately without a fourth:

``ok``           the object is readable and, when TeX was supplied, matches the
                 structure that TeX implies.
``degraded``     readable, but something the request needed is gone (a dropped
                 alignment, a matrix without column specification, a missing
                 template). Often the render still reported success.
``unreadable``   the record stream does not parse. Without a parse there is no
                 structural claim to make either way.

When no TeX is supplied only the intrinsic checks run and an object that trips none
of them is reported ``ok`` with ``tex_compared: false`` -- absence of a problem is
not proof of correctness, and the report says so instead of implying verification.
An object that does trip one is reported ``degraded`` with ``supply_tex``, because
which channel can still deliver it depends on what was asked for.

Matrices get a second comparison that does not need the writer: a matrix request
pins down its grid and column specification in the TeX itself, so the saved
``MATRIX`` record can be checked against both without building anything.
"""

from __future__ import annotations

import re

import mtef_nodes
import mtef_multiline
import mtef_read
import mtef_tier

ALIGN_RELATION = 4

#: MATRIX ``justification`` values, measured on MathType 7.8.2.441. The dialog offers one
#: radio group for the whole matrix ("列对齐方式"); changing it rewrites this byte and
#: leaves ``h_align`` at 1, so h_align is not the column alignment.
MATRIX_JUSTIFICATION = {0: "left", 1: "center", 2: "right", 3: "relation", 4: "decimal"}
#: column spec letters that the single justification value can express
MATRIX_SPEC_TO_JUSTIFICATION = {"l": 0, "c": 1, "r": 2}

OK = "ok"
DEGRADED = "degraded"
UNREADABLE = "unreadable"

KEEP = "keep"
NATIVE_MATH = "native_math"
NATIVE_MULTILINE = "native_multiline"
DESKTOP = "desktop"
REVIEW_ROUTES = "review_routes"
SUPPLY_TEX = "supply_tex"


def _saved_tokens(records):
    return mtef_read.skeleton(records)


def _intrinsic_flags(records):
    """Problems visible without knowing what was requested."""
    flags = []
    for entry in records:
        if entry.get("name") == "ANNOTATION(0)" or str(entry.get("name", "")).startswith("ANNOTATION("):
            flags.append({"code": "unknown-record", "detail": "a record tag outside the decoded set; "
                                                             "the object may carry structure this reader skips",
                          "tag": entry.get("tag")})
            break
    return flags


MATRIX_BLOCK = re.compile(
    r"\\begin\{(matrix|array|pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix)\}\s*(?:\{([a-zA-Z|]+)\})?\s*(.*?)\\end\{\1\}",
    re.S)


def _matrix_request(tex):
    """Grid and column specification a matrix-like TeX block asks for, if any."""
    match = MATRIX_BLOCK.search(tex or "")
    if not match:
        return None
    body = match.group(3)
    rows = re.split(r"\\\\", body)
    return {"rows": len(rows),
            "columns": max(len(row.split("&")) for row in rows),
            "spec": match.group(2),
            "environment": match.group(1)}


def _grid_flag(request, tokens):
    """A MATRIX keeps one column alignment for the whole block; a mixed spec cannot be stored."""
    saved = [token for token in tokens if token[0] == "MATRIX"]
    if not saved:
        return [{"code": "matrix-grid-missing",
                 "detail": f"the request is a {request['rows']}x{request['columns']} grid but the object "
                           f"holds no MATRIX record"}]
    flags = []
    rows, columns, justification = saved[0][1], saved[0][2], saved[0][3]
    if (rows, columns) != (request["rows"], request["columns"]):
        flags.append({"code": "matrix-grid-mismatch",
                      "detail": f"requested {request['rows']}x{request['columns']}, "
                                f"saved {rows}x{columns}"})
    spec = request["spec"]
    if spec and len(set(spec)) > 1:
        flags.append({"code": "matrix-column-alignment-unsupported",
                      "detail": ("the MTEF MATRIX record stores one justification for the whole block "
                                 f"({justification} = "
                                 f"{MATRIX_JUSTIFICATION.get(justification, 'unknown')}), and MathType's "
                                 "Change Matrix dialog exposes no per-column control, so a mixed spec "
                                 f"such as {spec!r} cannot be expressed; no channel restores it -- the "
                                 "desktop can only lay the block out by hand, it cannot store the "
                                 "spec either")})
    return flags


def _tex_check(tex, saved_records=None):
    """Build a comparison through either verified writer, without Office or conversion."""
    fonts = [style[0] for style in mtef_read.glyph_styles(saved_records or []) if style and style[1] & 1]
    font = fonts[0] if fonts else mtef_nodes.DEFAULT_STYLE_FONT
    errors = []
    for channel, builder in ((NATIVE_MATH, mtef_nodes.build_equation_mtef),
                             (NATIVE_MULTILINE, mtef_multiline.build_multiline_mtef)):
        try:
            expected = builder(tex, 10.5, style_font=font)
        except mtef_nodes.MtefUnsupported as exc:
            errors.append(f"{channel}: {exc}")
        else:
            return {"surface": True, "reason": None, "expected": expected, "channel": channel}
    return {"surface": False, "reason": "; ".join(errors), "expected": None, "channel": None}


def _pile_details(records):
    """Describe the outermost PILE and count only its direct row LINEs, not template slots."""
    for index, record in enumerate(records):
        if record["name"] != "PILE":
            continue
        depth = record["depth"]
        rows = 0
        for child in records[index + 1:]:
            if child["depth"] <= depth:
                break
            if child["depth"] == depth + 1 and child["name"] == "LINE":
                rows += 1
        return {"rows": rows, "align_a": record["align_a"], "align_b": record["align_b"]}
    return None


def _multiline_flags(expected_records, saved_records):
    requested, actual = _pile_details(expected_records), _pile_details(saved_records)
    flags = []
    if actual is None:
        flags.append({"code": "pile-missing", "detail": "the requested native multi-row PILE is missing"})
    else:
        if requested["rows"] != actual["rows"]:
            flags.append({"code": "pile-row-count-mismatch",
                          "detail": f"requested {requested['rows']} rows, saved {actual['rows']}"})
        if (requested["align_a"], requested["align_b"]) != (actual["align_a"], actual["align_b"]):
            flags.append({"code": "pile-alignment-mismatch",
                          "detail": f"requested PILE alignment {requested['align_a']}/{requested['align_b']}, "
                                    f"saved {actual['align_a']}/{actual['align_b']}"})
    return requested, actual, flags


def diagnose(saved: bytes, tex: str | None = None) -> dict:
    """Diagnose one saved Equation Native payload (already stripped of its OLE header)."""
    report = {"verdict": None, "flags": [], "tex_compared": False, "tex_surface": None,
              "suggested_channel": None, "reason": None}

    try:
        parsed = mtef_read.read(saved)
    except Exception as exc:  # a truncated or foreign stream is a finding, not a crash
        report.update(verdict=UNREADABLE, suggested_channel=REVIEW_ROUTES if tex else SUPPLY_TEX,
                      fallback=mtef_tier.fallback_advice(),
                      reason=f"record stream did not parse: {type(exc).__name__}: {exc}")
        return report

    records = parsed["records"]
    tokens = _saved_tokens(records)
    report["flags"] = _intrinsic_flags(records)
    report["records"] = len(tokens)
    if parsed.get("untranslated"):
        report["flags"].append({"code": "untranslated-command",
                                "detail": "MathType wrote an untranslated TeX command as literal red text",
                                "text": parsed["untranslated"]})
    if not tokens:
        report.update(verdict=DEGRADED, suggested_channel=REVIEW_ROUTES if tex else SUPPLY_TEX,
                      fallback=mtef_tier.fallback_advice(),
                      reason="the object holds no structural records")
        return report

    if tex is None:
        piles = [token for token in tokens if token[0] == "PILE"]
        if piles:
            report.setdefault("notes", []).append({
                "code": "pile-intent-unknown",
                "detail": "A PILE's centring or relation alignment is not inherently wrong; "
                          "supply reviewed expected TeX to verify rows, content and alignment."})
        matrix_tokens = [token for token in tokens if token[0] == "MATRIX"]
        if matrix_tokens:
            report.setdefault("notes", []).append({
                "code": "matrix-intent-unknown",
                "detail": ("a MATRIX record stores one justification for the whole block "
                           f"({matrix_tokens[0][3]} = "
                           f"{MATRIX_JUSTIFICATION.get(matrix_tokens[0][3], 'unknown')}); without the "
                           "requested TeX this report cannot tell whether a per-column specification "
                           "was asked for")})
        if report["flags"]:
            report.update(verdict=DEGRADED, suggested_channel=SUPPLY_TEX,
                          reason="intrinsic flags only; pass the manifest's TeX to learn which channel can "
                                 "still deliver this object")
        else:
            report.update(verdict=OK, suggested_channel=SUPPLY_TEX if piles else KEEP)
        return report

    check = _tex_check(tex, records)
    report["tex_surface"] = check["surface"]
    request = _matrix_request(tex)
    if request:
        # The writer cannot build a matrix, but a matrix request can still be checked
        # against the saved grid, which is the part TeX actually pins down.
        grid_flags = _grid_flag(request, tokens)
        report["flags"].extend(grid_flags)
        report["tex_compared"] = True
        report["tex_compared_via"] = "matrix-grid"
        report["request"] = request
        if grid_flags:
            report.update(verdict=DEGRADED, suggested_channel=REVIEW_ROUTES,
                          fallback=mtef_tier.fallback_advice(),
                          reason="the saved matrix does not match the requested grid or column spec")
        else:
            report.update(verdict=OK, suggested_channel=REVIEW_ROUTES,
                          fallback=mtef_tier.fallback_advice(),
                          reason="grid matches; this does not verify all source appearance. No rebuild is "
                                 "required merely because native writers do not build matrices; if replacement "
                                 "is needed, review established rendering or a faithful donor.")
        return report
    if not check["surface"]:
        report.update(verdict=DEGRADED if report["flags"] else OK,
                      suggested_channel=REVIEW_ROUTES,
                      fallback=mtef_tier.fallback_advice(),
                      reason=f"requested TeX is outside this comparator's surface: {check['reason']}. "
                             "This does not establish failure of other routes; review rendering or donor options.")
        return report

    diff = mtef_read.compare(check["expected"], saved)
    report["tex_compared"] = True
    report["tex_compared_via"] = check["channel"]
    if check["channel"] == NATIVE_MULTILINE:
        requested, actual, flags = _multiline_flags(mtef_read.read(check["expected"])["records"], records)
        report.update(request=requested, saved_multiline=actual)
        report["flags"].extend(flags)
        if not diff["same"] and not flags:
            report["flags"].append({
                "code": "pile-structure-mismatch",
                "detail": "Row contents, template structure, alignment marks, effective sizes or explicit styles differ."})
    if diff["same"]:
        report.update(verdict=OK if not report["flags"] else DEGRADED,
                      suggested_channel=KEEP if not report["flags"] else check["channel"])
        if report["flags"]:
            report["reason"] = "structure matches the request but intrinsic flags remain"
        return report

    saved_tokens = tokens
    expected_tokens = mtef_read.skeleton(mtef_read.read(check["expected"])["records"])
    missing = [token for token in expected_tokens if token not in saved_tokens]
    report.update(verdict=DEGRADED, suggested_channel=check["channel"],
                  reason="saved structure differs from the requested one")
    report["first_difference"] = diff["first_difference"]
    if missing:
        report["reason"] = "the saved object dropped structure the request needed"
        report["missing"] = [list(token) for token in missing[:8]]
    return report


def summarize(reports) -> dict:
    counts = {OK: 0, DEGRADED: 0, UNREADABLE: 0}
    channels = {KEEP: 0, NATIVE_MATH: 0, NATIVE_MULTILINE: 0, DESKTOP: 0, SUPPLY_TEX: 0, REVIEW_ROUTES: 0}
    for report in reports:
        counts[report["verdict"]] = counts.get(report["verdict"], 0) + 1
        channels[report["suggested_channel"]] = channels.get(report["suggested_channel"], 0) + 1
    return {"verdicts": counts, "suggested_channels": channels, "ready": counts[DEGRADED] == 0
            and counts[UNREADABLE] == 0}
