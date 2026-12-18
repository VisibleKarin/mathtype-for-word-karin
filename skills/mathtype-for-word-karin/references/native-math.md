# Native math: writing MathType equations without Toggle TeX

`replace_mathtype_native_math` builds the MTEF 5 record chain itself and hands it to the
installed MathType SDK, which writes the OLE object. The equation never passes through
Toggle TeX, so there is no Word document to render, no marker to place and no clipboard.

Without local MCP, the same writer and its companions run from the command line:
`python scripts\mathtype_local.py native-math`, `native-multiline`, `beside` and `diagnose`
(see "CLI equivalents for hosts without local MCP" in `SKILL.md`).

## When to use it

This route is a fallback, not the default: the established Toggle TeX / donor routes run
first, and this one is used only when they cannot deliver the expression (see the channel
priority in `SKILL.md`). Placeholders created in step 3 are cheap by design — the object only
has to exist, its content is overwritten.

- A single-row formula inside the covered surface, replacing an existing object that
  `inspect_mathtype_equations` already reported (the plan needs `part`, `index` and
  `native_sha256`).
- A batch of such replacements in one document — the plan is a list of operations and each
  target is verified independently.

Use Toggle TeX instead when the formula needs a construct the surface refuses (matrices,
cases, fences that must stretch, the accents MathType stores without an `EMBELL` record), and
`replace_mathtype_native_multiline` when the
formula is genuinely multi-row with its rows aligned on one relation sign. That second tool
is not a variant of this one: it wraps the same single-row surface per row inside a native
`PILE`, so a row can hold a fraction while the block as a whole still aligns on `=`.

## Covered surface

| Construct | TeX | MTEF |
| --- | --- | --- |
| fraction | `\frac{a}{b}` | `TMPL` 11 |
| radical | `\sqrt{x}`, `\sqrt[3]{x}` | `TMPL` 10, variation `0x01` only when an index is present |
| sub / sup / both | `x_1`, `x^2`, `x_1^2` | `TMPL` 27 / 28 / 29 |
| sum, integral | `\sum_{i=1}^{n} i`, `\int_0^1 x dx` | `TMPL` 16 / 15, variation `0x70` / `0x31` |
| limit | `\lim_{x \to 0}` | `TMPL` 23, variation `0x10` |
| Greek | `\alpha \beta \gamma \theta \lambda \pi \Delta` | typeface 132 / 133 |
| operators, relations | `+ - = \pm \times \cdot \to \infty \ge \le \ne \approx` | typeface 134 with a Symbol-font slot byte |
| upright functions | `\sin \cos \tan \cot \log \ln \exp \max \min` | typeface 130, option `0x02` on the first letter |
| accent on one character | `\hat{x}`, `\bar{y}`, `\vec{v}`, `\tilde{n}`, `\dot{q}`, `\ddot{x}`, `\breve{a}` | `CHAR` with option `0x01`, then `EMBELL` `06 00 <type>` inside it |
| bold upright | `\mathbf{x}` | explicit `FONT_STYLE_DEF`, style bits 1 |
| bold math | `\boldsymbol{x}`, `\bm{x}` | explicit `FONT_STYLE_DEF`, bits 3 for Latin variables/lower Greek; bits 1 for digits/upper Greek |
| roman | `\mathrm{d}` | typeface 129 |

The accent type byte is measured per command, not inferred: each command was rendered through
Toggle TeX on 7.8.2.441 and the object's bytes read back.

| Accent | Type byte |
| --- | --- |
| `\dot` | `0x02` |
| `\ddot` | `0x03` |
| `\tilde` | `0x08` |
| `\hat` | `0x09` |
| `\vec` | `0x0B` |
| `\bar` | `0x11` |
| `\breve` | `0x14` |

`\hat{x}` therefore serializes as `02 01 83 78 00 | 06 00 09 | 00`: a `CHAR` record carrying
`x` (typeface 131, option `0x01`), the three-byte `EMBELL` inside it, and the one `END` that
closes the `CHAR`. The `EMBELL` carries no `END` of its own. MathType saves that back unchanged,
and its own MathML export reads `<mover accent='true'><mi>x</mi><mo>^</mo></mover>`.

