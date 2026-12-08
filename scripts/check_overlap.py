#!/usr/bin/env python3
"""Find repeated sentences and long shared phrases across documents in a variant folder.

A cover letter and a free-text application answer ("Why <company>?") are often read back to back,
so an opening line reused in both stands out. This compares, pairwise:
- each .tex document (resume, cover letter), using its body text without the name/contact header;
- any other .md/.txt drafts in the folder (application answers, notes) that are not exports of a .tex.
job_description.* and assessment.* are skipped, since they quote everything by design.
"""

from __future__ import annotations

import argparse
import re
import sys
from itertools import combinations
from pathlib import Path

from export_md import parse_document
from export_txt import clean_inline_text

SKIP_PREFIXES = ("job_description", "job-description", "assessment")
DEFAULT_NGRAM = 8
MIN_SENTENCE_WORDS = 6


def tex_body_text(path: Path) -> str:
    _, blocks = parse_document(path.read_text(encoding="utf-8"))
    parts: list[str] = []
    for kind, args in blocks:
        if kind in ("para", "item", "letteropening"):
            parts.append(clean_inline_text(args[0]))
        elif kind == "skillrow":
            parts.append(clean_inline_text(args[1]))
    return "\n".join(p for p in parts if p)


def plain_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # Markdown links -> label
    return re.sub(r"[*_`#>]+", " ", text)


def collect_documents(folder: Path) -> dict[str, str]:
    """Map document file name -> comparable body text."""
    docs: dict[str, str] = {}
    tex_stems = set()
    for tex in sorted(folder.glob("*.tex")):
        tex_stems.add(tex.stem)
        try:
            docs[tex.name] = tex_body_text(tex)
        except ValueError:
            continue
    for path in sorted(list(folder.glob("*.md")) + list(folder.glob("*.txt"))):
        if path.stem in tex_stems or path.name.lower().startswith(SKIP_PREFIXES):
            continue
        # Plain-text exports with options (e.g. letter-body.txt written with -o) of a .tex.
        if any(path.stem.startswith(stem) for stem in tex_stems):
            continue
        docs[path.name] = plain_text(path)
    return docs


def words_of(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower().replace("’", "'"))


def tokens_of(text: str, tag: str) -> list[str]:
    """Words of each line, separated by a per-document sentinel so shared runs never cross lines."""
    out: list[str] = []
    for i, line in enumerate(text.splitlines()):
        out.extend(words_of(line))
        out.append(f"\x00{tag}{i}")
    return out


def sentences_of(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def shared_runs(a: list[str], b: list[str], n: int) -> list[str]:
    """Return maximal word runs of length >= n that appear in both token lists."""
    if len(a) < n or len(b) < n:
        return []
    b_grams = {tuple(b[i : i + n]) for i in range(len(b) - n + 1)}
    hits = [i for i in range(len(a) - n + 1) if tuple(a[i : i + n]) in b_grams]
    runs: list[str] = []
    start = prev = None
    for i in hits + [None]:
        if start is not None and (i is None or i != prev + 1):
            runs.append(" ".join(a[start : prev + n]))
            start = None
        if i is not None and start is None:
            start = i
        prev = i
    return runs


def find_overlaps(folder: Path, n: int = DEFAULT_NGRAM) -> list[str]:
    """Return human-readable overlap findings for every pair of documents in folder."""
    docs = collect_documents(folder)
    findings: list[str] = []
    for (name_a, text_a), (name_b, text_b) in combinations(docs.items(), 2):
        reported: list[str] = []
        sents_b = {" ".join(words_of(s)) for s in sentences_of(text_b)}
        for sent in sentences_of(text_a):
            key = " ".join(words_of(sent))
            if len(key.split()) >= MIN_SENTENCE_WORDS and key in sents_b:
                reported.append(key)
        for run in shared_runs(tokens_of(text_a, "a"), tokens_of(text_b, "b"), n):
            if not any(run in r or r in run for r in reported):
                reported.append(run)
        for r in reported:
            snippet = r if len(r) <= 140 else r[:137] + "..."
            findings.append(f"{name_a} <-> {name_b}: \"{snippet}\"")
    return findings


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", help="Variant folder or slug (e.g., acme-backend-engineer)")
    parser.add_argument("-n", "--ngram", type=int, default=DEFAULT_NGRAM, help=f"Shared phrase length in words (default {DEFAULT_NGRAM})")
    args = parser.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        folder = repo_root / "variants" / args.folder
    if not folder.is_dir():
        print(f"ERROR: folder not found: {args.folder}", file=sys.stderr)
        return 2

    docs = collect_documents(folder)
    print(f"=== Overlap Check: {folder.name} ({', '.join(docs) or 'no documents'}) ===")
    findings = find_overlaps(folder, args.ngram)
    for f in findings:
        print(f"  [WARN] Repeated text {f}")
    if not findings:
        print("  OK: no repeated sentences or long shared phrases across documents.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
