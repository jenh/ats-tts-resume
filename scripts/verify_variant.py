#!/usr/bin/env python3
"""Verify on disk that a tailored variant in variants/<slug>/ exists, was edited, and is fresh."""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

PLACEHOLDER_STRINGS = (
    "Jane Filetrader",
    "jane.filetrader@example.com",
    "Alex Rivera",
    "alex.rivera@example.com",
    "Opening paragraph: why this role caught your eye",
    "First high-leverage proof point from your resume",
    "Closing paragraph: reiterate enthusiasm",
)


def fmt_mtime(path: Path) -> str:
    """Format file mtime in local time for human and agent inspection."""
    return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")


def strip_comment_lines(text: str) -> str:
    """Remove leading TeX comment lines so variant banner lines don't mask identical copies."""
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("%")).strip()


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug", help="Variant slug or path (e.g., acme-backend-engineer)")
    parser.add_argument(
        "--require-pdf",
        action="store_true",
        help="Fail if compiled .pdf files are missing (default: warn only)",
    )
    parser.add_argument(
        "--max-age-minutes",
        type=float,
        default=None,
        help="Fail if .tex (or existing .md/.pdf) is older than N minutes (catches leftover runs)",
    )
    args = parser.parse_args()

    raw = args.slug.strip().rstrip("/")
    variants_dir = repo_root / "variants"
    candidate_dir = Path(raw)
    if not candidate_dir.is_absolute():
        if (repo_root / raw).exists():
            candidate_dir = repo_root / raw
        elif (variants_dir / raw).exists():
            candidate_dir = variants_dir / raw
        elif (variants_dir / f"{raw}.tex").exists():
            candidate_dir = variants_dir / f"{raw}.tex"
        else:
            candidate_dir = variants_dir / raw

    errors: list[str] = []
    warnings: list[str] = []

    if candidate_dir.is_file() and candidate_dir.suffix == ".tex":
        tex_files = [candidate_dir]
        folder = candidate_dir.parent
    elif candidate_dir.is_dir():
        folder = candidate_dir
        tex_files = sorted(folder.glob("*.tex"))
    else:
        print(f"FAIL: Variant path not found on disk: {candidate_dir}", file=sys.stderr)
        return 1

    if not tex_files:
        print(f"FAIL: No .tex files found inside {folder}", file=sys.stderr)
        return 1

    base_resume_tex = repo_root / "resume.tex"
    base_body = strip_comment_lines(base_resume_tex.read_text(encoding="utf-8")) if base_resume_tex.exists() else ""
    now = time.time()

    def check_age(path: Path) -> None:
        if args.max_age_minutes is None:
            return
        age_min = (now - path.stat().st_mtime) / 60.0
        if age_min > args.max_age_minutes:
            errors.append(
                f"{path.name} was modified {age_min:.1f} min ago (exceeds --max-age-minutes {args.max_age_minutes:g}; possible stale file from an earlier run)"
            )

    print(f"=== Variant Disk Check: {folder.relative_to(repo_root)} ===")
    for tex in tex_files:
        size = tex.stat().st_size
        text = tex.read_text(encoding="utf-8", errors="replace")
        print(f"  [FILE] {tex.name} ({size} bytes, modified {fmt_mtime(tex)})")
        if size == 0:
            errors.append(f"{tex.name} is empty (0 bytes)")
        check_age(tex)

        for marker in PLACEHOLDER_STRINGS:
            if marker in text:
                errors.append(f"{tex.name} still contains unedited placeholder text: {marker!r}")

        if not tex.stem.endswith("cover-letter") and base_body and strip_comment_lines(text) == base_body:
            errors.append(f"{tex.name} is identical to resume.tex (copied without any tailoring edits)")

        md = tex.with_suffix(".md")
        if md.exists():
            print(f"  [FILE] {md.name} ({md.stat().st_size} bytes, modified {fmt_mtime(md)})")
            check_age(md)
            if md.stat().st_mtime + 1 < tex.stat().st_mtime:
                errors.append(f"{md.name} is older than {tex.name} (stale Markdown export; re-run export_md.py / ./build.sh)")
        else:
            warnings.append(f"Missing Markdown export: {md.name}")

        pdf = tex.with_suffix(".pdf")
        if pdf.exists():
            print(f"  [FILE] {pdf.name} ({pdf.stat().st_size} bytes, modified {fmt_mtime(pdf)})")
            check_age(pdf)
            if pdf.stat().st_mtime + 1 < tex.stat().st_mtime:
                errors.append(f"{pdf.name} is older than {tex.name} (stale PDF from an earlier run; re-run ./build.sh)")
        else:
            msg = f"Missing compiled PDF: {pdf.name}"
            if args.require_pdf:
                errors.append(msg)
            else:
                warnings.append(msg)

    if folder != variants_dir:
        for doc in ("job_description.txt", "assessment.md"):
            p = folder / doc
            if p.exists():
                print(f"  [FILE] {doc} ({p.stat().st_size} bytes, modified {fmt_mtime(p)})")
            else:
                warnings.append(f"Optional artifact not present: {doc}")

    for w in warnings:
        print(f"  [WARN] {w}")
    for e in errors:
        print(f"  [FAIL] {e}", file=sys.stderr)

    if errors:
        return 1
    print("PASS: Variant files exist on disk, are freshly updated, and contain no unedited placeholders.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
