#!/usr/bin/env python3
"""Verify that a compiled resume PDF parses cleanly for ATS and TTS."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

PUA_RANGES = (
    (0xE000, 0xF8FF),
    (0xF0000, 0xFFFFD),
    (0x100000, 0x10FFFD),
)

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}


def extract_text(pdf_path: Path) -> str:
    """Extract plain text from a PDF using pdftotext."""
    result = subprocess.run(
        ["pdftotext", str(pdf_path), "-"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def check_pdf_tagging(pdf_path: Path) -> tuple[bool, list[str]]:
    """Inspect PDF catalog via qpdf to confirm PDF/UA / TTS structure tagging."""
    notes: list[str] = []
    try:
        result = subprocess.run(
            ["qpdf", "--json", str(pdf_path)],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return False, ["qpdf not installed; skipping PDF structure tree check"]
    except subprocess.CalledProcessError as exc:
        return False, [f"qpdf failed: {exc.stderr.strip()}"]

    data = json.loads(result.stdout)
    qpdf_objs = data.get("qpdf", [])
    if len(qpdf_objs) < 2 or not isinstance(qpdf_objs[1], dict):
        return False, ["Unexpected qpdf JSON structure"]

    objects = qpdf_objs[1]
    trailer = objects.get("trailer", {}).get("value", {})
    root_ref = trailer.get("/Root")
    if isinstance(root_ref, dict):
        root_ref = root_ref.get("value")
    root_obj = objects.get(f"obj:{root_ref}", {}).get("value", {})

    has_struct_tree = "/StructTreeRoot" in root_obj
    mark_info = root_obj.get("/MarkInfo", {})
    if isinstance(mark_info, str):
        mark_info = objects.get(f"obj:{mark_info}", {}).get("value", {})
    is_marked = mark_info.get("/Marked") is True
    lang = root_obj.get("/Lang")

    if not has_struct_tree:
        notes.append("Missing /StructTreeRoot (not a tagged PDF for TTS)")
    if not is_marked:
        notes.append("Missing /MarkInfo /Marked true")
    if not lang:
        notes.append("Missing /Lang metadata on document root")

    return has_struct_tree and is_marked and bool(lang), notes


def find_pua_chars(text: str) -> list[tuple[int, str]]:
    """Return unique private-use or replacement characters found in text."""
    found: dict[int, str] = {}
    for ch in text:
        cp = ord(ch)
        if cp == 0xFFFD or any(lo <= cp <= hi for lo, hi in PUA_RANGES):
            found[cp] = ch
    return sorted(found.items())


def check_resume(pdf_path: Path, current_year: int = 2026) -> int:
    """Run ATS and TTS readability checks on pdf_path and return exit code."""
    if not pdf_path.exists():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 2

    text = extract_text(pdf_path)
    errors: list[str] = []
    warnings: list[str] = []

    pua = find_pua_chars(text)
    if pua:
        codes = ", ".join(f"U+{cp:04X}" for cp, _ in pua)
        errors.append(f"Private-use/replacement glyphs found (breaks ATS & TTS): {codes}")

    found_ligs = [f"{repr(k)} ({v})" for k, v in LIGATURES.items() if k in text]
    if found_ligs:
        errors.append(f"Unicode ligature glyphs found (use NoCommon/NoRare): {', '.join(found_ligs)}")

    broken_hyphens = re.findall(r"[A-Za-z]{2,}[-\u2011]\n[A-Za-z]{2,}", text)
    if broken_hyphens:
        sample = ", ".join(repr(m) for m in broken_hyphens[:5])
        errors.append(f"Line-break hyphenation split words ({len(broken_hyphens)}): {sample}")

    if re.search(r"\bL\s*A\s*T\s*E\s*X\b", text) or "LATEX" in text:
        warnings.append("Detected styled/uppercase LATEX text; prefer plain 'LaTeX' for ATS/TTS.")

    years = sorted({int(y) for y in re.findall(r"\b(19\d{2}|20\d{2})\b", text)})
    old_years = [y for y in years if y < current_year - 15]
    if old_years:
        warnings.append(
            f"Dates older than 15 years detected ({', '.join(map(str, old_years))}) "
            "- consider moving older roles into an undated 'Earlier Career Highlights' section."
        )

    tagged_ok, tag_notes = check_pdf_tagging(pdf_path)
    if not tagged_ok:
        warnings.extend(tag_notes)

    pages = [p.strip() for p in text.split("\x0c") if p.strip()]
    print(f"=== ATS & TTS Check: {pdf_path.name} ===")
    print(f"Pages: {len(pages)} | Extracted chars: {len(text.strip())}")
    print(f"Tagged PDF (TTS/PDF-UA): {'YES' if tagged_ok else 'NO'}")

    if warnings:
        print("\nAdvisories:")
        for w in warnings:
            print(f"  [WARN] {w}")

    if errors:
        print("\nFailures:")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1

    print("\nPASS: Clean text extraction, zero PUA icons, zero ligature splits, zero broken hyphens.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="Path to compiled resume PDF")
    parser.add_argument("--dump-text", action="store_true", help="Print extracted text")
    args = parser.parse_args()

    code = check_resume(args.pdf)
    if args.dump_text and args.pdf.exists():
        print("\n--- Extracted Text Preview ---")
        print(extract_text(args.pdf))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
