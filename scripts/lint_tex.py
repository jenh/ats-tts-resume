#!/usr/bin/env python3
"""Sanity-check ats-resume.cls sources before export, and exported .md/.txt files for leftover markup.

Usage:
  python3 scripts/lint_tex.py variants/<slug>/<file>.tex          # source structure check
  python3 scripts/lint_tex.py --output variants/<slug>/<file>.md   # LaTeX residue in Markdown
  python3 scripts/lint_tex.py --output variants/<slug>/<file>.txt  # LaTeX + Markdown residue in plain text
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from export_md import strip_comments

LATEX_RESIDUE_RE = re.compile(r"\\[A-Za-z]+\*?|\\[&%$#_{}]|\{document\b")

MARKDOWN_RESIDUE_PATTERNS = (
    ("bold", re.compile(r"\*\*[^*\n]+\*\*|__[^_\n]+__")),
    ("italics", re.compile(r"(?<![\w*])\*(?![\s*])[^*\n]+(?<![\s*])\*(?![\w*])")),
    ("link", re.compile(r"\[[^\]\n]+\]\([^)\s]+\)")),
    ("heading", re.compile(r"(?m)^#{1,6}\s")),
    ("code", re.compile(r"`[^`\n]+`")),
)


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def lint_tex_source(tex: str) -> list[str]:
    """Return structural problems that would leak into exports or break compilation."""
    problems: list[str] = []
    src = strip_comments(tex)

    if not re.search(r"\\documentclass\b", src):
        problems.append("Missing \\documentclass")

    begins = [m.start() for m in re.finditer(r"\\begin\{document\}", src)]
    ends = [m.start() for m in re.finditer(r"\\end\{document\}", src)]
    for m in re.finditer(r"\\(begin|end)\{document(?!\})", src):
        problems.append(f"Line {_line_of(src, m.start())}: unterminated \\{m.group(1)}{{document (missing '}}')")
    if len(begins) != 1:
        problems.append(f"Expected exactly one \\begin{{document}}, found {len(begins)}")
    if len(ends) != 1:
        problems.append(f"Expected exactly one \\end{{document}}, found {len(ends)}")
    if begins and ends and ends[-1] < begins[0]:
        problems.append("\\end{document} appears before \\begin{document}")

    # Brace balance, skipping escaped braces (\{ \}) and control symbols like \\.
    stack: list[int] = []
    i = 0
    while i < len(src):
        ch = src[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            stack.append(i)
        elif ch == "}":
            if stack:
                stack.pop()
            else:
                problems.append(f"Line {_line_of(src, i)}: unmatched '}}'")
        i += 1
    for pos in stack[:3]:
        snippet = src[pos : pos + 40].splitlines()[0]
        problems.append(f"Line {_line_of(src, pos)}: unclosed '{{' near {snippet!r}")
    if len(stack) > 3:
        problems.append(f"... and {len(stack) - 3} more unclosed '{{'")

    # Environment balance (\begin{x} ... \end{x}).
    env_stack: list[tuple[str, int]] = []
    for m in re.finditer(r"\\(begin|end)\{([^}\n]+)\}", src):
        kind, env = m.group(1), m.group(2)
        if kind == "begin":
            env_stack.append((env, m.start()))
        elif env_stack and env_stack[-1][0] == env:
            env_stack.pop()
        else:
            expected = env_stack[-1][0] if env_stack else "nothing open"
            problems.append(f"Line {_line_of(src, m.start())}: \\end{{{env}}} does not match ({expected})")
    for env, pos in env_stack:
        problems.append(f"Line {_line_of(src, pos)}: \\begin{{{env}}} is never closed")

    return problems


def latex_residue(text: str) -> list[str]:
    """Return unique LaTeX commands/escapes left in exported text."""
    found: list[str] = []
    for m in LATEX_RESIDUE_RE.finditer(text):
        if m.group(0) not in found:
            found.append(m.group(0))
    return found


def markdown_residue(text: str) -> list[str]:
    """Return Markdown markup left in a plain-text export, as 'kind: sample' strings."""
    found: list[str] = []
    for kind, pattern in MARKDOWN_RESIDUE_PATTERNS:
        m = pattern.search(text)
        if m:
            found.append(f"{kind}: {m.group(0).strip()[:40]!r}")
    return found


def output_residue(path: Path) -> list[str]:
    """Residue problems for an exported .md (LaTeX only) or .txt (LaTeX + Markdown)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    problems = [f"LaTeX residue: {', '.join(latex_residue(text))}"] if latex_residue(text) else []
    if path.suffix == ".txt":
        problems.extend(f"Markdown residue ({p})" for p in markdown_residue(text))
    return problems


def print_lint_report(path: Path, problems: list[str]) -> None:
    print(f"LINT_FAILED: {path} has structural problems; fix them before exporting or compiling:", file=sys.stderr)
    for p in problems:
        print(f"  [FAIL] {p}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", type=Path, help=".tex sources (or exports with --output)")
    parser.add_argument("--output", action="store_true", help="Check exported .md/.txt files for markup residue")
    args = parser.parse_args()

    code = 0
    for path in args.files:
        if not path.exists():
            print(f"ERROR: not found: {path}", file=sys.stderr)
            code = 2
            continue
        if args.output:
            problems = output_residue(path)
            if problems:
                print(f"RESIDUE: {path}", file=sys.stderr)
                for p in problems:
                    print(f"  [FAIL] {p}", file=sys.stderr)
                code = max(code, 1)
            else:
                print(f"OK: {path} has no LaTeX{' or Markdown' if path.suffix == '.txt' else ''} residue")
        else:
            problems = lint_tex_source(path.read_text(encoding="utf-8"))
            if problems:
                print_lint_report(path, problems)
                code = max(code, 1)
            else:
                print(f"OK: {path}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
