"""Controlled MTEF 5 writer for MathType-native equations.

The original template and character layouts were sampled from objects MathType 7.8.2.441 wrote
itself through Toggle TeX on 2026-12-08 (see
``构造模板采集-261208/mtef-template-library.json`` and ``char-table.json``), not
from a reading of the MTEF specification. The template selectors, slot orders
and the Symbol-font slot byte that each operator carries are therefore
reproducible rather than inferred. Size transitions are emitted from row/template
contexts and checked against MathType's own nested-formula output; a template END
does not restore the stream-wide size state. Explicit font/style bindings were added on
2026-12-09 and verified through SDK save/reopen and actual PDF font faces; role 135 alone
does not determine weight or slant.

Supported surface today:

* characters: ASCII letters (italic 131), digits (136), fixed punctuation (130),
  lower Greek (132), upper Greek (133), operators and relations (134)
* fraction, radical (with optional index), subscript, superscript,
  subscript+superscript
* n-ary sum and integral with lower/upper limits, and ``\\lim`` with its
  condition
* accents over a single character: ``\\hat``, ``\\bar``, ``\\vec``, ``\\tilde``,
  ``\\dot``, ``\\ddot``, ``\\breve``
* explicit bold/italic style: ``\\mathbf`` (bold upright), ``\\boldsymbol`` / ``\\bm``
  (bold math, italic for Latin variables and lower Greek), and ``\\mathrm`` (role 129).
  Bold uses equation-local FONT_STYLE_DEF bindings, not the mutable Vector-Matrix role 135.

Every accent byte is measured too: the ``EMBELL`` record that carries it sits inside
the ``CHAR`` record (``options`` bit 0 set), and the type code came from rendering each
command through Toggle TeX on 7.8.2.441 and reading the byte back — see
``ACCENT_CODES``. ``\\acute``, ``\\grave``, ``\\check``, ``\\overline`` and ``\\underline``
are still refused: they come back with no ``EMBELL`` at all, so they use some other
mechanism that has not been decoded.
"""
from __future__ import annotations

import struct
from typing import Sequence

from mtef_chain import _size_dimension

# --- template selectors, verified against MathType 7.8.2.441 ----------------
FRACTION = 11
RADICAL = 10
SUBSCRIPT = 27
SUPERSCRIPT = 28
SUB_SUPERSCRIPT = 29
INTEGRAL = 15
SUM = 16
LIMIT = 23

TYPEFACE_TEXT = 130
TYPEFACE_VARIABLE = 131
TYPEFACE_GREEK = 132
TYPEFACE_GREEK_UPPER = 133
TYPEFACE_OPERATOR = 134
TYPEFACE_NUMBER = 136
TYPEFACE_BOLD = 127          # explicit font/style definition 1: bold upright
TYPEFACE_BOLD_ITALIC = 126   # explicit font/style definition 2: bold italic
TYPEFACE_ROMAN = 129
DEFAULT_STYLE_FONT = "Times New Roman"
# Native nonprinting alignment mark: verified SDK save/reopen and PDF alignment.
TYPEFACE_MARKER = 151
ALIGNMENT_MARK = 0xEF00

#: style command -> verified explicit native font/style binding, or the existing roman role
TEX_STYLES = {"mathbf": TYPEFACE_BOLD, "boldsymbol": TYPEFACE_BOLD_ITALIC, "bm": TYPEFACE_BOLD_ITALIC,
              "mathrm": TYPEFACE_ROMAN}

#: which source typefaces each style has actually been seen to cover
RESTYLE_COVERAGE = {
    TYPEFACE_BOLD: (TYPEFACE_VARIABLE, TYPEFACE_GREEK, TYPEFACE_GREEK_UPPER, TYPEFACE_NUMBER),
    TYPEFACE_BOLD_ITALIC: (TYPEFACE_VARIABLE, TYPEFACE_GREEK, TYPEFACE_GREEK_UPPER, TYPEFACE_NUMBER),
    TYPEFACE_ROMAN: (TYPEFACE_VARIABLE, TYPEFACE_NUMBER),
}

