"""Read a saved MathType object back into MTEF records (pure Python).

This is the reader the writer is checked against: it walks the same record chain
that the bridge's C# walker (``scripts/mathtype-word.ps1``) exposes, including the
variable-length preference records that sit between the version block and the
body, so no fixed offset is ever assumed.

``skeleton`` deliberately keeps only the records that carry structure or glyph
identity. Colour wrappers and the TeX annotation are dropped, because our writer
does not emit them and MathType re-adds them on save.
"""
from __future__ import annotations

TAGS = {0: "END", 1: "LINE", 2: "CHAR", 3: "TMPL", 4: "PILE", 5: "MATRIX", 6: "EMBELL",
        7: "RULER", 8: "FONT_STYLE_DEF", 9: "SIZE", 10: "FULL", 11: "SUB", 12: "SUB2",
        13: "SYM", 14: "SUBSYM", 15: "COLOR", 16: "COLOR_DEF", 17: "FONT_DEF",
        18: "EQN_PREFS", 19: "ENCODING_DEF"}

#: records that are part of the equation's structure or glyph content
STRUCTURAL = {"LINE", "CHAR", "TMPL", "PILE", "MATRIX", "EMBELL", "FULL", "SUB", "SUB2",
              "SYM", "SUBSYM", "END"}


class MtefError(Exception):
    pass


