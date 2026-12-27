---
name: mathtype-for-word-karin
description: v0.3.2 — Faithfully reproduce or convert selected mathematical expressions and equations in Word and PowerPoint, with MathType-native Word numbering and references. Prefer Word characters only when they preserve the source appearance and structure; use MathType for unsupported structures. Preserve surrounding prose and source typography; this skill does not edit manuscripts or enforce writing conventions.
license: MIT
metadata:
  author: Jia-Ming Zhou (Felimet)
  version: 0.3.2
---

# MathType for Word - Karin Fork

This personal fork was improved with Codex assistance. Use cautiously and review results on document copies.

Use this fork's `mathtype-for-word-karin` MCP server when both versions are installed. The upstream `mathtype-for-word` server does not provide this fork's complete interface. Choose one version per document task.

## ChatGPT execution requirement and first-use reminder

For ChatGPT, this skill requires **Codex mode**. **Work mode is unsupported and fails in the tested environment**: its chat could read the installed skill, but lacked the local MathType MCP tools, and CLI Word activation returned `0x80070005`. This is a requirement of this skill's supported workflow, not a claim about every future Work environment or other AI clients.

- On first use in each ChatGPT chat, briefly tell the user in their language to run in Codex mode and that Work is not supported. Include this in the normal progress update; do not ask for confirmation or repeat it per formula.
- Before promising Word/MathType execution, confirm that the CURRENT chat exposes this fork's actual MCP tools, then run the matching Word/PowerPoint probe. A readable SKILL.md, a selected skill name, an existing configuration file, or success in another chat does not prove the current chat is connected.
- In Work, explain the execution limitation and direct the user to Codex; reading instructions remains possible. Do not repeatedly try CLI alternatives after environment-level Word activation is denied.
- If tools are missing or Word startup fails, repeat the Codex requirement and distinguish skill installation, MCP connection, and Word execution permissions. If already in Codex, report the actual failed check and follow [troubleshooting](references/troubleshooting.md); do not label every `0x80070005` as a Work-only error or assume switching modes guarantees success.

Suggested first-use wording: “若使用 ChatGPT，本 skill 需要在 Codex 模式下运行，Work 模式在已测试环境中会失败。我会先确认当前对话的 MathType MCP 工具连接及 Word 探测结果。”

Reproduce selected expressions, equations and numbering as supplied. Change only those targets and explicitly requested reference-number tokens; preserve source appearance and all other document content. Do not rewrite prose, add definitions or writing advice, correct mathematics, or enforce a typographic standard. Explicit target changes take precedence; otherwise preserve the source, including size, slant, weight and placement. Treat source Office files as user data: write a new output unless the user explicitly authorizes in-place replacement.

## Non-negotiable invariants

- New MathType objects are genuine `Equation.DSMT4` objects created by MathType Toggle TeX; native-object formatting uses the installed SDK and a verified empty MathType object. Faithful Word-character expressions do not need OLE conversion.
- Numbered displays use MathType `MACROBUTTON MTPlaceRef` and `SEQ MTEqn` fields.
- References use `MTCommand_InsertEqnRef`, its `MTReference` placeholder, and the target number's `MTPlaceRef` action. A resolved reference is a `GOTOBUTTON` containing a nested `REF` to a `ZEqnNum...` bookmark.
- Preserve existing numbering and unnumbered status. Simple `(1)`, `(2)` is only a new-authoring default when numbering is requested without another format; it does not authorize reformatting a source document.
- Marker rendering supports `numbering: simple|chapter|section|chapter_section|preserve`; the default stays simple for compatibility. Existing-document local edits preserve the source numbering scheme and fields. Refresh fields when their order or targets change; formatting alone does not require a field update.
- Never substitute Word numbered lists, captions, `SEQ Equation`, OMath, images, or manually typed numbers for requested MathType equations/fields. Ordinary prose variables and Word sub/superscripts may remain text. Use a fallback for requested equations only when explicitly accepted and clearly labeled.
- PowerPoint equations are centered, floating `Equation.DSMT4` OLE objects. PowerPoint has no MathType-native equivalent of Word's equation-number/reference fields, so do not imitate them with typed numbers or links.
- Match each selected symbol's actual source style. Do not standardize its occurrences across equations, prose, captions or definitions according to an inferred mathematical role.
- Never treat a DOCX saved by an online document editor as an editable MathType source. Inspect before editing; if `integrity.online_editor_damage_suspected` is true (for example `INCLUDEPICTURE` fields wrapping OLE objects, `ooxWord://` targets, `LarkEquation` markers, lost native objects or unexpected OMML), stop and restore from the original or a clean backup. Local mutating commands refuse such a source; do not treat a field-wrapped OLE object as an ordinary picture.
- When telling a user about detected online-editor damage, explain it briefly and in plain language: “This DOCX was saved by an online document editor, which turned some editable MathType equations into picture fields or the editor's own formula format. The page may still look normal, but the underlying MathType objects were damaged. This is not caused by MathType or desktop Word. Please restore from the original or a clean backup and work on a local copy; do not re-save the original in the online editor.” Use the user's language, avoid raw XML markers unless asked, and ask for the original or backup path before continuing. If no original or backup is available, ask whether the user wants to attempt rebuilding the affected formulas from visible image previews or OMML on a working copy; state that this is best-effort content reconstruction and cannot guarantee identical internal structure, fonts, sizes, numbering or references, and never overwrite the damaged original. The user may also choose to stop.
- Keep Word, PowerPoint, and MathType automation silent: leave application windows hidden, suppress modal alerts, do not steal focus, and do not automate visible UI with mouse, keyboard, `AppActivate`, or `SendKeys`. If a step cannot run silently, stop and report the limitation.

