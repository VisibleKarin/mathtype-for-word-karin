# Faithful equation reproduction

## Scope and authority

Handle only selected mathematical expressions, their equation numbers and the number tokens of their references. Reproduce the supplied source. This skill is not a manuscript editor, notation adviser or mathematical proof checker. A request to convert equations is not permission to apply IEEE, a journal style, or any other preferred convention.

Preserve spelling, wording, punctuation outside the selected math, captions, definitions, headings, body formatting, comments and paragraph boundaries. Do not add introductions, `where`/`其中` paragraphs, symbol explanations, units, or writing advice. Do not correct, simplify, reorder or standardize the mathematics. Ask only when an ambiguity prevents identifying or reproducing the selected target; leave unrelated inconsistencies alone.

If a separate user instruction explicitly requests a change, apply that change only to its stated targets. Otherwise source appearance takes precedence over generic typography defaults and earlier body-size preferences.

## Read the source before translating it

Record each selected expression's tokens and grouping; subscript/superscript scope; fractions, radicals, accents and their spans; delimiters; font family, weight, slant and size; and inline/display placement. Distinguish mathematical accents from linguistic accented letters using the source structure and context. Read OMML/MTEF or inspect a source page when linear text loses structure.

Keep actual source distinctions even when they differ from a familiar convention: an italic function name stays italic, an upright scalar stays upright, a nonbold vector stays nonbold, and different-looking occurrences are not automatically unified. Do not infer appearance from a symbol's presumed physical meaning. MathType/TeX style defaults can silently change these properties; compare the translated result against the source and use supported explicit styles or a reviewed donor. Stop and report any property the available route cannot reproduce.

Preserve source equation size by default. Existing native Full size is the relevant value for MathType; Word character size or OLE scaling alone does not prove it. For a source without Full, match its actual visible sizes and hierarchy rather than replacing them with nearby body size. `match_context` is available only for an explicit body-size-matching request. Cross-engine fraction/script sizing is not guaranteed identical; do not claim exact reproduction when that difference remains.

## Placement and numbering

Classify by existing source placement, not by a rule that a complex expression deserves a display. Keep inline expressions inline and existing displays in place. Plain Word text versus MathType is an implementation decision within that placement; see [inline representation](inline-representation.md).

Preserve numbered versus unnumbered status, numbering scheme and existing reference prose. Do not promote an unnumbered expression because a later sentence mentions it. When a source reference cannot be mapped, ask about that target instead of inventing a number. Add or change numbers only as explicitly requested. Preserve native number fields/bookmarks; update their results after an authorized numbering/order change.

For a requested reference conversion, select only the number token: in `由式 (2) 得知` or `Equation (2) indicates ...`, the surrounding words stay byte-for-byte textually identical. Multiple reference occurrences may share a target but need unique markers. A native MathType reference requires a native numbered target; report a conflict with the preserved source rather than changing surrounding text or creating an unauthorized number.

For an existing MathType object, prefer local donor replacement or internal-size operations so surrounding XML stays intact. For selected OMML converted in place, use object-only `layout: inline, numbered: false` insertion, `numbering: preserve`, `exact_line_spacing: keep` and an explicit remaining-OMML count. Here `inline` means inserting an inline OLE without rebuilding the source paragraph; a source display remains visibly displayed. Do not invoke display-tab rebuilding or clipping repair on a source paragraph merely to convert its object. If the renderer would restructure a range, preserve it and report the limitation.

## TeX and export

Use a CR/LF-free, MathType-compatible TeX string that represents the source, with JSON-escaped backslashes; supported in-environment row breaks use `\\`. This JSON-string rule does not authorize flattening a source multi-line displayed equation onto one line. Do not rely on document preambles, packages, custom macros, `\label` or `\ref`. Native MathType broken lines and relation alignment are outside Toggle TeX's supported TeX surface. An `array` is a two-dimensional template, not a native formula line: its cells may center, and MathType's `=`/`<`/`>` relation alignment operates on native lines rather than array columns. If the source's native line layout cannot be preserved, report the difference, use a reviewed donor, or use the restricted local native-chain route only for a verified simple ASCII calculation chain; do not substitute a centered array for an unsupported layout. Mathematical accents should remain accent structures, e.g. `\hat{y}` with source-matching base/mark styles, rather than an italic precomposed `ŷ` shortcut.

For bold accented symbols, this host's Word PDF export retains accents when they are inside the bold command (`\mathbf{\hat{y}}`); some outer-accent forms lose their marks. Choose an equivalent supported form only if both appearance and mathematical structure match the source. Do not change a source symbol to bold in order to use this workaround.

## Verification

- Compare the selected expressions against the source: tokens, order, grouping, accent span/attachment, scripts, delimiters, size, weight and slant. Algebraic equivalence is not a substitute for reproduction.
- Review the saved native object and the Word/PDF page. XML/MathML checks do not prove matching fonts, accent geometry, baseline, or absence of clipping.
- Check that surrounding text and paragraph/break structure remain unchanged, including source punctuation outside the target and native number/reference fields.
- Report actual differences or unsupported properties. If exact appearance cannot be matched, retain the source or seek a decision about that specific target; do not silently substitute a standard style.
