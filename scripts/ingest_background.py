#!/usr/bin/env python3
"""Extract readable text from a user's background/ (or archive/) folder efficiently."""

from __future__ import annotations

import argparse
import hashlib
import re
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path

if hasattr(signal, "SIGPIPE"):
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)

TEXT_EXTS = {".txt", ".md", ".tex", ".rst", ".csv", ".json", ".yaml", ".yml"}
DOCX_EXTS = {".docx"}
ODT_EXTS = {".odt"}
PDF_EXTS = {".pdf"}
SUPPORTED_EXTS = TEXT_EXTS | DOCX_EXTS | ODT_EXTS | PDF_EXTS

SKIP_FILENAMES = {"readme.md", ".gitkeep", ".ds_store"}


def file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest for deduplicating identical career files."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_pdf(path: Path) -> str:
    """Extract text from a PDF using pdftotext."""
    try:
        res = subprocess.run(
            ["pdftotext", str(path), "-"],
            check=True,
            capture_output=True,
            text=True,
        )
        return res.stdout
    except FileNotFoundError:
        return "[pdftotext not installed; skipping PDF extraction]"
    except subprocess.CalledProcessError as exc:
        return f"[pdftotext failed: {exc.stderr.strip()}]"


def extract_xml_archive(path: Path, inner_path: str) -> str:
    """Extract plain text from XML-based documents (.docx, .odt) using Python stdlib."""
    try:
        with zipfile.ZipFile(path) as zf:
            xml_bytes = zf.read(inner_path)
    except (zipfile.BadZipFile, KeyError) as exc:
        return f"[Could not read {path.name}: {exc}]"

    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = "".join(t for t in elem.itertext()).strip()
            if text:
                paragraphs.append(text)
    return "\n".join(paragraphs)


def extract_file(path: Path) -> str:
    """Extract text from a supported file format."""
    ext = path.suffix.lower()
    if ext in TEXT_EXTS:
        return path.read_text(encoding="utf-8", errors="replace")
    if ext in PDF_EXTS:
        return extract_pdf(path)
    if ext in DOCX_EXTS:
        return extract_xml_archive(path, "word/document.xml")
    if ext in ODT_EXTS:
        return extract_xml_archive(path, "content.xml")
    return ""


def iter_sources(paths: list[Path]) -> list[Path]:
    """Discover supported source documents from files or folders, newest modified first."""
    files: list[Path] = []
    for target in paths:
        if not target.exists():
            continue
        if target.is_file():
            if target.suffix.lower() in SUPPORTED_EXTS:
                files.append(target)
            continue
        if not target.is_dir():
            continue
        for p in target.rglob("*"):
            if not p.is_file():
                continue
            if any(part.startswith(".") for part in p.relative_to(target).parts):
                continue
            if p.name.lower() in SKIP_FILENAMES:
                continue
            if p.suffix.lower() in SUPPORTED_EXTS:
                files.append(p)
    return sorted(files, key=lambda p: (-p.stat().st_mtime, str(p)))


def search_paragraphs(text: str, pattern: re.Pattern[str]) -> list[str]:
    """Return matching paragraphs/lines from extracted text."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    hits: list[str] = []
    for block in blocks:
        if pattern.search(block):
            hits.append(block)
        elif len(block) > 600:
            # Fallback to line-level match for dense single-block extracts.
            for line in block.splitlines():
                if pattern.search(line):
                    hits.append(line.strip())
    return hits


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folders",
        nargs="*",
        type=Path,
        help="Files or folders to scan (defaults to background/ and archive/ if present)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List discovered files (newest first) without dumping contents",
    )
    parser.add_argument(
        "--search",
        nargs="+",
        default=None,
        help="Only print paragraphs matching any of these case-insensitive keywords/regexes",
    )
    parser.add_argument(
        "--max-file-mb",
        type=float,
        default=5.0,
        help="Skip files larger than N MB (default: 5.0, 0 for unlimited)",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=8000,
        help="Maximum characters per file (default: 8000, 0 for unlimited)",
    )
    parser.add_argument(
        "--max-total-chars",
        type=int,
        default=32000,
        help="Maximum total characters printed across all files (default: 32000, 0 for unlimited)",
    )
    parser.add_argument(
        "--all-duplicates",
        action="store_true",
        help="Include byte-identical duplicate files instead of skipping them",
    )
    args = parser.parse_args()

    folders = args.folders or [repo_root / "background", repo_root / "archive"]
    sources = iter_sources(folders)
    if not sources:
        checked = ", ".join(str(f) for f in folders)
        print(f"No supported source files found in: {checked}", file=sys.stderr)
        print("Supported formats: .md, .txt, .tex, .pdf, .docx, .odt", file=sys.stderr)
        return 1

    max_bytes = int(args.max_file_mb * 1024 * 1024) if args.max_file_mb > 0 else 0
    seen_hashes: dict[str, Path] = {}
    filtered: list[Path] = []

    for src in sources:
        size = src.stat().st_size
        too_big = max_bytes > 0 and size > max_bytes
        dup_of: Path | None = None
        if not too_big and not args.all_duplicates:
            digest = file_sha256(src)
            if digest in seen_hashes:
                dup_of = seen_hashes[digest]
            else:
                seen_hashes[digest] = src

        if args.list:
            mtime = datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y-%m-%d")
            flags = []
            if too_big:
                flags.append(f"SKIP>{args.max_file_mb:g}MB")
            if dup_of is not None:
                flags.append(f"DUP of {dup_of.name}")
            tag = f" [{' '.join(flags)}]" if flags else ""
            print(f"{mtime} | {size:>8} B | {src}{tag}")
            continue

        if not too_big and dup_of is None:
            filtered.append(src)

    if args.list:
        return 0

    pattern = re.compile("|".join(args.search), re.IGNORECASE) if args.search else None
    total_printed = 0

    for src in filtered:
        raw = extract_file(src).strip()
        if not raw:
            continue
        if pattern is not None:
            hits = search_paragraphs(raw, pattern)
            if not hits:
                continue
            text = "\n\n".join(hits)
        else:
            text = raw

        if args.max_chars > 0 and len(text) > args.max_chars:
            text = text[: args.max_chars] + f"\n... [truncated at {args.max_chars} chars]"
        if args.max_total_chars > 0 and total_printed + len(text) > args.max_total_chars:
            remaining = args.max_total_chars - total_printed
            if remaining <= 200:
                print(
                    f"[Reached --max-total-chars {args.max_total_chars}; pass specific file paths or --search to read more]",
                    file=sys.stderr,
                )
                break
            text = text[:remaining] + f"\n... [stopped at --max-total-chars {args.max_total_chars}]"

        print(f"===== FILE: {src} =====")
        print(text)
        print()
        total_printed += len(text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
