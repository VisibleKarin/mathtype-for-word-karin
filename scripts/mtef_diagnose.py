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
"""

from __future__ import annotations

import mtef_nodes
import mtef_read

ALIGN_RELATION = 4

OK = "ok"
DEGRADED = "degraded"
UNREADABLE = "unreadable"

KEEP = "keep"
NATIVE_MATH = "native_math"
DESKTOP = "desktop"
SUPPLY_TEX = "supply_tex"


def _saved_tokens(records):
    return mtef_read.skeleton(records)


def _intrinsic_flags(records, tokens):
    """Problems visible without knowing what was requested."""
    flags = []
    matrices = [token for token in tokens if token[0] == "MATRIX"]
    if matrices:
        flags.append({
            "code": "matrix-without-column-spec",
            "detail": ("a MATRIX record keeps no per-column alignment, so an array written "
                       "this way renders with centered cells instead of the declared r/c/l"),
            "count": len(matrices),
        })
    piles = [token for token in tokens if token[0] == "PILE"]
    centered = [token for token in piles if token[1] == 2 and token[2] != ALIGN_RELATION]
    if centered:
        flags.append({
            "code": "pile-centered",
            "detail": ("PILE align_a=2 centers every row; relation signs are only aligned when "
                       "align_a=4, so a chain rendered this way is justified but not aligned"),
            "count": len(centered),
        })
    for entry in records:
        if entry.get("name") == "ANNOTATION(0)" or str(entry.get("name", "")).startswith("ANNOTATION("):
            flags.append({"code": "unknown-record", "detail": "a record tag outside the decoded set; "
                                                             "the object may carry structure this reader skips",
                          "tag": entry.get("tag")})
            break
    return flags


def _tex_check(tex):
    """What the requested TeX implies, and whether we can build it at all."""
    try:
        expected = mtef_nodes.build_equation_mtef(tex, 10.5)
    except mtef_nodes.MtefUnsupported as exc:
        return {"surface": False, "reason": str(exc), "expected": None}
    return {"surface": True, "reason": None, "expected": expected}


def diagnose(saved: bytes, tex: str | None = None) -> dict:
    """Diagnose one saved Equation Native payload (already stripped of its OLE header)."""
    report = {"verdict": None, "flags": [], "tex_compared": False, "tex_surface": None,
              "suggested_channel": None, "reason": None}

    try:
        parsed = mtef_read.read(saved)
    except Exception as exc:  # a truncated or foreign stream is a finding, not a crash
        report.update(verdict=UNREADABLE, suggested_channel=DESKTOP,
                      reason=f"record stream did not parse: {type(exc).__name__}: {exc}")
        return report

    records = parsed["records"]
    tokens = _saved_tokens(records)
    report["flags"] = _intrinsic_flags(records, tokens)
    report["records"] = len(tokens)
    if parsed.get("untranslated"):
        report["flags"].append({"code": "untranslated-command",
                                "detail": "MathType wrote an untranslated TeX command as literal red text",
                                "text": parsed["untranslated"]})
    if not tokens:
        report.update(verdict=DEGRADED, suggested_channel=DESKTOP,
                      reason="the object holds no structural records")
        return report

    if tex is None:
        if report["flags"]:
            report.update(verdict=DEGRADED, suggested_channel=SUPPLY_TEX,
                          reason="intrinsic flags only; pass the manifest's TeX to learn which channel can "
                                 "still deliver this object")
        else:
            report.update(verdict=OK, suggested_channel=KEEP)
        return report

    check = _tex_check(tex)
    report["tex_surface"] = check["surface"]
    if not check["surface"]:
        report.update(verdict=DEGRADED if report["flags"] else OK,
                      suggested_channel=DESKTOP,
                      reason=f"requested TeX is outside the native-math surface: {check['reason']}")
        return report

    diff = mtef_read.compare(check["expected"], saved)
    report["tex_compared"] = True
    if diff["same"]:
        report["flags"] = [flag for flag in report["flags"]
                           if flag["code"] not in ("matrix-without-column-spec",)]
        report.update(verdict=OK if not report["flags"] else DEGRADED,
                      suggested_channel=KEEP if not report["flags"] else NATIVE_MATH)
        if report["flags"]:
            report["reason"] = "structure matches the request but intrinsic flags remain"
        return report

    saved_tokens = tokens
    expected_tokens = mtef_read.skeleton(mtef_read.read(check["expected"])["records"])
    missing = [token for token in expected_tokens if token not in saved_tokens]
    report.update(verdict=DEGRADED, suggested_channel=NATIVE_MATH,
                  reason="saved structure differs from the requested one")
    report["first_difference"] = diff["first_difference"]
    if missing:
        report["reason"] = "the saved object dropped structure the request needed"
        report["missing"] = [list(token) for token in missing[:8]]
    return report


def summarize(reports) -> dict:
    counts = {OK: 0, DEGRADED: 0, UNREADABLE: 0}
    channels = {KEEP: 0, NATIVE_MATH: 0, DESKTOP: 0, SUPPLY_TEX: 0}
    for report in reports:
        counts[report["verdict"]] = counts.get(report["verdict"], 0) + 1
        channels[report["suggested_channel"]] = channels.get(report["suggested_channel"], 0) + 1
    return {"verdicts": counts, "suggested_channels": channels, "ready": counts[DEGRADED] == 0
            and counts[UNREADABLE] == 0}