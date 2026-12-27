# Existing Word equations: inspect, format, replace

Use these tools for existing `Equation.DSMT4` objects, especially paragraphs mixing an equation, native number, soft break, explanation and comment anchors. They work on DOCX copies and preserve existing numbering schemes; the legacy marker renderer remains the path for creating new equations and native references.

## Inspect and select

Call `inspect_mathtype_equations(document_path)` first. It reads the DOCX package without Office and returns `source_sha256` plus each equation's `part`, one-based `index` within that part, `native_sha256`, embedding and preview paths. Indices describe this saved input, not permanent object identities. Reinspect after any source edit; Word may also reassign ObjectID/ShapeID and comment IDs during SaveAs. Inspect does not report internal Full size.

The same report carries an OLE `fingerprint` (`equation_count`, ordered `native_sha256_sequence`, active embedding/preview parts and preview formats), DOCX `structure` counts (`word_builtin_omath`, `w_object_elements`, `include_picture_fields`, `include_picture_object_fields`, `ooxword_targets`, `lark_equation_markers`, `embedding_files`) and an `integrity` summary (`status`, `protected_document`, `online_editor_damage_suspected`, `editable_source_allowed`, `alerts`). An unmodified MathType source should report the expected equation count, `preview_formats` such as `wmf`, and `integrity.status: clean` (or `review_required` for unrelated picture fields without online-editor markers).

### Online-editor-damaged documents

Online document editors can save a DOCX while wrapping MathType OLE objects in `INCLUDEPICTURE` fields whose target uses `ooxWord://…png`, rewriting an equation as a `LarkEquation`-tagged OMML control, or dropping an OLE embedding. The page may still show formulas, so never judge by previews. When `integrity.status` is `online_editor_damage_suspected` (the report lists `include_picture_fields`, `include_picture_object_fields`, `ooxword_targets` and/or `lark_equation_markers`), stop: preserve that file for diagnosis and restore the affected objects from the original or a clean backup. Do not treat an `INCLUDEPICTURE`-wrapped OLE object as an ordinary picture, and do not continue local edits on it: `format`, `replace`, `native-*` and `beside` refuse such a source with an `online-editor-saved MathType damage` error before writing anything.

### Compare with a pre-edit baseline

Pass `baseline_path` (CLI: `--baseline`) to inspect to compare a saved DOCX against an earlier copy. `baseline_comparison` reports `same_equation_count`, `same_native_sha256_sequence`, `same_active_embedding_parts`, `same_active_preview_parts`, `same_preview_formats`, `current_objects_missing_preview`, `structure_differences`, `new_alerts`, `missing_native_sha256`, `added_native_sha256` and the overall `preserved` flag. For a non-formula edit, require `preserved: true`: same count, same ordered native sequence, same preview format with no missing previews, no new structural alerts and no critical structure differences. Word may rename embedding/preview parts on SaveAs, so path renames alone are informational; changed `native_sha256` values are not. For an authorized MathType edit, expect only the selected target hashes to change and confirm every unselected hash remains.

Write a local edit plan (different from the marker-render manifest):

```json
{
  "schema_version": 1,
  "source_sha256": "<from source inspection>",
  "operations": [
    {
      "target": {
        "part": "word/document.xml",
        "index": 2,
        "native_sha256": "<from the selected source equation>"
      },
      "full_size_pt": 10.5
    }
  ]
}
```

The size above is an example, not a default. Preserve the source size unless changing size is explicitly requested; during conversion use measured source sizes, not a presumed body-text standard. Explain any requested change. Avoid guessing from headings, captions, an equation's font size or mixed-size text. For an explicit request to match actual body text, use `full_size_pt: "match_context"`: the worker reads actual nonscript characters of the nearest eligible plain body paragraph, including direct formatting; it excludes headings, equations and fields and refuses an ambiguous size. The selected paragraph and basis are returned. It does not change the Normal/body style itself. `part` defaults to `word/document.xml`. Hashes are required and stale plans fail before publication. Each target occurs once.

## Internal Full size

### First use and SDK preflight

For an internal-size task, call `probe_mathtype_word` with `check_native_formatting: true`. In addition to the ordinary Word checks, this compiles a helper matching the installed SDK architecture, loads the installed MT6.dll with its dependency directory, checks the required exported functions, and actually connects/disconnects the SDK. The native sub-probe opens no Word document and does not use the clipboard. Require `native_formatting.ok: true` before continuing. A successful connection does not replace the saved-equation/content/size validation below.

Use `format_mathtype_equations` as the initial formatting route. Its worker performs the same SDK checks before opening its private Word carrier, so a caller that omits the optional probe still does not try the legacy VBA format route. Ordinary equation creation, number insertion and references continue to use their working MathType Word commands; they do not require the optional SDK formatting preflight.

