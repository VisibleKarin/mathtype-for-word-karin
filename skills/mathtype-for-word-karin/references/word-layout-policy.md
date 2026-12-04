# Source-preserving Word equation layout

Apply [faithful reproduction](equation-fidelity.md). Only selected math and authorized numbering/reference tokens are editable. Existing body text, definitions, punctuation outside math, paragraph styles, breaks, indentation and document grid are outside scope. Do not suggest soft breaks, new explanatory paragraphs or a preferred scientific style as part of conversion.

## Selected OMML and existing objects

Use a copy. `scan_mathtype_candidates` returns `source_sha256` and `word_equation_objects` with one-based `omml_index`, paragraph and readable text. Inspect OMML XML or a source render for fractions, scripts, matrices and accents; linear text loses those relations. Record the source's actual styles and size before making markers.

`mark_mathtype_document` accepts complete OMML targets:

```json
{"schema_version":1,"source_sha256":"<scan hash>","marks":[
  {"omml_index":1,"marker":"{{MATH:energy}}"}
]}
```

The hash must match. The bridge replaces complete contents before removing the OMML container, avoiding leftover scripts. Fields/comments inside a selected target are refused for range review. Unselected OMML remains unchanged; declare its exact count through `expected_remaining_omml`. Do not convert all other formulas to satisfy a zero-OMML validation default.

For an in-place object conversion, use `layout: inline, numbered: false`, top-level `numbering: preserve` and `exact_line_spacing: keep`. This retains an existing display's paragraph, tabs, number, soft break and explanation instead of creating a new display paragraph or another number. The insertion setting does not reclassify the source display as prose. For existing MathType objects, prefer package-local donor replacement or size formatting. Their saved-source XML checks are stronger than a whole-document Word resave; report any unsupported container.

Plain Word characters use a scoped run edit preserving neighboring runs, not the OLE marker renderer. Consult [inline representation](inline-representation.md); do not flatten mathematical accents into text shortcuts solely because they exist in Unicode.

## Size and baseline

Preserve source size, font, slant, weight, script hierarchy and baseline. Do not overwrite them with Normal's settings or the surrounding body's size. Set Full only to reproduce a measured source or an explicit request. `full_size_pt: "match_context"` remains available for an explicit body-size-matching request; it reads nearby actual characters and returns its basis, rather than changing the Normal style.

For donor replacement, match the selected source object, not the donor's default styles. Match fraction/script hierarchy rather than automatically accepting a cross-engine appearance change. Current formatting changes only Full and preserves the other native preferences; it is not an arbitrary per-component typography cloning interface. If those preferences cannot reproduce the source, report that difference or obtain a reviewed donor instead of claiming exact reproduction.

When diagnosing a target's baseline, inspect run position, true sub/superscripts, paragraph line rule/height and text alignment, paragraph/character grid snapping, and section grid definition separately. The supplied grid examples show interactions; they do not justify changing any of these globally. Keep all unrelated settings intact. Do not reapply an entire paragraph style or clear baseline offsets over neighboring text.

## Displays and surrounding layout

Preserve the source display's location, indentation, tabs and number placement. The marker renderer's `display` route deliberately rebuilds center/right tab stops in physical units for a new independent display; use it only for such an explicitly requested new display or layout change. Unequal-width columns require a reviewed layout. Existing displays use object-only insertion or local replacement.

Keep existing soft/hard breaks exactly. Do not automatically join/split paragraphs, remove indentation, add `where`/`其中` text, or adjust paragraph spacing. If an explicit user request includes those changes, treat them as that separate instruction's scope, not a default responsibility of this skill.

The legacy renderer defaults to `exact_line_spacing: at_least` and can disable paragraph grid snapping locally or relax exact table-row height when clipping is predicted. Source-preserving edits must explicitly choose `keep` to avoid this. If the replacement clips under the preserved layout, retain/report the conflict; do not silently change surrounding layout. An authorized size or layout change can be proposed for that target only when needed to finish the requested reproduction.
