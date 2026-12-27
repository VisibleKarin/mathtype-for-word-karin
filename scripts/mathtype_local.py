"""Targeted DOCX equation edits. Standard library only; never resave the source in Word.

The Office worker operates on a disposable carrier. Only the selected OLE,
matching preview, geometry and baseline are grafted back into the source package.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import posixpath
import re
import struct
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from xml.dom import minidom as DOM
from xml.etree import ElementTree as ET
from urllib.parse import unquote

from mtef_chain import build_chain_mtef, chain_mathml_rows, validate_chain_lines
from mtef_multiline import alignment_kind, build_multiline_mtef, row_texts, stack_rows
from mtef_nodes import MtefUnsupported, build_equation_mtef
import mtef_beside
import mtef_diagnose
import mtef_read
import mtef_tier

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
O = "urn:schemas-microsoft-com:office:office"
V = "urn:schemas-microsoft-com:vml"
MATH = "http://schemas.openxmlformats.org/officeDocument/2006/math"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
MAIN = "word/document.xml"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def xml(data: bytes):
    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)\b", data, re.I):
        raise ValueError("DTD/entity declarations are not supported in Office XML or MathML.")
    return DOM.parseString(data)


def elements(node, namespace: str, local: str):
    return list(node.getElementsByTagNameNS(namespace, local))


def _field_records(doc):
    """Return field instructions assembled across split w:instrText runs."""
    records = []
    stack = []
    def text(node):
        return "".join(child.data for child in node.childNodes if child.nodeType == 3)
    def walk(node):
        for child in node.childNodes:
            if child.nodeType != 1:
                continue
            if child.namespaceURI == W and child.localName == "fldSimple":
                records.append({"code": child.getAttributeNS(W, "instr") or "",
                                "result_object": bool(child.getElementsByTagNameNS(W, "object"))})
            if child.namespaceURI == W and child.localName == "fldChar":
                kind = child.getAttributeNS(W, "fldCharType")
                if kind == "begin":
                    stack.append({"code": [], "in_result": False, "result_object": False})
                elif kind == "separate" and stack:
                    stack[-1]["in_result"] = True
                elif kind == "end" and stack:
                    frame = stack.pop()
                    records.append({"code": "".join(frame["code"]),
                                    "result_object": frame["result_object"]})
            if (child.namespaceURI == W and child.localName == "instrText"
                    and stack and not stack[-1]["in_result"]):
                stack[-1]["code"].append(text(child))
            if (stack and stack[-1]["in_result"] and child.namespaceURI == W
                    and child.localName == "object"):
                stack[-1]["result_object"] = True
            walk(child)
    walk(doc)
    return records


def _structure_counts(data):
    counts = {
        "word_builtin_omath": 0,
        "w_object_elements": 0,
        "include_picture_fields": 0,
        "include_picture_object_fields": 0,
        "lark_equation_markers": 0,
        "ooxword_targets": 0,
    }
    for part, raw in data.items():
        if not part.startswith("word/") or not part.endswith(".xml"):
            continue
        doc = xml(raw)
        counts["word_builtin_omath"] += len(doc.getElementsByTagNameNS(MATH, "oMath"))
        counts["w_object_elements"] += len(elements(doc, W, "object"))
        counts["lark_equation_markers"] += sum(
            1 for tag in elements(doc, W, "tag")
            if "LarkEquation" in (tag.getAttributeNS(W, "val") or ""))
        for field in _field_records(doc):
            code = field["code"]
            if re.search(r"(?i)(?:^|\s)INCLUDEPICTURE(?:\s|$)", code):
                counts["include_picture_fields"] += 1
                if field["result_object"]:
                    counts["include_picture_object_fields"] += 1
            counts["ooxword_targets"] += code.lower().count("ooxword://")
    counts["embedding_files"] = sum(1 for name in data if name.startswith("word/embeddings/"))
    return counts


def _integrity_summary(objects, structure):
    damage = bool(structure["lark_equation_markers"] or structure["include_picture_object_fields"]
                  or (structure["include_picture_fields"] and structure["ooxword_targets"]))
    alerts = [name for name in ("include_picture_fields", "include_picture_object_fields",
                                "ooxword_targets", "lark_equation_markers")
              if structure[name]]
    return {
        "status": ("online_editor_damage_suspected" if damage
                   else "review_required" if alerts else "clean"),
        "protected_document": bool(objects or structure["w_object_elements"]
                                   or structure["embedding_files"]),
        "online_editor_damage_suspected": damage,
        "editable_source_allowed": not damage,
        "alerts": alerts,
    }


def _fingerprint(package):
    return {
        "equation_count": len(package.objects),
        "native_sha256_sequence": [row["native_sha256"] for row in package.objects],
        "active_embedding_parts": sorted({row["embedding"] for row in package.objects}),
        "active_preview_parts": sorted({row["preview"] for row in package.objects if row["preview"]}),
        "preview_formats": sorted({Path(row["preview"]).suffix.lower().lstrip(".")
                                   for row in package.objects if row["preview"]}),
    }


def _compare_to_baseline(base, current):
    base_fp, current_fp = _fingerprint(base), _fingerprint(current)
    keys = sorted(set(base.structure) | set(current.structure))
    differences = {key: {"baseline": base.structure.get(key, 0), "current": current.structure.get(key, 0)}
                   for key in keys if base.structure.get(key, 0) != current.structure.get(key, 0)}
    critical_keys = {"w_object_elements", "word_builtin_omath", "include_picture_fields",
                     "include_picture_object_fields", "lark_equation_markers", "ooxword_targets"}
    critical_differences = {k: v for k, v in differences.items() if k in critical_keys}
    base_seq, current_seq = base_fp["native_sha256_sequence"], current_fp["native_sha256_sequence"]
    same_count = base_fp["equation_count"] == current_fp["equation_count"]
    same_sequence = base_seq == current_seq
    same_embeddings = base_fp["active_embedding_parts"] == current_fp["active_embedding_parts"]
    same_previews = base_fp["active_preview_parts"] == current_fp["active_preview_parts"]
    same_preview_formats = base_fp["preview_formats"] == current_fp["preview_formats"]
    current_missing_preview = sum(1 for row in current.objects if not row["preview"])
    return {
        "baseline_path": str(base.path),
        "baseline_source_sha256": base.digest,
        "baseline_equation_count": base_fp["equation_count"],
        "current_equation_count": current_fp["equation_count"],
        "same_equation_count": same_count,
        "same_native_sha256_sequence": same_sequence,
        "same_active_embedding_parts": same_embeddings,
        "same_active_preview_parts": same_previews,
        "same_preview_formats": same_preview_formats,
        "current_objects_missing_preview": current_missing_preview,
        "baseline_integrity_status": base.integrity["status"],
        "current_integrity_status": current.integrity["status"],
        "new_alerts": [a for a in current.integrity["alerts"] if a not in base.integrity["alerts"]],
        "missing_native_sha256": list((Counter(base_seq) - Counter(current_seq)).elements()),
        "added_native_sha256": list((Counter(current_seq) - Counter(base_seq)).elements()),
        "structure_differences": differences,
        "preserved": bool(same_count and same_sequence and same_preview_formats and not current_missing_preview
                          and not critical_differences),
    }


def stream(data: bytes, wanted: str = "Equation Native") -> bytes:
    """Read a bounded CFB v3/v4 stream, including mini streams. Reject cycles/truncation."""
    if len(data) < 512 or data[:8] != bytes.fromhex("d0cf11e0a1b11ae1"):
        raise ValueError("Not an OLE compound file.")
    u16 = lambda at: struct.unpack_from("<H", data, at)[0]
    u32 = lambda at: struct.unpack_from("<I", data, at)[0]
    version = u16(26)
    shift = u16(30)
    if u16(28) != 0xFFFE or (version, shift) not in ((3, 9), (4, 12)) or u16(32) != 6:
        raise ValueError("Unsupported compound-file header.")
    size, mini_size = 1 << shift, 64
    limit = len(data) // size - 1
    if limit < 1:
        raise ValueError("Truncated compound file.")

    def sector(index):
        if not 0 <= index < limit:
            raise ValueError("Compound-file sector outside file.")
        return data[(index + 1) * size:(index + 2) * size]

    def chain(start, table):
        seen = set()
        while start != 0xFFFFFFFE:
            if start in seen or not 0 <= start < len(table) or len(seen) > limit * (size // mini_size):
                raise ValueError("Cyclic or invalid compound-file chain.")
            seen.add(start)
            yield start
            start = table[start]

    fat_count = u32(44)
    if fat_count > limit or u32(72) > limit:
        raise ValueError("Invalid compound-file allocation count.")
    difat = list(struct.unpack_from("<109I", data, 76))
    nxt, seen = u32(68), set()
    for _ in range(u32(72)):
        if nxt in seen:
            raise ValueError("Cyclic DIFAT.")
        seen.add(nxt)
        values = struct.unpack("<" + "I" * (size // 4), sector(nxt))
        difat.extend(values[:-1])
        nxt = values[-1]
    fat = []
    for index in difat[:fat_count]:
        fat.extend(struct.unpack("<" + "I" * (size // 4), sector(index)))

    def big(start):
        return b"".join(sector(i) for i in chain(start, fat))

    directory = big(u32(48))
    entries = []
    for at in range(0, len(directory), 128):
        entry = directory[at:at + 128]
        n = struct.unpack_from("<H", entry, 64)[0]
        kind = entry[66]
        if not kind:
            continue
        if n < 2 or n > 64 or n % 2:
            raise ValueError("Invalid compound-file directory name.")
        name = entry[:n - 2].decode("utf-16le")
        start = struct.unpack_from("<I", entry, 116)[0]
        length = struct.unpack_from("<Q" if version == 4 else "<I", entry, 120)[0]
        if length > len(data):
            raise ValueError("Compound-file stream exceeds file size.")
        entries.append((name, kind, start, length))
    matches = [e for e in entries if e[0] == wanted and e[1] == 2]
    if len(matches) != 1:
        raise ValueError("Expected one Equation Native stream.")
    _, _, start, length = matches[0]
    if length == 0:
        return b""
    if length >= u32(56):
        result = big(start)
    else:
        roots = [e for e in entries if e[1] == 5]
        if len(roots) != 1:
            raise ValueError("Expected one compound-file root.")
        mini = big(roots[0][2])[:roots[0][3]]
        raw = big(u32(60))
        mini_fat = struct.unpack("<" + "I" * (len(raw) // 4), raw)
        pieces = []
        for i in chain(start, mini_fat):
            if (i + 1) * mini_size > len(mini):
                raise ValueError("Mini stream outside root stream.")
            pieces.append(mini[i * mini_size:(i + 1) * mini_size])
        result = b"".join(pieces)
    if len(result) < length:
        raise ValueError("Truncated compound-file stream.")
    return result[:length]


def mtef(data: bytes) -> bytes:
    native = stream(data)
    if len(native) < 34 or struct.unpack_from("<I", native)[0] != 28 or native[28] != 5:
        raise ValueError("Only Equation Native with a 28-byte header and MTEF 5 is supported.")
    return native[28:]


def native_preferences(data: bytes):
    """Read the MTEF 5 preference preamble, without Office or clipboard access.

    Refuse unknown preambles instead of searching for a byte that could be equation
    content. Return Full in points and a strict signature of every other preference.
    See the MTEF 5 EQN_PREFS and dimension-array specification.
    """
    pos = 5

    def byte():
        nonlocal pos
        if pos >= len(data):
            raise ValueError("Truncated MTEF preferences.")
        value = data[pos]
        pos += 1
        return value

    def number():
        value = byte()
        return byte() | (byte() << 8) if value == 255 else value

    def text():
        start = pos
        while byte():
            pass
        return data[start:pos - 1]

    if len(data) < 7 or data[0] != 5:
        raise ValueError("Expected MTEF 5 preferences.")
    text()
    if byte() & ~1:
        raise ValueError("Unsupported MTEF header options.")
    definitions = []
    while True:
        tag = byte()
        if tag == 19:
            definitions.append((tag, text()))
        elif tag == 17:
            definitions.append((tag, number(), text()))
        elif tag == 8:
            definitions.append((tag, number(), byte()))
        elif tag == 18:
            break
        elif tag >= 100:
            length = number()
            if pos + length > len(data):
                raise ValueError("Truncated future MTEF record.")
            # Retain future/annotation data verbatim; it must survive formatting.
            definitions.append((tag, data[pos:pos + length]))
            pos += length
        else:
            raise ValueError(f"Unsupported MTEF preference preamble: {tag}")
    if byte() != 0:
        raise ValueError("Unsupported EQN_PREFS options.")

    def dimensions():
        nonlocal pos
        count, nibble = byte(), 0

        def take():
            nonlocal nibble
            if pos + nibble // 2 >= len(data):
                raise ValueError("Truncated MTEF dimension array.")
            value = (data[pos + nibble // 2] >> (4 if nibble % 2 == 0 else 0)) & 15
            nibble += 1
            return value

        values = []
        for _ in range(count):
            unit, digits = take(), []
            if unit > 4:
                raise ValueError("Invalid MTEF dimension unit.")
            while (n := take()) != 15:
                if n > 11 or len(digits) >= 64:
                    raise ValueError("Invalid MTEF dimension value.")
                digits.append("0123456789.-"[n])
            value = float("".join(digits))
            if not math.isfinite(value):
                raise ValueError("Non-finite MTEF dimension.")
            values.append((unit, value))
        pos += (nibble + 1) // 2
        return values

    sizes, spacing = dimensions(), dimensions()
    styles = []
    for _ in range(byte()):
        font = number()
        styles.append((font, byte() if font else None))
    if not sizes or sizes[0][0] == 4:
        raise ValueError("Missing or relative internal Full size.")
    full = sizes[0][1] * (72, 72 / 2.54, 1, 12)[sizes[0][0]]
    return full, (tuple(definitions), tuple(sizes[1:]), tuple(spacing), tuple(styles))


def math_tree(value: str):
    """Compare structure, tokens, roles and matrix shape; ignore only size/presentation metadata.

    Intentionally conservative: mrow/msub/msup/mfrac and mathvariant remain significant.
    A formatting-only round trip that changes any of them must fail, even if its text matches.
    """
    doc = xml(value.encode("utf-8"))
    root = doc.documentElement
    if root.localName != "math":
        raise ValueError("Expected a MathML math root.")
    ignored_attributes = {"mathsize", "fontsize", "fontfamily", "fontname", "color", "mathcolor"}

    def walk(node):
        tag = node.localName
        if tag in ("annotation", "annotation-xml"):
            return None
        attrs = tuple(sorted((a.namespaceURI or "", a.localName or a.name, a.value)
                             for a in node.attributes.values()
                             if a.namespaceURI != "http://www.w3.org/2000/xmlns/"
                             and (a.localName or a.name) not in ignored_attributes))
        children = []
        for child in node.childNodes:
            if child.nodeType == child.ELEMENT_NODE:
                item = walk(child)
                if item is not None:
                    children.append(item)
            elif child.nodeType in (child.TEXT_NODE, child.CDATA_SECTION_NODE):
                # Token whitespace is significant (especially mtext); indentation is not.
                if tag in ("mi", "mn", "mo", "mtext", "ms") or child.data.strip():
                    children.append(child.data.replace("\r\n", "\n"))
        if tag == "semantics" and len(children) == 1 and not attrs:
            return children[0]
        return (node.namespaceURI or "", tag, attrs, tuple(children))

    return walk(root)


class Package:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if self.path.suffix.lower() != ".docx":
            raise ValueError("Local equation operations require a .docx file.")
        self.digest = sha(self.path.read_bytes())
        with zipfile.ZipFile(self.path) as z:
            self.infos = z.infolist()
            if len({i.filename for i in self.infos}) != len(self.infos):
                raise ValueError("Duplicate ZIP entries are not supported.")
            self.data = {i.filename: z.read(i) for i in self.infos}
        if any(n.startswith("_xmlsignatures/") for n in self.data):
            raise ValueError("Editing a digitally signed package requires a separate signing workflow.")
        self.docs = {}
        self.objects = []
        self.owners = {}
        for rel_path, raw in self.data.items():
            if not rel_path.endswith(".rels"):
                continue
            folder, name = posixpath.split(rel_path)
            base = posixpath.dirname(folder)
            owner = posixpath.join(base, name[:-5])
            owner_tree = ET.fromstring(self.data[owner]) if owner in self.data else None
            for rel in ET.fromstring(raw):
                if rel.get("TargetMode") == "External":
                    continue
                target = unquote(rel.get("Target", ""))
                resolved = posixpath.normpath(posixpath.join(base, target)) if not target.startswith("/") else target[1:]
                uses = sum(v == rel.get("Id") for n in owner_tree.iter() for k, v in n.attrib.items()
                           if k.startswith("{" + R + "}")) if owner_tree is not None else 1
                self.owners.setdefault(resolved, []).append((owner, rel.get("Id"), uses))
        for part in sorted(self.data):
            if not part.startswith("word/") or not part.endswith(".xml") or "/_rels/" in part:
                continue
            if b"Equation.DSMT4" not in self.data[part]:
                continue
            doc = xml(self.data[part])
            self.docs[part] = doc
            rel_path = posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")
            rels = ET.fromstring(self.data[rel_path])
            mapping = {e.attrib["Id"]: e.attrib for e in rels}

            def related(rid, kind):
                rel = mapping.get(rid, {})
                target = unquote(rel.get("Target", ""))
                if rel.get("TargetMode") == "External" or not rel.get("Type", "").endswith("/" + kind):
                    raise ValueError("Expected an internal " + kind + " relationship.")
                name = posixpath.normpath(posixpath.join(posixpath.dirname(part), target)) if not target.startswith("/") else target[1:]
                if name not in self.data or name.startswith("../"):
                    raise ValueError("Missing or invalid equation relationship: " + name)
                return name

            index = 0
            for ole in elements(doc, O, "OLEObject"):
                if ole.getAttribute("ProgID") != "Equation.DSMT4":
                    continue
                index += 1
                obj = ole.parentNode
                while obj is not None and not (obj.namespaceURI == W and obj.localName == "object"):
                    obj = obj.parentNode
                if obj is None:
                    raise ValueError("Unsupported MathType object container.")
                previews = elements(obj, V, "imagedata")
                embedding = related(ole.getAttributeNS(R, "id"), "oleObject")
                preview = related(previews[0].getAttributeNS(R, "id"), "image") if len(previews) == 1 else None
                payload = mtef(self.data[embedding])
                self.objects.append({"part": part, "index": index, "native_sha256": sha(payload),
                                     "embedding": embedding, "preview": preview,
                                     "object_id": ole.getAttribute("ObjectID"), "_node": obj})
        self.structure = _structure_counts(self.data)
        self.integrity = _integrity_summary(self.objects, self.structure)

    def rows(self):
        return [{k: v for k, v in row.items() if not k.startswith("_")} for row in self.objects]

    def target(self, selector):
        part = selector.get("part", MAIN)
        index = selector.get("index")
        if type(index) is not int or index < 1:
            raise ValueError("A target needs a positive integer index.")
        matches = [r for r in self.objects if r["part"] == part and r["index"] == index]
        if len(matches) != 1:
            raise ValueError(f"Equation target not found: {part} #{index}.")
        row = matches[0]
        if selector.get("native_sha256") != row["native_sha256"]:
            raise ValueError(f"Stale or missing native_sha256 for {part} #{index}; inspect the source again.")
        return row


def inspect_document(document_path, baseline_path=None):
    p = Package(document_path)
    result = {"ok": True, "document_path": str(p.path), "source_sha256": p.digest,
              "equations": p.rows(), "fingerprint": _fingerprint(p),
              "structure": p.structure, "integrity": p.integrity,
              "scope": "DOCX package; no Office session or internal Full-size readback"}
    if baseline_path:
        result["baseline_comparison"] = _compare_to_baseline(Package(baseline_path), p)
    return result


def _diagnosis_mapping(package, rows, plan, annotations):
    """Bind requests by snapshot-checked targets or unique exact TeX provenance.

    Never use document/manifest order or mathematical structure to guess a match.
    The saved TeX annotation records input provenance, not the correctness of its
    associated MTEF or its placement; source placement needs reviewed targets.
    """
    if plan is None:
        return {}, [], "no-manifest", None
    if not isinstance(plan, dict) or type(plan.get("schema_version")) is not int or plan["schema_version"] != 1:
        raise ValueError("Diagnosis manifest requires schema_version 1.")
    equations = plan.get("equations")
    if not isinstance(equations, list):
        raise ValueError("Diagnosis manifest needs an equations array.")
    ids = set()
    for index, entry in enumerate(equations, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("tex"), str) or not entry["tex"].strip():
            raise ValueError(f"Diagnosis equation {index} needs a nonempty TeX string.")
        if "id" in entry:
            ident = entry["id"]
            if not isinstance(ident, str) or not ident.strip() or ident in ids:
                raise ValueError("Diagnosis equation IDs must be nonempty, unique strings.")
            ids.add(ident)
    explicit = any("target" in entry for entry in equations)
    if explicit and "source_sha256" not in plan:
        raise ValueError("Explicit diagnosis targets require the diagnosed document's source_sha256.")
    if "source_sha256" in plan and plan["source_sha256"] != package.digest:
        raise ValueError("Diagnosis source SHA-256 changed; inspect the document and review the mapping again.")

    row_keys = {(row["part"], row["index"]) for row in rows}
    matches, used = {}, set()
    for index, entry in enumerate(equations):
        if "target" not in entry:
            continue
        selector = entry["target"]
        if (not isinstance(selector, dict) or not set(selector) <= {"part", "index", "native_sha256"}
                or not {"index", "native_sha256"} <= set(selector)):
            raise ValueError("Diagnosis targets require index and native_sha256, with optional part.")
        row = package.target(selector)
        key = row["part"], row["index"]
        if key not in row_keys:
            raise ValueError("Diagnosis mapping currently covers main-document equations only.")
        if key in matches:
            raise ValueError("Duplicate diagnosis target: one object cannot receive two requests.")
        matches[key] = (index, entry, "target")
        used.add(index)

    objects_by_tex, requests_by_tex = {}, {}
    for row in rows:
        key = row["part"], row["index"]
        annotation = annotations.get(key)
        if key not in matches and annotation is not None:
            objects_by_tex.setdefault(annotation, []).append(key)
    for index, entry in enumerate(equations):
        if index not in used:
            requests_by_tex.setdefault(entry["tex"], []).append(index)
    issues = []
    for tex, indexes in requests_by_tex.items():
        candidates = objects_by_tex.get(tex, [])
        if len(indexes) == 1 and len(candidates) == 1:
            index = indexes[0]
            matches[candidates[0]] = (index, equations[index], "tex-annotation")
            used.add(index)
            continue
        reason = "no exact unique saved TeX annotation" if not candidates else "ambiguous saved TeX/request provenance"
        for index in indexes:
            issues.append({"manifest_index": index + 1, "manifest_id": equations[index].get("id"),
                           "reason": reason,
                           "candidates": [{"part": key[0], "index": key[1]} for key in candidates]})
    methods = {match[2] for match in matches.values()}
    method = (next(iter(methods)) if len(methods) == 1 else "mixed" if methods
              else "unmatched" if equations else "no-requests")
    coverage = {"requested_equations": len(equations), "matched_equations": len(used),
                "unmatched_equations": len(issues), "complete": not issues}
    return matches, issues, method, coverage


def diagnose_document(document_path, manifest_path=None):
    """Report what each saved object's structure actually is. Read-only by construction.

    A render that reported success is not evidence of a correct structure: an array
    can lose its column alignment on save while the object still looks finished. This
    reports the difference and names the channel that could still deliver it, and
    leaves the decision to the caller.
    """
    p = Package(document_path)
    main = [row for row in p.objects if row["part"] == MAIN]
    plan = json.loads(Path(manifest_path).read_text(encoding="utf-8-sig")) if manifest_path else None
    if manifest_path and plan is None:
        raise ValueError("Diagnosis manifest requires schema_version 1.")
    annotations = {}
    for row in main:
        key = row["part"], row["index"]
        try:
            parsed = mtef_read.read(mtef(p.data[row["embedding"]]))
            entries = [r for r in parsed["records"] if "tex_raw" in r]
            annotations[key] = entries[0]["tex_raw"] if len(entries) == 1 and entries[0]["tex_raw"].strip() else None
        except Exception:
            # An unreadable stream must remain a per-object finding. It cannot
            # supply evidence for an automatic manifest association.
            annotations[key] = None
    matches, issues, mapping, coverage = _diagnosis_mapping(p, main, plan, annotations)

    reports = []
    for row in main:
        key = row["part"], row["index"]
        match = matches.get(key)
        tex = match[1]["tex"] if match else None
        try:
            saved = mtef(p.data[row["embedding"]])
        except Exception as exc:
            report = {"verdict": mtef_diagnose.UNREADABLE, "flags": [],
                      "tex_compared": False, "tex_surface": None,
                      "suggested_channel": mtef_diagnose.REVIEW_ROUTES if tex else mtef_diagnose.SUPPLY_TEX,
                      "fallback": mtef_tier.fallback_advice(),
                      "reason": f"not an MTEF 5 object: {exc}"}
        else:
            report = mtef_diagnose.diagnose(saved, tex)
        report["part"] = row["part"]
        report["index"] = row["index"]
        report["native_sha256"] = row["native_sha256"]
        report["recorded_tex"] = annotations[key]
        report["mapping_status"] = ("matched" if match else "no-manifest" if plan is None
                                    else "unmatched" if issues else "not-requested")
        report["mapping_method"] = match[2] if match else None
        report["manifest_index"] = match[0] + 1 if match else None
        report["manifest_id"] = match[1].get("id") if match else None
        if plan is not None and not match and issues and report["verdict"] != mtef_diagnose.UNREADABLE:
            report["suggested_channel"] = mtef_diagnose.SUPPLY_TEX
            report["reason"] = "No proven manifest mapping; only intrinsic checks ran. Supply reviewed snapshot-bound targets."
        reports.append(report)

    summary = mtef_diagnose.summarize(reports)
    summary["manifest_mapping_complete"] = coverage["complete"] if coverage is not None else None
    if coverage is not None and not coverage["complete"]:
        summary["ready"] = False
    if sha(p.path.read_bytes()) != p.digest:
        raise ValueError("Source changed during diagnosis; inspect the current document and retry the mapping.")
    return {"ok": True, "document_path": str(p.path), "source_sha256": p.digest,
            "manifest_mapping": mapping, "equations": reports,
            "mapping_coverage": coverage, "mapping_issues": issues, "summary": summary,
            "scope": "Main-document DOCX objects, read only; nothing rewritten, no Office session"}


def read_plan(path, source):
    plan = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or type(plan.get("schema_version")) is not int or plan["schema_version"] != 1:
        raise ValueError("Local edit plan needs schema_version: 1.")
    if plan.get("source_sha256") != source.digest:
        raise ValueError("Source SHA-256 changed; inspect and review the edit plan again.")
    operations = plan.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("Local edit plan needs a nonempty operations array.")
    seen = set()
    for op in operations:
        if not isinstance(op, dict) or not isinstance(op.get("target"), dict):
            raise ValueError("Each operation needs a target object.")
        row = source.target(op["target"])
        key = (row["part"], row["index"])
        if key in seen:
            raise ValueError("Duplicate local edit target.")
        seen.add(key)
    return plan


def _position(run):
    props = [n for n in run.childNodes if n.nodeType == n.ELEMENT_NODE and n.namespaceURI == W and n.localName == "rPr"]
    return elements(props[0], W, "position") if props else []


def _import(doc, node):
    # minidom preserves namespace prefixes but importNode does not copy declarations inherited from ancestors.
    bindings = {}
    ancestor = node
    while ancestor is not None and ancestor.nodeType == ancestor.ELEMENT_NODE:
        for attr in ancestor.attributes.values():
            if attr.name == "xmlns" or attr.name.startswith("xmlns:"):
                bindings.setdefault(attr.name, attr.value)
        ancestor = ancestor.parentNode
    clone = doc.importNode(node, True)
    for name, value in bindings.items():
        clone.setAttributeNS("http://www.w3.org/2000/xmlns/", name, value)
    return clone


def _graft(source, target, donor, replacement, changes):
    old, new = target["_node"], replacement["_node"]
    for package, row in ((source, target), (donor, replacement)):
        for name in (row["embedding"], row["preview"]):
            if name is None:
                raise ValueError("A local edit requires one VML preview per equation.")
            # A shared OLE/preview must not change another equation, image, or alternate-content fallback.
            owners = package.owners.get(name, [])
            if len(owners) != 1 or owners[0][2] != 1:
                raise ValueError("Shared equation embedding/preview cannot be edited independently.")
        if row["preview"].rsplit(".", 1)[-1].lower() != target["preview"].rsplit(".", 1)[-1].lower():
            raise ValueError("Preview formats must match; content-type changes are not implicit.")
    run, donor_run = old.parentNode, new.parentNode
    if run.namespaceURI != W or run.localName != "r" or donor_run.namespaceURI != W or donor_run.localName != "r":
        raise ValueError("Local edits require inline MathType objects in Word runs.")
    if any(n.nodeType == n.ELEMENT_NODE and not (n.namespaceURI == W and n.localName in ("rPr", "object")) for n in run.childNodes):
        raise ValueError("The target object shares a run with text/breaks; isolate that run before editing.")
    if len(elements(run, W, "object")) != 1:
        raise ValueError("The target run must contain exactly one object.")
    old_shapes, new_shapes = elements(old, V, "shape"), elements(new, V, "shape")
    if len(old_shapes) != 1 or len(new_shapes) != 1:
        raise ValueError("Local edits support a single VML equation shape.")
    # Keep target relationships, ObjectID, ShapeID, alt text and numbering. Refresh the complete geometry.
    shape = old_shapes[0]
    fresh = _import(source.docs[target["part"]], new_shapes[0])
    for attr in ("id", "type", "alt", "title"):
        if shape.hasAttribute(attr):
            fresh.setAttribute(attr, shape.getAttribute(attr))
    image = elements(fresh, V, "imagedata")[0]
    old_image = elements(old, V, "imagedata")[0]
    image.setAttributeNS(R, old_image.getAttributeNodeNS(R, "id").name, old_image.getAttributeNS(R, "id"))
    image.setAttributeNS("http://www.w3.org/2000/xmlns/", "xmlns:" + old_image.getAttributeNodeNS(R, "id").prefix, R)
    shape.parentNode.replaceChild(fresh, shape)
    for attr in ("dxaOrig", "dyaOrig"):
        old.removeAttributeNS(W, attr) if old.hasAttributeNS(W, attr) else None
        if new.hasAttributeNS(W, attr):
            old.setAttributeNS(W, old.prefix + ":" + attr, new.getAttributeNS(W, attr))
    for pos in _position(run):
        pos.parentNode.removeChild(pos)
    positions = _position(donor_run)
    if len(positions) > 1:
        raise ValueError("Ambiguous donor baseline.")
    if positions:
        props = [n for n in run.childNodes if n.nodeType == n.ELEMENT_NODE and n.namespaceURI == W and n.localName == "rPr"]
        if not props:
            props = [source.docs[target["part"]].createElementNS(W, run.prefix + ":rPr")]
            run.insertBefore(props[0], run.firstChild)
        props[0].appendChild(_import(source.docs[target["part"]], positions[0]))
    for field in ("embedding", "preview"):
        name = target[field]
        if name in changes:
            raise ValueError("Two operations would overwrite the same package part.")
        changes[name] = donor.data[replacement[field]]


def _outside_targets(raw, indices):
    root = ET.fromstring(raw)
    parents = {child: node for node in root.iter() for child in node}
    index = 0
    for ole in list(root.iter("{" + O + "}OLEObject")):
        if ole.get("ProgID") != "Equation.DSMT4":
            continue
        index += 1
        if index not in indices:
            continue
        obj = ole
        while obj.tag != "{" + W + "}object":
            obj = parents[obj]
        run = parents[obj]
        marker = ET.Element("local-edit-target", {"index": str(index)})
        marker.tail = obj.tail
        run.insert(list(run).index(obj), marker)
        run.remove(obj)
        props = run.find("{" + W + "}rPr")
        if props is not None:
            for pos in list(props.findall("{" + W + "}position")):
                props.remove(pos)
            if not len(props) and not props.attrib and not (props.text or "").strip():
                run.remove(props)

    def tree(node):
        return node.tag, sorted(node.attrib.items()), node.text, node.tail, [tree(c) for c in node]
    return tree(root)


def _output_path(source, output_path, overwrite):
    if source.integrity["online_editor_damage_suspected"]:
        raise ValueError("Source shows online-editor-saved MathType damage (INCLUDEPICTURE/ooxWord/LarkEquation); "
                         "restore from the original or a clean backup before editing. "
                         "inspect_mathtype_equations reports the structure and fingerprint details.")
    output = Path(output_path).resolve()
    if output == source.path or output.suffix.lower() != ".docx":
        raise ValueError("Output must be a distinct .docx file.")
    if output.exists() and (os.path.samefile(source.path, output) or not overwrite):
        raise ValueError("Output already exists or aliases the source; use a distinct path or overwrite.")
    return output


def _publish(source, output_path, pairs, overwrite=False, evidence=None):
    output = _output_path(source, output_path, overwrite)
    changes = {}
    changed_xml = set()
    for target, donor, replacement in pairs:
        _graft(source, target, donor, replacement, changes)
        changed_xml.add(target["part"])
    for part in changed_xml:
        changes[part] = source.docs[part].toxml(encoding="utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".docx", delete=False) as f:
            temp = Path(f.name)
        with zipfile.ZipFile(temp, "w") as z:
            for info in source.infos:
                z.writestr(copy.copy(info), changes.get(info.filename, source.data[info.filename]))
        check = Package(temp)
        if set(check.data) != set(source.data) or len(check.objects) != len(source.objects):
            raise ValueError("Saved package lost parts or equations.")
        actual_changes = [n for n in source.data if source.data[n] != check.data[n]]
        if not set(actual_changes) <= set(changes):
            raise ValueError("Saved package changed an unselected part.")
        for part in changed_xml:
            indices = {t["index"] for t, _, _ in pairs if t["part"] == part}
            if _outside_targets(source.data[part], indices) != _outside_targets(check.data[part], indices):
                raise ValueError("Saved XML changed text, fields, anchors or layout outside selected objects/baselines.")
        for target, donor, replacement in pairs:
            row = next(r for r in check.objects if (r["part"], r["index"]) == (target["part"], target["index"]))
            if row["native_sha256"] != replacement["native_sha256"]:
                raise ValueError("Saved native content differs from the verified donor.")
        if sha(source.path.read_bytes()) != source.digest:
            raise ValueError("Source changed during processing; output was not published.")
        if overwrite:
            os.replace(temp, output)
        else:
            # Windows rename refuses an existing destination, including one created during processing.
            if os.name == "nt":
                os.rename(temp, output)
            else:
                os.link(temp, output)
                temp.unlink()
        temp = None
        return {"ok": True, "output_path": str(output), "source_sha256": source.digest,
                "output_sha256": check.digest, "changed_parts": sorted(actual_changes),
                "preserved_parts": len(source.data) - len(actual_changes),
                "equations_changed": len(pairs), "evidence": evidence or [],
                "validation": {"ok": True, "unselected_parts_byte_identical": True,
                               "saved_native_matches_donor": True, "outside_target_xml_preserved": True},
                "limitations": ["Local package validation; visual layout still requires review.",
                                "Number/reference fields, styles, comments and paragraph layout are preserved; fields are not refreshed."]}
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def replace_equations(input_path, output_path, manifest_path, donor_path, overwrite=False):
    source, donor = Package(input_path), Package(donor_path)
    if Path(output_path).resolve() == donor.path:
        raise ValueError("Output must differ from the donor document.")
    plan = read_plan(manifest_path, source)
    if plan.get("donor_sha256") != donor.digest:
        raise ValueError("Donor SHA-256 changed; inspect and review the edit plan again.")
    pairs = []
    for op in plan["operations"]:
        if set(op) != {"target", "donor"}:
            raise ValueError("Replacement operations require exactly target and donor selectors.")
        pairs.append((source.target(op["target"]), donor, donor.target(op["donor"])))
    return _publish(source, output_path, pairs, overwrite)


def format_equations(input_path, output_path, manifest_path, overwrite=False, bridge=None):
    source = Package(input_path)
    _output_path(source, output_path, overwrite)
    plan = read_plan(manifest_path, source)
    jobs = []
    for op in plan["operations"]:
        if set(op) != {"target", "full_size_pt"}:
            raise ValueError("Formatting operations require exactly target and full_size_pt.")
        size = op["full_size_pt"]
        if size != "match_context" and (isinstance(size, bool) or not isinstance(size, (float, int)) or not math.isfinite(size) or not 1 <= size <= 127):
            raise ValueError("full_size_pt must be a finite number between 1 and 127, or match_context.")
        target = source.target(op["target"])
        if target["part"] != MAIN:
            raise ValueError("Internal-size formatting currently supports main-document inline equations only.")
        native_preferences(mtef(source.data[target["embedding"]]))
        jobs.append((target, size))
    # A private, short-lived carrier prevents InsertFile/Word SaveAs from importing styles or renumbering the source.
    with tempfile.TemporaryDirectory(prefix="mathtype-local-") as folder:
        work = Path(folder)
        carrier = work / "carrier.docx"
        job = {"input_path": str(source.path), "output_path": str(carrier), "work_dir": str(work), "operations": []}
        for target, size in jobs:
            path = work / f"{target['index']}.mtef"
            path.write_bytes(mtef(source.data[target["embedding"]]))
            job["operations"].append({"index": target["index"], "full_size_pt": size, "mtef_path": str(path)})
        job_path = work / "job.json"
        job_path.write_text(json.dumps(job, ensure_ascii=True), encoding="utf-8")
        if bridge is None:
            import mcp_server
            import mathtype_batch
            mathtype_batch.refuse_concurrent_job()
            bridge = mcp_server._invoke_bridge
        result = bridge("format-native", {"manifest_path": str(job_path)})
        if not result.get("ok"):
            return result
        donor = Package(carrier)
        evidence = []
        pairs = []
        for target, size in jobs:
            index = target["index"]
            basis = None
            if size == "match_context":
                basis = json.loads((work / f"{index}-target.json").read_text(encoding="utf-8-sig"))
                size = float(basis["full_size_pt"])
            before = (work / f"{index}-before.mml").read_text(encoding="utf-8-sig")
            saved = (work / f"{index}-saved.mml").read_text(encoding="utf-8-sig")
            if math_tree(before) != math_tree(saved):
                raise ValueError(f"Equation #{index} changed mathematical structure (possible appended content).")
            replacement = next(r for r in donor.objects if r["part"] == MAIN and r["index"] == index)
            _, old_prefs = native_preferences(mtef(source.data[target["embedding"]]))
            actual, new_prefs = native_preferences(mtef(donor.data[replacement["embedding"]]))
            if abs(actual - size) > 0.001 or old_prefs != new_prefs:
                raise ValueError(f"Equation #{index} failed internal Full-size/style readback.")
            pairs.append((target, donor, replacement))
            evidence.append({"index": index, "target_full_size_pt": size, "saved_full_size_pt": actual,
                             "preferences_readback": "saved_mtef", "clipboard_used": False,
                             "body_size_source": basis,
                             "mathml_tree_equal": True, "other_preferences_preserved": True,
                             "saved_native_sha256": replacement["native_sha256"]})
        return _publish(source, output_path, pairs, overwrite, evidence)


def native_chain_equations(input_path, output_path, manifest_path, overwrite=False, bridge=None):
    """Replace selected placeholder equations with native MTEF PILE relation-aligned chains.

    This is deliberately narrower than the general renderer: only plain ASCII variables,
    digits, ``=``, ``+`` and ``-`` are encoded. Everything else must stay on the reviewed
    TeX/array or donor-replacement path.
    """
    source = Package(input_path)
    _output_path(source, output_path, overwrite)
    plan = json.loads(Path(manifest_path).read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or plan.get("schema_version") != 1:
        raise ValueError("Native-chain plan requires schema_version 1.")
    if plan.get("source_sha256") != source.digest:
        raise ValueError("Source SHA-256 changed; inspect and review the native-chain edit plan again.")

    operations = plan.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("Native-chain plan needs a nonempty operations array.")
    jobs = []
    seen = set()
    for op in operations:
        if set(op) != {"target", "chain", "full_size_pt"}:
            raise ValueError("Native-chain operations require exactly target, chain and full_size_pt.")
        size = op["full_size_pt"]
        if size != "match_context" and (isinstance(size, bool) or not isinstance(size, (float, int))
                                        or not math.isfinite(size) or not 1 <= size <= 127):
            raise ValueError("full_size_pt must be a finite number between 1 and 127, or match_context.")
        target = source.target(op["target"])
        key = (target["part"], target["index"])
        if key in seen:
            raise ValueError("Duplicate native-chain target.")
        seen.add(key)
        if target["part"] != MAIN:
            raise ValueError("Native-chain replacement currently supports main-document inline equations only.")
        chain = validate_chain_lines(op["chain"])
        jobs.append((target, size, chain))

    with tempfile.TemporaryDirectory(prefix="mathtype-native-chain-") as folder:
        work = Path(folder)
        carrier = work / "carrier.docx"
        job = {"input_path": str(source.path), "output_path": str(carrier), "work_dir": str(work), "operations": []}
        for target, size, chain in jobs:
            placeholder_size = 10.5 if size == "match_context" else float(size)
            mtef_path = work / f"{target['index']}.mtef"
            mtef_path.write_bytes(build_chain_mtef(chain, placeholder_size))
            job["operations"].append({"index": target["index"], "full_size_pt": size, "chain": chain,
                                      "mtef_path": str(mtef_path)})
        job_path = work / "job.json"
        job_path.write_text(json.dumps(job, ensure_ascii=True), encoding="utf-8")

        if bridge is None:
            import mcp_server
            import mathtype_batch
            mathtype_batch.refuse_concurrent_job()
            bridge = mcp_server._invoke_bridge
        result = bridge("format-native", {"manifest_path": str(job_path)})
        if not result.get("ok"):
            return result

        donor = Package(carrier)
        evidence = []
        pairs = []
        for target, size, chain in jobs:
            index = target["index"]
            actual_size = size
            if size == "match_context":
                basis = json.loads((work / f"{index}-target.json").read_text(encoding="utf-8-sig"))
                actual_size = float(basis["full_size_pt"])
            saved = (work / f"{index}-saved.mml").read_text(encoding="utf-8-sig")
            saved_rows = chain_mathml_rows(saved)
            if saved_rows != chain:
                raise ValueError(f"Native chain #{index} readback does not match the requested relation-aligned rows.")
            replacement = next(r for r in donor.objects if r["part"] == MAIN and r["index"] == index)
            actual, new_prefs = native_preferences(mtef(donor.data[replacement["embedding"]]))
            if abs(actual - actual_size) > 0.001:
                raise ValueError(f"Native chain #{index} failed Full-size readback.")
            pairs.append((target, donor, replacement))
            evidence.append({"index": index, "chain": chain, "saved_full_size_pt": actual,
                             "mathml_rows": saved_rows, "native_alignment": "relation",
                             "clipboard_used": False, "saved_native_sha256": replacement["native_sha256"]})
        return _publish(source, output_path, pairs, overwrite, evidence)


def _native_body(builder, source, target, tex, size):
    """Resolve the target's bold-role font only for explicit styled input.

    Keep static refusals first. Never silently guess a replacement font family
    when an existing object's style information cannot be read.
    """
    body = builder(tex, size)
    records = mtef_read.read(body)["records"]
    if any(r["name"] == "CHAR" and r["typeface"] < 128 for r in records):
        try:
            original = mtef_read.read(mtef(source.data[target["embedding"]]))["records"]
            font = mtef_read.role_font(original)
        except (ValueError, mtef_read.MtefError) as exc:
            raise MtefUnsupported(f"cannot resolve the target's explicit style font: {exc}") from exc
        body = builder(tex, size, style_font=font)
    return body


def _style_evidence(body):
    styles = {style for style in mtef_read.glyph_styles(mtef_read.read(body)["records"]) if style is not None}
    return [{"font": font, "bold": bool(bits & 1), "italic": bool(bits & 2)} for font, bits in sorted(styles)]


def native_math_equations(input_path, output_path, manifest_path, overwrite=False, bridge=None):
    """Replace selected placeholder equations with a native MTEF equation built from TeX.

    Unlike the chain writer this is not restricted to ASCII chains: the composition
    surface covers fraction, radical, scripts, n-ary sum/integral, ``\\lim``, accents over one
    character, bold and roman style (``\\mathbf``/``\\boldsymbol``/``\\bm``/``\\mathrm``) and the
    verified Greek/relation character table. One row per equation; multi-row relation
    alignment stays with ``native-chain``.
    """
    source = Package(input_path)
    _output_path(source, output_path, overwrite)
    plan = json.loads(Path(manifest_path).read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or plan.get("schema_version") != 1:
        raise ValueError("Native-math plan requires schema_version 1.")
    if plan.get("source_sha256") != source.digest:
        raise ValueError("Source SHA-256 changed; inspect and review the native-math edit plan again.")

    operations = plan.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("Native-math plan needs a nonempty operations array.")
    jobs = []
    seen = set()
    for op in operations:
        if set(op) != {"target", "tex", "full_size_pt"}:
            raise ValueError("Native-math operations require exactly target, tex and full_size_pt.")
        size = op["full_size_pt"]
        if size != "match_context" and (isinstance(size, bool) or not isinstance(size, (float, int))
                                        or not math.isfinite(size) or not 1 <= size <= 127):
            raise ValueError("full_size_pt must be a finite number between 1 and 127, or match_context.")
        target = source.target(op["target"])
        key = (target["part"], target["index"])
        if key in seen:
            raise ValueError("Duplicate native-math target.")
        seen.add(key)
        if target["part"] != MAIN:
            raise ValueError("Native-math replacement currently supports main-document inline equations only.")
        try:
            body = _native_body(build_equation_mtef, source, target, op["tex"],
                                10.5 if size == "match_context" else float(size))
        except MtefUnsupported as exc:
            # The refused construct and unassessed fallback options come back with the refusal
            # so the caller can tell the user instead of parsing an error string.
            return mtef_tier.refusal(op["tex"], exc, target["index"])
        jobs.append((target, size, op["tex"], body))

    with tempfile.TemporaryDirectory(prefix="mathtype-native-math-") as folder:
        work = Path(folder)
        carrier = work / "carrier.docx"
        job = {"input_path": str(source.path), "output_path": str(carrier), "work_dir": str(work), "operations": []}
        for target, size, tex, body in jobs:
            mtef_path = work / f"{target['index']}.mtef"
            mtef_path.write_bytes(body)
            job["operations"].append({"index": target["index"], "full_size_pt": size,
                                      "mtef_path": str(mtef_path)})
        job_path = work / "job.json"
        job_path.write_text(json.dumps(job, ensure_ascii=True), encoding="utf-8")

        if bridge is None:
            import mcp_server
            import mathtype_batch
            mathtype_batch.refuse_concurrent_job()
            bridge = mcp_server._invoke_bridge
        result = bridge("format-native", {"manifest_path": str(job_path)})
        if not result.get("ok"):
            return result

        donor = Package(carrier)
        evidence = []
        pairs = []
        for target, size, tex, body in jobs:
            index = target["index"]
            expected_size = size
            if size == "match_context":
                basis = json.loads((work / f"{index}-target.json").read_text(encoding="utf-8-sig"))
                expected_size = float(basis["full_size_pt"])
            replacement = next(r for r in donor.objects if r["part"] == MAIN and r["index"] == index)
            saved_mtef = mtef(donor.data[replacement["embedding"]])
            diff = mtef_read.compare(body, saved_mtef)
            if not diff["same"]:
                raise ValueError(f"Equation #{index} changed structure on save: first difference "
                                 f"{diff['first_difference']}")
            actual, _ = native_preferences(saved_mtef)
            if abs(actual - expected_size) > 0.001:
                raise ValueError(f"Equation #{index} failed Full-size readback.")
            pairs.append((target, donor, replacement))
            evidence.append({"index": index, "tex": tex, "saved_full_size_pt": actual,
                             "native_records": diff["saved_records"], "structure_readback": "mtef_records",
                             "verified_explicit_styles": _style_evidence(body),
                             "clipboard_used": False, "saved_native_sha256": replacement["native_sha256"]})
        return _publish(source, output_path, pairs, overwrite, evidence)


def native_multiline_equations(input_path, output_path, manifest_path, overwrite=False, bridge=None):
    """Replace selected placeholder equations with a native MTEF multi-row block.

    Rows are TeX: ``\\\\`` separates them, a surrounding ``\\begin{aligned}`` is optional and
    stripped, and each row is parsed by the single-row writer's TeX subset, so a row may hold
    a fraction, radical, scripts, an n-ary operator or ``\\lim``. One PILE per equation:
    ``align_a=4`` aligns on one explicit native mark per row when ``&`` is present, otherwise
    on a relation sign. ``\\begin{gathered}`` asks for the centred form (``align_a=2``).
    """
    source = Package(input_path)
    _output_path(source, output_path, overwrite)
    plan = json.loads(Path(manifest_path).read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or plan.get("schema_version") != 1:
        raise ValueError("Native-multiline plan requires schema_version 1.")
    if plan.get("source_sha256") != source.digest:
        raise ValueError("Source SHA-256 changed; inspect and review the native-multiline edit plan again.")

    operations = plan.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("Native-multiline plan needs a nonempty operations array.")
    jobs = []
    seen = set()
    for op in operations:
        if set(op) != {"target", "tex", "full_size_pt"}:
            raise ValueError("Native-multiline operations require exactly target, tex and full_size_pt.")
        size = op["full_size_pt"]
        if size != "match_context" and (isinstance(size, bool) or not isinstance(size, (float, int))
                                        or not math.isfinite(size) or not 1 <= size <= 127):
            raise ValueError("full_size_pt must be a finite number between 1 and 127, or match_context.")
        target = source.target(op["target"])
        key = (target["part"], target["index"])
        if key in seen:
            raise ValueError("Duplicate native-multiline target.")
        seen.add(key)
        if target["part"] != MAIN:
            raise ValueError("Native-multiline replacement currently supports main-document inline equations only.")
        try:
            body = _native_body(build_multiline_mtef, source, target, op["tex"],
                                10.5 if size == "match_context" else float(size))
            _, rows = stack_rows(op["tex"])
        except MtefUnsupported as exc:
            return mtef_tier.refusal(op["tex"], exc, target["index"])
        jobs.append((target, size, op["tex"], rows, body, alignment_kind(op["tex"])))

    with tempfile.TemporaryDirectory(prefix="mathtype-native-multiline-") as folder:
        work = Path(folder)
        carrier = work / "carrier.docx"
        job = {"input_path": str(source.path), "output_path": str(carrier), "work_dir": str(work), "operations": []}
        for target, size, tex, rows, body, align in jobs:
            mtef_path = work / f"{target['index']}.mtef"
            mtef_path.write_bytes(body)
            job["operations"].append({"index": target["index"], "full_size_pt": size,
                                      "mtef_path": str(mtef_path)})
        job_path = work / "job.json"
        job_path.write_text(json.dumps(job, ensure_ascii=True), encoding="utf-8")

        if bridge is None:
            import mcp_server
            import mathtype_batch
            mathtype_batch.refuse_concurrent_job()
            bridge = mcp_server._invoke_bridge
        result = bridge("format-native", {"manifest_path": str(job_path)})
        if not result.get("ok"):
            return result

        donor = Package(carrier)
        evidence = []
        pairs = []
        for target, size, tex, rows, body, align in jobs:
            index = target["index"]
            expected_size = size
            if size == "match_context":
                basis = json.loads((work / f"{index}-target.json").read_text(encoding="utf-8-sig"))
                expected_size = float(basis["full_size_pt"])
            replacement = next(r for r in donor.objects if r["part"] == MAIN and r["index"] == index)
            saved_mtef = mtef(donor.data[replacement["embedding"]])
            diff = mtef_read.compare(body, saved_mtef)
            if not diff["same"]:
                raise ValueError(f"Equation #{index} changed structure on save: first difference "
                                 f"{diff['first_difference']}")
            saved_rows = chain_mathml_rows((work / f"{index}-saved.mml").read_text(encoding="utf-8-sig"))
            plain = all(re.fullmatch(r"[A-Za-z0-9=+\-<>.,\s]+", row) for row in rows)
            if plain and [row.replace(" ", "") for row in saved_rows] != [row.replace(" ", "") for row in rows]:
                raise ValueError(f"Equation #{index} readback rows do not match the requested rows.")
            actual, _ = native_preferences(saved_mtef)
            if abs(actual - expected_size) > 0.001:
                raise ValueError(f"Equation #{index} failed Full-size readback.")
            pairs.append((target, donor, replacement))
            evidence.append({"index": index, "tex": tex, "rows": rows,
                             "saved_rows": saved_rows if plain else None,
                             "saved_full_size_pt": actual, "structure_readback": "mtef_records",
                             "row_text_readback": "mathml" if plain else "structure-only",
                             "native_alignment": align, "clipboard_used": False,
                             "verified_explicit_styles": _style_evidence(body),
                             "saved_native_sha256": replacement["native_sha256"]})
        return _publish(source, output_path, pairs, overwrite, evidence)


def _write_package(source, output, changes, drop=(), overwrite=False):
    """Write the package with replaced parts; dropped parts leave the archive, nothing else moves."""
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".docx", delete=False) as f:
            temp = Path(f.name)
        with zipfile.ZipFile(temp, "w") as zip_file:
            for info in source.infos:
                if info.filename in drop:
                    continue
                zip_file.writestr(copy.copy(info), changes.get(info.filename, source.data[info.filename]))
        if overwrite:
            os.replace(temp, output)
        else:
            # Windows rename refuses an existing destination, including one created during processing.
            if os.name == "nt":
                os.rename(temp, output)
            else:
                os.link(temp, output)
                temp.unlink()
        temp = None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _paragraph(node):
    while node is not None and not (node.namespaceURI == W and node.localName == "p"):
        node = node.parentNode
    return node


def beside_equations(input_path, output_path, manifest_path, overwrite=False, bridge=None):
    """Render a correct object beside each target, verify it, and only then remove the target.

    This is the route for a formula no writer will build: the TeX goes through Toggle TeX exactly
    as an ordinary render would, so MathType's own translator is what produces matrices, cases, the
    accents that carry no EMBELL record, and anything else outside the native surface. The difference
    from an ordinary render is the
    position - the marker sits in the run right after the object being replaced - and the last
    step, which removes the original only after the new object has passed the readback.

    The source file is never written: marking, rendering and removal all happen on copies, so a
    refused render leaves the equation exactly as it was. That is the whole point of going beside
    instead of editing in place - an in-place session has no undo at the file level.
    """
    source = Package(input_path)
    _output_path(source, output_path, overwrite)
    plan = json.loads(Path(manifest_path).read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or plan.get("schema_version") != 1:
        raise ValueError("Beside plan requires schema_version 1.")
    if plan.get("source_sha256") != source.digest:
        raise ValueError("Source SHA-256 changed; inspect and review the beside plan again.")

    operations = plan.get("operations")
    if not isinstance(operations, list) or not operations:
        raise ValueError("Beside plan needs a nonempty operations array.")
    jobs = []
    seen = set()
    for op in operations:
        if not isinstance(op, dict) or set(op) != {"target", "tex", "full_size_pt"}:
            raise ValueError("Beside operations require exactly target, tex and full_size_pt.")
        if op["full_size_pt"] != "match_context":
            raise ValueError("Beside placement takes its size from the paragraph it joins; "
                             "full_size_pt must be match_context.")
        tex = op["tex"]
        if not isinstance(tex, str) or not tex.strip() or any(char in tex for char in "\r\n"):
            raise ValueError("Beside tex must be one nonempty line.")
        target = source.target(op["target"])
        if target["part"] != MAIN:
            raise ValueError("Beside placement supports main-document inline equations only.")
        if target["index"] in seen:
            raise ValueError("Duplicate beside target.")
        seen.add(target["index"])
        jobs.append((target, tex))
    jobs.sort(key=lambda job: job[0]["index"])

    with tempfile.TemporaryDirectory(prefix="mathtype-beside-") as folder:
        work = Path(folder)
        # 1. One marker per target, in the run right after the object it will replace.
        marked = work / "marked.docx"
        document = source.docs[MAIN]
        for target, _ in jobs:
            mtef_beside.mark_after(document, target["_node"], mtef_beside.marker_text(target["index"]))
        _write_package(source, marked, {MAIN: document.toxml(encoding="utf-8")})

        # 2. The ordinary render route builds the object where the marker sits.
        manifest = {"schema_version": 1, "numbering": "preserve", "expected_remaining_omml": 0,
                    "exact_line_spacing": "keep", "references": [], "external_targets": [],
                    "equations": [{"id": f"beside_{target['index']}",
                                   "marker": mtef_beside.marker_text(target["index"]),
                                   "tex": tex, "layout": "inline", "numbered": False,
                                   "break_before": "none"} for target, tex in jobs]}
        manifest_file = work / "render.json"
        manifest_file.write_text(json.dumps(manifest, ensure_ascii=True), encoding="utf-8")
        carrier = work / "carrier.docx"

        import mathtype_batch
        if bridge is None:
            import mcp_server
            mathtype_batch.refuse_concurrent_job()
            bridge = mcp_server._invoke_bridge
        rendered = mathtype_batch.render(str(marked), str(carrier), str(manifest_file),
                                         bridge=bridge, resume=False)
        if not rendered.get("ok"):
            return {"ok": False, "action": "beside", "verified": False, "removed_original": 0,
                    "source_untouched": True, "render": rendered,
                    "next": "Nothing was removed and the source was not written: the render runs on a "
                            "copy. Review the TeX against the source and correct transcription errors only. "
                            "Consider a faithful reviewed MathType donor; otherwise report the limitation. "
                            "This failure does not authorize visible UI automation."}

        # 3. Read both objects back before anything is removed.
        built = Package(carrier)
        by_index = {(row["part"], row["index"]): row for row in built.objects}
        evidence = []
        for position, (target, tex) in enumerate(jobs):
            # Each marker becomes one object right after the object it followed, so a target at
            # index i moves to i + position and its replacement lands at i + position + 1.
            old_index = target["index"] + position
            old = by_index.get((MAIN, old_index))
            new = by_index.get((MAIN, old_index + 1))
            if old is None or old["native_sha256"] != target["native_sha256"]:
                return {"ok": False, "action": "beside", "verified": False, "removed_original": 0,
                        "source_untouched": True, "index": target["index"],
                        "error": "The original object changed during rendering; nothing was removed."}
            if new is None:
                return {"ok": False, "action": "beside", "verified": False, "removed_original": 0,
                        "source_untouched": True, "index": target["index"],
                        "error": "Toggle TeX created no object beside the target; nothing was removed."}
            if _paragraph(new["_node"]) is not _paragraph(old["_node"]):
                return {"ok": False, "action": "beside", "verified": False, "removed_original": 0,
                        "source_untouched": True, "index": target["index"],
                        "error": "The new object is not in the target's paragraph; nothing was removed."}

            saved = mtef(built.data[new["embedding"]])
            try:
                expected_size = native_preferences(mtef(built.data[old["embedding"]]))[0]
            except (ValueError, struct.error, IndexError):
                expected_size = None
            actual_size = native_preferences(saved)[0]
            outcome = mtef_beside.verdict(saved, tex, expected_size, actual_size)
            if not outcome["ok"]:
                failed = [check for check in outcome["checks"] if check["blocking"] and not check["ok"]]
                return {"ok": False, "action": "beside", "verified": False, "removed_original": 0,
                        "source_untouched": True, "index": target["index"], "tex": tex,
                        "checks": outcome["checks"], "warnings": outcome["warnings"],
                        "error": "The new object failed the readback: "
                                 + "; ".join(f"{check['check']} ({check['detail']})" for check in failed),
                        "next": "Nothing was removed. The original equation is still exactly as it was."}
            evidence.append({"index": target["index"], "tex": tex, "beside_index": old_index + 1,
                             "saved_full_size_pt": actual_size, "original_full_size_pt": expected_size,
                             "structure_readback": "mtef_records", "checks": outcome["checks"],
                             "warnings": outcome["warnings"],
                             "tex_annotation": outcome["info"]["tex"],
                             "saved_native_sha256": new["native_sha256"]})

        # 4. Only now: drop the originals, their now-unreferenced OLE parts, and publish.
        changes_doc = built.docs[MAIN]
        removed_rows = []
        for position, (target, _) in enumerate(jobs):
            removed = by_index[(MAIN, target["index"] + position)]
            removed_rows.append(removed)
            mtef_beside.remove_object(changes_doc, removed["_node"])
        changes = {MAIN: changes_doc.toxml(encoding="utf-8")}
        orphans = mtef_beside.orphan_parts(
            changes[MAIN].decode("utf-8"), built.owners, built.data,
            [name for row in removed_rows for name in (row["embedding"], row["preview"])], MAIN)
        if orphans["relationships"]:
            rels_name = "word/_rels/document.xml.rels"
            rels_doc = xml(built.data[rels_name])
            for rel in list(rels_doc.getElementsByTagNameNS(REL, "Relationship")):
                if rel.getAttribute("Id") in orphans["relationships"]:
                    rel.parentNode.removeChild(rel)
            changes[rels_name] = rels_doc.toxml(encoding="utf-8")
        _write_package(built, _output_path(source, output_path, overwrite), changes,
                       orphans["parts"], overwrite)

        final = Package(output_path)
        if len(final.objects) != len(source.objects):
            raise ValueError("Saved package lost or added equations.")
        if b"{{MATH:beside_" in final.data[MAIN]:
            raise ValueError("A beside marker survived the render.")
        for name in orphans["parts"]:
            if name in final.data:
                raise ValueError(f"An unreferenced part survived the cleanup: {name}")
        for position, (target, _) in enumerate(jobs):
            row = next(r for r in final.objects if (r["part"], r["index"]) == (MAIN, target["index"]))
            if row["native_sha256"] != evidence[position]["saved_native_sha256"]:
                raise ValueError(f"Equation #{target['index']} does not hold the verified object.")
        return {"ok": True, "action": "beside", "output_path": str(Path(output_path).resolve()),
                "source_sha256": source.digest, "output_sha256": final.digest,
                "equations_replaced": len(jobs), "source_untouched": True, "evidence": evidence,
                "package_cleanup": {"parts_removed": orphans["parts"],
                                    "relationships_removed": orphans["relationships"],
                                    "kept_shared_parts": [name for row in removed_rows
                                                          for name in (row["embedding"], row["preview"])
                                                          if name and name not in orphans["parts"]]},
                "validation": {"ok": True, "verified_before_removal": True,
                               "source_written_last": True, "markers_consumed": True,
                               "render_validation": rendered.get("validation")},
                "limitations": [
                    "Coverage stops where Toggle TeX stops: a command MathType keeps as red text "
                    "fails the readback instead of being accepted.",
                    "Structural readback and one-time positioning; the page render still needs a look."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inspect", "diagnose", "format", "replace", "native-chain",
                                           "native-math", "native-multiline", "beside"))
    parser.add_argument("--input", required=True)
    parser.add_argument("--output")
    parser.add_argument("--manifest")
    parser.add_argument("--donor")
    parser.add_argument("--baseline")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "inspect":
            result = inspect_document(args.input, args.baseline)
        elif args.action == "diagnose":
            result = diagnose_document(args.input, args.manifest)
        elif not args.output or not args.manifest:
            raise ValueError("format/replace require --output and --manifest.")
        elif args.action == "format":
            result = format_equations(args.input, args.output, args.manifest, args.overwrite)
        elif args.action == "native-chain":
            result = native_chain_equations(args.input, args.output, args.manifest, args.overwrite)
        elif args.action == "native-math":
            result = native_math_equations(args.input, args.output, args.manifest, args.overwrite)
        elif args.action == "native-multiline":
            result = native_multiline_equations(args.input, args.output, args.manifest, args.overwrite)
        elif args.action == "beside":
            result = beside_equations(args.input, args.output, args.manifest, args.overwrite)
        elif not args.donor:
            raise ValueError("replace requires --donor.")
        else:
            result = replace_equations(args.input, args.output, args.manifest, args.donor, args.overwrite)
    except Exception as exc:
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