class Walker:
    def __init__(self, data: bytes, start: int = 0):
        self.b = data
        self.i = start
        self.trace: list[dict] = []
        self.depth = 0
        self.tex = None
        self.untranslated: list[str] = []
        self.replacement_chars = 0

    def u8(self) -> int:
        if self.i >= len(self.b):
            raise MtefError("unexpected end of MTEF stream")
        value = self.b[self.i]
        self.i += 1
        return value

    def u16(self) -> int:
        value = self.b[self.i] | (self.b[self.i + 1] << 8)
        self.i += 2
        return value

    def uint(self) -> int:
        value = self.u8()
        return self.u16() if value == 0xFF else value

    def cstring(self) -> str:
        end = self.b.find(b"\x00", self.i)
        if end < 0:
            raise MtefError("unterminated MTEF string")
        value = self.b[self.i:end].decode("latin-1")
        self.i = end + 1
        return value

    def nudge(self, options: int) -> None:
        if not options & 0x08:
            return
        dx, dy = self.u8(), self.u8()
        if dx == 128 and dy == 128:
            self.i += 4

    def ruler(self) -> None:
        self.i += 3 * self.u8()

    def dimensions(self, count: int) -> None:
        high = True
        found = 0
        while found < count:
            nibble = (self.b[self.i] >> 4) if high else (self.b[self.i] & 15)
            if not high:
                self.i += 1
            high = not high
            if nibble == 15:
                found += 1
        if not high:
            self.i += 1

    def run(self) -> dict:
        start = self.i
        self.i += 5
        application_key = self.cstring()
        equation_options = self.u8()
        body_start = self.i
        self.record_list()
        return {"start": start, "application_key": application_key,
                "equation_options": equation_options, "body_offset": body_start,
                "consumed": self.i, "total": len(self.b), "tex": self.tex,
                "untranslated": "".join(self.untranslated),
                "replacement_chars": self.replacement_chars, "records": self.trace}

    def record_list(self) -> None:
        self.depth += 1
        if self.depth > 200:
            raise MtefError("MTEF records nest too deeply")
        try:
            while self.i < len(self.b):
                offset = self.i
                tag = self.u8()
                name = TAGS.get(tag, f"ANNOTATION({tag})")
                entry = {"depth": self.depth, "offset": offset, "tag": tag, "name": name}
                if tag == 0:
                    self.trace.append(entry)
                    return
                if tag == 1:
                    options = self.u8()
                    entry["options"] = options
                    self.nudge(options)
                    if options & 0x04:
                        entry["max_height"] = self.u16()
                    if options & 0x02:
                        if self.u8() != 7:
                            raise MtefError("LINE ruler expected")
                        self.ruler()
                    self.trace.append(entry)
                    if not options & 0x01:
                        self.record_list()
                    continue
                if tag == 2:
                    options = self.u8()
                    entry["options"] = options
                    self.nudge(options)
                    entry["typeface"] = self.u8()
                    code = -1 if options & 0x20 else self.u16()
                    entry["code"] = code
                    if options & 0x04:
                        entry["slot"] = self.u8()
                    if options & 0x10:
                        self.u16()
                    if options & 0x80 and code >= 0:
                        self.untranslated.append(chr(code))
                    if code == 0xFFFD:
                        self.replacement_chars += 1
                    self.trace.append(entry)
                    if options & 0x01:
                        self.record_list()
                    continue
                if tag == 3:
                    options = self.u8()
                    entry["options"] = options
                    self.nudge(options)
                    entry["selector"] = self.u8()
                    variation = self.u8()
                    if variation & 0x80:
                        entry["variation_ext"] = self.u8()
                    entry["variation"] = variation & 0x7F
                    entry["tmpl_options"] = self.u8()
                    self.trace.append(entry)
                    self.record_list()
                    continue
                if tag == 4:
                    options = self.u8()
                    entry["options"] = options
                    self.nudge(options)
                    entry["align_a"] = self.u8()
                    entry["align_b"] = self.u8()
                    if options & 0x02:
                        if self.u8() != 7:
                            raise MtefError("PILE ruler expected")
                        self.ruler()
                    self.trace.append(entry)
                    self.record_list()
                    continue
                if tag == 5:
                    options = self.u8()
                    entry["options"] = options
                    self.nudge(options)
                    entry["valign"] = self.u8()
                    entry["justification"] = self.u8()
                    entry["h_align"] = self.u8()
                    rows, columns = self.u8(), self.u8()
                    entry["rows"] = rows
                    entry["columns"] = columns
                    self.i += ((rows + 1) * 2 + 7) // 8 + ((columns + 1) * 2 + 7) // 8
                    self.trace.append(entry)
                    self.record_list()
                    continue
                if tag == 6:
                    options = self.u8()
                    self.nudge(options)
                    entry["embell_option"] = self.u8()
                    self.trace.append(entry)
                    continue
                if tag == 7:
                    self.ruler()
                    self.trace.append(entry)
                    continue
                if tag == 8:
                    entry["font_index"] = self.uint()
                    entry["style_bits"] = self.u8()
                    self.trace.append(entry)
                    continue
                if tag == 9:
                    size = self.u8()
                    if size == 101:
                        entry["point_size_32nds_raw"] = self.u16()
                    elif size == 100:
                        entry["logical_size"] = self.u8()
                        delta = self.u16()
                        entry["size_delta"] = delta - 65536 if delta & 0x8000 else delta
                    else:
                        entry["logical_size"] = size
                        entry["size_delta"] = self.u8() - 128
                    self.trace.append(entry)
                    continue
                if 10 <= tag <= 14:
                    self.trace.append(entry)
                    continue
                if tag == 15:
                    self.uint()
                    self.trace.append(entry)
                    continue
                if tag == 16:
                    options = self.u8()
                    self.i += 8 if options & 0x01 else 6
                    if options & 0x04:
                        self.cstring()
                    self.trace.append(entry)
                    continue
                if tag == 17:
                    entry["index"] = self.uint()
                    entry["font"] = self.cstring()
                    self.trace.append(entry)
                    continue
                if tag == 18:
                    self.u8()
                    self.dimensions(self.u8())
                    self.dimensions(self.u8())
                    styles = self.u8()
                    entry["styles"] = styles
                    entry["style_definitions"] = []
                    for _ in range(styles):
                        font = self.uint()
                        entry["style_definitions"].append((font, self.u8() if font else None))
                    self.trace.append(entry)
                    continue
                if tag == 19:
                    entry["encoding"] = self.cstring()
                    self.trace.append(entry)
                    continue
                if tag < 100:
                    raise MtefError(f"unknown MTEF record {tag}")
                length = self.uint()
                entry["length"] = length
                entry["name"] = "ANNOTATION"
                annotation = "TeX Input Language\x00"
                head = self.b[self.i:self.i + len(annotation)].decode("latin-1")
                if length > len(annotation) and head == annotation:
                    raw = self.b[self.i + len(annotation):self.i + length]
                    entry["tex_raw"] = raw.decode("latin-1").rstrip("\x00")
                    entry["tex"] = entry["tex_raw"].strip()
                    self.tex = entry["tex"]
                self.i += length
                self.trace.append(entry)
        finally:
            self.depth -= 1


