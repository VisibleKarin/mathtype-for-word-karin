from __future__ import annotations

import json
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "installation-base.docx"
MANIFEST = ROOT / "tests" / "fixtures" / "installation-manifest.json"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
O = "{urn:schemas-microsoft-com:office:office}"


class InstallationFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        with zipfile.ZipFile(FIXTURE) as package:
            cls.document_xml = package.read("word/document.xml").decode("utf-8")
            cls.entries = set(package.namelist())
        cls.root = ET.fromstring(cls.document_xml)

    def test_manifest_defines_only_two_unmarked_inline_equations(self):
        self.assertEqual(self.manifest["schema_version"], 1)
        self.assertEqual(self.manifest["numbering"], "preserve")
        self.assertEqual(self.manifest["exact_line_spacing"], "keep")
        self.assertEqual(self.manifest["references"], [])
        equations = self.manifest["equations"]
        self.assertEqual([item["id"] for item in equations], ["install_alpha", "install_pythagoras"])
        self.assertEqual([item["layout"] for item in equations], ["inline", "inline"])
        self.assertFalse(any(item.get("numbered", False) for item in equations))
        self.assertEqual([item["marker"] for item in equations],
                         ["{{MATH:install_alpha}}", "{{MATH:install_pythagoras}}"])

    def test_fixture_preserves_six_chapter_numbered_donor_objects(self):
        objects = list(self.root.iter(f"{O}OLEObject"))
        self.assertEqual(len(objects), 6)
        embeddings = [name for name in self.entries if name.startswith("word/embeddings/oleObject")]
        previews = [name for name in self.entries if name.startswith("word/media/image")]
        self.assertEqual(len(embeddings), 6)
        self.assertEqual(len(previews), 6)

        instructions = "".join(node.text or "" for node in self.root.iter(f"{W}instrText"))
        self.assertEqual(instructions.count("MTPlaceRef"), 6)
        self.assertEqual(instructions.count("GOTOBUTTON"), 6)
        bookmarks = [node.attrib[f"{W}name"] for node in self.root.iter(f"{W}bookmarkStart")]
        self.assertEqual(sum(name.startswith("ZEqnNum") for name in bookmarks), 5)

    def test_fixture_contains_installation_markers_and_no_new_reference_marker(self):
        for marker in ("{{MATH:install_alpha}}", "{{MATH:install_pythagoras}}"):
            self.assertIn(marker, self.document_xml)
        self.assertNotIn("{{EQREF:", self.document_xml)
        for equation in self.manifest["equations"]:
            self.assertIn(equation["marker"], self.document_xml)


if __name__ == "__main__":
    unittest.main()
