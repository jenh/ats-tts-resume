#!/usr/bin/env python3
"""Advisory checks for an ats-resume.cls cover letter: length, em dashes, clichés, and \\today dates.

Counts only the letter body (greeting through the paragraph before the sign-off), not the letterhead.
Always exits 0 unless the file is missing or unparseable; findings are advisories for the writer.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from export_md import is_cover_letter, parse_document, strip_comments
from export_txt import clean_inline_text

MIN_WORDS = 300
MAX_WORDS = 450
MAX_EM_DASHES = 2

# Phrases that read as generic or AI-generated to many reviewers (see skills/tailor-application/SKILL.md).
CLICHES = (
    r"thrilled",
    r"passionate",
    r"self[- ]starter",
    r"tapestry",
    r"leverag(?:e|ing) synerg(?:y|ies)",
    r"synerg(?:y|ies)",
    r"delve",
    r"unwavering",
    r"testament to",
    r"game[- ]chang(?:er|ing)",
    r"fast[- ]paced",
    r"dynamic (?:team|environment)",
    r"results[- ]driven",
    r"go[- ]getter",
    r"think outside the box",
    r"wear many hats",
    r"hit the ground running",
    r"(?:i am|i'm) (?:excited|eager) to (?:apply|submit)",
    r"perfect fit",
    r"in today's (?:fast-paced|ever-changing|rapidly evolving)",
    r"ever[- ]evolving landscape",
    r"seamless(?:ly)?",
    r"cutting[- ]edge",
)


def letter_body(tex: str) -> str:
    """Return the cleaned letter body: opening paragraphs and list items, without header or sign-off."""
    _, blocks = parse_document(tex)
    parts = [clean_inline_text(args[0]) for kind, args in blocks if kind in ("para", "item")]
    return "\n\n".join(p for p in parts if p)


def check_letter(tex_path: Path, min_words: int = MIN_WORDS, max_words: int = MAX_WORDS) -> list[str]:
    """Return advisory warnings for a cover letter source file."""
    tex = tex_path.read_text(encoding="utf-8")
    body = letter_body(tex)
    warnings: list[str] = []

    words = len(re.findall(r"\b[\w'’-]+\b", body))
    if words < min_words or words > max_words:
        warnings.append(f"Body is {words} words (target {min_words}-{max_words} so it reads fully and fits one page).")

    dashes = body.count("—")
    if dashes > MAX_EM_DASHES:
        warnings.append(
            f"{dashes} em dashes in the body; some reviewers read heavy em-dash use as an AI tell. "
            "Consider commas, colons, or separate sentences for most of them."
        )

    hits: list[str] = []
    for pattern in CLICHES:
        for m in re.finditer(rf"\b{pattern}\b", body, re.IGNORECASE):
            if m.group(0).lower() not in (h.lower() for h in hits):
                hits.append(m.group(0))
    if hits:
        warnings.append(f"Generic/cliché phrasing: {', '.join(repr(h) for h in hits)}. Say what you did instead.")

    if "\\today" in strip_comments(tex):
        warnings.append(
            "Uses \\letterdate{\\today}: the date is fixed when the PDF is built. Rebuild on the day you submit, "
            "or write the date explicitly."
        )
    return warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tex", nargs="+", type=Path, help="Cover letter .tex file(s)")
    parser.add_argument("--min-words", type=int, default=MIN_WORDS)
    parser.add_argument("--max-words", type=int, default=MAX_WORDS)
    args = parser.parse_args()

    code = 0
    for tex_path in args.tex:
        if not tex_path.exists():
            print(f"ERROR: not found: {tex_path}", file=sys.stderr)
            code = 2
            continue
        tex = tex_path.read_text(encoding="utf-8")
        if not is_cover_letter(tex):
            print(f"Skipping {tex_path.name} (not \\documentclass[coverletter]{{ats-resume}})")
            continue
        try:
            warnings = check_letter(tex_path, args.min_words, args.max_words)
        except ValueError as exc:
            print(f"ERROR: could not parse {tex_path}: {exc}", file=sys.stderr)
            code = 2
            continue
        body_words = len(re.findall(r"\b[\w'’-]+\b", letter_body(tex)))
        print(f"=== Cover Letter Check: {tex_path.name} ({body_words} words) ===")
        for w in warnings:
            print(f"  [WARN] {w}")
        if not warnings:
            print("  OK: length, em dashes, and phrasing look fine.")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
