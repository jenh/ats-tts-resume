#!/usr/bin/env python3
"""Create a tailored resume variant in variants/<slug>/<candidate>-resume.tex."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from export_md import parse_command_args, strip_comments


def slugify_name(raw_name: str) -> str:
    """Convert a candidate name like 'Jane Filetrader' into 'jane-filetrader'."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", raw_name.strip().lower()).strip("-")
    return cleaned or "resume"


def candidate_slug_from_tex(source: Path) -> str:
    """Extract a safe lowercase slug from \\resumename{...}, falling back to 'resume'."""
    if not source.exists():
        return "resume"
    tex = strip_comments(source.read_text(encoding="utf-8"))
    m = re.search(r"\\resumename\b", tex)
    if not m:
        return "resume"
    try:
        args, _ = parse_command_args(tex, m.end(), 1)
    except ValueError:
        return "resume"
    slug = slugify_name(args[0])
    return slug


def normalize_variant_slug(name: str, variants_dir: Path) -> Path:
    """Validate and normalize a variant slug (or variants/<slug> path)."""
    raw = name.strip()
    if not raw:
        raise ValueError("Variant name cannot be empty.")

    candidate = Path(raw)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"Invalid variant name (must stay inside variants/): {name}")

    parts = list(candidate.parts)
    if parts and parts[0] == variants_dir.name:
        parts = parts[1:]
    if not parts:
        raise ValueError(f"Missing variant name after '{variants_dir.name}/': {name}")

    rel = Path(*parts).with_suffix("")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", rel.as_posix()):
        raise ValueError(f"Use only letters, numbers, '.', '_', '-', or '/' in variant name: {name}")
    return rel


def resolve_destination(
    name: str,
    variants_dir: Path,
    source: Path,
    flat: bool = False,
    filename: str | None = None,
) -> Path:
    """Resolve target .tex path inside variants/."""
    rel = normalize_variant_slug(name, variants_dir)
    if flat:
        return variants_dir / rel.with_suffix(".tex")

    if filename:
        stem = Path(filename).with_suffix("").name
    else:
        cand = candidate_slug_from_tex(source)
        stem = "resume" if cand == "resume" else f"{cand}-resume"
    return variants_dir / rel / f"{stem}.tex"


def create_variant(source: Path, dest: Path) -> None:
    """Copy `source` to `dest` without overwriting existing files."""
    if not source.exists():
        raise FileNotFoundError(f"Base resume not found: {source}")
    if dest.exists():
        raise FileExistsError(f"Variant already exists (refusing to overwrite): {dest}")

    content = source.read_text(encoding="utf-8")
    variant_label = dest.parent.name if dest.parent.name != "variants" else dest.stem
    banner = f"% Tailored variant: {variant_label} (branched from {source.name})"
    lines = content.splitlines(keepends=True)
    if lines and lines[0].startswith("% !TEX"):
        lines.insert(1, banner + "\n")
        new_content = "".join(lines)
    else:
        new_content = banner + "\n" + content

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(new_content, encoding="utf-8")


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "name",
        help="Variant slug or path (e.g., acme-backend-engineer)",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=repo_root / "resume.tex",
        help="Source .tex template to copy (default: resume.tex)",
    )
    parser.add_argument(
        "--filename",
        default=None,
        help="Custom output filename stem inside variants/<name>/ (default: <candidate>-resume)",
    )
    parser.add_argument(
        "--flat",
        action="store_true",
        help="Create flat variants/<name>.tex instead of variants/<name>/<candidate>-resume.tex",
    )
    args = parser.parse_args()

    variants_dir = repo_root / "variants"
    try:
        dest = resolve_destination(
            args.name,
            variants_dir,
            args.source,
            flat=args.flat,
            filename=args.filename,
        )
        create_variant(args.source, dest)
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    rel_dest = dest.relative_to(repo_root)
    print(f"Created {rel_dest} from {args.source.name}")
    print(f"Next: edit {rel_dest}, then run ./build.sh {rel_dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
