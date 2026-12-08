"""Regenerate the installation-smoke fixture from a reviewed chapter-numbered donor DOCX.

The committed fixture preserves the donor's six native chapter-numbered equations and references,
and adds one prose paragraph with two inline MathType markers. Run this only when the reviewed
donor changes; the test runtime uses the committed fixture and does not require the donor path.
"""
from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "tests" / "fixtures" / "installation-base.docx"
MARKERS = ("{{MATH:install_alpha}}", "{{MATH:install_pythagoras}}")
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
O = "urn:schemas-microsoft-com:office:office"

MARKER_PARAGRAPH = (
    '<w:p><w:r><w:t xml:space="preserve">安装检查：文内字符 '
    "{{MATH:install_alpha}} 与内联公式 {{MATH:install_pythagoras}} 均应保持不编号。"
    "</w:t></w:r></w:p>"
)


def inject_markers(document_xml: str) -> str:
    if MARKERS[0] in document_xml or MARKERS[1] in document_xml:
        raise ValueError("Installation fixture already contains a smoke-test marker.")
    if "<w:sectPr" not in document_xml:
        raise ValueError("Donor document lacks a sectPr element.")
    return document_xml.replace("<w:sectPr", MARKER_PARAGRAPH + "<w:sectPr", 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Reviewed chapter-numbered MathType DOCX.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    with zipfile.ZipFile(args.source) as source:
        entries = {info.filename: source.read(info.filename) for info in source.infolist()}
    document_name = "word/document.xml"
    entries[document_name] = inject_markers(entries[document_name].decode("utf-8")).encode("utf-8")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for name, data in entries.items():
            output.writestr(name, data)

    with zipfile.ZipFile(args.output) as package:
        xml = package.read(document_name).decode("utf-8")
        root = ET.fromstring(xml)
        ole_count = len(list(root.iter(f"{{{O}}}OLEObject")))
        if ole_count != 6:
            raise AssertionError(f"Expected six donor OLE objects, found {ole_count}.")
        for marker in MARKERS:
            if marker not in xml:
                raise AssertionError(f"Missing marker: {marker}")
    print(f"Created {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
