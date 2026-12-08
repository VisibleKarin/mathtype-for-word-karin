"""Opt-in installation smoke test: chapter-numbered donor plus inline MathType equations.

Usage:
    python tests/run-installation-smoke.py --output-dir <new absolute folder>

Requires installed Word and MathType. The committed fixture already contains six reviewed native
chapter-numbered equations and references; this test renders two additional inline markers, verifies
the original six native OLE streams and number/reference fields are preserved, and checks that the
new inline equations receive no equation number.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import mathtype_batch
import mathtype_local
import mcp_server

FIXTURE = ROOT / "tests" / "fixtures" / "installation-base.docx"
MANIFEST = ROOT / "tests" / "fixtures" / "installation-manifest.json"
EXPECTED_LABELS = {"(1-1)", "(1-2)", "(1-3)", "(2-1)", "(2-2)", "(2-3)"}
MATH_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"


def fail(message: str) -> None:
    raise AssertionError(message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    os.environ["MATHTYPE_JOBS_DIR"] = str(output_dir / "jobs")

    baseline = mcp_server._process_pids("WINWORD.EXE")
    try:
        probe = mcp_server._invoke_bridge("probe", {}, timeout=120)
        if not probe.get("ok") or probe.get("word_ready") is False:
            fail(f"Word/MathType probe failed: {probe.get('error', probe)}")

        input_path = output_dir / "installation-input.docx"
        output_path = output_dir / "installation-output.docx"
        shutil.copy2(FIXTURE, input_path)

        source = mathtype_local.Package(input_path)
        if len(source.objects) != 6:
            fail(f"Installation fixture should contain six donor objects, found {len(source.objects)}.")
        source_hashes = [row["native_sha256"] for row in source.objects]

        result = mathtype_batch.render(
            str(input_path),
            str(output_path),
            str(MANIFEST),
            bridge=mcp_server._invoke_bridge,
            overwrite=False,
        )
        if not result.get("ok"):
            fail(f"Render failed: {result.get('error', result)}")

        validation = result.get("validation") or {}
        counts = validation.get("counts") or {}
        if counts.get("mathtype_objects") != 8:
            fail(f"Expected eight MathType objects, counts were {counts}.")
        if counts.get("native_number_fields") != 6:
            fail(f"Expected six preserved native number fields, counts were {counts}.")
        if counts.get("native_reference_fields") != 6:
            fail(f"Expected six preserved native reference fields, counts were {counts}.")
        if set(validation.get("equation_labels") or []) != EXPECTED_LABELS:
            fail(f"Unexpected equation labels: {validation.get('equation_labels')}")

        saved = mathtype_local.Package(output_path)
        if len(saved.objects) != 8:
            fail(f"Saved document should contain eight objects, found {len(saved.objects)}.")
        saved_hashes = [row["native_sha256"] for row in saved.objects[:6]]
        if saved_hashes != source_hashes:
            fail("The six donor OLE native streams were not preserved byte-for-byte.")

        saved_xml = saved.data[mathtype_local.MAIN].decode("utf-8")
        if "{{MATH:" in saved_xml or "{{EQREF:" in saved_xml:
            fail("A render marker remained in the saved document.")
        saved_tree = ET.fromstring(saved_xml.encode("utf-8"))
        if list(saved_tree.iter(f"{MATH_NS}oMath")):
            fail("The saved document contains an unrendered Word OMath object.")

        deadline = time.monotonic() + 8
        while mcp_server._process_pids("WINWORD.EXE") != baseline:
            if time.monotonic() >= deadline:
                fail("The Word process baseline was not restored after the installation smoke test.")
            time.sleep(0.1)

        report = {
            "ok": True,
            "fixture": str(FIXTURE),
            "input_path": str(input_path),
            "output_path": str(output_path),
            "validation": validation,
            "donor_native_streams_preserved": True,
            "added_inline_equations": 2,
            "added_numbered_equations": 0,
            "word_process_baseline_restored": True,
        }
        report_path = output_dir / "installation-smoke-report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=True, indent=2), encoding="utf-8")
        print(json.dumps({"ok": True, "report": str(report_path), "counts": counts}, ensure_ascii=True))
        return 0
    finally:
        os.environ.pop("MATHTYPE_JOBS_DIR", None)


if __name__ == "__main__":
    raise SystemExit(main())
