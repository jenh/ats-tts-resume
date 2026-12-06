#!/usr/bin/env python3
"""Export an ats-resume.cls .tex file into clean, ATS-friendly Markdown."""

from __future__ import annotations

import argparse
import re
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
    text = text.replace("\\&", "&").replace("\\%", "%")
    text = text.replace("---", " — ").replace("--", "–")
    text = re.sub(r"\s+\|\s+", " | ", text)
    text = re.sub(r"\s*—\s*", " — ", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip()


def convert_tex_to_markdown(tex: str) -> str:
    """Convert ats-resume.cls document source into clean Markdown."""
    tex = strip_comments(tex)
    begin_doc = tex.find("\\begin{document}")
    end_doc = tex.find("\\end{document}")
    preamble = tex[:begin_doc] if begin_doc != -1 else tex
    body = tex[begin_doc + len("\\begin{document}") : end_doc] if begin_doc != -1 else tex

    header_fields: dict[str, str] = {}
    for key in ("resumename", "resumesubtitle", "resumecontact"):
        m = re.search(rf"\\{key}\b", preamble)
        if m:
            args, _ = parse_command_args(preamble, m.end(), 1)
            header_fields[key] = clean_inline(args[0])

    out: list[str] = []
    if "resumename" in header_fields:
        out.append(f"# {header_fields['resumename']}")
    if "resumesubtitle" in header_fields:
        out.append(f"**{header_fields['resumesubtitle']}**")
    if "resumecontact" in header_fields:
        out.append(header_fields["resumecontact"])

    # Walk body macros in order.
    macro_specs = {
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
            item_text = clean_inline(body[pos:stop])
            if item_text:
                out.append(f"- {item_text}")
            pos = stop
            continue

        matched = False
        for name, argc in macro_specs.items():
            prefix = f"\\{name}"
            if body.startswith(prefix, pos) and (
                pos + len(prefix) == len(body) or not body[pos + len(prefix)].isalpha()
            ):
                args, end_pos = parse_command_args(body, pos + len(prefix), argc)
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
                pos = end_pos
                matched = True
                break
        if matched:
            continue

        # Plain paragraphs (e.g., Summary, Earlier Career Highlights, cover letter body).
        next_macro = len(body)
        for marker in (
            "\\resumesection",
            "\\resumecompany",
            "\\resumerole",
            "\\resumeentry",
            "\\skillrow",
            "\\detailentry",
            "\\letterdate",
            "\\letterrecipient",
            "\\letteropening",
            "\\letterclosing",
            "\\begin{resumelist}",
        ):
            idx = body.find(marker, pos)
            if idx != -1 and idx < next_macro:
                next_macro = idx
        chunk = body[pos:next_macro]
        for raw_para in re.split(r"\n\s*\n", chunk):
            para = clean_inline(raw_para)
            if para:
                out.append("")
                out.append(para)
        pos = next_macro

    return "\n".join(out).strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tex", type=Path, help="Input .tex file")
    parser.add_argument("-o", "--output", type=Path, help="Output .md file (default: <tex>.md)")
    args = parser.parse_args()

    out_path = args.output or args.tex.with_suffix(".md")
    md = convert_tex_to_markdown(args.tex.read_text(encoding="utf-8"))
    out_path.write_text(md, encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
