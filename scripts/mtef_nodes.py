"""Controlled MTEF 5 writer for MathType-native equations.

The template and character layouts were sampled from objects MathType 7.8.2.441 wrote
itself through Toggle TeX on 2026-12-08 (see
``构造模板采集-261208/mtef-template-library.json`` and ``char-table.json``), not
from a reading of the MTEF specification. The template selectors, slot orders
and the Symbol-font slot byte that each operator carries are therefore
reproducible rather than inferred. Size transitions are emitted from row/template
contexts and checked against MathType's own nested-formula output; a template END
does not restore the stream-wide size state.

Supported surface today:

* characters: ASCII letters (italic 131), digits (136), punctuation (130),
  lower Greek (132), upper Greek (133), operators and relations (134)
* fraction, radical (with optional index), subscript, superscript,
  subscript+superscript
* n-ary sum and integral with lower/upper limits, and ``\\lim`` with its
  condition
* accents over a single character: ``\\hat``, ``\\bar``, ``\\vec``, ``\\tilde``,
  ``\\dot``, ``\\ddot``, ``\\breve``
* bold and roman style: ``\\mathbf``, ``\\boldsymbol``, ``\\bm`` (typeface 135) and ``\\mathrm``
  (typeface 129), which MathType stores as another typeface, not as a style wrapper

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
TYPEFACE_BOLD = 135
TYPEFACE_ROMAN = 129

#: style command -> the typeface MathType gives the characters inside it (measured)
TEX_STYLES = {"mathbf": TYPEFACE_BOLD, "boldsymbol": TYPEFACE_BOLD, "bm": TYPEFACE_BOLD,
              "mathrm": TYPEFACE_ROMAN}

#: which source typefaces each style has actually been seen to cover
RESTYLE_COVERAGE = {
    TYPEFACE_BOLD: (TYPEFACE_VARIABLE, TYPEFACE_GREEK, TYPEFACE_GREEK_UPPER, TYPEFACE_NUMBER),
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
    if ch in SYMBOL_CHARACTERS:
        typeface, slot = SYMBOL_CHARACTERS[ch]
        return ("char", 4, typeface, ord(ch), slot)
    if ch.isdigit():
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
    """Give a character another typeface the way MathType stores it.

    Measured: ``\\mathbf{x}`` is one CHAR with typeface 135 and no Symbol slot byte, and
    ``\\mathbf{\\alpha}`` is the same typeface with the Unicode code - so a styled character
    keeps its code and loses the slot. Operators are left alone: ``\\mathbf{+}`` comes back as
    the plain 134 operator.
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
            "\\mathrm around an operator is not measured; only \\mathbf leaves operators alone")
    #: what has actually been seen, per style: bold covers letters, digits and Greek, roman only
    #: letters and digits
    if current not in RESTYLE_COVERAGE.get(typeface, ()):
        raise MtefUnsupported(
            f"no measured typeface {typeface} form for a character of typeface {current}")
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


def mtef_prefix(full_size_pt: float = 10.5) -> bytes:
    """Everything before the record body: version block, application, preferences."""
    if isinstance(full_size_pt, bool) or not isinstance(full_size_pt, (int, float)):
        raise MtefUnsupported("full_size_pt must be a finite number between 1 and 127")
    if not 1 <= full_size_pt <= 127:
        raise MtefUnsupported("full_size_pt must be between 1 and 127")
    header = b"\x05\x01\x00\x07\x08DSMT7\x00\x00"
    preferences = b"\x12\x00\x01" + _size_dimension(float(full_size_pt)) + b"\x00\x00"
    return header + preferences


def wrap_mtef(body: bytes, full_size_pt: float = 10.5) -> bytes:
    return mtef_prefix(full_size_pt) + body + b"\x00"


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
    def __init__(self, text: str):
        self.text = text
        self.i = 0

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
        self.skip_spaces()
        if self.peek() != "{":
            return self.atom()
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
        self.skip_spaces()
        if self.peek() == "{":
            return self.group()
        if self.peek() == "\\":
            return self.command_atom()
        ch = self.take()
        if ch == "":
            raise MtefUnsupported("script marker at end of TeX")
        if ch in "^_":
            raise MtefUnsupported(f"nested script marker {ch!r} without a base")
        return [char(_normalise(ch))]

    def sequence(self, stop: str = "") -> list[tuple]:
        nodes: list[tuple] = []
        while True:
            self.skip_spaces()
            ch = self.peek()
            if ch == "" or ch == stop:
                break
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
        if ch == "\\":
            return self.command_atom()
        if ch == "{":
            return self.group()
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
        if name in ("left", "right"):
            return []
        if name in TEX_FUNCTIONS:
            return self.with_scripts([function_char(letter, index == 0)
                                      for index, letter in enumerate(name)])
        if name in ("sum", "int"):
            lower: list[tuple] = []
            upper: list[tuple] = []
            while True:
                self.skip_spaces()
                marker = self.peek()
                if marker not in ("^", "_"):
                    break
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


def parse_tex(tex: str) -> list[tuple]:
    """Parse the verified TeX subset into record nodes (without the FULL pass)."""
    if not isinstance(tex, str) or not tex.strip():
        raise MtefUnsupported("composition TeX must be a non-empty string")
    if "\n" in tex or "\r" in tex:
        raise MtefUnsupported("composition TeX must stay on one line")
    reader = _Reader(tex)
    nodes = reader.sequence()
    if reader.peek() != "":
        raise MtefUnsupported(f"unexpected {reader.peek()!r} in TeX")
    if not nodes:
        raise MtefUnsupported("composition TeX produced no content")
    return nodes


def build_equation_mtef(tex: str, full_size_pt: float = 10.5) -> bytes:
    """Build MTEF 5 bytes for a single-row equation written in the verified TeX subset."""
    root = scope_sizes(line(parse_tex(tex)))
    return wrap_mtef(emit(root), full_size_pt)