### Explicit bold and italic, independent of the Vector-Matrix setting

Typeface 135 is MathType's **Vector-Matrix role**, whose font, bold and italic settings are
configurable. It does not mean fixed bold italic. The old writer mapped `\mathbf`,
`\boldsymbol` and `\bm` to that role; on this machine all three therefore became bold upright.

Since 2026-12-09 the native writer uses equation-local `FONT_DEF` / `FONT_STYLE_DEF` records
and negative typefaces (biased bytes 127/126), explicitly distinguishing the commands:

| Reviewed TeX | Explicit output |
| --- | --- |
| `\mathbf{x}` | bold upright, style bits 1 |
| `\bm{x}`, `\boldsymbol{x}`, `\bm{\alpha}` | bold italic, style bits 3 |
| `\bm{1}`, `\bm{\Delta}` | bold upright; bold math does not italicize digits/upper Greek |
| `\bm{\hat{x}}`, `\mathbf{\hat{x}}` | same respective styles, retaining the independent accent |
| `\mathrm{x}`, `\mathrm{1}` | existing roman role 129 |
| `\mathbf{+}` | unchanged operator role 134, matching MathType's translator |

These are input-command meanings, not a policy to restyle a manuscript. Supply commands
matching the reviewed source, or use a reviewed donor for a layout outside this surface.
Both bold styles can coexist in one row or multi-row block. Local replacements read the
selected object's Vector-Matrix **font family** and retain it for the explicit bold glyphs;
they do not change global preferences or redefine User 1 / User 2. If that family cannot be
resolved, or its name is outside the verified ASCII-name encoding, stop before Office starts.
The standalone byte builder's default family is Times New Roman for static classification;
it does not override the target-font check performed by local replacement tools.

Save/reopen validation now resolves each explicitly styled glyph's font family and bold/
italic bits, so unchanged character/typeface IDs cannot hide a wrong slant. Equivalent font
definition renumbering is allowed. PDF checks on 7.8.2.441 confirmed real Bold/BoldItalic
font faces, including mixed styles, Greek, accents, scripts and the original multi-row case;
an Arial probe also retained that family. MathML alone is insufficient: explicit font styles
may export as plain `mi` without `mathvariant` even while the OLE preview is correctly styled.

Coverage remains characters and single-character accents, with one explicit bold font family
per object. A styled template (`\bm{\frac{a}{b}}`), a bold-math operator (`\bm{+}` or
`\boldsymbol{x+y}`), arbitrary mixed font families, and `\mathrm{\alpha}` / `\mathrm{+}` are
not verified and are refused rather than guessed. Operators outside a bold command remain
in their original roles. Toggle TeX still does not translate `\bm`; this fix is in the native
single-row and multi-row routes.

### Argument binding and refusal before writing

The native front end is a restricted TeX reader, not a general TeX engine. An argument is
one bare character/supported zero-argument command, or a complete `{...}` group. Reading
that argument does not consume the following `^` / `_`. For example, `\frac23` remains
supported, `\frac2{3^2}` deliberately puts the power in the denominator, and `x^\alpha_1`
puts both scripts on `x`. Compound command arguments must be braced, e.g.
`x^{\frac{1}{2}}`; unbraced compound arguments are refused.

`\frac23^2` means a power on the **whole fraction**, not `\frac{2}{3^2}`. Whole-template
scripts remain outside this writer's verified surface, so that input is refused before
Office starts. Do not move the power into the denominator or add/remove source parentheses
to make it pass. Use a supported existing route or a reviewed donor for the original layout.

Stretch delimiters (`\left` / `\right`) and mathematical prime notation (`x'`, `x′`,
`x^\prime`, including repeated primes) are also refused. Their commands/symbols are never
dropped or replaced with fixed-size parentheses or literal apostrophes. Bare literal
parentheses still represent fixed-size parentheses only. Unsupported TeX syntax tokens,
control characters, and duplicate sum/integral limits are not emitted or silently overwritten.