## Terminal selection

- Detect the active terminal and available executables before invoking the bridge.
- Use PowerShell 7 directly when the active host is `pwsh.exe` 7 or later.
- From Bash on Windows, including Git Bash, or from CMD, invoke the same Windows `pwsh.exe` bridge commands. From WSL Bash, invoke Windows `pwsh.exe`; Linux `pwsh` cannot automate Windows Office COM.
- Never run the bridge inside Windows PowerShell 5.1. If 5.1 is active, switch to Git Bash or CMD and invoke Windows `pwsh.exe` there.
- When `pwsh.exe` is missing, the MCP server installs PowerShell 7.6.6 (LTS) for the current user on the first tool call that needs it (official GitHub ZIP into `%USERPROFILE%\.mathtype-for-word\PowerShell\<version>`, pinned SHA-256 and Microsoft signature checked, no administrator rights, PATH unchanged). While it installs, the call fails with `powershell.status: installing`; tell the user and call the tool again a minute later. The call after it finishes fails with `powershell.status: installed` and a `notice`; relay the notice and call the tool again. Without MCP, run `powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File scripts/ensure-pwsh.ps1` from any terminal, with a shell timeout of several minutes (it downloads about 106 MB); it prints one JSON line whose `path` replaces `pwsh.exe` in the commands below, and `installed: true` means it installed PowerShell 7 now. `python scripts\mathtype_batch.py render` installs it the same way and returns the `notice`.
- Whenever PowerShell 7 is installed this way (a tool result's `notice`, or `installed: true`), tell the user which version was installed, the folder, and the source, in the user's language.
- If the installation fails (`powershell.status: failed`, or `ok: false`), stop and ask the user to install PowerShell 7, for example with the MSI installer `winget install --id Microsoft.PowerShell --source winget --installer-type wix` (administrator rights), or using <https://learn.microsoft.com/zh-tw/powershell/scripting/install/microsoft-update-faq?view=powershell-7.6>. Do not silently downgrade the workflow.
- Read [installation-matrix.md](references/installation-matrix.md) for cross-shell commands and agent-specific installation paths.

## Shared output coordination

- Resolve relative paths against the user's current working directory and pass every path to the tools as an absolute path; the tools refuse relative ones. Do not default to the plugin repository or create a tool-named output subdirectory.
- Obey an explicit user-supplied input, output, or directory. Never reinterpret an explicit path, and never treat an input path as permission to overwrite it.
- Operate as a complete standalone skill. Do not assume, require, install, or prompt for `endnote-for-word` merely to complete MathType work.
- Prefix retained non-document artifacts with this skill name, for example `mathtype-for-word-karin-manifest.json` or `mathtype-for-word-karin-validation.json`.
- Give every newly generated DOCX or PPTX a descriptive suffix before its extension. Use `-mathtype` when this skill runs alone. Use `-mathtype-endnote`, for example `<source-stem>-mathtype-endnote.docx`, only when `endnote-for-word` is available and the task requires both skills.
- Verify that `endnote-for-word` is available before planning a joint workflow. If it is unavailable, complete only the MathType scope, keep the standalone suffix, report the unperformed EndNote scope, and never claim combined completion.
- When `endnote-for-word` is available and required, plan one shared final DOCX. Do not create separate MathType and EndNote document trees or keep one document per skill. Preserve the original source, let the first skill publish the shared working copy, let the second skill continue on that same copy with explicit overwrite authorization, then validate the final shared document with both skills.
- Keep bridge-owned temporary sibling files temporary. Do not present them as outputs, and remove retained intermediates after the shared document passes both validations.

## Mandatory Word workflow

Read [faithful reproduction](references/equation-fidelity.md) and, when choosing an inline representation, [Word characters versus MathType](references/inline-representation.md). Word text is suitable only if it matches the original structure and appearance; a single mathematical hat may require MathType. Read [Word layout policy](references/word-layout-policy.md) for preserving paragraphs, size, grid and baseline.

Choose the operation before using the marker renderer. For internal-size changes or replacement of existing objects, follow [local-equation-edits.md](references/local-equation-edits.md). Those paths preserve mixed paragraphs, soft-break explanations, comments, bookmarks and existing native fields; they do not require rebuilding the document or renumbering from 1. General in-place structural edits inside the same OLE identity are not implemented; the restricted native-chain route publishes a new verified carrier OLE grafted over the selected target.

### Composition channel priority

When more than one route could produce the same object, try them in this order and stop at the first one that passes its own check. The order keeps this skill's established behaviour as the default and only reaches for the byte-level writer where the established route cannot deliver.

1. **Established routes first.** Toggle TeX rendering (`render_mathtype_word_document`), donor replacement (`replace_mathtype_equations`) and Word-character reproduction, used exactly as documented above. Nothing below is a precondition for them.
2. **`replace_mathtype_native_math` only where step 1 fails.** A route fails when Toggle TeX creates no object, creates more than one, or when the saved object does not survive the structural readback — a degraded `array` that lost its column alignment is a failure even though the render reported success. `diagnose_mathtype_equations` reports exactly that, and reports it as advice rather than as a refusal: the render keeps its current meaning, and review the output, select an applicable silent replacement or report the remaining limitation. "Rendered" is not "correct".
3. **Placeholder, then native math.** When the expression is inside the native-math surface but no object exists to write into, create the object by the cheapest route available (an intentionally simple Toggle TeX placeholder is enough) and write the bytes over it. The placeholder only has to produce an OLE; its own content is replaced.
4. **Beside placement for what the writers refuse.** `replace_mathtype_equation_beside` renders the replacement with Toggle TeX in the run immediately after the target object, verifies it, and only then removes the original. Matrices, cases and the accents that carry no `EMBELL` record land here: MathType's own translator builds them, so they do not need a byte writer. Nothing is lost when the render refuses, because the source file is never written — the marker, the render and the removal all happen on copies.
5. **Report a remaining limitation.** If the applicable silent routes cannot reproduce the source, use a faithful reviewed donor when available. Otherwise explain the unsupported content and ask for a user-created MathType donor if needed. Manual editing is a user option after these routes are exhausted; classification never authorizes visible UI automation, mouse/keyboard control, `AppActivate`, or `SendKeys`.

**Why beside rather than in place.** Editing an object inside MathType has no undo at the file level: the acceptance run on 2026-12-08 pressed one stray key and overwrote the equation, and only closing Word without saving recovered it. Beside placement trades that risk for two extra steps — a marker run with the original's formatting, and an XML removal after the readback — and it can tell the caller exactly what failed, because the new object is still there to be inspected when the check refuses.

`classify_mathtype_tex` dry-runs only the native writers: `A` means the single-row writer accepts the TeX, `B` the multi-row writer, and `C` neither. These labels do not determine whether an established route works, or whether an existing render is wrong. A `C` result includes the refusal and `fallback.status: unassessed`, naming established options to select by task and verify. It keeps `desktop.needed: false`; conditional manual hints are for the user, never a desktop-automation instruction. Review malformed or unsupported source shapes against the original; correct transcription errors only. Do not remove intentional spacing, flatten nesting, or change alignment to force a writer to accept the input.

`replace_mathtype_native_multiline` sits at step 2 for multi-row equations: one native `PILE`, with relation alignment, one explicit top-level `&` per row, or centred rows under `gathered`. Toggle TeX does not expose these native line breaks (`aligned` is untranslated), and an `array` only approximates their layout. Several alignment points, mixed marked/unmarked rows and matrix-like environments remain outside this writer's surface.

Also call `replace_mathtype_native_math` deliberately when the user asks for that route, so the byte-level writer keeps real regression coverage instead of only ever running on already-broken input. Per-construct limits are in [native-math.md](references/native-math.md).

Expressions retained or reproduced as Word characters bypass the MathType marker/render/Full-size steps; do not put them in an OLE conversion manifest. Preserve them with scoped run edits or leave them unchanged.

1. Preserve the input DOCX and choose an explicit output path.
2. Call `probe_mathtype_word` once per task, not before every render. Stop on a failed prerequisite; report the exact failed check.
3. Inspect document context to identify only the requested expressions and reference targets. Preserve source inline/display placement and numbered status using [equation-fidelity.md](references/equation-fidelity.md); do not create numbers or change placement based on mathematical importance. Use ordinary Word characters only after the [inline representation checks](references/inline-representation.md). For existing MathType objects, run `inspect_mathtype_equations` first and check `integrity`; an online-editor-damaged document must be restored before editing. For unmarked text or OMML, scan, review the source structure and TeX, then mark a working copy. OMML marks use one-based object index and source hash; text marks use exact spans. Preserve surrounding words: mark only the reference number. For in-place conversion, use object-only inline insertion with `numbering: preserve` and `exact_line_spacing: keep`, retaining native fields, tabs, styles and breaks. New display markers alone in their paragraph are for explicitly requested new displays; do not restructure an existing paragraph to fit a tool.
4. Create a schema v1 JSON manifest. Read [workflow-and-schema.md](references/workflow-and-schema.md) for the exact contract and examples.
5. Encode the actual source appearance and grouping. Do not add lead-ins, definitions, units, punctuation, or style corrections. If a feature cannot be reproduced by the selected route, keep it or report that specific limitation rather than applying a convention.
6. Call `render_mathtype_word_document`. Do not edit the same DOCX concurrently in Word. Manifests whose equations plus references exceed `batch_size` (default 40) render in fresh Word sessions with checkpoints; a foreground render runs all of them in one tool call, which can outlast the client's time limit (Codex: 1200 s with the plugin), so for such manifests pass `background: true` and poll `get_mathtype_render_status` while its status is `queued` or `running`, and stop on any other status. On `interrupted`, call render again with the same paths (and `background: true` again) to resume from the last checkpoint. On `failed`, read `error` first: a bad marker, TeX, or validation result needs a corrected manifest or document, which starts the job over.
7. Read the render result's `validation` (for a background job, `result.validation` from `get_mathtype_render_status` once it is `completed`). The bridge validates the saved file against the whole manifest before it publishes the output, so a successful render already carries the `ok: true` report; do not call `validate_mathtype_word_document` again for it. A render is incomplete until that report is `ok: true`. Call the validate tool only to re-check a document changed later, with the same manifest and the render's `existing_number_fields` and `existing_references`.
8. Preserve source equation sizes and styles by default. Use internal Full-size formatting only to match a measured source or an explicit size-change request; `match_context` is not a default. Keep saved readback and structure evidence. Rendering uses current MathType preferences, which may differ from the source, so verify and correct that difference within the selected object. Reopen/render and compare accents, scripts, fonts, size and baseline against the original. Report unresolved differences; structural success is not proof of identical appearance.
9. Report the output path, counts, native number/reference mechanism, validation result, and any limitations.

## Mandatory PowerPoint workflow

1. Preserve the input PPTX and choose a distinct output path.
2. Call `probe_mathtype_powerpoint` once per task. Stop and report the exact failed check when `powerpoint_ready` is false.
3. Put each `{{MATH:id}}` marker alone in a top-level text box. PowerPoint does not support inline external objects.
4. Create a presentation schema v1 manifest, preserve the source according to [equation-fidelity.md](references/equation-fidelity.md), and read [powerpoint-workflow.md](references/powerpoint-workflow.md). If the floating-object renderer cannot retain the source placement/appearance, report that limitation.
5. Call `render_mathtype_powerpoint_presentation`. Its result carries the validation of the saved presentation, which must be `ok: true`; call `validate_mathtype_powerpoint_presentation` only to re-check a presentation changed later.
6. Render every output slide and inspect the full-size image. Structural OLE checks do not prove legibility or absence of overlap.
7. Report that the result contains editable floating MathType OLE objects and that Word-style dynamic numbering/references are unavailable in PPTX.

## MCP tools and their CLI equivalents

The bundled local MCP server (`scripts/mcp_server.py`) exposes the 20 tools below when the host can start a local stdio MCP server. On a host that cannot (for example one whose plugin protocol only accepts remote MCP endpoints), the same scripts run directly from the command line: every tool has a CLI equivalent in [CLI equivalents for hosts without local MCP](#cli-equivalents-for-hosts-without-local-mcp). Operations, checks, outputs and silent Office handling are identical; use whichever route the host supports.

- `probe_mathtype_word`: read-only prerequisite check.
- `configure_mathtype_word_defaults`: persist the packaged default profile and MathType warning preferences. Invoke only when the user asks to configure defaults or during an explicitly requested installation.
- `scan_mathtype_candidates`: read-only scan for text mathematics and indexed Word equations; writes candidates and a source hash.
- `mark_mathtype_document`: replace exact text spans or selected complete OMML objects with markers in a new DOCX; all marks apply or nothing is saved.
- `render_mathtype_word_document`: marker-driven conversion and reference placement; batched, resumable, and optionally in the background.
- `get_mathtype_render_status`: progress, log tail, and final result of a render job, keyed by its output path.
- `validate_mathtype_word_document`: read-only structural validation.
- `update_mathtype_word_fields`: update number/reference fields after moving, adding, or deleting equations.
- `inspect_mathtype_equations`: inspect DOCX object indices, native hashes, relationships, package structure counts (`word_builtin_omath`, `INCLUDEPICTURE` fields, `ooxWord://` targets, `LarkEquation` markers, `w:object` elements) and `integrity` status without Office; pass `baseline_path` to compare OLE fingerprints with an earlier DOCX. Mutating local tools refuse online-editor-damaged sources.
- `diagnose_mathtype_equations`: report each saved object's actual structure without Office or file changes. Bind expected TeX with reviewed `target` selectors and the CURRENT diagnosed document's hash from `inspect_mathtype_equations`; an ordinary render manifest can instead auto-match only unique, exact saved TeX annotations. Never infer correspondence from array order or equal counts. Missing/ambiguous matches stay `unmatched`, run intrinsic checks only, and make `summary.ready` false. Consult `mapping_coverage`, each object's `mapping_status`, and `tex_compared` separately from its verdict (`ok`, `degraded`, `unreadable`); supported native multi-row blocks compare row contents/counts, alignment and exact native marks; a proven multi-row mismatch advises `native_multiline`. Without expected TeX, PILE alignment is unknown rather than wrong. A matched request can still be outside both comparison surfaces. See [diagnosis mapping](references/native-math.md#binding-expected-tex-to-the-correct-object). Advisory only: it never refuses a render or rewrites the file; the next step stays your decision.
- `format_mathtype_equations`: set selected existing objects' internal Full size, verify saved readback and MathML structure, then publish only local changes.
- `replace_mathtype_equations`: replace selected objects using a reviewed donor DOCX, including the matching vector preview, geometry and baseline.
- `replace_mathtype_native_chain`: replace a selected object with a restricted native MathType relation-aligned calculation chain; only simple ASCII letters, digits, `=`, `+` and `-` are encoded, and unsupported structures are rejected.
- `replace_mathtype_native_math`: replace a selected object with a native equation built directly from a TeX subset, so a simple formula does not have to go through Toggle TeX at all. Covered: fraction, radical with or without index, sub/superscript, sum and integral with both limits, `\lim` with its condition, an accent over one character (`\hat`, `\bar`, `\vec`, `\tilde`, `\dot`, `\ddot`, `\breve` — the `EMBELL` inside the `CHAR` record), bold and roman style (`\mathbf`, `\boldsymbol`, `\bm`, `\mathrm` — explicit font/style bindings distinguish upright bold `\mathbf{x}` from bold italic `\bm{x}` / `\boldsymbol{x}`; local replacements retain the target Vector-Matrix font family and verify font/weight/slant after saving; `\mathrm` retains role 129), the verified Greek letters, operators and relations (`\pm \times \cdot \to \infty \ge \le \ne \approx`), and upright function names (`\sin \cos \tan \log \ln \exp \max \min`). One row per equation. Native arguments stop at one token or a complete braced group; never move a following script into an unbraced argument. Unsupported prime notation, stretch delimiters and whole-template scripts are refused before Office starts; preserve them through a supported existing route or reviewed donor. Do not delete modifiers or change grouping to force acceptance. Matrices, cases, multi-row alignment, an accent over more than one character, the accents MathType stores with no `EMBELL` (`\acute`, `\grave`, `\check`, `\overline`, `\underline`), a style command around a template, and a style applied to a character class whose typeface has not been measured are refused with an error naming the construct, so consider an applicable Toggle TeX, native-chain, native-multiline or faithful reviewed donor route; if no silent route preserves the source, report the limitation. Method and its evidence: [native-math.md](references/native-math.md).
- `replace_mathtype_native_multiline`: replace a selected object with a native multi-row `PILE`. Supply TeX rows separated by `\\`, optionally wrapped in `\begin{aligned}`, `\begin{split}` or `\begin{gathered}`. Each row uses the single-row TeX surface. With exactly one top-level `&` in every row, the writer preserves its position as a nonprinting native alignment mark (even before a second relation or a non-relation symbol); without marks, `align_a=4` automatically aligns on the first relation. `gathered` uses `align_a=2` to centre rows. Multiple marks per row, mixed marked/unmarked rows, marks inside groups/scripts/template arguments, escaped `\&`, any `&` in `gathered`, and matrix-like environments are refused before Office starts. Do not delete or move source markers to force acceptance; use a reviewed donor or user-performed manual editing for unsupported layouts. See [native-math.md](references/native-math.md#multi-row-replace_mathtype_native_multiline).
- `replace_mathtype_equation_beside`: replace a selected object with one built beside it and verified before the original is dropped. The marker goes in the run right after the target, inheriting that run's formatting, so the replacement comes out at the original's size and baseline; Toggle TeX then builds the object from the plan's TeX. The original is removed only when the new object parses, kept no untranslated command as red text, drew no replacement diamond and is not empty — a refused render therefore leaves the equation untouched and the source file unwritten. A size the paragraph owns is not configurable here: `full_size_pt` must be `match_context`. The removed object's OLE part and preview also leave the package with their relationships, so replacing an equation does not grow the file by a copy of the old one; a part another object still uses is kept. Use it for the constructs the byte writers refuse but MathType itself translates, which is most of tier `C`.
- `classify_mathtype_tex`: read-only native-writer check; no MathType, Word or document. `A` = single-row writer accepts, `B` = only multi-row accepts, `C` = neither accepts. On `C`, select an appropriate established renderer or reviewed donor from the unassessed `fallback` options and verify its result. A refusal neither invalidates an established render nor requires manual editing. Keep all automation silent.
- `probe_mathtype_powerpoint`: verify the desktop PowerPoint and MathType 7 integration.
- `render_mathtype_powerpoint_presentation`: replace marker-only text boxes with centered, editable MathType OLE objects.
- `validate_mathtype_powerpoint_presentation`: verify expected named OLE objects, centering, and resolved markers.

### CLI equivalents for hosts without local MCP

Run the same bridge and job runner directly from the installed skill folder. Set `$skill` to that folder (it holds `SKILL.md` and `scripts\`), pass absolute paths, and quote any path that contains spaces. Below, `mathtype-word.ps1 -Action <action>` stands for the full invocation:

```powershell
pwsh.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $skill\scripts\mathtype-word.ps1 -Action <action> ...
```

```powershell
# Resolve these variables from the user's attached or repository files; never reuse a sample path literally.
pwsh.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File scripts\mathtype-word.ps1 -Action probe
pwsh.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File scripts\mathtype-word.ps1 -Action scan -InputPath $draftDocx -OutputPath $candidatesJson
pwsh.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File scripts\mathtype-word.ps1 -Action mark -InputPath $draftDocx -OutputPath $inputDocx -MarksPath $marksJson
python scripts\mathtype_batch.py render --input $inputDocx --output $outputDocx --manifest $manifestJson --batch-size 40
python scripts\mathtype_batch.py status --output $outputDocx
pwsh.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File scripts\mathtype-word.ps1 -Action validate -InputPath $outputDocx -ManifestPath $manifestJson
```

| MCP tool | CLI command |
| --- | --- |
| `probe_mathtype_word` | `mathtype-word.ps1 -Action probe`; with `check_native_formatting: true` also run `-Action probe-native-format` and require both `ok: true` |
| `probe_mathtype_powerpoint` | `mathtype-word.ps1 -Action probe-pptx` |
| `configure_mathtype_word_defaults` | `mathtype-word.ps1 -Action configure-defaults` |
| `scan_mathtype_candidates` | `mathtype-word.ps1 -Action scan -InputPath <docx> -OutputPath <candidates.json>` |
| `mark_mathtype_document` | `mathtype-word.ps1 -Action mark -InputPath <docx> -OutputPath <marked.docx> -MarksPath <marks.json>` |
| `render_mathtype_word_document` | `python $skill\scripts\mathtype_batch.py render --input <docx> --output <out.docx> --manifest <manifest.json>` (add `--batch-size N`, `--overwrite`, `--no-resume` or `--partial-manifest` to match the tool options) |
| `get_mathtype_render_status` | `python $skill\scripts\mathtype_batch.py status --output <out.docx>` (add `--cleanup` to delete job state) |
| `validate_mathtype_word_document` | `mathtype-word.ps1 -Action validate -InputPath <out.docx> [-ManifestPath <manifest.json>] [-NumberingMode auto\|simple\|chapter\|section\|chapter_section] [-ExpectedRemainingOmml N] [-PartialManifest] [-ExistingNumberFields N] [-ExistingReferences N]` |
| `update_mathtype_word_fields` | `mathtype-word.ps1 -Action update -InputPath <docx> [-OutputPath <out.docx>] [-Overwrite]` |
| `render_mathtype_powerpoint_presentation` | `mathtype-word.ps1 -Action render-pptx -InputPath <pptx> -OutputPath <out.pptx> -ManifestPath <manifest.json>` |
| `validate_mathtype_powerpoint_presentation` | `mathtype-word.ps1 -Action validate-pptx -InputPath <out.pptx> -ManifestPath <manifest.json>` |
| `inspect_mathtype_equations` | `python $skill\scripts\mathtype_local.py inspect --input <docx> [--baseline <baseline.docx>]` |
| `diagnose_mathtype_equations` | `python $skill\scripts\mathtype_local.py diagnose --input <docx> [--manifest <manifest.json>]` |
| `format_mathtype_equations` | `python $skill\scripts\mathtype_local.py format --input <docx> --output <out.docx> --manifest <plan.json> [--overwrite]` |
| `replace_mathtype_equations` | `python $skill\scripts\mathtype_local.py replace --input <docx> --output <out.docx> --manifest <plan.json> --donor <donor.docx> [--overwrite]` |
| `replace_mathtype_native_chain` | `python $skill\scripts\mathtype_local.py native-chain --input <docx> --output <out.docx> --manifest <plan.json> [--overwrite]` |
| `replace_mathtype_native_math` | `python $skill\scripts\mathtype_local.py native-math --input <docx> --output <out.docx> --manifest <plan.json> [--overwrite]` |
| `replace_mathtype_native_multiline` | `python $skill\scripts\mathtype_local.py native-multiline --input <docx> --output <out.docx> --manifest <plan.json> [--overwrite]` |
| `replace_mathtype_equation_beside` | `python $skill\scripts\mathtype_local.py beside --input <docx> --output <out.docx> --manifest <plan.json> [--overwrite]` |
| `classify_mathtype_tex` | no subcommand: `python -c "import sys, json; sys.path.insert(0, r'<skill>\scripts'); import mtef_tier; print(json.dumps(mtef_tier.classify(r'<tex>')))"` |

Notes that the MCP schema would otherwise enforce:

- Output contract: every command prints one ASCII JSON object on its last stdout line; exit code 0 means `ok: true`. On failure read `error` first and fix the input (a stale or missing hash, a refused construct, a wrong `full_size_pt`) instead of retrying the same command.
- Plan and manifest files have the same shape as with MCP. Build local edit plans from `inspect` output (`source_sha256` and each target's `part`, `index`, `native_sha256`); the `mathtype_local.py` actions take the local edit plan, not the render manifest.
- `render_mathtype_word_document` with `background: true` has no CLI flag. Either run the render in the foreground (it blocks until the job completes or fails), or start it detached (`Start-Process python -ArgumentList ...`, quoting arguments that contain spaces) and poll `mathtype_batch.py status --output <out.docx>` exactly like `get_mathtype_render_status`. Running `render` again with the same paths resumes from the last checkpoint.
- `configure_mathtype_word_defaults` changes user-wide MathType warning preferences; run it only when the user asked for that, as with MCP.
- The bridge still refuses a second concurrent job, and every operation stays silent (hidden Word/PowerPoint instances); calling the CLI instead of MCP changes none of that. If a command fails with a permission error, report it — do not switch to visible UI automation.

Without Python, `-Action render` on the bridge renders in one Word session; use it only for manifests of at most 40 equations plus references. Every command prints one ASCII JSON line.

## Manifest decisions

- Use stable ASCII IDs such as `energy_balance` or `eq_motion_x`.
- Use collision-resistant visible markers such as `{{MATH:eq_motion_x}}` and `{{EQREF:eq_motion_x}}`.
- Each marker must occur exactly once. Never reuse a marker.
- Map `inline` to `layout: "inline", numbered: false`.
- Map `display` to `layout: "display", numbered: false`.
- Map `display_numbered` to `layout: "display", numbered: true`.
- Map each `reference` occurrence to its own unique `references[].marker`; multiple markers may target the same numbered equation.
- Preserve the source numbered state. A later reference is not permission to create a number; ask if the requested dynamic reference has no existing numbered target.
- Only display equations may set `numbered: true`. Never create a reference to an unnumbered equation.
- Every reference target must exist and be numbered.
- Keep the JSON TeX string free of CR/LF; express a supported in-environment row break with `\\`. This does not mean flatten a source multi-line displayed equation into one line. Prefer MathType-compatible TeX primitives, and avoid the commands MathType does not translate ([troubleshooting.md](references/troubleshooting.md#tex-that-toggle-tex-does-not-translate)), such as `\bm`, `\widetilde`, `\lvert`, `\iff`, `\Longrightarrow`, `\lceil`, and `aligned`. `\bm` is the one exception worth planning for: rendering still cannot translate it, but the native single-row route writes bold italic directly, so `\bm{x}` is reachable when the row is otherwise inside that surface. A native MathType line break and its relation alignment are not exposed through Toggle TeX. If the source uses native broken lines with left-aligned right-hand sides, do not claim an `array` substitutes for that structure: `\begin{array}{rcl}` is only a degraded TeX-compatible approximation whose right-hand cells may center and whose relation alignment is not MathType-native. A verified simple ASCII calculation chain can be converted after rendering through the restricted local `replace_mathtype_native_chain` route; a multi-row block can be written with `replace_mathtype_native_multiline` as one native `PILE`. Preserve one explicit top-level `&` per row as a native nonprinting alignment mark: it selects that exact position, including a second relation or a non-relation symbol. Without any `&`, the tool uses automatic relation alignment; `gathered` centres the rows. Do not remove or move source markers. Multiple markers, mixed marked/unmarked rows, and marks inside groups or template arguments are refused before Office starts; preserve such layouts through a reviewed donor or user-performed manual editing. See [native-math.md](references/native-math.md#multi-row-replace_mathtype_native_multiline) for the verified boundary. Explicit native styles follow the reviewed TeX; they do not authorize restyling other symbols. Unknown target fonts, non-ASCII font names, bold-math operators and styled templates require a reviewed donor or a reported limitation. A single-row formula inside the `replace_mathtype_native_math` surface can skip rendering entirely: that route writes the native MTEF itself, so no Toggle TeX object and no Office session are needed for the structure. Otherwise report the limitation or use a reviewed MathType donor. Put an accent inside a bold command (`\boldsymbol{\tilde{M}}`, `\mathbf{\hat{x}}`), not around it: Word's PDF export drops an accent drawn around a bold symbol. Do not depend on document preambles, user macros, packages, `\label`, or `\ref`.
- Escape backslashes correctly in JSON. For example, TeX `\frac{a}{b}` is JSON string `"\\frac{a}{b}"`.
- `numbered` defaults to `false` and `references` may be omitted. For existing-source conversion, explicitly set `numbering: "preserve"` and `exact_line_spacing: "keep"`. The legacy renderer otherwise defaults to simple numbering and may relax exact heights; do not trigger those changes without a matching user request. Report any clipping instead of silently changing surrounding layout.

## Numbering and reference policy

The bundled default mirrors the requested Format Equation Numbers configuration:

- Simple Format.
- Chapter Number off.
- Section Number off.
- Equation Number on, Arabic `1,2,3,...`.
- Enclosure on, parentheses.
- Separator off.
- New equation numbers and Whole document.
- Update equation numbers automatically on.
- Warn when inserting first equation number on.
- Warn when inserting equation references off.
- Use format as default for new documents on within this agent workflow.

The bridge temporarily suppresses blocking dialogs during headless automation and restores the user's warning preferences afterward. It writes the requested native format to the document only; standalone validation/update can infer the existing scheme. It normalizes to `(n)` only in simple mode. Read [numbering-and-references.md](references/numbering-and-references.md) before diagnosing or manually repairing a field.

## Editing existing documents

- Inspect existing objects and use the local edit tools for replacement, internal size, or a restricted native calculation chain. Use markers for new equations; the marker renderer cannot directly rewrite an existing OLE object's internals.
- Record the `inspect_mathtype_equations` `fingerprint`, `structure` and `integrity` before edits. After any save, inspect with `baseline_path` pointing to the pre-edit DOCX and review `baseline_comparison`: non-formula edits must preserve the object count, ordered `native_sha256` sequence and preview format with no new alerts; an authorized equation edit may change only its planned targets. Never deliver a `online_editor_damage_suspected` source or a save whose baseline comparison is not preserved for the authorized scope; restore a clean copy.
- Preserve the selected source's internal size and visible typography. For conversion, use measured source properties rather than a presumed standard. Choose `full_size_pt: "match_context"` only if matching nearby body size is explicitly requested; ambiguous context then requires an explicit pt value.
- Word font size, `ScaleWidth`/`ScaleHeight`, and visual shrinkage are not internal-size evidence. A zero scale readback does not establish 100% scaling. Require the saved internal Full-size report.
- Internal-size formatting reads source/saved MTEF preferences directly without copying equations to the system clipboard; unknown preference records fail without a clipboard fallback. This does not cover the inherited PowerPoint clipboard transfer; warn the user before that route.
- Local formatting changes only Full, preserving the object's other saved preferences. Never change global MathType defaults to format a single document.
- For internal Full-size work, call `probe_mathtype_word` with `check_native_formatting: true` and require its `native_formatting.ok`. Start with `format_mathtype_equations`, which uses the installed native SDK directly. Do not first attempt `MTFormatEquations.DoFormatEquations`, `MTInitAPI`, or repair DLL paths by trial and error: that auxiliary VBA/WLL formatting path failed on the tested 7.8.2 host. This is not evidence that ordinary Toggle TeX/number/reference macros are unusable. See [local-equation-edits.md](references/local-equation-edits.md#first-use-and-sdk-preflight).
- Rendering converts only the marked ranges: existing MathType objects stay byte-identical, and validation expects the document's existing numbers and references plus the manifest's (`existing_number_fields` and `existing_references` in the render result).
- Never use broad find/replace on TeX fragments or equation text.
- After reordering or deleting numbered equations, call `update_mathtype_word_fields`, then validate again.
- Do not unlink, flatten, or convert the MathType fields or OLE objects.
- Do not overwrite a locked file. Ask the user to close it or select another output path.

## Advanced ribbon operations

The screenshot-level workflow also includes symbol palettes, equation browsing, preferences, whole-document formatting, conversion, export, MathPage, and help. Read [advanced-ribbon-operations.md](references/advanced-ribbon-operations.md) before using any of them. The MCP surface intentionally automates only the deterministic subset; interactive or whole-document commands require explicit scope, a preserved source, and visual review.

## PowerPoint boundary

- Use desktop **MathType for Windows**, not the Microsoft 365 task-pane add-in.
- Treat every PowerPoint equation as a floating object; there is no inline OLE placement.
- Keep Word, PowerPoint, and MathType hidden. The bridge uses hidden Word conversion and briefly transfers the OLE object through the Windows clipboard, replacing what the user had copied, without mouse, keyboard, focus, `AppActivate`, or `SendKeys`.
- Do not open Word yourself for a PPTX job. `render_mathtype_powerpoint_presentation` launches one hidden Word conversion instance owned by the bridge; after the job, the set of `WINWORD` process IDs must return to its pre-job baseline.
- Ask the user to save and close a presentation they have open before rendering or validating it; the bridge refuses a presentation that is already open in PowerPoint.
- Do not promise MathType-native PowerPoint equation numbering or cross-references. Keep those features in Word, or ask the user to accept a clearly labeled static slide annotation.
- Do not rasterize equations. A valid PPTX output retains `Equation.DSMT4` and opens in desktop MathType when edited.

## Validation gates

Treat any of these as a failed deliverable:

- Missing `Equation.DSMT4` objects.
- An `inspect_mathtype_equations` `integrity.status` of `online_editor_damage_suspected`, including `INCLUDEPICTURE` fields wrapping OLE objects, `ooxWord://` targets or `LarkEquation` markers; or a baseline comparison that is not `preserved` for the authorized edit scope (new alerts, lost/changed native sequence, lost previews or unexpected structure changes).
- Any Word built-in `OMath` object when the requested equations must all be MathType; for a local conversion, a count different from the manifest's explicit `expected_remaining_omml`.
- A numbered equation without `MACROBUTTON MTPlaceRef`, hidden/current `SEQ MTEqn`, or parentheses.
- A current `MTSec` or `MTChap` component when simple-number mode was requested. These components are legitimate for MathType chapter/section numbering.
- A reference without `GOTOBUTTON`, nested `REF`, or a live `ZEqnNum...` bookmark.
- Remaining `{{MATH:...}}`, `{{EQREF:...}}`, or `equation reference goes here` text.
- Non-sequential equation values starting from 1 in simple-number mode. Chapter/section numbering restarts according to its native breaks.
- `Error! Reference source not found.`
- A manifest equation whose MathType object holds untranslated TeX (red text) or an unmapped symbol (a diamond).

## Failure handling

- If probe fails, use [troubleshooting.md](references/troubleshooting.md); do not silently fall back.
- If `inspect_mathtype_equations` reports `online_editor_damage_suspected`, stop: preserve the damaged file for diagnosis, restore from the original or a clean backup, and continue on a local copy. Local mutating commands refuse such a source; never reinterpret `INCLUDEPICTURE`-wrapped OLE objects as ordinary images.
- If Toggle TeX does not create exactly one `Equation.DSMT4` object, preserve the input, stop, and report the equation ID and TeX.
- If MathType fails to create or resolve `MTReference`, preserve the failed output only for diagnosis and do not present it as complete.
- If the MCP watchdog reports a timeout, record `bridge_office_pids`, `isolated_office_processes_terminated`, `new_office_pids_left_running`, and the cleanup result, verify the warning preferences were restored (`%APPDATA%\MathTypeForWordAgent\warning-preferences.json` absent means the user's values are back; present means the next render, render-pptx, or configure-defaults call restores them when it takes the bridge lock), then retry only the smallest fixture once before escalating. For `render_mathtype_word_document`, these keys are in the `timeouts` list of the render result, successful or failed, or of `get_mathtype_render_status`; other tools report them at the top level. The watchdog terminates only Office processes the bridge logged as its own; it never terminates other new Word or PowerPoint windows.
- A bridge killed before it finishes (with its MCP server, or by ending a background job's process, the `pid` in its status) skips its own cleanup. The next render, render-pptx, or configure-defaults call ends the hidden Word or PowerPoint that the killed run launched (unless it now shows a document window or a slide show) and restores the warning preferences when it takes the bridge lock.
- If validation names untranslated TeX or a diamond, replace that command using [troubleshooting.md](references/troubleshooting.md#tex-that-toggle-tex-does-not-translate) and render again from the preserved input. When no supported form exists, split the expression or ask for a MathType-authored source equation.
- Word COM is single-user desktop automation. Do not run two render jobs concurrently in the same Windows profile. The job runner refuses a second Word render job, and the MCP tools `render_mathtype_powerpoint_presentation` and `configure_mathtype_word_defaults` are refused while a Word render job is active. A direct `mathtype-word.ps1 -Action render-pptx` or `-Action configure-defaults` call is not checked: do not start one while `python scripts\mathtype_batch.py status --output <docx>` reports `queued` or `running`.

## Reference routing

- Word inline/display, grid/baseline, OMML conversion and continuation policy: [word-layout-policy.md](references/word-layout-policy.md)
- Existing-object inspection, internal size, local replacement and mixed paragraphs: [local-equation-edits.md](references/local-equation-edits.md)
- Manifest design and end-to-end examples: [workflow-and-schema.md](references/workflow-and-schema.md)
- Native field anatomy and Format Equation Numbers behavior: [numbering-and-references.md](references/numbering-and-references.md)
- Scope, faithful source typography and source-preserving TeX/MathML: [equation-fidelity.md](references/equation-fidelity.md)
- Word-character boundary, mathematical accents and `ŷ`: [inline-representation.md](references/inline-representation.md)
- Terminal selection plus Claude Code, Claude Desktop, Codex, and ChatGPT Desktop setup: [installation-matrix.md](references/installation-matrix.md)
- Errors, recovery, and fallback boundary: [troubleshooting.md](references/troubleshooting.md)
- MathType ribbon capability matrix and guarded interactive commands: [advanced-ribbon-operations.md](references/advanced-ribbon-operations.md)
- PowerPoint manifest, floating-object workflow, and validation: [powerpoint-workflow.md](references/powerpoint-workflow.md)
