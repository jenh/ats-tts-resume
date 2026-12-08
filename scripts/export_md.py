#!/usr/bin/env python3
"""Export an ats-resume.cls .tex file into clean, ATS-friendly Markdown."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path


def strip_comments(tex: str) -> str:
    """Remove TeX comments while preserving escaped percent signs (\\%)."""
    lines = []
    for line in tex.splitlines():
        out: list[str] = []
        i = 0
        while i < len(line):
            if line[i] == "%" and (i == 0 or line[i - 1] != "\\"):
                break
            out.append(line[i])
            i += 1
        lines.append("".join(out))
    return "\n".join(lines)


def extract_balanced_arg(text: str, pos: int) -> tuple[str, int]:
    """Read a brace-delimited { ... } argument starting at or after pos."""
    while pos < len(text) and text[pos].isspace():
        pos += 1
    if pos >= len(text) or text[pos] != "{":
        raise ValueError(f"Expected '{{' at index {pos}")
    depth = 0
    start = pos + 1
    i = pos
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    raise ValueError("Unclosed '{' in TeX source")


def parse_command_args(text: str, start: int, count: int) -> tuple[list[str], int]:
    """Extract `count` brace-delimited arguments starting at `start`."""
    args: list[str] = []
    pos = start
    for _ in range(count):
        arg, pos = extract_balanced_arg(text, pos)
        args.append(arg)
    return args, pos


def clean_inline(text: str) -> str:
    """Convert inline LaTeX markup to plain Markdown."""
    # Collapse line continuations first.
    text = re.sub(r"\s+", " ", text).strip()

    # Replace \href{url}{label}, \textbf{...}, \textit{...}, \texttt{...} iteratively for nesting.
    for cmd, fmt in (
        ("href", lambda a: f"[{a[1]}]({a[0]})"),
        ("textbf", lambda a: f"**{a[0]}**"),
        ("textit", lambda a: f"*{a[0]}*"),
        ("texttt", lambda a: f"`{a[0]}`"),
    ):
        arg_count = 2 if cmd == "href" else 1
        token = f"\\{cmd}"
        while True:
            idx = text.find(token)
            if idx == -1:
                break
            after = idx + len(token)
            if after < len(text) and text[after].isalpha():
                break
            args, end_pos = parse_command_args(text, after, arg_count)
            text = text[:idx] + fmt(args) + text[end_pos:]

    text = text.replace("\\today", date.today().strftime("%B %d, %Y").replace(" 0", " "))
    text = text.replace("\\resumesep", " | ")
    text = text.replace("\\par", "")
    text = text.replace("\\&", "&").replace("\\%", "%").replace("\\$", "$")
    text = text.replace("\\#", "#").replace("\\_", "_")
    text = text.replace("---", " — ").replace("--", "–")
    text = re.sub(r"\s+\|\s+", " | ", text)
    text = re.sub(r"\s*—\s*", " — ", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


HEADER_KEYS = ("resumename", "resumesubtitle", "resumecontact")

# Body macros understood by the exporters, with their argument counts.
MACRO_SPECS = {
    "resumesection": 1,
    "resumecompany": 2,
    "resumerole": 2,
    "resumeentry": 3,
    "skillrow": 2,
    "detailentry": 3,
    "letterdate": 1,
    "letterrecipient": 1,
    "letteropening": 1,
    "letterclosing": 2,
}

PARAGRAPH_STOPS = tuple(f"\\{name}" for name in MACRO_SPECS) + ("\\begin{resumelist}",)


def is_cover_letter(tex: str) -> bool:
    """Return True when the source uses \\documentclass[coverletter]{ats-resume}."""
    return bool(re.search(r"\\documentclass\s*\[[^\]]*coverletter[^\]]*\]", strip_comments(tex)))


def parse_document(tex: str) -> tuple[dict[str, str], list[tuple[str, list[str]]]]:
    """Parse ats-resume.cls source into raw header fields and an ordered list of body blocks.

    Each block is (kind, raw_tex_args). Kinds are the macro names in MACRO_SPECS plus
    "item" (one resumelist \\item) and "para" (a plain paragraph). Arguments stay raw TeX so
    each renderer (Markdown, plain text, overlap checks) can clean them its own way.
    """
    tex = strip_comments(tex)
    begin_doc = tex.find("\\begin{document}")
    end_doc = tex.find("\\end{document}")
    preamble = tex[:begin_doc] if begin_doc != -1 else tex
    body = tex[begin_doc + len("\\begin{document}") : end_doc] if begin_doc != -1 else tex

    header: dict[str, str] = {}
    for key in HEADER_KEYS:
        m = re.search(rf"\\{key}\b", preamble)
        if m:
            args, _ = parse_command_args(preamble, m.end(), 1)
            header[key] = args[0]

    blocks: list[tuple[str, list[str]]] = []
    pos = 0
    in_list = False
    while pos < len(body):
        # Skip whitespace and \makeheader.
        if body[pos].isspace():
            pos += 1
            continue
        if body.startswith("\\makeheader", pos):
            pos += len("\\makeheader")
            continue
        if body.startswith("\\begin{resumelist}", pos):
            in_list = True
            pos += len("\\begin{resumelist}")
            continue
        if body.startswith("\\end{resumelist}", pos):
            in_list = False
            pos += len("\\end{resumelist}")
            continue

        if in_list and body.startswith("\\item", pos):
            pos += len("\\item")
            # Read until next \item or \end{resumelist}.
            next_item = body.find("\\item", pos)
            next_end = body.find("\\end{resumelist}", pos)
            candidates = [c for c in (next_item, next_end) if c != -1]
            stop = min(candidates) if candidates else len(body)
            blocks.append(("item", [body[pos:stop]]))
            pos = stop
            continue

        matched = False
        for name, argc in MACRO_SPECS.items():
            prefix = f"\\{name}"
            if body.startswith(prefix, pos) and (
                pos + len(prefix) == len(body) or not body[pos + len(prefix)].isalpha()
            ):
                args, end_pos = parse_command_args(body, pos + len(prefix), argc)
                blocks.append((name, args))
                pos = end_pos
                matched = True
                break
        if matched:
            continue

        # Plain paragraphs (e.g., Summary, Earlier Career Highlights, cover letter body).
        next_macro = len(body)
        for marker in PARAGRAPH_STOPS:
            idx = body.find(marker, pos)
            if idx != -1 and idx < next_macro:
                next_macro = idx
        chunk = body[pos:next_macro]
        for raw_para in re.split(r"\n\s*\n", chunk):
            if raw_para.strip():
                blocks.append(("para", [raw_para]))
        pos = next_macro

    return header, blocks


def render_markdown(header: dict[str, str], blocks: list[tuple[str, list[str]]]) -> str:
    """Render parsed blocks as clean Markdown."""
    out: list[str] = []
    fields = {k: clean_inline(v) for k, v in header.items()}
    if "resumename" in fields:
        out.append(f"# {fields['resumename']}")
    if "resumesubtitle" in fields:
        out.append(f"**{fields['resumesubtitle']}**")
    if "resumecontact" in fields:
        out.append(fields["resumecontact"])

    for name, args in blocks:
        if name == "item":
            item_text = clean_inline(args[0])
            if item_text:
                out.append(f"- {item_text}")
            continue
        if name == "para":
            para = clean_inline(args[0])
            if para:
                out.append("")
                out.append(para)
            continue

        cargs = [clean_inline(a) for a in args]
        if name == "resumesection":
            out.append("")
            out.append(f"## {cargs[0]}")
        elif name == "resumecompany":
            out.append("")
            out.append(f"### {cargs[0]} | {cargs[1]}")
        elif name == "resumerole":
            out.append("")
            out.append(f"**{cargs[0]}** | *{cargs[1]}*")
        elif name == "resumeentry":
            out.append("")
            out.append(f"### {cargs[0]} — {cargs[1]} | *{cargs[2]}*")
        elif name == "skillrow":
            out.append(f"- **{cargs[0]}:** {cargs[1]}")
        elif name == "detailentry":
            line = f"- **{cargs[0]}**"
            if cargs[1]:
                line += f" — {cargs[1]}"
            if cargs[2]:
                line += f" | *{cargs[2]}*"
            out.append(line)
        elif name == "letterdate":
            if cargs[0]:
                out.append("")
                out.append(cargs[0])
        elif name == "letterrecipient":
            if cargs[0]:
                out.append("")
                for rline in re.split(r"\\\\", args[0]):
                    cleaned = clean_inline(rline)
                    if cleaned:
                        out.append(cleaned)
        elif name == "letteropening":
            if cargs[0]:
                out.append("")
                out.append(f"**{cargs[0]}**")
        elif name == "letterclosing":
            out.append("")
            if cargs[0]:
                out.append(cargs[0])
            if cargs[1]:
                out.append(f"**{cargs[1]}**")

    return "\n".join(out).strip() + "\n"


def convert_tex_to_markdown(tex: str) -> str:
    """Convert ats-resume.cls document source into clean Markdown."""
    header, blocks = parse_document(tex)
    return render_markdown(header, blocks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tex", type=Path, help="Input .tex file")
    parser.add_argument("-o", "--output", type=Path, help="Output .md file (default: <tex>.md)")
    args = parser.parse_args()

    from lint_tex import latex_residue, lint_tex_source, print_lint_report

    tex = args.tex.read_text(encoding="utf-8")
    problems = lint_tex_source(tex)
    if problems:
        print_lint_report(args.tex, problems)
        return 1

    out_path = args.output or args.tex.with_suffix(".md")
    md = convert_tex_to_markdown(tex)
    out_path.write_text(md, encoding="utf-8")
    print(f"Wrote {out_path}")
    residue = latex_residue(md)
    if residue:
        print(f"  [WARN] LaTeX left in {out_path.name}: {', '.join(residue)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
