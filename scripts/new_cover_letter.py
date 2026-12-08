#!/usr/bin/env python3
"""Create a matching ATS & TTS friendly cover letter .tex in variants/<slug>/<candidate>-cover-letter.tex."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from export_md import parse_command_args, strip_comments
from new_variant import default_base_resume, normalize_variant_slug, slugify_name, warn_if_sample_persona


TEMPLATE = """% !TEX program = lualatex
% Tailored cover letter: {variant_label}
% Build with `./build.sh {rel_dest}` (uses lualatex for PDF/UA-2 tagging + runs ATS/TTS checks).

\\ifdefined\\directlua
  \\DocumentMetadata{{
    tagging=on,
    pdfstandard=ua-2,
    lang=en-US
  }}
\\fi

\\documentclass[coverletter]{{ats-resume}}

%-------------------------------------------------------------------------------
% HEADER (inherited from {source_name})
%-------------------------------------------------------------------------------
\\resumename{{{name}}}
\\resumesubtitle{{{subtitle}}}
\\resumecontact{{{contact}}}

\\begin{{document}}
\\makeheader

\\letterdate{{\\today}}
% \\letterrecipient{{Hiring Team\\\\Company Name}}
\\letteropening{{Hello Hiring Team,}}

Opening paragraph: why this role caught your eye and the specific intersection of skills you bring to it.

\\begin{{resumelist}}
  \\item First high-leverage proof point from your resume, tied directly to the job description.
  \\item Second proof point showing measurable impact, hands-on craft, or cross-functional leadership.
\\end{{resumelist}}

Closing paragraph: reiterate enthusiasm and invite a conversation.

\\letterclosing{{Sincerely,}}{{{name}}}

\\end{{document}}
"""


def display_path(path: Path, repo_root: Path) -> str:
    """Repo-relative path when possible (a --source may live outside the repo)."""
    path = path.resolve()
    return path.relative_to(repo_root).as_posix() if path.is_relative_to(repo_root) else path.as_posix()


def extract_header(source: Path) -> tuple[str, str, str]:
    """Extract resumename, resumesubtitle, and resumecontact from a resume .tex file."""
    tex = strip_comments(source.read_text(encoding="utf-8"))
    fields: dict[str, str] = {}
    for key in ("resumename", "resumesubtitle", "resumecontact"):
        m = re.search(rf"\\{key}\b", tex)
        if m:
            args, _ = parse_command_args(tex, m.end(), 1)
            fields[key] = args[0].strip()
    return (
        fields.get("resumename", "Your Name"),
        fields.get("resumesubtitle", "Role Title"),
        fields.get("resumecontact", "email@example.com"),
    )


def find_folder_resume(folder: Path) -> Path | None:
    """Return the tailored resume .tex inside `folder` if present."""
    if not folder.is_dir():
        return None
    for tex in sorted(folder.glob("*.tex")):
        if not tex.stem.endswith("cover-letter"):
            return tex
    return None


def pick_header_source(
    repo_root: Path,
    variant_rel: Path,
    variants_dir: Path,
    explicit_source: Path | None,
) -> Path:
    """Prefer the matching tailored resume if it exists, otherwise fall back to resume.tex."""
    if explicit_source is not None:
        return explicit_source

    folder_resume = find_folder_resume(variants_dir / variant_rel)
    if folder_resume is not None:
        return folder_resume

    flat_resume = variants_dir / variant_rel.with_suffix(".tex")
    if flat_resume.exists():
        return flat_resume

    return default_base_resume(repo_root)


def resolve_cover_letter_dest(
    variant_rel: Path,
    variants_dir: Path,
    candidate_name: str,
    flat: bool,
    filename: str | None,
) -> Path:
    """Resolve destination path inside variants/."""
    if flat:
        if variant_rel.stem.endswith("-cover-letter"):
            return variants_dir / variant_rel.with_suffix(".tex")
        return variants_dir / variant_rel.with_name(f"{variant_rel.name}-cover-letter.tex")

    if filename:
        stem = Path(filename).with_suffix("").name
    else:
        cand = slugify_name(candidate_name)
        stem = "cover-letter" if cand == "resume" else f"{cand}-cover-letter"
    return variants_dir / variant_rel / f"{stem}.tex"


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "variant",
        help="Variant slug or path (e.g., acme-backend-engineer)",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Source .tex file to copy header fields from "
        "(defaults to the matching variant resume, then resume.local.tex, then resume.tex)",
    )
    parser.add_argument(
        "--name",
        default=None,
        help='Candidate name for the output filename (e.g., --name "Robin Doe" -> robin-doe-cover-letter.tex)',
    )
    parser.add_argument(
        "--filename",
        default=None,
        help="Custom output filename stem inside variants/<name>/ (default: <candidate>-cover-letter)",
    )
    parser.add_argument(
        "--flat",
        action="store_true",
        help="Create flat variants/<name>-cover-letter.tex instead of variants/<name>/<candidate>-cover-letter.tex",
    )
    args = parser.parse_args()

    variants_dir = repo_root / "variants"
    try:
        variant_rel = normalize_variant_slug(args.variant, variants_dir)
        source = pick_header_source(repo_root, variant_rel, variants_dir, args.source)
        if not source.exists():
            raise FileNotFoundError(f"Header source .tex not found: {source}")
        name, subtitle, contact = extract_header(source)
        if not args.name and not args.filename and not args.flat:
            warn_if_sample_persona(name)
        dest = resolve_cover_letter_dest(variant_rel, variants_dir, args.name or name, args.flat, args.filename)
        if dest.exists():
            raise FileExistsError(f"Cover letter already exists (refusing to overwrite): {dest}")
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    rel_dest = dest.relative_to(repo_root)
    content = TEMPLATE.format(
        variant_label=variant_rel.as_posix(),
        rel_dest=rel_dest.as_posix(),
        source_name=display_path(source, repo_root),
        name=name,
        subtitle=subtitle,
        contact=contact,
    )

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    print(f"Created {rel_dest} (header from {display_path(source, repo_root)})")
    print(f"Next: edit {rel_dest}, then run ./build.sh {rel_dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
