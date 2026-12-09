# Native math: writing MathType equations without Toggle TeX

`replace_mathtype_native_math` builds the MTEF 5 record chain itself and hands it to the
installed MathType SDK, which writes the OLE object. The equation never passes through
Toggle TeX, so there is no Word document to render, no marker to place and no clipboard.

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
| bold | `\mathbf{x}`, `\boldsymbol{x}`, `\bm{x}` | typeface 135, no Symbol slot byte |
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

### Bold and roman are typefaces, not style records

Bold needs no `FONT_STYLE_DEF`: MathType writes a different typeface on the `CHAR` itself.

| TeX through Toggle TeX | Stored as | Rendering |
| --- | --- | --- |
| `\mathbf{x}`, `\boldsymbol{x}` | `02 00 87 78 00` — typeface 135 | bold italic |
| `\mathrm{x}`, `\mathrm{1}` | typeface 129 | upright |
| `\mathbf{\hat{x}}` | `02 01 87 78 00 06 00 09` — typeface 135 with the accent inside | bold italic, hatted |
| `\mathbf{\alpha}` | typeface 135, code `0x03B1`, no slot byte | bold alpha |
| `\mathbf{+}` | unchanged, typeface 134 | operators keep their own typeface |

Two consequences worth knowing:

- `\bm` is **not** translated by Toggle TeX (red text), but bold italic is exactly what MathType
  stores for `\boldsymbol`, so the native writer maps `\bm` onto the same measured bytes. The
  route that renders through Toggle TeX still cannot take `\bm`; the native route can.
- `\mathbf` in LaTeX means upright bold, while MathType's own `\mathbf` comes back as bold
  italic (typeface 135, the preview confirms the slant). The writer follows MathType here, since
  that is what the bytes are; a source that really needs upright bold is not covered yet.

The writer restyles characters and accented characters only, and only where a form has been
seen: bold covers letters, digits and Greek; roman covers letters and digits. A template inside
`\bm{...}` (`\bm{\frac{a}{b}}`) and `\mathrm{\alpha}` or `\mathrm{+}` are refused rather than
guessed.

Refused with an explicit error: matrices, cases, `aligned`, any multi-row input, n-ary without
both limits, scripts on a multi-character base (`\sin^2`), an accent over more than one
character (`\hat{xy}` — MathType stores the mark inside a single `CHAR`), the accents that
come back from Toggle TeX with no `EMBELL` at all (`\acute`, `\grave`, `\check`, `\overline`,
`\underline`), a style command around a template, and a style/character combination whose
typeface has not been seen. Refusal is deliberate — the writer only emits bytes it has seen
MathType produce.

## Multi-row: `replace_mathtype_native_multiline`

Same writer, one level up. Input is TeX rows separated by `\\`; a surrounding
`\begin{aligned}`, `\begin{split}` or `\begin{gathered}` is accepted and stripped; `&` is
dropped, because relation alignment anchors on the relation glyph and not on the marker. Each
row is parsed by the surface above, so a row may carry a fraction, radical, scripts,
sum/integral or `\lim`.

Two alignments come out of this one tool, and only the `align_a` byte differs between them:

| Source | `align_a` | Meaning |
| --- | --- | --- |
| `aligned`, `split`, bare rows | 4 | relation alignment: the `=` signs line up |
| `gathered` | 2 | centred stack: every row centred, nothing to align on |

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

Refused, each with its own reason: `alignat` and a row with two `&` (one `PILE` holds a single
alignment point), `array`/`matrix`/`pmatrix`/`cases` (a real grid, saved as `MATRIX`), a single
row (use the single-row tool), bare rows with no relation at all (nothing to align — wrap them in
`\begin{gathered}` instead), an `&` inside `gathered` (one cell per row), an empty row in the
middle, and nested environments. Those go to the placeholder/desktop path.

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
| `A` | the single-row writer accepts it | `replace_mathtype_native_math` |
| `B` | only the multi-row writer accepts it | `replace_mathtype_native_multiline` |
| `C` | neither accepts it | tell the user the construct, then take the object over on the desktop |

A `C` result carries `construct`, `reason` and `desktop` (`why`, `work`, `steps`, `needed`,
`cheaper_fix`). Constructs seen so far: `accent` (only the accents with no known byte form, and
an accent over more than one character — `\hat`, `\bar`, `\vec`, `\tilde`, `\dot`, `\ddot` and
`\breve` over a single character are written natively now), `matrix`, `stack` (a centred
`gathered`), `multi-alignment` (a row with several `&`), `single-row`, `no-relation`, `empty-row`,
`nested-environment`, `malformed`, `other`.

Four of those are the shape of the source, not a MathType limitation — an empty row, no relation
sign, a nested environment, unbalanced braces. They come back with `desktop.needed: false` and a
`cheaper_fix`, because rewriting the TeX is cheaper than a desktop session, and calling them a
desktop problem would be wrong.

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
verdicts per object: `ok`, `degraded`, `unreadable`. Pass the render manifest and it compares
each object against the structure its TeX implies, which is what catches the failure that a
render report cannot: a construct that saved with less structure than it was asked for.

- It runs on the package only — no Office, no clipboard, nothing rewritten.
- It never changes a tool's result. Whether a degraded object is re-done with this writer, left
  as it is, or taken over on the desktop is the caller's decision, which is why the diagnosis is
  a separate call rather than a stricter renderer. Tightening the renderer would start rejecting
  manifests it accepts today.
- `suggested_channel` is `native_math` only when the requested TeX is inside this writer's
  surface; when the TeX itself is refused, the advice is `desktop` because no byte-level path
  exists yet for that construct.
- Without a manifest the report still flags intrinsic losses — a `MATRIX` record (an `array`
  that kept no column specification) and a `PILE` centred instead of relation-aligned — but it
  answers `supply_tex` rather than naming a channel, since which channel can still deliver the
  object depends on what was asked for.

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
  matrix finding that justifies moving the object to the desktop.
- `在 = 号` still works: it aligns the relation signs of every row inside the block, which is
  the same visual result as `PILE align_a=4` for a one-column block.