#: character -> (typeface, Symbol-font slot byte)
SYMBOL_CHARACTERS = {
    "α": (TYPEFACE_GREEK, 0x61),
    "β": (TYPEFACE_GREEK, 0x62),
    "γ": (TYPEFACE_GREEK, 0x67),
    "θ": (TYPEFACE_GREEK, 0x71),
    "λ": (TYPEFACE_GREEK, 0x6C),
    "π": (TYPEFACE_GREEK, 0x70),
    "Δ": (TYPEFACE_GREEK_UPPER, 0x44),
    "+": (TYPEFACE_OPERATOR, 0x2B),
    "-": (TYPEFACE_OPERATOR, 0x2D),
    "−": (TYPEFACE_OPERATOR, 0x2D),
    "=": (TYPEFACE_OPERATOR, 0x3D),
    "±": (TYPEFACE_OPERATOR, 0xB1),
    "×": (TYPEFACE_OPERATOR, 0xB4),
    "⋅": (TYPEFACE_OPERATOR, 0xD7),
    "→": (TYPEFACE_OPERATOR, 0xAE),
    "∞": (TYPEFACE_OPERATOR, 0xA5),
    "∑": (TYPEFACE_OPERATOR, 0xE5),
    "∫": (TYPEFACE_OPERATOR, 0xF2),
    "≈": (TYPEFACE_OPERATOR, 0xBB),
    "≠": (TYPEFACE_OPERATOR, 0xB9),
    "≤": (TYPEFACE_OPERATOR, 0xA3),
    "≥": (TYPEFACE_OPERATOR, 0xB3),
}

#: TeX command -> the single character it produces
TEX_SYMBOLS = {
    "alpha": "α", "beta": "β", "gamma": "γ", "theta": "θ", "lambda": "λ", "pi": "π",
    "Delta": "Δ", "ge": "≥", "geq": "≥", "le": "≤", "leq": "≤", "ne": "≠", "neq": "≠",
    "approx": "≈", "pm": "±", "times": "×", "cdot": "⋅", "to": "→", "infty": "∞",
    "sum": "∑", "int": "∫",
}

#: TeX command -> upright text (typeface 130), the harvested "function name" style
TEX_FUNCTIONS = {"sin", "cos", "tan", "cot", "log", "ln", "exp", "max", "min"}

NARY_SELECTORS = {"sum": SUM, "int": INTEGRAL}
PRIME_CHARACTERS = "'′″‴⁗"
PRIME_UNSUPPORTED = ("mathematical prime notation is not implemented by the native writer; "
                     "preserve it through Toggle TeX or a reviewed donor, not a literal apostrophe")
# These TeX tokens are not literal mathematical characters. Do not print them
# when their syntax/meaning is outside the verified front end.
UNSUPPORTED_LITERAL_TEX = frozenset('$%#~`"')


class MtefUnsupported(ValueError):
    """The requested TeX construct is outside the verified writer surface."""


# --- record nodes -----------------------------------------------------------
def line(children: Sequence[tuple]) -> tuple:
    """A line. An empty slot is written as a self-terminated LINE (options 0x01)."""
    if not children:
        return ("line", 1, ())
    return ("line", 0, tuple(children))


def pile(align_a: int, align_b: int, children: Sequence[tuple]) -> tuple:
    return ("pile", 0, align_a, align_b, tuple(children))


def tmpl(selector: int, children: Sequence[tuple], variation: int = 0,
         tmpl_options: int = 0) -> tuple:
    return ("tmpl", 0, selector, variation, tmpl_options, tuple(children))