def read(payload: bytes) -> dict:
    return Walker(payload).run()


def skeleton(records) -> list[tuple]:
    """Structure/glyph only: LINE, TEMPLATE selector, PILE alignment, CHAR identity.

    A ``SUB`` that is followed by a self-terminated empty slot is dropped: MathType
    removes that separator on save when the slot carries no content (seen on a
    radical without an index), and it has no layout meaning either way.
    """
    result = []
    for position, entry in enumerate(records):
        name = entry["name"]
        if name not in STRUCTURAL:
            continue
        if name == "SUB":
            following = next((r for r in records[position + 1:] if r["name"] in STRUCTURAL), None)
            if following is not None and following["name"] == "LINE" and following.get("options", 0) & 0x01:
                continue
            result.append(("SUB",))
            continue
        if name == "CHAR":
            result.append(("CHAR", entry.get("typeface"), entry.get("code")))
        elif name == "TMPL":
            result.append(("TMPL", entry.get("selector"), entry.get("variation")))
        elif name == "PILE":
            result.append(("PILE", entry.get("align_a"), entry.get("align_b")))
        elif name == "MATRIX":
            # ``justification`` is the one column-alignment value the record carries; it is
            # written by the "列对齐方式" radio group of MathType's Change Matrix dialog.
            result.append(("MATRIX", entry.get("rows"), entry.get("columns"),
                           entry.get("justification"), entry.get("h_align")))
        else:
            result.append((name,))
    while result and result[-1] == ("END",):
        result.pop()
    # MathType opens a saved object with a redundant FULL prologue record.
    while result and result[0] == ("FULL",):
        result.pop(0)
    return result


def sized_skeleton(records) -> list[tuple]:
    """Preserve each glyph's effective size while ignoring redundant transitions.

    SUB is a size instruction, not a harmless slot separator. Removing it is safe
    only when the effective size of every following character remains unchanged.
    """
    size_names = {"FULL", "SUB", "SUB2", "SYM", "SUBSYM", "SIZE"}
    current = ("logical", 0, 0)
    states = []
    for record in records:
        name = record["name"]
        if name in size_names:
            if name == "SIZE":
                if "point_size_32nds_raw" in record:
                    current = ("explicit", record["point_size_32nds_raw"])
                else:
                    current = ("logical", record["logical_size"], record["size_delta"])
            else:
                current = ("logical", record["tag"] - 10, 0)
        elif name == "CHAR":
            states.append(current)
    states = iter(states)
    return [(*node, next(states)) if node[0] == "CHAR" else node
            for node in skeleton([r for r in records if r["name"] not in size_names])]


