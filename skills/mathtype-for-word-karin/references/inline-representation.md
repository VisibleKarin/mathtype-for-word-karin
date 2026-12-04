# Choosing Word characters or MathType for inline math

## Decision rule

Use ordinary editable Word characters with true run formatting only when they reproduce the selected source's content, structure and appearance. A character's existence in Unicode is not evidence that it is an adequate mathematical representation. Prefer no change when existing plain Word math already matches the source.

Check all of these before choosing characters: exact symbols; grouping and script levels; independent style of each component; accent position/span; spacing and baseline in the actual sentence; and saved Word/PDF output in the required font. If an essential feature cannot be reproduced reliably, use a genuine inline MathType object for the smallest coherent expression, with source-matching styles. Do not create new OMML, images, overlay fields, floating accent text boxes or manual baseline-offset tricks as shortcuts.

| Source feature | Word characters are suitable when | Route when that condition fails |
|---|---|---|
| Single variables, digits, Greek letters, operators | The font has the correct glyph and the original weight/slant can be matched | MathType; do not silently accept a fallback glyph |
| A simple expression such as `x + y = 0`, `a/b`, or `(a,b)` | It is already a flat source expression with those exact symbols and spacing | MathType if the source uses a stacked fraction, stretchy delimiter or other structured layout |
| One-level `x` with subscript `i` or superscript `2` | True Word sub/superscript reproduces the size, position and scope, including mixed styles in the script | MathType for simultaneous or nested scripts, tensor-style placement, prescripts or mismatching geometry |
| An accented linguistic letter, e.g. Welsh `ŷ` | It is language text, not a mathematical accent | Leave the text alone; equation conversion does not authorize language editing |
| Mathematical hat, bar, tilde, vector arrow, dot or double dot | Only an already-reviewed character rendering demonstrably matches the source and retains every needed component style/attachment | Default to a native MathType accent; never automatically flatten it into a precomposed text letter |
| A radical, fraction, sum/integral with attached bounds, matrix or cases | Only genuinely flat source notation needs to be reproduced, not its two-dimensional structure | MathType for the actual structure; do not turn a source fraction into `/` notation |

These are source-dependent checks, not a length threshold. A single accented variable can require MathType, while a longer flat expression can remain characters. Do not split a base and its accent/scripts into disconnected Word/OLE fragments.

## Why `ŷ` needs review

`ŷ` is U+0177 LATIN SMALL LETTER Y WITH CIRCUMFLEX, canonically decomposable into `y` (U+0079) and COMBINING CIRCUMFLEX ACCENT (U+0302). A Word italic attribute selects an italic text glyph/font treatment for the whole precomposed letter; it does not provide independent mathematical base/accent controls. The hat may acquire the text font's slant or attachment. This is font-dependent, not a rule that every italic `ŷ` is visibly wrong.

Merely decomposing it into `y` plus U+0302 does not solve the problem: text shaping can produce the same composite glyph. Giving the combining mark a regular Word run is also not a general guarantee of mathematical attachment or export consistency. Unicode normalization is a text-encoding operation, not a math-layout engine. Likewise, mathematical-alphabet Unicode characters plus marks require font/rendering verification; do not normalize or replace existing source characters indiscriminately.

For a source with an italic `y` and an independently styled upright hat, use MathType's native hat structure (`\hat{y}` or its editor template) by default. Match the original font, weight, slant, accent span and scripts. If the original itself contains a precomposed italic `ŷ` and the task is literal reproduction, do not silently redesign it; keep the source appearance or ask about that specific ambiguity. No document-wide restyling follows from identifying this case.

## Local evidence and limits

On 2026-12-04, Word 16.0 / MathType 7.8.2.441 was checked with Times New Roman, Cambria and Arial. The synthetic one-page comparison used 28 pt text in three forms: italic U+0177, italic `y`+U+0302, and italic `y` with a regular accent run. The first two looked the same within each tested font; the hat geometry differed by font. Separating styles changed the result but did not supply a general mathematical layout guarantee. Native MathType hat, hat-with-subscript and bold-base hat objects were saved/read back at 28 pt and inspected in a Word PDF export. This is a local rendering observation, not a universal font certification or a standard imposed on source documents.

Sources for the encoding/layout distinction:

- [Unicode UTR #25, accented characters and combining marks](https://www.unicode.org/reports/tr25/): text accent characters, combining sequences and mathematical layout have distinct requirements; appearance depends on the renderer.
- [Unicode Latin Extended-A chart](https://www.unicode.org/charts/PDF/U0100.pdf): U+0177 and its canonical decomposition.
- [Microsoft OpenType MATH table](https://learn.microsoft.com/en-us/typography/opentype/spec/math): mathematical layout has dedicated accent-attachment and italic-correction information. This does not assert that MathType 7 uses this table internally.

For each actual manuscript, inspect its real font and exported line rather than relying solely on this comparison. The bundled marker bridge creates OLE objects, not a universal plain-character formatter; use a scoped, format-preserving Word edit for character conversion, or retain/report an unsupported target.