def char(ch: str, first_of_function: bool = False) -> tuple:
    if not isinstance(ch, str) or len(ch) != 1:
        raise MtefUnsupported("a native character must be exactly one character")
    if ch in PRIME_CHARACTERS:
        raise MtefUnsupported(PRIME_UNSUPPORTED)
    if ch in UNSUPPORTED_LITERAL_TEX or ord(ch) < 32 or ord(ch) == 127:
        raise MtefUnsupported(f"unsupported literal TeX token {ch!r}; it cannot be emitted as ordinary text")
    if ch in SYMBOL_CHARACTERS:
        typeface, slot = SYMBOL_CHARACTERS[ch]
        return ("char", 4, typeface, ord(ch), slot)
    if ch in "0123456789":
        return ("char", 0, TYPEFACE_NUMBER, ord(ch), None)
    if ch.isalpha() and ord(ch) < 128:
        options = 2 if first_of_function else 0
        return ("char", options, TYPEFACE_VARIABLE, ord(ch), None)
    if ord(ch) < 128:
        return ("char", 0, TYPEFACE_TEXT, ord(ch), None)
    raise MtefUnsupported(f"no verified MTEF character for {ch!r} (U+{ord(ch):04X})")


def function_char(letter: str, first: bool) -> tuple:
    """A function name letter: upright 130, with the harvested 0x02 flag on the first."""
    return ("char", 2 if first else 0, TYPEFACE_TEXT, ord(letter), None)


def alignment_mark() -> tuple:
    """MathType's nonprinting alignment mark, not a visible ampersand or a space."""
    return ("char", 0, TYPEFACE_MARKER, ALIGNMENT_MARK, None)


SUB = ("plain", 11)
SUB2 = ("plain", 12)
SYM = ("plain", 13)
SUBSYM = ("plain", 14)
FULL = ("plain", 10)
END = ("plain", 0)

#: embellishment type byte, measured one command at a time through Toggle TeX on 7.8.2.441
ACCENT_CODES = {
    "dot": 0x02,
    "ddot": 0x03,
    "tilde": 0x08,
    "hat": 0x09,
    "vec": 0x0B,
    "bar": 0x11,
    "breve": 0x14,
}
#: accents that exist in TeX but come back from MathType with no EMBELL record at all
UNDECODED_ACCENTS = ("acute", "grave", "check", "overline", "underline")


def accent(code: int, inner: tuple) -> tuple:
    """Decorate one character with an accent: the EMBELL sits inside the CHAR record."""
    return ("accent", code, inner)


def restyle(node: tuple, typeface: int) -> tuple:
    """Bind explicit weight/slant, not a mutable MathType Vector-Matrix role.

    Negative typefaces reference FONT_STYLE_DEF records in the equation itself.
    Bold math variables/lower Greek are italic; numbers/upper Greek remain upright.
    As in MathType's translator, mathbf leaves operators in their own role.
    """
    kind = node[0]
    if kind == "accent":
        return ("accent", node[1], restyle(node[2], typeface))
    if kind != "char":
        raise MtefUnsupported(
            "a style command is only decoded around characters and accents, not around a template")
    _, options, current, code, _slot = node
    if current == TYPEFACE_OPERATOR:
        if typeface == TYPEFACE_BOLD:
            return node
        raise MtefUnsupported(
            "style around an operator is not verified; only \\mathbf leaves operators alone")
    #: what has actually been seen, per style: bold covers letters, digits and Greek, roman only
    #: letters and digits
    if current not in RESTYLE_COVERAGE.get(typeface, ()):
        raise MtefUnsupported(
            f"no measured typeface {typeface} form for a character of typeface {current}")
    if typeface == TYPEFACE_BOLD_ITALIC and current in (TYPEFACE_NUMBER, TYPEFACE_GREEK_UPPER):
        typeface = TYPEFACE_BOLD
    return ("char", options & ~0x04, typeface, code, None)