The historical auxiliary route `Word -> MTFormatEquations.DoFormatEquations -> MathPage.WLL / MTInitAPI` failed on the tested MathType 7.8.2 host (WLL discovery, then -9999 initialization after a DLL-path adjustment). The root cause was not isolated; do not describe it as a proven bitness defect or as failure of the standard renderer. Do not reproduce that route first, change global defaults, or repeatedly adjust/reinstall add-ins to set Full size. The native worker uses a separate process matched to the SDK's PE architecture and sets its dependency directory explicitly.

Native failures include `stage`, `sdk_path` and `legacy_vba_format_attempted: false`, distinguishing load/export/connection, Word startup, equation formatting and saved readback failures. Missing SDK/template/compiler errors are reported by the bridge before a document is opened. Report the actual failed check; do not silently switch to the known-failing auxiliary macro path. Diagnose legacy VBA initialization separately only when that path is specifically requested.

Call `format_mathtype_equations(input_path, output_path, manifest_path, overwrite=false)`. Each operation contains exactly `target` and `full_size_pt` (finite numeric pt, 1–127, or `"match_context"`). Output must differ from the source; an existing output requires explicit overwrite authorization.

The worker discovers the installed MathType SDK/template, compiles its own helper for the SDK's x86/x64 architecture with the installed .NET Framework compiler, and opens a private hidden Word carrier. It reads the MTEF 5 preference preamble directly, changes only the first EQN_PREFS size dimension (Full), transforms MTEF to MTEF with existing embedded preferences and without setting a translator, and writes the result to a verified empty native MathType object. Writing into an existing nonempty object is prohibited because native setters can append content while returning success.

After saving and reopening the carrier, it reads MathML through the OLE data interface. Python independently reads Full and the other preference records from the saved DOCX embeddings, rather than trusting the requested size or the worker's in-memory result. Publication requires:

- The readback equals the requested pt and all other saved preferences, including font roles and script ratios, remain unchanged.
- The before/saved MathML trees agree after ignoring size/presentation metadata and annotations. Token order, subscripts/superscripts, fractions, matrix rows/cells and mathvariant remain significant. A same-text structural change or duplicated expression fails.
- Final-package MTEF matches that verified saved carrier, unselected parts remain byte-identical, and XML outside selected objects/baselines is unchanged.

The response includes `preferences_readback: saved_mtef`, `clipboard_used: false` for this formatting route, and per-equation `target_full_size_pt`, `saved_full_size_pt`, `mathml_tree_equal`, `other_preferences_preserved`, saved native hashes and changed package parts. Setting Word font size or scaling an OLE object is not equivalent to setting Full. A scale readback of zero is not proof of 100% scaling.

Internal-size formatting no longer copies equations or uses the system clipboard for preference readback. The source and saved preference records are checked directly, including font/encoding definitions, other size dimensions, spacing, style roles and prefix extension records. Unknown or malformed preference preambles stop the operation before Office starts; there is no automatic clipboard fallback. It still shares the Office bridge lock. Do not run it with another Office job. It does not change global defaults, paragraph styles, exact line spacing or row heights. Inspect the output for clipping/collisions and coordinate any needed layout change with the document workflow.

## Restricted native calculation chain

For a selected existing placeholder or degraded array equation that must become a simple relation-aligned calculation chain, use `replace_mathtype_native_chain(input_path, output_path, manifest_path, overwrite=false)`. The plan operation contains exactly `target`, `chain` and `full_size_pt`:

```json
{
  "schema_version": 1,
  "source_sha256": "<from source inspection>",
  "operations": [
    {
      "target": {"part": "word/document.xml", "index": 1, "native_sha256": "<old native hash>"},
      "chain": ["x=1+2+3", "=3+3", "=6"],
      "full_size_pt": "match_context"
    }
  ]
}
```

Like internal Full-size work, call `probe_mathtype_word` with `check_native_formatting: true` and require `native_formatting.ok: true`; the restricted worker repeats the SDK checks before opening its private carrier. The worker writes a restricted MTEF 5 `PILE` with relation alignment and one `LINE` per requested row, rather than placing each right-hand side in an `array`/`matrix` cell. After MathType saves and reopens the carrier, the local publisher independently reads back MathML, requires one inline cell per row and exact normalized row text, reads back Full size, verifies the saved native object matches the verified carrier, and grafts only the selected OLE, preview, geometry and baseline back to the source.

This route is intentionally narrow. It supports only ASCII letters, digits, `=`, `+` and `-`; every chain row must contain `=`. Fractions, subscripts/superscripts, fences, accents, Greek letters, other relation operators, templates and matrices are rejected before Office starts instead of being hand-encoded. It currently supports main-document inline equations only. The ordinary Toggle TeX renderer still cannot emit a native PILE directly; use this post-render/local replacement route only after inspecting the selected object and reviewing the requested chain, and inspect a PDF or page render for visual alignment.

## Local replacement from a donor

