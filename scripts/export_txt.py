#!/usr/bin/env python3
"""Export an ats-resume.cls .tex file to plain text for paste-in application form fields.

Unlike the Markdown export, the output has no **bold**, *italics*, or [text](url) markup:
- Links become readable short URLs (github.com/user/repo); long or query-string URLs are shortened or dropped.
- Resumes keep plain-caps section headings, "- " bullets, one "Title | Company | Dates" line per role,
  and contact details on separate lines.
- Cover letters can start at the greeting (--body-only), since forms already collect name/contact/date.
- --ascii swaps smart quotes and dashes for straight quotes and hyphens, which some form fields mangle.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from export_md import is_cover_letter, parse_command_args, parse_document

MAX_URL_CHARS = 60

ASCII_MAP = {
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u2026": "...",
    "\u00a0": " ",
    "\u2022": "-",
}


def short_url(url: str) -> str | None:
    """Return a readable URL without scheme or www, or None if it is too long to be useful in text."""
    url = url.strip()
    if url.lower().startswith("mailto:"):
        return url[len("mailto:") :]
    parts = urlsplit(url if "://" in url else f"https://{url}")
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parts.path.rstrip("/")
    full = host + path + (f"?{parts.query}" if parts.query else "")
    if len(full) <= MAX_URL_CHARS and not parts.query:
        return full
    base = host + path
    return base if len(base) <= MAX_URL_CHARS else None


def _norm_label(label: str) -> str:
    label = re.sub(r"^(https?://)?(www\.)?", "", label.strip().lower())
    return label.removeprefix("mailto:").rstrip("/")


def render_link(url: str, label: str, in_parens: bool) -> str:
    """Turn \\href{url}{label} into plain text that reads well in a form field."""
    short = short_url(url)
    if url.strip().lower().startswith("mailto:"):
        return label or short or ""
    if not label:
        return short or ""
    if short is None:
        return label
    if _norm_label(label) in (short.lower(), _norm_label(url)):
        return short
    if re.fullmatch(r"[\w.-]+\.[a-z]{2,}(/\S*)?", label.strip(), re.IGNORECASE):
        # Label is itself a URL-like string (e.g., a shortened display URL); keep it.
        return label.strip()
    return f"{label}, {short}" if in_parens else f"{label} ({short})"


def clean_inline_text(text: str, ascii_only: bool = False) -> str:
    """Convert inline LaTeX markup to plain text (no Markdown)."""
    text = re.sub(r"\s+", " ", text).strip()
    stash: list[str] = []

    def protect(value: str) -> str:
        stash.append(value)
        return f"\x00{len(stash) - 1}\x00"

    simple = ("textbf", "textit", "texttt", "emph", "underline", "textsc", "textsf", "textrm", "mbox")
    pattern = re.compile(r"\\(href|url|" + "|".join(simple) + r")(?![A-Za-z])")
    while True:
        m = pattern.search(text)
        if not m:
            break
        cmd = m.group(1)
        argc = 2 if cmd == "href" else 1
        try:
            args, end_pos = parse_command_args(text, m.end(), argc)
        except ValueError:
            break
        if cmd == "href":
            before = text[: m.start()]
            in_parens = before.count("(") > before.count(")")
            repl = protect(render_link(args[0], clean_inline_text(args[1], ascii_only), in_parens))
        elif cmd == "url":
            repl = protect(short_url(args[0]) or "")
        else:
            inner = args[0]
            lead = " " if inner[:1].isspace() else ""
            trail = " " if inner[-1:].isspace() else ""
            repl = lead + clean_inline_text(inner, ascii_only) + trail
        text = text[: m.start()] + repl + text[end_pos:]

    text = text.replace("\\today", date.today().strftime("%B %d, %Y").replace(" 0", " "))
    text = text.replace("\\resumesep", " | ")
    text = re.sub(r"\\textbar(\{\})?", "|", text)
    text = text.replace("\\par", "")
    for esc, plain in (("\\&", "&"), ("\\%", "%"), ("\\$", "$"), ("\\#", "#"), ("\\_", "_"), ("\\{", "{"), ("\\}", "}")):
        text = text.replace(esc, plain)
    text = text.replace("\\\\", " ").replace("\\,", " ").replace("\\ ", " ")
    text = re.sub(r"(?<!\\)~", " ", text)
    text = text.replace("``", "\u201c").replace("''", "\u201d")
    text = text.replace("---", " \u2014 ").replace("--", "\u2013")
    text = re.sub(r"\s+\|\s+", " | ", text)
    text = re.sub(r"\s*\u2014\s*", " \u2014 ", text)
    text = re.sub(r" {2,}", " ", text).strip()

    text = re.sub(r"\x00(\d+)\x00", lambda mm: stash[int(mm.group(1))], text)
    if ascii_only:
        for src, dst in ASCII_MAP.items():
            text = text.replace(src, dst)
    return text


def render_text(
    header: dict[str, str],
    blocks: list[tuple[str, list[str]]],
    cover_letter: bool,
    body_only: bool = False,
    ascii_only: bool = False,
) -> str:
    """Render parsed blocks as plain text."""
    out: list[str] = []
    headings: set[int] = set()  # indexes of section heading lines (no blank line directly below them)

    def clean(raw: str) -> str:
        return clean_inline_text(raw, ascii_only)

    def blank() -> None:
        if out and out[-1] != "" and (len(out) - 1) not in headings:
            out.append("")

    if not (cover_letter and body_only):
        if "resumename" in header:
            out.append(clean(header["resumename"]))
        if "resumesubtitle" in header:
            out.append(clean(header["resumesubtitle"]))
        if "resumecontact" in header:
            for part in re.split(r"\\resumesep\b", header["resumecontact"]):
                cleaned = clean(part)
                if cleaned:
                    out.append(cleaned)

    started = not (cover_letter and body_only)
    current_org = ""  # org of the latest \resumecompany, repeated on each of its role lines
    unlisted_company: str | None = None  # "Org | Dates" line to emit if no role follows

    def flush_company() -> None:
        nonlocal unlisted_company
        if unlisted_company:
            blank()
            out.append(unlisted_company)
        unlisted_company = None

    for name, args in blocks:
        if not started:
            if name in ("letteropening", "para", "item"):
                started = True
            else:
                continue

        if name == "resumerole":
            unlisted_company = None
            blank()
            out.append(" | ".join(p for p in (clean(args[0]), current_org, clean(args[1])) if p))
            continue
        if name != "item":
            flush_company()
        if name == "resumesection":
            current_org = ""

        if name == "resumecompany":
            current_org = clean(args[0])
            unlisted_company = " | ".join(p for p in (current_org, clean(args[1])) if p)
        elif name == "item":
            item = clean(args[0])
            if item:
                out.append(f"- {item}")
        elif name == "para":
            para = clean(args[0])
            if para:
                blank()
                out.append(para)
        elif name == "resumesection":
            blank()
            out.append(clean(args[0]).upper())
            headings.add(len(out) - 1)
        elif name == "resumeentry":
            blank()
            out.append(" | ".join(p for p in (clean(a) for a in args) if p))
        elif name == "skillrow":
            out.append(f"{clean(args[0])}: {clean(args[1])}")
        elif name == "detailentry":
            out.append(" | ".join(p for p in (clean(a) for a in args) if p))
        elif name == "letterdate":
            if clean(args[0]):
                blank()
                out.append(clean(args[0]))
        elif name == "letterrecipient":
            lines = [clean(r) for r in re.split(r"\\\\", args[0])]
            if any(lines):
                blank()
                out.extend(line for line in lines if line)
        elif name == "letteropening":
            if clean(args[0]):
                blank()
                out.append(clean(args[0]))
        elif name == "letterclosing":
            blank()
            out.extend(line for line in (clean(args[0]), clean(args[1])) if line)

    flush_company()
    return "\n".join(out).strip() + "\n"


def convert_tex_to_text(tex: str, body_only: bool = False, ascii_only: bool = False) -> str:
    header, blocks = parse_document(tex)
    return render_text(header, blocks, is_cover_letter(tex), body_only=body_only, ascii_only=ascii_only)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tex", type=Path, help="Input .tex file")
    parser.add_argument("-o", "--output", type=Path, help="Output .txt file (default: <tex>.txt)")
    parser.add_argument(
        "--body-only",
        action="store_true",
        help="Cover letters: start at the greeting (skip letterhead, date, recipient); keep the sign-off",
    )
    parser.add_argument("--ascii", action="store_true", help="Straight quotes and '-' dashes for fields that mangle Unicode")
    args = parser.parse_args()

    from lint_tex import latex_residue, lint_tex_source, markdown_residue, print_lint_report

    tex = args.tex.read_text(encoding="utf-8")
    problems = lint_tex_source(tex)
    if problems:
        print_lint_report(args.tex, problems)
        return 1

    out_path = args.output or args.tex.with_suffix(".txt")
    txt = convert_tex_to_text(tex, body_only=args.body_only, ascii_only=args.ascii)
    out_path.write_text(txt, encoding="utf-8")
    print(f"Wrote {out_path}")
    residue = latex_residue(txt) + markdown_residue(txt)
    if residue:
        print(f"  [WARN] Markup left in {out_path.name}: {', '.join(residue)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