def emit(node: tuple, out: list[bytearray] | None = None) -> bytes:
    """Serialize one node tree. Returns bytes; pass ``out`` for recursion only."""
    sink = out if out is not None else []
    kind = node[0]
    if kind == "char":
        _, options, typeface, code, extra = node
        sink.append(bytes([2, options, typeface]) + struct.pack("<H", code))
        if options & 0x04:
            sink.append(bytes([code & 0xFF if extra is None else extra]))
        return b"".join(sink)
    if kind == "line":
        _, options, children = node
        sink.append(bytes([1, options]))
        if options & 0x01:
            return b"".join(sink)
        for child in children:
            emit(child, sink)
        sink.append(b"\x00")
        return b"".join(sink)
    if kind == "pile":
        _, options, align_a, align_b, children = node
        sink.append(bytes([4, options, align_a, align_b]))
        for child in children:
            emit(child, sink)
        sink.append(b"\x00")
        return b"".join(sink)
    if kind == "tmpl":
        _, options, selector, variation, tmpl_options, children = node
        sink.append(bytes([3, options, selector, variation, tmpl_options]))
        for child in children:
            emit(child, sink)
        sink.append(b"\x00")
        return b"".join(sink)
    if kind == "accent":
        # Measured layout: CHAR with options bit 0 set, the three-byte EMBELL record inside it,
        # then the single END that closes the CHAR. EMBELL itself carries no END.
        _, code, inner = node
        if inner[0] != "char":
            raise MtefUnsupported("an accent applies to a single character")
        _, options, typeface, char_code, extra = inner
        sink.append(bytes([2, options | 0x01, typeface]) + struct.pack("<H", char_code))
        if options & 0x04:
            sink.append(bytes([char_code & 0xFF if extra is None else extra]))
        sink.append(bytes([6, 0, code]) + b"\x00")
        return b"".join(sink)
    if kind == "plain":
        sink.append(bytes([node[1]]))
        return b"".join(sink)
    raise MtefUnsupported(f"unknown node kind {kind!r}")


def build_body(nodes: Sequence[tuple]) -> bytes:
    """Wrap a node sequence in the top-level LINE that MathType uses for one row."""
    return emit(line(nodes))


def mtef_prefix(full_size_pt: float = 10.5, *, style_font: str | None = None) -> bytes:
    """Everything before the record body: version block, application, preferences."""
    if isinstance(full_size_pt, bool) or not isinstance(full_size_pt, (int, float)):
        raise MtefUnsupported("full_size_pt must be a finite number between 1 and 127")
    if not 1 <= full_size_pt <= 127:
        raise MtefUnsupported("full_size_pt must be between 1 and 127")
    header = b"\x05\x01\x00\x07\x08DSMT7\x00\x00"
    if style_font is not None:
        if (not isinstance(style_font, str) or not style_font.strip() or len(style_font) > 128
                or any(not 32 <= ord(ch) < 127 for ch in style_font)):
            raise MtefUnsupported("explicit style font must be a known ASCII font family, without control characters")
        # MTCode encoding, one font family, two explicit weight/slant definitions.
        # These are object-local; no user style or global MathType preference is changed.
        header += b"\x11\x01" + style_font.encode("ascii") + b"\x00\x08\x01\x01\x08\x01\x03"
    preferences = b"\x12\x00\x01" + _size_dimension(float(full_size_pt)) + b"\x00\x00"
    return header + preferences


def wrap_mtef(body: bytes, full_size_pt: float = 10.5, *, style_font: str | None = None) -> bytes:
    return mtef_prefix(full_size_pt, style_font=style_font) + body + b"\x00"


def uses_explicit_styles(node: tuple) -> bool:
    kind = node[0]
    if kind == "char":
        return node[2] in (TYPEFACE_BOLD, TYPEFACE_BOLD_ITALIC)
    if kind == "accent":
        return uses_explicit_styles(node[2])
    children = node[2] if kind == "line" else node[4] if kind == "pile" else node[5] if kind == "tmpl" else ()
    return any(uses_explicit_styles(child) for child in children)


# --- template builders ------------------------------------------------------
def fraction(numerator, denominator) -> tuple:
    return tmpl(FRACTION, [line(numerator), line(denominator)])


def radical(radicand, index=None) -> tuple:
    """variation bit 0 marks a root with an index (verified: ``\\sqrt[3]{x}`` -> 0x01)."""
    variation = 0x01 if index else 0x00
    return tmpl(RADICAL, [line(radicand), SUB, line(index or [])], variation)


def scripted(sub=None, sup=None) -> tuple:
    """The script template only; the base character is emitted before it."""
    if sub is not None and sup is not None:
        return tmpl(SUB_SUPERSCRIPT, [SUB, line(sub), line(sup)])
    if sup is not None:
        return tmpl(SUPERSCRIPT, [SUB, line([]), line(sup)])
    return tmpl(SUBSCRIPT, [SUB, line(sub), line([])])