Single-row and multi-row replacement both perform these checks for the whole plan before
launching Office. If a later operation fails, earlier operations are not partially published;
the source and requested output remain untouched. Save/reopen checks establish consistency
with the generated MTEF, not independent proof of TeX meaning; regression cases also check
argument binding against explicit expected structures and MathType's saved MathML.

Refused with an explicit error: matrices, cases, `aligned`, any multi-row input, n-ary without
both limits, scripts on a multi-character base (`\sin^2`), an accent over more than one
character (`\hat{xy}` — MathType stores the mark inside a single `CHAR`), the accents that
come back from Toggle TeX with no `EMBELL` at all (`\acute`, `\grave`, `\check`, `\overline`,
`\underline`), a style command around a template, and a style/character combination whose
typeface has not been seen. Refusal is deliberate — the writer only emits bytes it has seen
MathType produce.

## Multi-row: `replace_mathtype_native_multiline`

Same writer, one level up. Input is TeX rows separated by `\\`; a surrounding
`\begin{aligned}`, `\begin{split}` or `\begin{gathered}` is accepted and stripped. Each
row is parsed by the surface above, so a row may carry a fraction, radical, scripts,
sum/integral or `\lim`.

An explicit `&` is **not discarded**: one top-level `&` per row becomes MathType's native,
nonprinting alignment mark (`CHAR`, typeface 151, MTCode `0xEF00`). MathType's `align_a=4`
honours that mark instead of choosing the first relation. For example,
`\begin{aligned}x=1&=y\\p+q&=z\end{aligned}` aligns the **second** `=` of the first row with
the `=` of the second. Marks may also precede a non-relation symbol (`a+b&+c\\x&+y`) or sit
at a row's start/end. They must be between complete formula elements, outside groups,
scripts and template arguments. The existing `target`, `tex`, `full_size_pt` plan is unchanged.

The tool distinguishes three alignment modes in its evidence (`native_alignment`):

| Source | `align_a` | Evidence | Meaning |
| --- | --- | --- | --- |
| `aligned`, `split`, bare rows, exactly one `&` in every row | 4, plus native marks | `marker` | align at the specified positions, even with several `=` signs in a row |
| Same wrappers, no `&` anywhere | 4 | `relation` | automatic alignment on the first relation in each row |
| `gathered`, no `&` | 2 | `centre` | centred stack: every row centred, nothing to align on |

The records are one `PILE` (`options` 0, `align_b` 1 top) with one `LINE` per row:

```
4 0 4 1                     PILE, align_a=4 relation  (or 4 0 2 1 for a centred stack)
  1 0 <chars> 0             row 1
  1 0 <chars> 0             row 2
  0
```

`align_a` is read off the preview, not guessed: the same three unequal-width rows written with
1 / 2 / 3 came back flush left, centred and flush right, and 4 falls back to left when no row
holds a relation. Measured on 7.8.2.441 with `\begin{gathered} a+b+c+d+1 \\ xy \\ p \end{gathered}`
written into a real object: MathType saved it back as `PILE 4 0 2 1` byte-identical, the WMF
preview is a centred stack, and the document opens with one object.

Verified live on 7.8.2.441: four relation blocks (plain chain, fractions on both sides, `\sum`
with a fraction, `\sqrt` with Greek) came back byte-identical through `mtef_read.compare`, the
exported MathML is an `mtable` with one `mtd` per row, and the WMF preview of the written
object shows the equals signs vertically aligned. Full size readback, unselected-part
byte-identity and outside-target XML preservation all pass.