Generate and validate a small donor DOCX through the ordinary marker workflow. Set its internal size if required, then inspect both source and donor. Call `replace_mathtype_equations(input_path, output_path, manifest_path, donor_path, overwrite=false)` with:

```json
{
  "schema_version": 1,
  "source_sha256": "<source hash>",
  "donor_sha256": "<donor hash>",
  "operations": [
    {
      "target": {"part": "word/document.xml", "index": 3, "native_sha256": "<old native hash>"},
      "donor": {"part": "word/document.xml", "index": 1, "native_sha256": "<new native hash>"}
    }
  ]
}
```

Replacement is package-only and opens no Office session. It copies only the selected OLE data, matching VML preview, geometry and run baseline. It preserves the source's surrounding text, soft/hard breaks, comments, styles, bookmarks, native number/reference fields and relationship targets. Donor paragraph formatting and chapter-counter resets are not imported. Saved MTEF must match the donor; mathematical correctness and donor typography must be reviewed before this call. This is object replacement, not a claim of general editing within an unchanged OLE identity.

Neither local operation refreshes fields. Existing `(n)`, section/chapter schemes and current values are retained. The update/validation tools infer simple/chapter/section/chapter-section native schemes by default; pass `numbering_mode` to require a particular scheme. Adding/removing/reordering numbers or importing donor references is not implemented by local replacement.

## CLI and limits

From the full plugin root (use absolute paths):

```powershell
python scripts/mathtype_local.py inspect --input $sourceDocx
python scripts/mathtype_local.py inspect --input $outputDocx --baseline $sourceDocx
python scripts/mathtype_local.py diagnose --input $sourceDocx --manifest $diagnoseManifest
python scripts/mathtype_local.py format --input $sourceDocx --output $outputDocx --manifest $localPlan
python scripts/mathtype_local.py replace --input $sourceDocx --output $outputDocx --manifest $localPlan --donor $donorDocx
python scripts/mathtype_local.py native-chain --input $sourceDocx --output $outputDocx --manifest $localChainPlan
python scripts/mathtype_local.py native-math --input $sourceDocx --output $outputDocx --manifest $nativeMathPlan
python scripts/mathtype_local.py native-multiline --input $sourceDocx --output $outputDocx --manifest $nativeMultilinePlan
python scripts/mathtype_local.py beside --input $sourceDocx --output $outputDocx --manifest $besidePlan
```

The same actions are the CLI equivalents of `inspect_mathtype_equations`, `diagnose_mathtype_equations`, `format_mathtype_equations`, `replace_mathtype_equations`, `replace_mathtype_native_chain`, `replace_mathtype_native_math`, `replace_mathtype_native_multiline` and `replace_mathtype_equation_beside`; add `--overwrite` to replace an existing destination. The full tool-to-CLI table is in `SKILL.md` under "CLI equivalents for hosts without local MCP".

- Internal-size formatting currently supports inline equations in the main document, MTEF 5, with the installed native SDK and vendor blank template. Other stories and floating objects require separate work. x86 is live tested; x64 compilation is routed by DLL machine type but is not live tested.
- Package replacement requires a single VML shape/preview and an object-only Word run (other runs in the same paragraph can contain any text/fields/breaks). Shared embeddings/previews, signed packages, differing preview formats and unsupported containers are refused. An object sharing its own run with text/breaks must first be isolated in a working copy; never delete that text.
- The output is published atomically after package validation; failure leaves the source and any existing destination intact. No broad empty-paragraph cleanup is performed: intentional blank paragraphs and anchored breaks are preserved.
- Online-editor-damaged input is refused by all local mutating actions (`format`, `replace`, `native-chain`, `native-math`, `native-multiline`, `beside`) with an error before publication. Restore the original or a clean backup; inspect reports the damaged structure but never repairs it.
- Structure/preservation reports do not prove legibility or mathematical equivalence under arbitrary algebraic rewrites. Inspect a PDF/page render, especially for long fractions, matrices and exact line-height documents. Use the document workflow's existing renders when available.
- Do not publish private manuscripts, exported comments, vendor DLL/WLL/template files or historical logs as fixtures. The repository's local integration uses synthetic text and installed commercial components.

## Clipboard boundary

The Word internal-size route above is implemented without clipboard writes; it does not save/restore the clipboard, so it cannot restore stale data over a newer user copy. This does not claim clipboard isolation for every MathType command: the inherited PowerPoint transfer still calls Word Copy / PowerPoint PasteSpecial and can replace the system clipboard. Warn the user before that route.

The native preference preamble is decoded according to the [MTEF 5 specification](https://rtf2latex2e.sourceforge.net/MTEF5.html#EQN_PREFS_record). Supported preambles contain encoding, font, font-style and length-delimited extension definitions before EQN_PREFS. Unrecognized records are refused. The SDK's `MTGetPrefsFromFile` is not a substitute: in local tests it returned default settings for raw MTEF and even invalid input, so a successful return did not establish source-specific readback.