def glyph_styles(records) -> list[tuple | None]:
    """Resolve each glyph's font family and bold/italic bits, in stream order.

    Positive typefaces are equation-local roles; negative values (biased by 128)
    index FONT_STYLE_DEF records. Definitions may be inline, after EQN_PREFS.
    Missing preference entries mean inherited defaults, not a known font/style.
    """
    fonts, explicit, roles, result = [], [], [], []
    for record in records:
        name = record["name"]
        if name == "FONT_DEF":
            fonts.append(record["font"])
        elif name == "FONT_STYLE_DEF":
            explicit.append((record["font_index"], record["style_bits"]))
        elif name == "EQN_PREFS":
            roles = record.get("style_definitions", [])
        elif name == "CHAR":
            face = record["typeface"] - 128
            definitions = roles if face > 0 else explicit
            index = abs(face) - 1
            style = definitions[index] if 0 <= index < len(definitions) else None
            if style and 0 < style[0] <= len(fonts) and style[1] is not None:
                result.append((fonts[style[0] - 1], style[1]))
            else:
                result.append(None)
    return result


def role_font(records, role: int = 7) -> str:
    """Read an equation-local role's font; do not guess from a role number alone."""
    fonts = []
    for record in records:
        if record["name"] == "FONT_DEF":
            fonts.append(record["font"])
        elif record["name"] == "EQN_PREFS":
            styles = record.get("style_definitions", [])
            if 0 < role <= len(styles):
                index, _ = styles[role - 1]
                if 0 < index <= len(fonts):
                    return fonts[index - 1]
    raise MtefError(f"equation has no explicit font for style role {role}")


def compare(generated: bytes, saved: bytes) -> dict:
    """Compare structure, glyphs, effective sizes and declared font/style bindings on save."""
    generated_records, saved_records = read(generated)["records"], read(saved)["records"]
    left, right = sized_skeleton(generated_records), sized_skeleton(saved_records)
    # Compare the styles the input actually specifies, not inherited defaults it
    # leaves to MathType. A stable CHAR typeface does not prove stable font/slant.
    expected_styles, actual_styles = glyph_styles(generated_records), glyph_styles(saved_records)
    expected_faces = [r["typeface"] for r in generated_records if r["name"] == "CHAR"]
    def with_styles(skeleton, styles):
        index = 0
        result = []
        for node in skeleton:
            if node[0] == "CHAR":
                required = expected_styles[index] if index < len(expected_styles) else None
                style = styles[index] if index < len(styles) else None
                if required is not None and expected_faces[index] < 128:
                    # MathType may renumber explicit font definitions on save, or
                    # reuse an equivalent role. Compare the binding, not its ID.
                    node = (node[0], "explicit_font", *node[2:])
                node = (*node, style if required is not None else None)
                index += 1
            result.append(node)
        return result
    left, right = with_styles(left, expected_styles), with_styles(right, actual_styles)
    if left == right:
        def size_events(records):
            return [(r["name"], r.get("logical_size"), r.get("size_delta"), r.get("point_size_32nds_raw"))
                    for r in records if r["name"] in {"FULL", "SUB", "SUB2", "SYM", "SUBSYM", "SIZE"}]
        identical = (skeleton(generated_records) == skeleton(saved_records)
                     and size_events(generated_records) == size_events(saved_records))
        normalizations = []
        if [r["typeface"] for r in generated_records if r["name"] == "CHAR"] != [
                r["typeface"] for r in saved_records if r["name"] == "CHAR"]:
            normalizations.append("equivalent font/style bindings")
        if size_events(generated_records) != size_events(saved_records):
            normalizations.append("redundant size records")
        normalized = None if identical else "; ".join(normalizations) or None
        return {"same": True, "normalized": normalized, "generated_records": len(left),
                "saved_records": len(right), "first_difference": None,
                "generated": left[:16], "saved": right[:16]}
    first = None
    for index in range(min(len(left), len(right))):
        if left[index] != right[index]:
            first = {"index": index, "generated": left[index], "saved": right[index]}
            break
    if first is None:
        first = {"index": min(len(left), len(right)),
                 "generated": left[len(left) - 1] if left else None,
                 "saved": right[len(right) - 1] if right else None}
    return {"same": False, "normalized": None, "generated_records": len(left),
            "saved_records": len(right), "first_difference": first,
            "generated": left[:16], "saved": right[:16]}
