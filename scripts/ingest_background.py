#!/usr/bin/env python3
"""Extract readable text from background/ (or archive/) files, LinkedIn exports, and public GitHub."""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import re
import signal
import subprocess
import sys
import urllib.error
import urllib.request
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
ZIP_EXTS = {".zip"}
SUPPORTED_EXTS = TEXT_EXTS | DOCX_EXTS | ODT_EXTS | PDF_EXTS | ZIP_EXTS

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


def format_csv_text(raw_csv: str) -> str:
    """Format CSV exports (such as LinkedIn data exports) into compact readable lines."""
    reader = csv.reader(io.StringIO(raw_csv))
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows:
        return ""
    headers = [h.strip() for h in rows[0]]
    if len(rows) == 1:
        return ", ".join(h for h in headers if h)
    lines: list[str] = []
    for row in rows[1:]:
        pairs = []
        for idx, val in enumerate(row):
            cleaned = re.sub(r"\s+", " ", val).strip()
            if not cleaned:
                continue
            label = headers[idx] if idx < len(headers) and headers[idx] else f"col{idx + 1}"
            pairs.append(f"{label}: {cleaned}")
        if pairs:
            lines.append(" | ".join(pairs))
    return "\n".join(lines)


def extract_zip_archive(path: Path) -> str:
    """Extract readable CSV/text/Markdown entries from a .zip (e.g., LinkedIn export)."""
    try:
        with zipfile.ZipFile(path) as zf:
            sections: list[str] = []
            for info in sorted(zf.infolist(), key=lambda i: i.filename):
                if info.is_dir():
                    continue
                inner_name = info.filename
                if any(part.startswith(".") or part == "__MACOSX" for part in Path(inner_name).parts):
                    continue
                ext = Path(inner_name).suffix.lower()
                if ext not in TEXT_EXTS:
                    continue
                raw = zf.read(inner_name).decode("utf-8", errors="replace").strip()
                if not raw:
                    continue
                body = format_csv_text(raw) if ext == ".csv" else raw
                if body:
                    sections.append(f"--- {inner_name} ---\n{body}")
            return "\n\n".join(sections)
    except zipfile.BadZipFile as exc:
        return f"[Could not read zip {path.name}: {exc}]"


def extract_file(path: Path) -> str:
    """Extract text from a supported file format."""
    ext = path.suffix.lower()
    if ext == ".csv":
        return format_csv_text(path.read_text(encoding="utf-8", errors="replace"))
    if ext in TEXT_EXTS:
        return path.read_text(encoding="utf-8", errors="replace")
    if ext in PDF_EXTS:
        return extract_pdf(path)
    if ext in DOCX_EXTS:
        return extract_xml_archive(path, "word/document.xml")
    if ext in ODT_EXTS:
        return extract_xml_archive(path, "content.xml")
    if ext in ZIP_EXTS:
        return extract_zip_archive(path)
    return ""


def fetch_github_summary(
    username: str,
    include_forks: bool = False,
    fetch_readmes: bool = False,
    max_repos: int = 40,
) -> str:
    """Fetch public repositories for `username` via GitHub's unauthenticated REST API."""
    clean_user = username.strip().rstrip("/").split("/")[-1].lstrip("@")
    url = f"https://api.github.com/users/{clean_user}/repos?per_page=100&sort=updated"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ats-tts-resume-ingest",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            repos = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"NETWORK_BLOCKED: Could not fetch GitHub repos for '{clean_user}' ({exc}).\n"
            f"Ask the user for network permission or have them run locally:\n"
            f"  python3 scripts/ingest_background.py --github {clean_user} --save background/github-{clean_user}.md"
        ) from exc

    lines: list[str] = [f"# Public GitHub Repositories: {clean_user}", ""]
    kept = 0
    for repo in repos:
        if repo.get("fork") and not include_forks:
            continue
        if repo.get("archived"):
            continue
        kept += 1
        if kept > max_repos:
            break
        name = repo.get("name", "")
        html_url = repo.get("html_url", "")
        desc = (repo.get("description") or "").strip()
        lang = repo.get("language") or ""
        stars = repo.get("stargazers_count", 0)
        topics = ", ".join(repo.get("topics") or [])
        updated = (repo.get("updated_at") or "")[:10]

        meta = [p for p in (lang, f"{stars} stars" if stars else "", f"updated {updated}" if updated else "") if p]
        meta_str = f" ({', '.join(meta)})" if meta else ""
        lines.append(f"- **{name}**{meta_str}: {html_url}")
        if desc:
            lines.append(f"  - Description: {desc}")
        if topics:
            lines.append(f"  - Topics: {topics}")

        if fetch_readmes and kept <= 12:
            readme_url = f"https://api.github.com/repos/{clean_user}/{name}/readme"
            rreq = urllib.request.Request(
                readme_url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "ats-tts-resume-ingest",
                },
            )
            try:
                with urllib.request.urlopen(rreq, timeout=10) as rresp:
                    payload = json.loads(rresp.read().decode("utf-8"))
                if payload.get("encoding") == "base64" and payload.get("content"):
                    decoded = base64.b64decode(payload["content"]).decode("utf-8", errors="replace")
                    snippet = re.sub(r"\s+", " ", decoded).strip()[:500]
                    if snippet:
                        lines.append(f"  - README excerpt: {snippet}")
            except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
                pass

    if kept == 0:
        lines.append("(No non-fork public repositories found.)")
    return "\n".join(lines) + "\n"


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
        "--github",
        default=None,
        help="Fetch public GitHub repositories for a username or github.com/<user> URL",
    )
    parser.add_argument(
        "--include-forks",
        action="store_true",
        help="Include forked repositories when using --github",
    )
    parser.add_argument(
        "--fetch-readmes",
        action="store_true",
        help="Fetch short README excerpts for the 12 most recently updated repos (--github)",
    )
    parser.add_argument(
        "--save",
        type=Path,
        default=None,
        help="Save --github output to a Markdown file (e.g., background/github-user.md)",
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

    if args.github:
        try:
            gh_md = fetch_github_summary(
                args.github,
                include_forks=args.include_forks,
                fetch_readmes=args.fetch_readmes,
            )
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            args.save.write_text(gh_md, encoding="utf-8")
            print(f"Wrote {args.save}")
        else:
            print(gh_md)
        if not args.folders:
            return 0

    folders = args.folders or [repo_root / "background", repo_root / "archive"]
    sources = iter_sources(folders)
    if not sources:
        checked = ", ".join(str(f) for f in folders)
        print(f"No supported source files found in: {checked}", file=sys.stderr)
        print("Supported formats: .md, .txt, .tex, .csv, .pdf, .docx, .odt, .zip", file=sys.stderr)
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