def nary(kind: str, body, lower, upper) -> tuple:
    """variation carries the operator type and the stacked-limit flags.

    Only the harvested combination is encoded: sum with both limits -> 0x70,
    integral with both limits -> 0x31, lim with its condition -> 0x10. Other
    combinations are refused instead of guessed.
    """
    if not lower or not upper:
        raise MtefUnsupported(f"\\{kind} currently requires both a lower and an upper limit")
    glyph = "∑" if kind == "sum" else "∫"
    selector = NARY_SELECTORS[kind]
    variation = 0x70 if kind == "sum" else 0x31
    return tmpl(selector, [line(body), SUB, line(lower), line(upper), SYM, char(glyph)],
                variation)


def limit(condition) -> tuple:
    if not condition:
        raise MtefUnsupported("\\lim requires a non-empty condition")
    name = [function_char("l", True), function_char("i", False), function_char("m", False)]
    return tmpl(LIMIT, [line(name), SUB, line(condition), line([])], 0x10)


def scope_sizes(root: tuple) -> tuple:
    """Emit size transitions from semantic slot contexts, not the last template seen.

    MTEF size records change a stream-wide state: END and LINE do not restore it.
    Each row/slot therefore starts in its enclosing logical size. Scripts descend
    Full -> Script -> ScriptScript, while a nested template restores that enclosing
    size rather than unconditionally selecting Full. The MathType preferences still
    decide the point sizes; no global preferences or explicit glyph sizes are set.
    """
    current = FULL

    def select(size):
        nonlocal current
        if size == current:
            return []
        current = size
        return [size]

    def script_size(size):
        return SUB if size == FULL else SUB2

    def visit(node, context):
        kind = node[0]
        if kind in ("char", "accent"):
            return select(context) + [node]
        if kind == "plain":
            # Legacy builders contain SUB/SYM hints; derive them per slot instead.
            return [] if 10 <= node[1] <= 14 else [node]
        if kind == "line":
            if node[1] & 1:
                return [node]
            prefix = select(context)
            children = [child for item in node[2] for child in visit(item, context)]
            return prefix + [("line", node[1], tuple(children))]
        if kind == "pile":
            prefix = select(context)
            children = [child for item in node[4] for child in visit(item, context)]
            return prefix + [(*node[:4], tuple(children))]
        if kind == "tmpl":
            prefix = select(context)
            selector, slot = node[2], 0
            children = []
            for item in node[5]:
                if item[0] == "plain" and 10 <= item[1] <= 14:
                    continue
                size = context
                if item[0] == "line":
                    if selector in (SUBSCRIPT, SUPERSCRIPT, SUB_SUPERSCRIPT):
                        size = script_size(context)
                    elif selector in (RADICAL, INTEGRAL, SUM, LIMIT) and slot > 0:
                        size = script_size(context)
                    elif selector != FRACTION and selector not in (RADICAL, INTEGRAL, SUM, LIMIT):
                        raise MtefUnsupported(f"no size scope for template {selector}")
                    slot += 1
                elif selector in (SUM, INTEGRAL) and item[0] == "char":
                    size = SYM if context == FULL else SUBSYM
                children.extend(visit(item, size))
            return prefix + [(*node[:5], tuple(children))]
        raise MtefUnsupported(f"no size scope for node {kind!r}")

    scoped = visit(root, FULL)
    if len(scoped) != 1:
        raise MtefUnsupported("a size-scoped equation needs one root")
    return scoped[0]


def add_full_markers(nodes: Sequence[tuple]) -> list[tuple]:
    """Compatibility helper; restore the enclosing size recursively in every slot."""
    return list(scope_sizes(line(nodes))[2])


# --- TeX subset front end ---------------------------------------------------
def _normalise(ch: str) -> str:
    """MathType stores the math minus as U+2212 even when the source TeX does not."""
    if ch == "-":
        return "−"
    return ch