Refused, each with its own reason: `alignat` and a row with two `&` (this writer verifies only
one alignment point per row), mixing marked and unmarked rows, a mark inside a group/script/
template argument, escaped `\&` (a visible symbol, not an anchor),
`array`/`matrix`/`pmatrix`/`cases` (a real grid, saved as `MATRIX`), a single
row (use the single-row tool), bare rows with no relation at all (nothing to align — wrap them in
`\begin{gathered}` instead), an `&` inside `gathered` (one cell per row), an empty row in the
middle, and nested environments. Review the source and applicable established rendering
or faithful donor routes for those layouts; a refusal is not a desktop-control instruction.

Alignment-mark support was measured on 2026-12-09 with MathType 7.8.2.441: typeface **151**
and code `EF00` survive SDK save/reopen, MathML contains `malignmark`, and Word's PDF export
aligns the chosen second/third relation. Typeface 152 can export the same MathML element yet
still aligns on the first relation in the preview, so MathML alone is insufficient evidence.
The publisher compares the saved MTEF, including each mark's position and typeface, before
publishing. It does not claim several independent columns or arbitrary TeX alignment support.

Note where this surface came from: Toggle TeX does **not** translate `aligned`, `split` or
`gathered` at all — on 7.8.2.441 it leaves them as red text inside the object. The `PILE` shape
is written from the MTEF record, then proven by the round-trip and the preview, not by asking
MathType to convert the same LaTeX.

Row text readback differs by row content: rows of plain characters are also compared against
the exported MathML rows, while rows carrying templates rely on the record comparison alone —
`chain_mathml_rows` flattens a fraction to its digits, so comparing that text would be a
weaker check than the bytes.

## How the surface was established

1. MathType 7.8.2.441 was asked to render 30 constructs through Toggle TeX, one document each,
   and every successful object was read back record by record into
   `构造模板采集-261208/mtef-template-library.json`.
2. `scripts/mtef_nodes.py` reproduces those chains; `scripts/mtef_read.py` walks a saved object
   the same way the bridge does (variable-length preference records included, never a fixed
   offset).
3. Offline check: all 26 comparable harvested constructs rebuild to an identical structure,
   variation bytes included.
4. Live check: 11 formulas were written into a real object, saved by MathType, and compared
   again. MathType's own MathML export was read for every case, e.g.
   `\frac{x^2+1}{\sqrt{3}}` came back as `mfrac(msup(x,2)+1, msqrt(3))`.

## Size scopes and readback

MTEF size instructions change a stream-wide state. Closing a template or starting another
row does not restore the caller's size. The writer therefore tracks each row and template
slot's intended context: scripts descend from Full to Script to ScriptScript, fraction slots
keep their enclosing size, and the glyph of a nested large operator uses SubSymbol. Later
content resumes its enclosing size, including content inside a script; it is not blindly
reset to Full. This applies to both the single-row and multi-row writers.

Saved comparison preserves structure, character identity and every character's effective
logical size (or explicit size/delta). MathType may remove redundant `FULL`/`SUB` instructions,
but they are normalized only when every character's effective size is unchanged. `SUB` is a
size instruction, not a disposable slot separator. Missing a meaningful `SUB` now fails
readback even when the tokens and template tree still match.

Full-size readback alone does not certify local script/row sizes. Six nested single-row
examples were checked against independent Toggle TeX controls on 7.8.2.441, including a
fraction and a sum inside an exponent. Word-exported PDFs were also reviewed; the saved
record comparison does not replace visual review.

## Which tier a formula is in, before doing any work

`classify_mathtype_tex` dry-runs both writers on the TeX and answers `A`, `B` or `C`. Because it
is a dry run, the answer is the writers' own behaviour rather than a second opinion that could
drift; it needs no MathType, no Word and no document.

| Tier | Meaning | Next step |
| --- | --- | --- |
| `A` | the single-row writer accepts it | Native single-row option; established routes retain their priority |
| `B` | only the multi-row writer accepts it | Native multi-row option, including centred `gathered` |
| `C` | neither native writer accepts it | Review applicable established rendering or a faithful donor; verify the output |

