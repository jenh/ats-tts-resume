#!/usr/bin/env python3
"""Verify on disk that a tailored variant in variants/<slug>/ exists, was edited, and is fresh.

Freshness is checked per output: each .pdf/.md/.txt must be at least as new as its own .tex source,
so editing only the resume does not make an untouched cover letter fail. --max-age-minutes adds a
wall-clock check that at least one .tex in the folder was edited recently (catches leftover runs).
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from check_overlap import find_overlaps
from check_provenance import (
    CONFIRMED_FILE,
    base_resume_path,
    check_folder,
    default_sources,
    no_variant_message,
    unresolved_message,
)
from export_md import is_cover_letter
from lint_tex import lint_tex_source, output_residue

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
        help="Fail if no .tex in the variant was modified in the last N minutes (catches leftover runs); "
        "files not touched in that window are listed as info",
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        type=Path,
        default=[],
        help="Career folders/files outside background/ to use as provenance evidence "
        "(or list them in variants/<slug>/sources.txt)",
    )
    parser.add_argument(
        "--today-max-age-hours",
        type=float,
        default=24.0,
        help="Warn when a letter dated with \\today has a PDF older than N hours (default: 24)",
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
        print(f"FAIL: {no_variant_message(raw)}", file=sys.stderr)
        return 1

    if not tex_files:
        print(f"FAIL: No .tex files found inside {folder}", file=sys.stderr)
        return 1

    base_resume_tex = repo_root / "resume.local.tex"
    if not base_resume_tex.exists():
        base_resume_tex = repo_root / "resume.tex"
    base_body = strip_comment_lines(base_resume_tex.read_text(encoding="utf-8")) if base_resume_tex.exists() else ""
    now = time.time()
    infos: list[str] = []
    confirmed_only: list[str] = []

    def age_minutes(path: Path) -> float:
        return (now - path.stat().st_mtime) / 60.0

    def check_output(out: Path, tex: Path, what: str, rebuild: str) -> None:
        print(f"  [FILE] {out.name} ({out.stat().st_size} bytes, modified {fmt_mtime(out)})")
        if out.stat().st_mtime + 1 < tex.stat().st_mtime:
            errors.append(f"{out.name} is older than {tex.name} (stale {what}; {rebuild})")
        if out.suffix in (".md", ".txt"):
            for problem in output_residue(out):
                errors.append(f"{out.name}: {problem} (fix the .tex source and re-export)")

    shown = folder.relative_to(repo_root) if folder.is_relative_to(repo_root) else folder
    print(f"=== Variant Disk Check: {shown} ===")
    for tex in tex_files:
        size = tex.stat().st_size
        text = tex.read_text(encoding="utf-8", errors="replace")
        print(f"  [FILE] {tex.name} ({size} bytes, modified {fmt_mtime(tex)})")
        if size == 0:
            errors.append(f"{tex.name} is empty (0 bytes)")
            continue
        if args.max_age_minutes is not None and age_minutes(tex) > args.max_age_minutes:
            infos.append(f"{tex.name} not modified in the last {args.max_age_minutes:g} min ({age_minutes(tex):.0f} min ago)")

        for problem in lint_tex_source(text):
            errors.append(f"{tex.name}: {problem}")

        for marker in PLACEHOLDER_STRINGS:
            if marker in text:
                errors.append(f"{tex.name} still contains unedited placeholder text: {marker!r}")

        if not is_cover_letter(text) and base_body and strip_comment_lines(text) == base_body:
            errors.append(f"{tex.name} is identical to {base_resume_tex.name} (copied without any tailoring edits)")

        md = tex.with_suffix(".md")
        if md.exists():
            check_output(md, tex, "Markdown export", "re-run ./build.sh")
        else:
            warnings.append(f"Missing Markdown export: {md.name}")

        txt = tex.with_suffix(".txt")
        if txt.exists():
            check_output(txt, tex, "plain-text export", "re-run ./build.sh or ./build.sh --txt")
        else:
            warnings.append(f"Missing plain-text export: {txt.name} (./build.sh --txt {tex.as_posix()})")

        pdf = tex.with_suffix(".pdf")
        if pdf.exists():
            check_output(pdf, tex, "PDF from an earlier run", "re-run ./build.sh")
            uses_today = any("\\today" in line.split("%", 1)[0] for line in text.splitlines())
            pdf_age_h = age_minutes(pdf) / 60.0
            if uses_today and pdf_age_h > args.today_max_age_hours:
                warnings.append(
                    f"{pdf.name} uses \\today and was built {fmt_mtime(pdf)}; its date is stale. "
                    "Rebuild on the day you submit."
                )
        else:
            msg = f"Missing compiled PDF: {pdf.name}"
            if args.require_pdf:
                errors.append(msg)
            else:
                warnings.append(msg)

    if args.max_age_minutes is not None and all(age_minutes(t) > args.max_age_minutes for t in tex_files):
        errors.append(
            f"No .tex in {folder.name} was modified in the last {args.max_age_minutes:g} min "
            "(possible stale files from an earlier run)"
        )

    if folder != variants_dir:
        for doc in ("job_description.txt", "assessment.md"):
            p = folder / doc
            if p.exists():
                print(f"  [FILE] {doc} ({p.stat().st_size} bytes, modified {fmt_mtime(p)})")
            else:
                warnings.append(f"Optional artifact not present: {doc}")

    if folder != variants_dir:
        for finding in find_overlaps(folder):
            warnings.append(f"Repeated text across documents: {finding}")

        # Provenance: every high-risk claim, employer, and title must trace to a real source file.
        findings, corpus = check_folder(folder, default_sources(repo_root, folder, args.sources), base_resume_path(repo_root))
        infos.append(f"Provenance evidence: {len(corpus.files)} source file(s); {len(corpus.excluded)} generated file(s) ignored")
        # Provenance: FAIL blocks (fabricated employers/titles/credentials/JD echoes); WARN is advisory for review.
        for f in findings:
            detail = f" ({f.detail})" if f.detail else ""
            if f.level == "FAIL":
                errors.append(f"PROVENANCE FAIL: {f.doc}: {f.category} not found in any source: {f.claim!r}{detail}")
            elif f.level == "WARN":
                warnings.append(f"PROVENANCE WARN: {f.doc}: {f.category} not found verbatim in sources: {f.claim!r}{detail}")
            elif f.level == "REVIEW":
                infos.append(f"Review: {f.doc}: job-description term used about the employer (fine if so): {f.claim!r}")
            else:
                confirmed_only.append(f"{f.doc}: {f.category} supported only by {CONFIRMED_FILE}: {f.claim!r}")
        fails = sum(f.level == "FAIL" for f in findings)
        warns = sum(f.level == "WARN" for f in findings)
        if fails:
            errors.append(unresolved_message(folder.name, fails, warns))

    for i in infos:
        print(f"  [INFO] {i}")
    for w in warnings:
        print(f"  [WARN] {w}")
    for c in confirmed_only:
        print(f"  [CONFIRM WITH USER] {c}")
    for e in errors:
        print(f"  [FAIL] {e}", file=sys.stderr)
    print(
        f"Summary: {len(errors)} blocking ([FAIL]), {len(warnings)} advisory ([WARN]), "
        f"{len(confirmed_only)} confirmation(s) ([CONFIRM WITH USER])."
    )

    if errors:
        return 1
    print("PASS: Variant files exist on disk, exports are newer than their sources, no placeholders or markup residue remain,")
    print("      and every claim traces to a source file.")
    if confirmed_only:
        print(f"      {len(confirmed_only)} claim(s) rest only on {CONFIRMED_FILE} (listed above): show them to the user before submitting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
