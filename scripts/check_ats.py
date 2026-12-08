#!/usr/bin/env python3
"""Verify that a compiled resume PDF parses cleanly for ATS and TTS."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from export_md import clean_inline, is_cover_letter, parse_document

PUA_RANGES = (
    (0xE000, 0xF8FF),
    (0xF0000, 0xFFFFD),
    (0x100000, 0x10FFFD),
)

LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
}


DATE_WINDOW_YEARS = 15

MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
    r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?|Spring|Summer|Fall|Autumn|Winter)\.?"
)
YEAR = r"(?:19|20)\d{2}"
# "March 2022 – Present", "2019 - 2021", "Jan. 2020 to Dec 2023". \s also matches newlines so
# ranges wrapped across extracted lines are still found (and flagged).
DATE_RANGE_RE = re.compile(
    rf"(?:{MONTH}\s+)?(?P<start>{YEAR})\s*(?:–|—|-|to)\s*"
    rf"(?:(?:{MONTH}\s+)?(?P<end>{YEAR})\b|(?P<present>Present|Current|Now|Today)\b)",
    re.IGNORECASE,
)
YEAR_RE = re.compile(rf"\b{YEAR}\b")
LEGAL_SUFFIX_RE = re.compile(r"\b(?:Inc|LLC|L\.L\.C|Ltd|Corp|Co|GmbH|LLP|PLC|S\.A|AG|BV)\b\.?", re.IGNORECASE)

STOPWORDS = set(
    """a about above across after all also an and any are as at be been being both but by can could do does
    each etc for from has have having how if in including into is it its may more most must new not of on one
    or other our out over per such than that the their them then there these they this those through to under
    up us use using via we well what when where which while who will with within work working would you your
    able ability across strong experience years year team teams role roles help including like make plus
    candidate candidates ideal looking join based related etc e.g i.e nice own requirements required
    preferred qualifications minimum responsibilities bonus senior junior""".split()
)


def end_year(match: re.Match[str], current_year: int) -> int:
    return current_year if match.group("present") else int(match.group("end"))


def parse_entries(tex_path: Path | None, text: str) -> tuple[list[dict[str, str]], str]:
    """Return dated entries as dicts (title, org, dates) plus where they came from ("tex" or "pdf")."""
    entries: list[dict[str, str]] = []
    if tex_path is not None and tex_path.exists():
        try:
            _, blocks = parse_document(tex_path.read_text(encoding="utf-8"))
        except ValueError:
            blocks = []
        org = ""
        for name, args in blocks:
            cargs = [clean_inline(a) for a in args]
            if name == "resumecompany":
                org = cargs[0]
                entries.append({"kind": "company", "title": "", "org": cargs[0], "dates": cargs[1]})
            elif name == "resumerole":
                entries.append({"kind": "role", "title": cargs[0], "org": org, "dates": cargs[1]})
            elif name == "resumeentry":
                entries.append({"kind": "entry", "title": cargs[0], "org": cargs[1], "dates": cargs[2]})
            elif name == "detailentry" and DATE_RANGE_RE.search(cargs[2]):
                entries.append({"kind": "detail", "title": cargs[0], "org": cargs[1], "dates": cargs[2]})
            elif name == "resumesection":
                org = ""
        if entries:
            return entries, "tex"

    # Fallback: lines of extracted PDF text ending in a date range ("Title — Org | Dates").
    for line in text.splitlines():
        m = DATE_RANGE_RE.search(line)
        if not m:
            continue
        prefix = line[: m.start()].strip().rstrip("|,–—-").strip()
        if " — " in prefix:
            title, org = (p.strip() for p in prefix.split(" — ", 1))
        else:
            title, org = prefix, ""
        entries.append({"kind": "line", "title": title, "org": org, "dates": m.group(0)})
    return entries, "pdf"


def field_warnings(entries: list[dict[str, str]], text: str, current_year: int) -> list[str]:
    """Heuristics for how field-level ATS parsers will read title/org/dates."""
    warnings: list[str] = []
    cutoff = current_year - DATE_WINDOW_YEARS
    old: list[str] = []
    for e in entries:
        label = " | ".join(p for p in (e["title"], e["org"]) if p) or "(untitled entry)"
        m = DATE_RANGE_RE.search(e["dates"])
        if m and end_year(m, current_year) < cutoff:
            old.append(f"{label} ({e['dates']})")
        if e["kind"] != "company" and YEAR_RE.search(e["title"]):
            warnings.append(
                f"Year inside a title ({e['title']!r}): parsers may read it as the start date; "
                "move it into a bullet or drop it."
            )
        org = e["org"]
        if org and e["kind"] in ("company", "entry", "line", "detail"):
            if "," in org:
                warnings.append(
                    f"Comma in organization field ({org!r}): comma-splitting parsers may truncate it to "
                    f"{org.split(',')[0].strip()!r}."
                )
            parts = re.split(r"\s+(?:&|and)\s+", org)
            if len(parts) > 1 and LEGAL_SUFFIX_RE.search(parts[0]):
                warnings.append(
                    f"Organization field looks like two organizations joined ({org!r}); list them as separate entries "
                    "or pick the employer of record."
                )
    if old:
        warnings.append(
            f"Entries that ended more than {DATE_WINDOW_YEARS} years ago (before {cutoff}): "
            + "; ".join(old)
            + " - consider moving them into an undated 'Earlier Career Highlights' section."
        )

    wrapped_entries = 0
    for e in entries:
        # Rebuild the line ats-resume.cls prints for this entry and look for it in the PDF text,
        # allowing any whitespace (including line breaks) between words.
        if e["kind"] == "company":
            shown = f"{e['org']} | {e['dates']}"
        elif e["kind"] == "role":
            shown = f"{e['title']} | {e['dates']}"
        elif e["kind"] == "entry":
            shown = f"{e['title']} — {e['org']} | {e['dates']}"
        else:
            continue
        words = shown.split()
        m = re.search(r"\s+".join(re.escape(w) for w in words), text) if words else None
        if m and "\n" in m.group(0):
            wrapped_entries += 1
            label = e["title"] or e["org"]
            warnings.append(
                f"Entry line wraps across lines ({label!r} ... {e['dates']!r}): parsers may split the title, "
                "organization, or dates; shorten the title or organization so it fits on one line."
            )
    if wrapped_entries:
        return warnings

    for m in DATE_RANGE_RE.finditer(text):
        if "\n" in m.group(0):
            line_start = text.rfind("\n", 0, m.start()) + 1
            context = text[line_start : m.start()].strip()[-50:]
            warnings.append(
                f"Date range wrapped across lines ({m.group(0)!r} after {context!r}): parsers may lose the end date; "
                "shorten the title/org line."
            )
    return warnings


def keyword_terms(jd_text: str, top: int) -> list[str]:
    """Rank candidate keywords from a job description: repeated two-word phrases, then single words."""
    word_re = re.compile(r"[A-Za-z][A-Za-z0-9+#/-]*[A-Za-z0-9+#]|[A-Za-z]")
    unigrams: Counter[str] = Counter()
    bigrams: Counter[str] = Counter()
    # Phrases never span punctuation, so "platform. Requirements" is not a phrase.
    for segment in re.split(r"[.,;:!?()\[\]\n•|]+", jd_text):
        tokens = [w.lower() for w in word_re.findall(segment)]
        for i, tok in enumerate(tokens):
            if tok not in STOPWORDS and len(tok) > 2:
                unigrams[tok] += 1
            if i + 1 < len(tokens):
                nxt = tokens[i + 1]
                if tok not in STOPWORDS and nxt not in STOPWORDS and len(tok) > 1 and len(nxt) > 1:
                    bigrams[f"{tok} {nxt}"] += 1
    phrases = {t: c for t, c in bigrams.items() if c >= 2}
    scored = {t: c * 2 for t, c in phrases.items()}
    for tok, c in unigrams.items():
        # Skip single words that only ever appear inside a kept phrase.
        if c > sum(pc for t, pc in phrases.items() if tok in t.split()):
            scored[tok] = c
    ranked = sorted(scored, key=lambda t: (-scored[t], t))
    return ranked[:top]


def keyword_report(jd_path: Path, text: str, top: int) -> None:
    jd = jd_path.read_text(encoding="utf-8", errors="replace")
    haystack = re.sub(r"\s+", " ", text.lower())
    terms = keyword_terms(jd, top)
    present = [t for t in terms if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", haystack)]
    missing = [t for t in terms if t not in present]
    print(f"\nJD keyword coverage ({len(present)}/{len(terms)} of the top terms in {jd_path.name}):")
    print(f"  Present: {', '.join(present) or '(none)'}")
    print(f"  Missing: {', '.join(missing) or '(none)'}")
    print("  (Heuristic list: add a missing term only where it truthfully describes verified work.)")


def extract_text(pdf_path: Path) -> str:
    """Extract plain text from a PDF using pdftotext."""
    result = subprocess.run(
        ["pdftotext", str(pdf_path), "-"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def check_pdf_tagging(pdf_path: Path) -> tuple[bool, list[str]]:
    """Inspect PDF catalog via qpdf to confirm PDF/UA / TTS structure tagging."""
    notes: list[str] = []
    try:
        result = subprocess.run(
            ["qpdf", "--json", str(pdf_path)],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return False, ["qpdf not installed; skipping PDF structure tree check"]
    except subprocess.CalledProcessError as exc:
        return False, [f"qpdf failed: {exc.stderr.strip()}"]

    data = json.loads(result.stdout)
    qpdf_objs = data.get("qpdf", [])
    if len(qpdf_objs) < 2 or not isinstance(qpdf_objs[1], dict):
        return False, ["Unexpected qpdf JSON structure"]

    objects = qpdf_objs[1]
    trailer = objects.get("trailer", {}).get("value", {})
    root_ref = trailer.get("/Root")
    if isinstance(root_ref, dict):
        root_ref = root_ref.get("value")
    root_obj = objects.get(f"obj:{root_ref}", {}).get("value", {})

    has_struct_tree = "/StructTreeRoot" in root_obj
    mark_info = root_obj.get("/MarkInfo", {})
    if isinstance(mark_info, str):
        mark_info = objects.get(f"obj:{mark_info}", {}).get("value", {})
    is_marked = mark_info.get("/Marked") is True
    lang = root_obj.get("/Lang")

    if not has_struct_tree:
        notes.append("Missing /StructTreeRoot (not a tagged PDF for TTS)")
    if not is_marked:
        notes.append("Missing /MarkInfo /Marked true")
    if not lang:
        notes.append("Missing /Lang metadata on document root")

    return has_struct_tree and is_marked and bool(lang), notes


def find_pua_chars(text: str) -> list[tuple[int, str]]:
    """Return unique private-use or replacement characters found in text."""
    found: dict[int, str] = {}
    for ch in text:
        cp = ord(ch)
        if cp == 0xFFFD or any(lo <= cp <= hi for lo, hi in PUA_RANGES):
            found[cp] = ch
    return sorted(found.items())


def check_resume(
    pdf_path: Path,
    current_year: int | None = None,
    tex_path: Path | None = None,
    show_fields: bool = False,
    keywords: Path | None = None,
    top_keywords: int = 40,
) -> int:
    """Run ATS and TTS readability checks on pdf_path and return exit code."""
    if not pdf_path.exists():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 2
    if current_year is None:
        current_year = date.today().year
    if tex_path is None and pdf_path.with_suffix(".tex").exists():
        tex_path = pdf_path.with_suffix(".tex")

    text = extract_text(pdf_path)
    errors: list[str] = []
    warnings: list[str] = []

    pua = find_pua_chars(text)
    if pua:
        codes = ", ".join(f"U+{cp:04X}" for cp, _ in pua)
        errors.append(f"Private-use/replacement glyphs found (breaks ATS & TTS): {codes}")

    found_ligs = [f"{repr(k)} ({v})" for k, v in LIGATURES.items() if k in text]
    if found_ligs:
        errors.append(f"Unicode ligature glyphs found (use NoCommon/NoRare): {', '.join(found_ligs)}")

    broken_hyphens = re.findall(r"[A-Za-z]{2,}[-\u2011]\n[A-Za-z]{2,}", text)
    if broken_hyphens:
        sample = ", ".join(repr(m) for m in broken_hyphens[:5])
        errors.append(f"Line-break hyphenation split words ({len(broken_hyphens)}): {sample}")

    if re.search(r"\bL\s*A\s*T\s*E\s*X\b", text) or "LATEX" in text:
        warnings.append("Detected styled/uppercase LATEX text; prefer plain 'LaTeX' for ATS/TTS.")

    letter = tex_path is not None and tex_path.exists() and is_cover_letter(tex_path.read_text(encoding="utf-8"))
    entries: list[dict[str, str]] = []
    source = "pdf"
    if not letter:
        entries, source = parse_entries(tex_path, text)
        warnings.extend(field_warnings(entries, text, current_year))

    tagged_ok, tag_notes = check_pdf_tagging(pdf_path)
    if not tagged_ok:
        warnings.extend(tag_notes)

    pages = [p.strip() for p in text.split("\x0c") if p.strip()]
    print(f"=== ATS & TTS Check: {pdf_path.name} ===")
    print(f"Pages: {len(pages)} | Extracted chars: {len(text.strip())}")
    print(f"Tagged PDF (TTS/PDF-UA): {'YES' if tagged_ok else 'NO'}")

    if show_fields:
        origin = f"structure from {tex_path.name}" if source == "tex" else "heuristic parse of PDF text lines"
        print(f"\nParsed fields ({origin}):")
        if not entries:
            print("  (no dated entries found)")
        for e in entries:
            m = DATE_RANGE_RE.search(e["dates"])
            start = m.group("start") if m else "?"
            end = (m.group("end") or m.group("present")) if m else "?"
            print(f"  - title: {e['title'] or '-'} | org: {e['org'] or '-'} | start: {start} | end: {end}")

    if keywords is not None:
        keyword_report(keywords, text, top_keywords)

    if warnings:
        print("\nAdvisories:")
        for w in warnings:
            print(f"  [WARN] {w}")

    if errors:
        print("\nFailures:")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1

    print("\nPASS: Clean text extraction, zero PUA icons, zero ligature splits, zero broken hyphens.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="Path to compiled resume PDF")
    parser.add_argument("--dump-text", action="store_true", help="Print extracted text")
    parser.add_argument(
        "--tex",
        type=Path,
        default=None,
        help="Source .tex for field structure (default: the .tex next to the PDF, if any)",
    )
    parser.add_argument(
        "--fields",
        action="store_true",
        help="Print the title/org/start/end a field-level parser would see for each dated entry",
    )
    parser.add_argument(
        "--keywords",
        type=Path,
        default=None,
        metavar="JOB_DESCRIPTION",
        help="Report which top job-description terms appear in the extracted text",
    )
    parser.add_argument("--top", type=int, default=40, help="Number of JD terms for --keywords (default: 40)")
    parser.add_argument("--year", type=int, default=None, help="Override the current year for the date window")
    args = parser.parse_args()

    code = check_resume(
        args.pdf,
        current_year=args.year,
        tex_path=args.tex,
        show_fields=args.fields,
        keywords=args.keywords,
        top_keywords=args.top,
    )
    if args.dump_text and args.pdf.exists():
        print("\n--- Extracted Text Preview ---")
        print(extract_text(args.pdf))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
