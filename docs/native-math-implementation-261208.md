# Native equation writing: what was built and what was learned

This note records the work of 2026-12-08 on this fork: how MathType stores an equation inside a DOCX, which of those facts were established by measurement, which guesses turned out to be wrong, and how the code in `scripts/mtef_*.py` follows the measurements. It is written for the next person who has to touch the byte writers, not as user documentation; the user-facing contract lives in `skills/mathtype-for-word-karin/references/native-math.md`.

Baseline: MathType **7.8.2.441**, desktop Word **16.0.20625.20174 x64 (C2R)**, Windows 11, Python 3.13. Every claim below is tied to a run whose output is kept under `构造模板采集-261208\` (evidence directory, outside the repo).

---

## 1. The goal, and the shape of the answer

Upstream 1.4.3 and this fork could only *replace* something that already existed (a donor object) or *render* TeX through MathType's own translator (Toggle TeX). Neither can **compose an equation that MathType never produced**. The task was to add composition, with three delivery tiers agreed up front:

| Tier | Meaning | Route |
|---|---|---|
| A | single-row formula | `replace_mathtype_native_math` — build MTEF bytes from a TeX subset |
| B | multi-row block aligned on one relation (`=`, `≤`, …) | `replace_mathtype_native_multiline` — one `PILE` with `align_a=4` |
| C | everything the native writers refuse | Classification leaves established rendering/beside/donor capability unassessed; select an applicable route and verify it |

Established routes (Toggle TeX / donor / faithful Word characters) retain priority; native single-row or multi-row writing, with a placeholder if needed, supplements them. Beside placement offers an established translator for selected existing objects. Classification alone cannot mark any untested route as failed. If applicable silent routes cannot preserve the source and no faithful donor is available, report the limitation for user handling; do not automate visible UI. Structure is *advisory*; it never blocks a caller on its own.

---

## 2. How MathType stores an equation in a DOCX

An inline equation in `word/document.xml` is a `w:object` holding a `v:shape` plus an `o:OLEObject` with `ProgID="Equation.DSMT4"` and a relationship id. That id points at two parts, which always travel together:

- `word/embeddings/oleObjectN.bin` — a compound file whose `Equation Native` stream is the MTEF payload;
- `word/media/imageM.wmf` — the static preview Word draws when the object is not activated.

The `v:shape` carries a `style` with width/height and `w:position` (baseline offset in half-points). Font size, slant and spacing are **not** in the shape: they are inside the MTEF.

### 2.1 MTEF 5, as far as this fork needs it

The payload starts with a 28-byte header (MTEF version, platform, product, product version, product subversion, application key) followed by a `FULL` record that carries the equation's main ("Full") size in half-points. Then comes a flat record stream, and after the last record a `PARAM`/annotation record holding the TeX MathType itself remembers.

Records this fork writes:

| Record | Bytes used here | Notes |
|---|---|---|
| `LINE` (1) | `01 00`-style, options then a nested list | every row is one `LINE` under a `PILE` |
| `CHAR` (2) | options, typeface, glyph code (+ 1 byte slot when the typeface needs one) | options bit 0 = "an embellishment follows", bit 3 = "a function name" |
| `TMPL` (3) | selector, variation, options, then subobjects | `FRACTION`, `RADICAL`, sub/superscript, `SUM`, integral, `LIM` |
| `PILE` (4) | options with `align_a`/`align_b` packed in, then rows | the only multi-row container that aligns on a relation |
| `MATRIX` (5) | rows, cols, then per-column justification | written by MathType, not by this fork |
| `EMBELL` (6) | a 3-byte child record inside a `CHAR` | the accent itself |
| `FULL` | size in half-points, style, spacing | appears at header level and inside subobjects |

Two consequences that shaped the code:

1. **Bytes are not the contract.** MathType rewrites its own data whenever it saves an object (annotation text, record order, redundant `FULL`s). Every write is therefore verified by *re-parsing* the saved payload and comparing structure and the TeX annotation — never by comparing byte strings.
2. **A record is a tree, not a list.** `PILE` and `TMPL` own children, so the writer builds a node tree (`mtef_nodes.parse_tex` → `emit`) and the reader rebuilds one (`mtef_read.read` → `skeleton`) so that the two can be compared shape for shape.

### 2.2 Typefaces

Measured by sampling one character at a time and dumping the `CHAR` record:

| Typeface | Meaning |
|---|---|
| 129 | roman / upright |
| 130 | text |
| 131 | italic variable (the default for an ASCII letter) |
| 132 | lowercase Greek |
| 133 | uppercase Greek |
| 134 | operator, relation, punctuation |
| 135 | Vector-Matrix role; weight/slant depend on equation preferences, not a fixed bold-italic style |
| 136 | digit |

`\mathbf`, `\boldsymbol` and `\bm` all land on 135; `\mathrm` on 129. Nothing else changes: there is no `FONT_STYLE_DEF` record in any of the six bold samples.

### 2.3 `PILE` alignment

`align_a` decides how the rows line up: `1` left, `2` centre, `3` right, `4` on a relation symbol (a row with no relation falls back to left). `align_b` was sampled over 0..4 and only moved the geometry by ~1.6 pt, with 3 and 4 measuring the same as 1 — so `align_b` stays at 1 and bottom alignment is not promised.

Update, 2026-12-09: `align_a=4` also honours an explicit native alignment mark: `CHAR` options 0,
typeface 151 (`fnMARKER`), MTCode `0xEF00` (bytes `02 00 97 00 EF`). One top-level TeX `&`
per row now emits this record at that exact position instead of being discarded. A row with
several relations can therefore align on its second or third relation, and a relation is not
required when every row carries a mark. SDK save/reopen preserves the mark and MathML exports
`maligngroup`/`malignmark`; PDF coordinates confirm the chosen glyphs line up. Typeface 152
(`fnSPACE`) is a useful negative control: its MathML still contains `malignmark`, but the
preview ignores it as an anchor and aligns on the first relation. This is why both native
record comparison and visual/coordinate checks are required. Several marks per row, mixed
marked/unmarked rows and marks inside template arguments remain refused; no new alignment
enum value or array approximation is introduced.

### 2.4 `EMBELL`

An accent is not a template. It is a three-byte child record of the `CHAR` it decorates: `06 00 <type>`, with the parent `CHAR`'s options bit 0 set. `EMBELL` is a leaf, so unlike `CHAR`/`TMPL` it does not consume an `END`.

| Accent | `EMBELL` type |
|---|---|
| `\dot` | `02` |
| `\ddot` | `03` |
| `\tilde` | `08` |
| `\hat` | `09` |
| `\vec` | `0b` |
| `\bar` | `11` |
| `\breve` | `14` |

`\acute`, `\grave`, `\check`, `\overline` and `\underline` produce **no** `EMBELL` at all — the mechanism for those is still unknown, so they stay refused (tier C).

---

## 3. What went wrong, and what corrected it

Each entry is a judgement that had to be replaced by a measurement. They are listed because the same traps are still in the code.

### 3.1 "Toggle TeX builds whatever TeX says"

False, and it is the reason the byte writers exist. `MTCommand_TeXToggle` on 7.8.2.441 leaves `aligned`, `gathered`, `split`, `\bm`, `\widetilde`, `\lvert`, `\iff`, `\Longrightarrow`, `\lceil` as literal red text; the log line is "MathType kept untranslated TeX as red text". What it *does* translate: `\mathbf`, `\boldsymbol`, `\mathrm`, `array{c}` (→ `MATRIX`), single-character accents.

An earlier B-tier report said the `array` result "is MathType's own shape" for a multi-row block. That wording was wrong: an `array` becomes a `MATRIX`, whose rows are independent cells and whose relation alignment is not native. `PILE` is the native shape, and Toggle TeX cannot make one.

### 3.2 "A matrix is just columns, so `h_align` decides it"

The `MATRIX` record's column justification lives in `justification`, not `h_align`; reading the wrong field made every matrix look identical. Fixed by judging each matrix against the grid its own TeX states (`fcb3b54`), which is also what `diagnose_mathtype_equations` reports.

### 3.3 "An accent needs one `END` per record"

The first `\hat{x}` wrote two `END`s and MathType rejected the object. `EMBELL` is a leaf: it closes nothing, and the single `END` that follows belongs to the `CHAR`. The corrected stream for `\hat{x}` is `02 01 83 78 00 | 06 00 09 | 00`, byte-identical to the sampled object from `LINE` onward.

### 3.4 Typeface 135 does not prove bold italic (corrected 2026-12-09)

The initial samples showed `\mathbf` / `\boldsymbol` using role 135 and no explicit style
record. Inferring fixed bold italic from that role was wrong: the saved local preferences
assign role 7 to Times New Roman with style bits **1**, and Word exports **BoldMT**. The same
CHAR records can render differently under different role definitions.

The native fix defines one font family and explicit `FONT_STYLE_DEF` records with bits 1
(bold upright) and 3 (bold italic); CHAR typefaces 127/126 reference them. These can coexist
in one equation without changing global preferences or user styles. MathType may move the
definitions inline or renumber them on save. The reader now resolves definitions, including
equation-local role mappings, and the comparator verifies the supplied font/weight/slant
binding rather than relying on the CHAR ID. Local replacements derive the font family from
the selected object's Vector-Matrix preference and refuse missing/unverified font names.

Live evidence: explicit bold, explicit bold italic, mixed styles, a vector-role override,
and Arial all preserved their requested fonts in Word PDF output. Eight end-to-end samples
also passed native save/reopen and number/reference validation, including Greek, accents,
scripts and the original multi-row `\bm{x}` / `\bm{a}` / `\bm{b}` / `\bm{c}` example. MathML
does not reliably emit `mathvariant` for negative explicit font references, so it cannot
replace native binding checks and PDF inspection. UI sampling was not needed.

### 3.5 "`gathered` should be an `array{c}`"

`array{c}` produces a `MATRIX` of one column, which is not what a centred stack is: no relation, no row alignment of its own, different spacing. `\begin{gathered}` maps to `PILE` with `align_a=2`, confirmed by rendering all four `align_a` values and comparing previews: 1 left, 2 centre, 3 right, 4 relation (with a relation-free row falling back to left).

### 3.6 "`w:position` is inherited when you clone the shape"

`w:position` is recomputed by Word from the object's own box: a source object sat at `-10` and the matrix that replaced it was saved at `-28`. Beside placement therefore does not clone it; Word is allowed to recompute.

### 3.7 "Deleting the object is enough"

Replacing an object and leaving its parts behind grows the file by a copy of the old equation and leaves two orphan parts. The cleanup requires `owners` to be exactly one *and* the serialised `word/document.xml` to contain no `"<rel_id>"` — with the quotes, otherwise `rId6` matches inside `rId60`. Relationship and part must be dropped in the same pass.

### 3.8 "`describe()` can read any object"

Found while verifying this round: `mtef_beside.describe()` read a PILE record's `selector`, which only templates have, so any document that already contained a multi-row equation crashed the beside path with `KeyError`. Fixed to report `(align_a, align_b)` pairs, with a regression test that describes a `PILE` built by the multi-line writer. This is exactly the kind of defect that only an end-to-end run across tiers can surface: tier B output feeding tier C input.

### 3.9 `full_size_pt: "match_context"` needs neighbours

In a document whose paragraph holds only the object, `match_context` raises `Cannot infer nearby body size`. The beside plan therefore takes an explicit point value as a fallback, and the skill documents that this size must match the paragraph.

---

## 4. How it is implemented

```
skills/.../references/native-math.md   user-facing contract: coverage, refusals, evidence method
scripts/mtef_nodes.py                  TeX subset -> node tree -> MTEF bytes (char/restyle/accent/emit)
scripts/mtef_multiline.py              rows -> one PILE (relation or centred), row splitting
scripts/mtef_read.py                   MTEF bytes -> records / skeleton (verification only)
scripts/mtef_beside.py                 marker run, verdict gate, removal, orphan cleanup
scripts/mtef_tier.py                   native-writer A/B/C classification + conditional fallback advice
scripts/mathtype_local.py              DOCX package surgery, SDK bridge calls, tool bodies
scripts/mcp_server.py                  5 new tools wired into the existing 15
```

The five new MCP tools: `replace_mathtype_native_math`, `replace_mathtype_native_multiline`, `replace_mathtype_equation_beside`, `classify_mathtype_tex`, `diagnose_mathtype_equations`.

Write path for tiers A and B: `inspect_mathtype_equations` gives each object a native hash → the plan names `(part, index, native_sha256)` plus the TeX → the target's `Equation Native` stream is rebuilt from the node tree, the preview is left to MathType, and the saved object is re-parsed. A stale hash refuses the operation before Office starts.

Write path for tier C: a marker run is inserted immediately after the target (inheriting its run formatting), Toggle TeX builds the replacement from the plan's TeX, a copy is saved, and the replacement is kept only if the payload parses, kept no red text, drew no replacement diamond and is not empty. The original's parts and relationships are then removed. The source file is never written: marker, render and removal all happen on copies.

The three refusals of the writers are deliberate and static: `mtef_nodes` refuses a construct it has not measured (a style around a template, `\mathrm{\alpha}`, an accent over two characters, the five accents with no `EMBELL`), and `mtef_multiline` refuses a second alignment point, an `&` inside `gathered`, and matrix-like environments. `classify_mathtype_tex` is a dry run of both writers, so a tier answer cannot drift from what they actually accept.

---

## 5. Verification

| What | Result |
|---|---|
| Unit + static suite (`python -m unittest discover -s tests -q`) | **238 tests, OK (1 skipped)** |
| Offline reconstruction (`scripts/regress_writer.py`) | 26 constructs rebuilt and re-parsed |
| Live single-row battery (`scripts/live_battery.py`) | 11 equations rendered by MathType, saved, re-read: identical structure |
| Accents (`live_accents.py`, 8 cases) and bold (`live_bold.py`, 7 cases) | every saved object `same`; `EMBELL` and typeface codes not rewritten by MathType |
| `gathered` (`live_gathered.py`) | one `PILE`, `align_a=2`, three rows |
| Multi-target beside (`live_beside_multi.py`) | plan order `[1,2]` and `[2,1]` identical field by field; 4 orphan parts + 4 relationships removed; source bytes unchanged |
| End-to-end across tiers (`verify_final_261208.py`) | one DOCX, three objects, /A/ then /B/ then /C/ on the same file: all three `ok`, Word reopens with 3 objects, object 3's `oleObject3.bin` + `image3.wmf` removed, no untranslated text |
| UI activation (double-click, 2026-12-08) | each of the three objects opened MathType's own editor: A showed `x̂ = 1/2`, B showed the two rows aligned on `=`, C showed the 2×2 grid; the caret entered the C grid, a palette template inserted into it and was undone; closed without saving, file hash unchanged |

The last row is the one that answers "can a user edit these?" — every earlier check proves the payload is valid, this one proves the OLE server accepts it and hands the user a normal editor. Note what it does *not* prove: that the equation looks right in every MathType preference set, and that saving from the UI returns the same bytes (it does not — MathType rewrites its own data on save, which is why every check re-parses instead of comparing bytes).

The end-to-end run is the one that matters most, because it exercises the transition that unit tests cannot: the output of tier B (a `PILE`) is the input of tier C's beside path, which is where the `describe()` defect appeared.

---

## 6. What is still open

Recorded separately in [open-items.md](open-items.md) so that it can be picked up later without re-deriving it: the matrix byte route, the five accents without `EMBELL`, upright bold, `align_b` bottom alignment, `alignat`, `dist/` rebuild policy, and whether the evidence-directory scripts belong in git.

## 2026-12-09 correction: diagnosis identity

The original diagnosis paired requests with objects by array order whenever their total
counts agreed. Reversing a six-equation render manifest therefore generated three false
degradation findings. Diagnosis now requires snapshot-checked explicit targets or unique,
exact saved TeX annotations; it does not pair by order or by mathematical similarity.
Ambiguity remains unmatched and prevents a ready summary, while explicit targets still
detect genuine expression mismatches. See the current
[mapping contract](../skills/mathtype-for-word-karin/references/native-math.md#binding-expected-tex-to-the-correct-object).
This changes neither rendering nor the mathematical comparison surface. The MCP entry
also skips PowerShell setup, consistent with diagnosis being entirely offline.

## 2026-12-09 correction: route advice

Tier `C` now means only that neither native writer accepts the input. Its `fallback`
lists established rendering and reviewed donor options as `unassessed`; no translator
success is promised. The compatibility `desktop` field remains present with
`needed: false`, conditional user-authoring hints, and no automation steps. Diagnosis
uses `review_routes` for unassessed alternatives rather than prescribing desktop work.
These advisory changes neither start another route nor expand mathematical comparison.
Centred `gathered` is supported by the writer; its diagnostic handling was addressed in
the following correction. All automation stays silent; exhausted routes lead to a reported
limitation or a user-created donor.

## 2026-12-09 correction: multi-row diagnosis

Diagnosis now builds supported expected structures through either native writer. It
compares multi-row saved content, line boundaries, PILE alignment, explicit marker
positions, effective sizes and explicit styles. A centred PILE is no longer an intrinsic
failure: without expected TeX its intent is unknown; with supported `gathered` it passes.
Real multi-row mismatches advise `native_multiline` rather than the single-row writer.
Unverified TeX remains uncompared with conditional fallback advice. The change is read
only and does not alter formula creation, document contents or numbering.