A `C` result carries `construct`, `reason`, `fallback`, and conditional `desktop` hints.
`fallback.status` is `unassessed`: classification does not call Toggle TeX or inspect a donor.
Choose marker rendering for new/marked content, beside rendering for existing objects, or
donor replacement when a faithful reviewed MathType donor is available. These are options,
not promises that a translator accepts arbitrary TeX. Verify saved content, structure,
typography and layout before using a replacement; retain a correct existing object when
only the native writer lacks coverage.

`desktop.needed` is always false at this stage, `desktop.status` is `conditional`, and
`desktop.steps` is empty. Its `why` and `work` describe possible source review or manual
authoring by the user, not required visible automation. If applicable silent routes cannot
preserve the source and no faithful donor is available, report the limitation and request
a user-created donor when appropriate. Do not take over the desktop, use `AppActivate`,
or send keystrokes because a classifier/diagnostic returns a limitation. The legacy Python
constant `TIER_DESKTOP` remains an alias for `C` for import compatibility; its name does
not describe the current routing contract.

Constructs seen so far: `accent` (only the accents with no known byte form, and
an accent over more than one character — `\hat`, `\bar`, `\vec`, `\tilde`, `\dot`, `\ddot` and
`\breve` over a single character are written natively now), `matrix`,
`multi-alignment` (a row with several `&`), `single-row`, `no-relation`, `empty-row`,
`nested-environment`, `malformed`, `other`.

Empty rows, absent relations, nesting and unbalanced braces need review against the source,
not automatic rewriting. Their `cheaper_fix` calls for correcting transcription errors only.
Intentional spacing, nesting and alignment must survive; never delete or flatten them merely
to enter a writer's surface. `gathered` supports centred rows in both the writer and the
diagnostic comparator, so it is not a tier-C limitation.

Both writers return this same payload instead of a bare error string when they refuse an
operation, with the target `index` included, so a caller never has to parse an error message to
find out which equation and which construct blocked the plan.

## Beside placement: `replace_mathtype_equation_beside`

Tier `C` is where the byte writers stop, not where MathType stops. This route lets MathType build the
replacement and keeps the original until that replacement has been checked:

1. A marker run is inserted in the run right after the target object, cloning that run's properties
   and dropping only its `w:position` — the object Word builds there therefore inherits the size and
   font of the equation being replaced, and computes its own baseline.
2. The ordinary render route turns the marker into a real `Equation.DSMT4` object from the plan's
   TeX, so accents, matrices, cases and every other construct Toggle TeX understands are available.
3. Only after that object passes the readback is the original removed, as an XML edit.

Measured on MathType 7.8.2.441 (2026-12-08), one document each, source file never written:

| Original object | Plan TeX | Result |
| --- | --- | --- |
| `\frac{a+b}{2}` | `\hat{x}=1` | 1 object, 20 records, one `EMBELL`, TeX annotation `\hat{x}=1`, size 12.0 pt kept |
| `\frac{a+b}{2}` | `\begin{matrix}a&b\\c&d\end{matrix}` | 1 object, 35 records, one `MATRIX`, size 12.0 pt kept |
| `\frac{a+b}{2}` | `\bm{x}=1` | refused before removal: render validation named `\bm` as red text |

In both successful cases the render's validation saw **two** objects in the carrier — the original and
the new one side by side — which is the placement itself, and the published file held one.

What blocks the removal, and what only warns:

| Check | Blocks | Why |
| --- | --- | --- |
| `mtef_parses` | yes | an unreadable stream is not a formula |
| `no_untranslated_tex` | yes | red text means MathType kept a command it could not translate |
| `no_replacement_glyph` | yes | a diamond is a substituted glyph, not the requested symbol |
| `not_empty` | yes | an object with no characters replaces a formula with nothing |
| TeX annotation differs | no | MathType may rewrite `\frac12` as `\frac{1}{2}`; recorded as a warning |
| Full size differs by > 0.6 pt | no | a layout question, not a broken equation |