class _Reader:
    def __init__(self, text: str, alignment_marks: bool = False):
        self.text = text
        self.i = 0
        self.alignment_marks = alignment_marks

    def peek(self) -> str:
        return self.text[self.i] if self.i < len(self.text) else ""

    def take(self) -> str:
        ch = self.peek()
        self.i += 1
        return ch

    def skip_spaces(self) -> None:
        while self.peek() == " ":
            self.i += 1

    def command(self) -> str:
        self.take()  # backslash
        name = ""
        while self.peek().isalpha():
            name += self.take()
        if not name:
            name = self.take()
        return name

    def group(self) -> list[tuple]:
        """One macro argument: a braced group or one bare token, never its scripts.

        In \\frac23^2 the second argument is only 3. The trailing ^2 applies to
        the fraction; consuming it here would silently change the mathematics.
        Compound command arguments must be braced in this restricted front end.
        """
        self.skip_spaces()
        ch = self.peek()
        if ch == "":
            raise MtefUnsupported("missing required TeX argument")
        if ch == "\\":
            name = self.command()
            if name == "prime":
                raise MtefUnsupported(PRIME_UNSUPPORTED)
            if name in TEX_SYMBOLS and name not in NARY_SELECTORS:
                return [char(TEX_SYMBOLS[name])]
            if name in TEX_FUNCTIONS:
                return [function_char(letter, index == 0) for index, letter in enumerate(name)]
            if name not in ("frac", "sqrt", "lim", *NARY_SELECTORS, *TEX_STYLES, *ACCENT_CODES):
                raise MtefUnsupported(f"unsupported TeX command \\{name} in an argument")
            raise MtefUnsupported(
                f"unbraced command argument \\{name} is not supported; compound arguments require braces")
        if ch != "{":
            if ch in "^_}&":
                raise MtefUnsupported(f"expected a TeX argument, found {ch!r}")
            self.take()
            return [char(_normalise(ch))]
        self.take()
        nodes = self.sequence(stop="}")
        if self.peek() != "}":
            raise MtefUnsupported("unbalanced braces in TeX")
        self.take()
        return nodes

    def optional(self) -> list[tuple] | None:
        self.skip_spaces()
        if self.peek() != "[":
            return None
        self.take()
        nodes = self.sequence(stop="]")
        if self.peek() != "]":
            raise MtefUnsupported("unbalanced brackets in TeX")
        self.take()
        return nodes

    def script_group(self) -> list[tuple]:
        """One script argument: a braced group, a command, or exactly one bare token."""
        return self.group()

    def sequence(self, stop: str = "") -> list[tuple]:
        nodes: list[tuple] = []
        while True:
            self.skip_spaces()
            ch = self.peek()
            if ch == "" or ch == stop:
                break
            if ch == "&":
                if not self.alignment_marks or stop:
                    raise MtefUnsupported(
                        "alignment marker must be between complete top-level expressions in a multi-row block")
                self.take()
                nodes.append(alignment_mark())
                continue
            if ch in "^_":
                # a script without a preceding atom is meaningless in this surface
                raise MtefUnsupported(f"script {ch!r} without a base in TeX")
            if ch == "}":
                break
            nodes.extend(self.atom())
        return nodes

    def atom(self) -> list[tuple]:
        self.skip_spaces()
        ch = self.peek()
        if ch == "":
            raise MtefUnsupported("missing required TeX argument")
        if ch == "\\":
            return self.command_atom()
        if ch == "{":
            return self.group()
        if ch == "&":
            raise MtefUnsupported("alignment marker cannot replace a required formula argument")
        self.take()
        if ch in "^_":
            raise MtefUnsupported(f"script {ch!r} without a base in TeX")
        base = char(_normalise(ch))
        return self.with_scripts([base])

    def with_scripts(self, base: list[tuple]) -> list[tuple]:
        sub = sup = None
        changed = False
        while True:
            self.skip_spaces()
            marker = self.peek()
            if marker not in ("^", "_"):
                break
            self.take()
            content = self.script_group()
            if marker == "^":
                if sup is not None:
                    raise MtefUnsupported("double superscript in TeX")
                sup = content
            else:
                if sub is not None:
                    raise MtefUnsupported("double subscript in TeX")
                sub = content
            changed = True
        if not changed:
            return base
        if len(base) != 1 or base[0][0] not in ("char", "accent"):
            raise MtefUnsupported("scripts are only supported on a single character base")
        return base + [scripted(sub, sup)]

    def command_atom(self) -> list[tuple]:
        name = self.command()
        if name == "prime":
            raise MtefUnsupported(PRIME_UNSUPPORTED)
        if name in ("left", "right"):
            raise MtefUnsupported(
                "stretch delimiters (\\left / \\right) are not implemented by the native writer; "
                "use Toggle TeX or a reviewed donor without dropping the delimiter commands")
        if name in TEX_FUNCTIONS:
            return self.with_scripts([function_char(letter, index == 0)
                                      for index, letter in enumerate(name)])
        if name in ("sum", "int"):
            lower: list[tuple] = []
            upper: list[tuple] = []
            seen = set()
            while True:
                self.skip_spaces()
                marker = self.peek()
                if marker not in ("^", "_"):
                    break
                if marker in seen:
                    raise MtefUnsupported(f"duplicate limit {marker!r} for \\{name}")
                seen.add(marker)
                self.take()
                content = self.script_group()
                if marker == "^":
                    upper = content
                else:
                    lower = content
            self.skip_spaces()
            body: list[tuple] = []
            if self.peek() not in ("", "}", "]", "=", "+", "-"):
                body = self.atom()
            return [nary(name, body, lower, upper)]
        if name == "lim":
            self.skip_spaces()
            if self.peek() != "_":
                raise MtefUnsupported("\\lim requires a subscript condition")
            self.take()
            return [limit(self.script_group())]
        if name == "frac":
            numerator = self.group()
            denominator = self.group()
            return self.with_scripts([fraction(numerator, denominator)])
        if name == "sqrt":
            index = self.optional()
            radicand = self.group()
            return self.with_scripts([radical(radicand, index)])
        if name in TEX_STYLES:
            argument = self.group()
            if not argument:
                raise MtefUnsupported(f"\\{name} needs at least one character")
            typeface = TEX_STYLES[name]
            return self.with_scripts([restyle(node, typeface) for node in argument])
        if name in ACCENT_CODES:
            argument = self.group()
            if len(argument) != 1 or argument[0][0] != "char":
                raise MtefUnsupported(
                    f"accent \\{name} over more than one character is not decoded; MathType stores "
                    "the accent inside a single CHAR record")
            return self.with_scripts([accent(ACCENT_CODES[name], argument[0])])
        if name in UNDECODED_ACCENTS:
            raise MtefUnsupported(
                f"accent \\{name} is not decoded: MathType saves it with no EMBELL record, so it "
                "uses a mechanism this writer does not reproduce yet")
        if name in TEX_SYMBOLS:
            return self.with_scripts([char(TEX_SYMBOLS[name])])
        raise MtefUnsupported(f"unsupported TeX command \\{name}")


def parse_tex(tex: str, *, alignment_marks: bool = False) -> list[tuple]:
    """Parse the verified TeX subset into record nodes (without the FULL pass)."""
    if not isinstance(tex, str) or not tex.strip():
        raise MtefUnsupported("composition TeX must be a non-empty string")
    if "\n" in tex or "\r" in tex:
        raise MtefUnsupported("composition TeX must stay on one line")
    reader = _Reader(tex, alignment_marks=alignment_marks)
    nodes = reader.sequence()
    if reader.peek() != "":
        raise MtefUnsupported(f"unexpected {reader.peek()!r} in TeX")
    if not nodes:
        raise MtefUnsupported("composition TeX produced no content")
    return nodes


def build_equation_mtef(tex: str, full_size_pt: float = 10.5, *, style_font: str = DEFAULT_STYLE_FONT) -> bytes:
    """Build MTEF 5 bytes for a single-row equation written in the verified TeX subset."""
    root = scope_sizes(line(parse_tex(tex)))
    return wrap_mtef(emit(root), full_size_pt,
                     style_font=style_font if uses_explicit_styles(root) else None)