Two consequences worth stating plainly. The removed object leaves nothing behind: its OLE part and
preview leave the package together with the two relationships that pointed at them, because dropping
the part alone would leave a relationship aimed at a missing file, which is what actually breaks a
package. A part that another object or another part still uses stays, since breaking a live object
costs more than the kilobytes it saves. Measured on the accent case: `oleObject1.bin` (3584 B) and
`image1.wmf` (974 B) left the archive, the file went from 29087 B to 25353 B, and Word reopened the
result reporting one object. And coverage still stops where Toggle TeX stops: this route reaches the
constructs MathType itself can translate, which is most of `C` but not the commands in
[troubleshooting.md](troubleshooting.md#tex-that-toggle-tex-does-not-translate).

## Operating notes

- `full_size_pt` is required in practice: `match_context` needs neighbouring body text, and a
  document whose only object is the equation has none, so the worker refuses to guess.
- Size, structure and native hash are asserted after the save; a mismatch fails the run instead
  of publishing.
- The bridge needs `HKCU\Software\Design Science\DSMT7\WordCommands` to exist (an empty key is
  enough) on hosts where MathType was reinstalled.

## Knowing whether the previous route actually delivered

`diagnose_mathtype_equations` is the read-only companion to this file. It reads a finished DOCX,
walks each saved object the same way this writer's readback does, and reports one of three
verdicts per object: `ok`, `degraded`, `unreadable`. Within the supported comparison surface,
it compares a reliably matched request against its saved object. This can catch a failure
that a render report cannot: a construct that saved with less structure than requested.
Matching a request and verifying its mathematical structure are separate checks.

- It runs on the package only — no Office, no clipboard, nothing rewritten.
- It never changes a tool's result. Whether a degraded object is re-done through an applicable
  silent route, left for source review, or replaced from a faithful donor is the caller's decision; diagnosis is
  a separate call rather than a stricter renderer. Tightening the renderer would start rejecting
  manifests it accepts today.
- `suggested_channel: native_math` or `native_multiline` identifies the corresponding
  supported writer when a mismatch is found. `review_routes` means further options remain unassessed, with the same
  `fallback` contract as classification. It is used when comparison is unsupported, a
  matrix needs further review, or a known source must be recreated after unreadable data.
  Native-writer refusal does not invalidate established rendering or require a rebuild.
  `supply_tex` calls for reviewed expected content or mapping evidence before comparison.
  These values never authorize visible UI automation.
- Without reviewed expected TeX, centring is not an error. A PILE gets a
  `pile-intent-unknown` note, `tex_compared: false`, and `supply_tex`; a matrix similarly
  carries an intent-unknown note. Only independently detectable problems such as
  untranslated commands or unknown records can produce intrinsic flags. Neither a readable
  object nor `verdict: ok` without a comparison verifies agreement with the source.

Supported `aligned`, `split`, bare relation-aligned rows and `gathered` now use the same
multi-row builder as native writing, followed by saved-record comparison. The report sets
`tex_compared_via: native_multiline` and describes the requested and saved PILE in `request`
and `saved_multiline` (`rows`, `align_a`, `align_b`). Row counts exclude fraction/script
slots. Comparison also covers each row's content, template nesting, exact explicit `&`
mark positions, effective sizes and declared explicit font/style bindings. Alignment,
missing PILE and row-count mismatches get specific flags; other structural differences
get `pile-structure-mismatch` and `first_difference`. Valid centred `gathered` is kept.

An explicit `&` must survive as the requested native mark; an unmarked automatic PILE
is structurally different even if the current preview happens to align the same way.
No algebraic or visual equivalence is inferred. Apart from independent matrix-grid checks,
constructs outside both writer surfaces remain `tex_compared: false` with `review_routes`; do not delete unsupported content to
force comparison. These are structural checks, not certification of page geometry or
arbitrary hand-edited layouts; visual review remains necessary for delivered documents.

### Binding expected TeX to the correct object

Neither equal formula counts nor manifest array order proves correspondence. Diagnosis
supports two ways to bind an expected expression to an object:

1. **Reviewed selectors (preferred).** Call `inspect_mathtype_equations` on the CURRENT
   DOCX being diagnosed, then use its `source_sha256` and each selected object's
   `part`, `index`, and `native_sha256`. Supply the independently reviewed expected TeX:

   ```json
   {
     "schema_version": 1,
     "source_sha256": "<current diagnosed DOCX SHA-256>",
     "equations": [
       {
         "id": "reviewed-equation",
         "tex": "x=1",
         "target": {
           "part": "word/document.xml",
           "index": 2,
           "native_sha256": "<selected object's native SHA-256>"
         }
       }
     ]
   }
   ```

   The hashes bind these locations to this exact document snapshot. They must not come
   from the original marker document or a previous render. Stale hashes, duplicate IDs
   or duplicate targets are errors; there is no fallback to order. Explicit targets take
   priority even when the expected TeX differs from the object's stored annotation, so
   an actual wrong-expression finding is not hidden by matching a different object.

2. **Exact saved TeX provenance.** An ordinary schema-v1 render manifest with
   `equations[].tex` can auto-match when exactly one unbound object stores exactly that
   TeX annotation and exactly one unbound request uses it. Whitespace is not normalized.
   Duplicate formulas, missing/rewritten annotations, or multiple annotations on one
   object require reviewed selectors instead. The annotation records input provenance;
   it does not prove the equation occupies the intended source location or looks right.
   Use selectors when location identity matters. Any supplied `source_sha256` must
   refer to the CURRENT diagnosed DOCX, including in this automatic mode.

Partial manifests are supported; when all requests are bound, other objects are `not-requested`.
The report exposes `manifest_mapping`, `mapping_coverage`, `mapping_issues`, and each
object's `mapping_status`, `mapping_method`, `manifest_index`, and `manifest_id`.
An unbound request produces an unmatched finding, not a guessed mathematical mismatch.
Unmatched objects receive intrinsic checks only (`tex_compared: false`); unresolved
requests make `summary.ready: false`. Their intrinsic `verdict: ok` must not be presented
as proof of a successful comparison with the source. With no manifest, only intrinsic
checks run and `manifest_mapping` is `no-manifest`.

`mapping_coverage.complete` means every request was bound. It does **not** mean every
requested construct was compared: also inspect `tex_compared`, `tex_surface`, flags,
and unresolved layout findings. The mapping fix does not expand the mathematical
comparison surface or certify visual fidelity. Diagnosis remains read only and requires
neither Office, PowerShell, nor the clipboard.

### A matrix holds one alignment for the whole block

The `MATRIX` record's field order is `options, valign, justification, h_align, rows, columns`,
followed by the row and column separator bitmaps. `justification` is the column alignment —
all columns share it. Measured on 7.8.2.441 by changing 格式 > 矩阵 > 更改矩阵 > 列对齐方式 and
reading the saved bytes back:

| 列对齐方式 | `justification` |
| --- | --- |
| 左侧 | 0 |
| 居中 | 1 |
| 右侧 | 2 (by position in the enum; not read back) |
| 在 = 号 | 3 |
| 在 . 号 | 4 (by position in the enum; not read back) |

`h_align` stayed at 1 through every change, so it is not the column alignment. The dialog has
no per-column control at all — the grid area in it only draws separator lines. Two consequences:

- A uniform column spec is expressible (`ll` → 0, `cc` → 1, `rr` → 2), so it is not a loss.
- A mixed spec (`array{rcl}`, the usual reason someone writes `array` instead of `matrix`)
  cannot be expressed by any route: the byte field is scalar and the UI that writes it is
  scalar too. `matrix-column-alignment-unsupported` means exactly this, and it is the one
  matrix finding that calls for reporting an unsupported layout and considering a faithful
  donor or user-performed manual authoring, rather than automating desktop control.
- `在 = 号` still works: it aligns the relation signs of every row inside the block, which is
  the same visual result as `PILE align_a=4` for a one-column block.
