#!/usr/bin/env python3
"""Check that claims in a tailored variant trace back to the candidate's own source files.

A plain-code backstop for the "never fabricate" rule, for when a model ignores it. It knows nothing
about any field, country, or profession: every rule compares the variant against data the user
supplies.

Evidence: the base resume (resume.local.tex or resume.tex), files in background/ and archive/, folders
listed in variants/<slug>/sources.txt or passed with --sources, and variants/<slug>/confirmed.md (facts
the user stated in conversation). Files tagged [GENERATED] (earlier tailored output, assessments) are
never evidence, so an earlier run's mistake can't vouch for itself.

What is checked:
  FAIL   employers, job titles, and Education/credential entries that appear in no source
  FAIL   job-description echoes on the resume: a distinctive term (acronym, capitalized name, code
         with digits) or a phrase copied from job_description.txt whose words don't appear together
         in any one source line
  FAIL   terms the user listed in background/provenance-terms.txt, wherever they appear, unless a
         source line contains the term together with the words around it (so a qualifier next to
         the term must be in the source too)
  WARN   skills, numbers, date years, partially matched credentials, and other distinctive terms
         that appear in no source (advisory: listed for judgment/user review, non-blocking)
  WARN   job-description echoes in cover letters/answers used as the candidate's own experience
  REVIEW job-description wording in letter sentences about the employer (listed, not blocking)

Every FAIL blocks (exit 1). Advisory WARN lines do not block; check them against the candidate's real
history (or ask the user and record confirmations in confirmed.md), never by rewording to dodge the matcher.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from export_md import is_cover_letter, parse_document
from export_txt import clean_inline_text, convert_tex_to_text
from ingest_background import extract_file, generated_reason, iter_sources

CONFIRMED_FILE = "confirmed.md"
SOURCES_FILE = "sources.txt"
TERMS_FILE = "provenance-terms.txt"
SKIP_PREFIXES = ("job_description", "job-description", "assessment", "confirmed", "sources", "provenance-terms")
JD_FILES = ("job_description.txt", "job_description.md", "job-description.txt", "job-description.md")
NOT_EVIDENCE = {CONFIRMED_FILE, SOURCES_FILE, TERMS_FILE}

TOKEN = re.compile(r"[^\W_](?:[\w+#.'’-]*[\w+#])?")
METRIC = re.compile(r"(?<![\w.])(\$?\d[\d,]*(?:\.\d+)?)\+?\s*(%|x\b|k\b|m\b|b\b)?\+?", re.I)
YEAR = re.compile(r"\b(19|20)\d{2}\b")
MAX_PHRASE = 6
CONNECTORS = {"in", "of", "for", "and", "the", "with", "at", "to", "on", "a", "an"}


def norm(text: str) -> str:
    """Lowercase word tokens joined by spaces (Unicode letters, digits, + # and decimal points)."""
    text = text.lower().replace("’", "'").replace("&", " and ")
    # Collapse dotted initialisms (B.S., M.S., Ph.D., U.S.) so "B.S." matches "BS".
    text = re.sub(r"(?<![a-z0-9])(?:[a-z]{1,2}\.){2,}", lambda m: m.group(0).replace(".", ""), text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 45,000 -> 45000
    # Strip trailing '+' on numbers/scales (35+ -> 35, 10k+ -> 10k) while keeping C++ / A+ intact.
    text = re.sub(r"(?<=\d)\+(?!\d)", "", text)
    text = re.sub(r"(?<=\d)([a-z]+)\+(?!\w)", r"\1", text)
    return " ".join(re.findall(r"[^\W_](?:[\w+#]|\.(?=\d))*", text))


def contains(haystack: str, needle: str) -> bool:
    """Whole-word containment on normalized text."""
    return bool(needle) and f" {needle} " in f" {haystack} "


def sentences(text: str) -> list[str]:
    # Don't split after initials/abbreviations like "U.S." or "B.S.".
    return [s.strip() for s in re.split(r"(?<=[.!?;])(?<![A-Z]\.)\s+|\n+", text) if s.strip()]


def at_sentence_start(before: str) -> bool:
    before = before.rstrip()
    return not before or before[-1] in ".!?:;•*-–—(\"'|/" or not re.search(r"[^\W\d_]", before)


def distinctive_tokens(text: str) -> list[str]:
    """Orthographically distinctive tokens: acronyms, codes with digits, and words capitalized
    mid-sentence (names, products). No word lists: a capitalized word that also appears lowercase
    in the same text is treated as an ordinary word."""
    lower_forms = {m.group(0) for m in re.finditer(r"(?<![\w])[a-z][\w-]*", text)}
    found: list[str] = []
    for sentence in sentences(text):
        for m in TOKEN.finditer(sentence):
            tok = m.group(0).strip(".-'")
            letters = [c for c in tok if c.isalpha()]
            if len(letters) < 2:
                continue
            has_digit = any(c.isdigit() for c in tok)
            caps = sum(c.isupper() for c in letters)
            if has_digit:
                found.append(tok)  # codes like S1000D, QRT-9, H100
            elif caps >= 2:
                found.append(tok)  # acronyms and mixed-case names (XYZOPS, GraphQL)
            elif (
                letters[0].isupper()
                and not at_sentence_start(sentence[: m.start()])
                and tok.lower() not in lower_forms
            ):
                found.append(tok)  # capitalized mid-sentence
    return list(dict.fromkeys(found))


@dataclass
class Corpus:
    windows: list[str] = field(default_factory=list)  # normalized lines (+ neighbors) from real sources
    lines: list[str] = field(default_factory=list)  # normalized single lines from real sources
    confirmed: list[str] = field(default_factory=list)  # normalized lines from confirmed.md
    files: list[Path] = field(default_factory=list)
    excluded: list[tuple[Path, str]] = field(default_factory=list)

    @staticmethod
    def to_windows(text: str) -> list[str]:
        lines = [norm(line) for line in text.splitlines()]
        lines = [line for line in lines if line]
        # Join each line with its neighbors so facts wrapped across PDF lines still match.
        return [" ".join(lines[max(0, i - 1) : i + 2]) for i in range(len(lines))]

    def find(self, terms: list[str]) -> str | None:
        """'source' if one real source window has all terms, 'confirmed' if only confirmed.md does."""
        if any(all(contains(w, t) for t in terms) for w in self.windows):
            return "source"
        if any(all(contains(w, t) for t in terms) for w in self.confirmed):
            return "confirmed"
        return None

    def add(self, text: str) -> None:
        self.windows.extend(Corpus.to_windows(text))
        self.lines.extend(line for line in map(norm, text.splitlines()) if line)


def build_corpus(source_paths: list[Path], confirmed: Path | None, base_resume: Path | None = None) -> Corpus:
    """Collect evidence. The base resume always counts (it is the user's canonical resume, even though
    it uses this toolkit's class); other toolkit-generated files never do."""
    corpus = Corpus()
    base = base_resume.resolve() if base_resume and base_resume.exists() else None
    if base is not None:
        corpus.files.append(base)
        corpus.add(convert_tex_to_text(base.read_text(encoding="utf-8")))
    for src in iter_sources(source_paths):
        if src.name.lower() in NOT_EVIDENCE or src.resolve() == base:
            continue
        text = extract_file(src)
        reason = generated_reason(src, text[:4000])
        if reason:
            corpus.excluded.append((src, reason))
            continue
        corpus.files.append(src)
        corpus.add(text)
    if confirmed is not None and confirmed.exists():
        corpus.confirmed = Corpus.to_windows(confirmed.read_text(encoding="utf-8", errors="replace"))
    return corpus


def function_words(corpus: Corpus) -> set[str]:
    """Words too common to need support (the, and, de, und...), learned from the candidate's own sources
    in whatever language they use: words found in at least 15% of source lines (and at least 3)."""
    if not corpus.lines:
        return set()
    df = Counter(w for line in corpus.lines for w in set(line.split()))
    threshold = max(3, math.ceil(0.15 * len(corpus.lines)))
    return {w for w, c in df.items() if c >= threshold}


@dataclass
class Finding:
    level: str  # FAIL / WARN / REVIEW / CONFIRMED
    doc: str
    category: str
    claim: str
    detail: str = ""


@dataclass
class Claim:
    category: str
    text: str  # what to show the user
    terms: list[str]  # normalized terms that must co-occur in one source line
    level: str  # level if unsupported
    alternatives: list[list[str]] = field(default_factory=list)  # other term sets that also count as support


@dataclass
class Context:
    """Everything the claim extractors need besides the document itself."""

    corpus: Corpus
    jd_norm: str = ""
    jd_grams: set[tuple[str, ...]] = field(default_factory=set)
    stop: set[str] = field(default_factory=set)
    user_terms: list[str] = field(default_factory=list)
    employer_words: set[str] = field(default_factory=set)


def jd_ngrams(jd_text: str) -> set[tuple[str, ...]]:
    grams: set[tuple[str, ...]] = set()
    for s in sentences(jd_text):
        toks = norm(s).split()
        for n in range(2, MAX_PHRASE + 1):
            grams.update(tuple(toks[i : i + n]) for i in range(len(toks) - n + 1))
    return grams


def echoed_phrases(sentence: str, ctx: Context) -> list[list[str]]:
    """Maximal runs of 2+ words a sentence shares with the job description."""
    toks = norm(sentence).split()
    runs: list[list[str]] = []
    i = 0
    while i < len(toks) - 1:
        j = i + 2
        if tuple(toks[i:j]) not in ctx.jd_grams:
            i += 1
            continue
        while j < len(toks) and j - i < MAX_PHRASE and tuple(toks[i : j + 1]) in ctx.jd_grams:
            j += 1
        runs.append(toks[i:j])
        i = j
    return runs


def echo_level(sentence: str, ctx: Context, is_resume: bool) -> str:
    if is_resume:
        return "FAIL"
    mentions_employer = bool(set(norm(sentence).split()) & ctx.employer_words)
    return "REVIEW" if mentions_employer else "WARN"


def sentence_claims(sentence: str, ctx: Context, is_resume: bool) -> list[Claim]:
    """Claims in one prose sentence, bullet, or subtitle."""
    claims: list[Claim] = []
    # Job-description phrases: their content words must appear together in one source line.
    for run in echoed_phrases(sentence, ctx) if ctx.jd_grams else []:
        content = [w for w in run if w not in ctx.stop and w not in ctx.employer_words]
        if content:
            claims.append(
                Claim("job-description phrase", f"{' '.join(run)}: {sentence}", content, echo_level(sentence, ctx, is_resume))
            )
    # Distinctive terms (acronyms, names, codes): must appear in a source.
    for tok in distinctive_tokens(sentence):
        t = norm(tok)
        if not t or set(t.split()) <= ctx.employer_words:
            continue
        if ctx.jd_norm and contains(ctx.jd_norm, t):
            claims.append(Claim("job-description term", f"{tok}: {sentence}", [t], echo_level(sentence, ctx, is_resume)))
        else:
            # In letters, a sentence about the employer ("the Platform role at Contoso") is listed, not blocked.
            claims.append(Claim("term", f"{tok}: {sentence}", [t], "WARN" if is_resume else echo_level(sentence, ctx, False)))
    # User-listed terms: the term plus its neighboring words must appear together in one source line.
    toks = norm(sentence).split()
    for term in ctx.user_terms:
        tt = term.split()
        for i in range(len(toks) - len(tt) + 1):
            if toks[i : i + len(tt)] == tt:
                around = [w for w in toks[max(0, i - 2) : i + len(tt) + 2] if w in tt or w not in ctx.stop]
                claims.append(Claim("listed term", f"{term}: {sentence}", list(dict.fromkeys(around)), "FAIL"))
    # Numbers.
    for m in METRIC.finditer(sentence):
        number = m.group(1).replace(",", "").lstrip("$")
        if not number or YEAR.fullmatch(number) or (number.isdigit() and int(number) < 2 and not m.group(2)):
            continue
        claims.append(Claim("number", m.group(0).strip(), [norm(m.group(0))], "WARN"))
    return claims


def segment_claim(category: str, segment: str, ctx: Context, is_resume: bool) -> Claim | None:
    """A short Title Case segment (subtitle part, skill): its words must appear together in one source
    line, in any order. Copied from the job description and unsupported: FAIL on a resume."""
    words = [w for w in norm(segment).split() if w not in ctx.stop] or norm(segment).split()
    if not words:
        return None
    from_jd = bool(ctx.jd_norm) and contains(ctx.jd_norm, norm(segment))
    if from_jd:
        return Claim("job-description term", segment, words, "FAIL" if is_resume else "WARN")
    return Claim(category, segment, words, "WARN")


def date_claims(dates: str, anchors: list[str]) -> list[Claim]:
    """Each year in an entry's dates should appear in a source line near that employer or title."""
    anchors = [a for a in anchors if a]
    if not anchors:
        return []
    claims = []
    for year in sorted({m.group(0) for m in YEAR.finditer(dates)}):
        options = [[year, norm(a)] for a in anchors]
        claims.append(Claim("dates", f"{year} ({' / '.join(anchors)})", options[0], "WARN", options[1:]))
    return claims


def tex_claims(path: Path, ctx: Context) -> list[Claim]:
    raw = path.read_text(encoding="utf-8")
    header, blocks = parse_document(raw)
    is_resume = not is_cover_letter(raw)
    claims: list[Claim] = []
    # Cover letters repeat the resume header, so only the resume's subtitle is checked.
    if is_resume and header.get("resumesubtitle"):
        for segment in re.split(r"[|,;]", clean_inline_text(header["resumesubtitle"])):
            claim = segment_claim("subtitle", segment.strip(), ctx, is_resume)
            if claim:
                claims.append(claim)
    org = ""
    for kind, args in blocks:
        cargs = [clean_inline_text(a) for a in args]
        if kind == "resumecompany":
            org = cargs[0]
            claims.append(Claim("employer", org, [norm(org)], "FAIL"))
            claims += date_claims(cargs[1], [org])
        elif kind in ("resumerole", "resumeentry"):
            title, dates = cargs[0], cargs[-1]
            entry_org = cargs[1] if kind == "resumeentry" else org
            claims.append(Claim("job title", title, [norm(title)], "FAIL"))
            if kind == "resumeentry":
                claims.append(Claim("employer", entry_org, [norm(entry_org)], "FAIL"))
            claims += date_claims(dates, [title, entry_org])
        elif kind == "skillrow":
            for item in re.split(r",|;", cargs[1]):
                claim = segment_claim("skill", item.strip(), ctx, is_resume)
                if claim:
                    claims.append(claim)
        elif kind == "detailentry":
            # Education, credentials, publications: both parts must be in a source.
            if cargs[0]:
                claims.append(Claim("credential", cargs[0], [norm(cargs[0])], "FAIL"))
            if cargs[1]:
                claims.append(Claim("institution", cargs[1], [norm(cargs[1])], "FAIL"))
        elif kind in ("item", "para"):
            for s in sentences(cargs[0]):
                claims += sentence_claims(s, ctx, is_resume)
        elif kind == "resumesection":
            org = ""
    return claims


def draft_claims(path: Path, ctx: Context) -> list[Claim]:
    """Application-answer drafts (.md/.txt) are checked like cover-letter prose."""
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"(?m)^#+\s.*$", "", text)  # headings repeat the question, not claims
    claims: list[Claim] = []
    for s in sentences(re.sub(r"[*_`>]+", " ", text)):
        claims += sentence_claims(s, ctx, is_resume=False)
    return claims


def variant_documents(folder: Path) -> list[Path]:
    docs = sorted(folder.glob("*.tex"))
    stems = {d.stem for d in docs}
    for p in sorted(list(folder.glob("*.md")) + list(folder.glob("*.txt"))):
        if p.name.lower().startswith(SKIP_PREFIXES) or any(p.stem.startswith(s) for s in stems):
            continue
        docs.append(p)
    return docs


def base_resume_path(repo_root: Path) -> Path:
    local = repo_root / "resume.local.tex"
    return local if local.exists() else repo_root / "resume.tex"


def default_sources(repo_root: Path, folder: Path, extra: list[Path]) -> list[Path]:
    sources = list(extra)
    listed = folder / SOURCES_FILE
    if listed.exists():
        for line in listed.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                p = Path(line).expanduser()
                sources.append(p if p.is_absolute() else (repo_root / p))
    sources += [repo_root / "background", repo_root / "archive"]
    return sources


def read_user_terms(paths: list[Path]) -> list[str]:
    """Terms from provenance-terms.txt files (one per line, # comments). The toolkit ships none."""
    terms: list[str] = []
    for p in paths:
        if p.is_file():
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                t = norm(line.split("#", 1)[0])
                if t:
                    terms.append(t)
    return list(dict.fromkeys(terms))


def employer_words(folder: Path) -> set[str]:
    """Words naming the target employer: the variant folder name and any letter recipient."""
    words = set(norm(folder.name.replace("-", " ").replace("_", " ")).split())
    for tex in folder.glob("*.tex"):
        try:
            _, blocks = parse_document(tex.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for kind, args in blocks:
            if kind == "letterrecipient":
                words |= set(norm(clean_inline_text(args[0].replace("\\\\", " "))).split())
    return words


def has_partial_source_match(terms: list[str], ctx: Context) -> bool:
    """True when at least half of a credential's content tokens appear together in one source window."""
    tokens = [w for w in terms[0].split() if w not in ctx.stop and w not in CONNECTORS]
    if len(tokens) < 2:
        return False
    needed = (len(tokens) + 1) // 2
    return any(sum(contains(win, t) for t in tokens) >= needed for win in ctx.corpus.windows)


def token_gap_detail(tokens: list[str], ctx: Context, contiguous: bool = False) -> str:
    """Explain which tokens are absent from all sources vs never co-occurring in a 3-line window."""
    unique = list(dict.fromkeys(w for w in tokens if w))
    if not unique:
        return ""
    missing = [t for t in unique if not any(contains(win, t) for win in ctx.corpus.windows)]
    if missing:
        return f"missing from sources: {', '.join(missing)}"
    if contiguous:
        return f"words appear in sources, but never together as {' '.join(tokens)!r}"
    return f"words appear separately, never together in one 3-line window: {', '.join(unique)}"


def missing_detail(claim: Claim, ctx: Context) -> str:
    """Actionable failure/warning detail showing the missing token(s) or window mismatch."""
    if len(claim.terms) == 1 and " " in claim.terms[0]:
        toks = [w for w in claim.terms[0].split() if w not in ctx.stop] or claim.terms[0].split()
        gap = token_gap_detail(toks, ctx, contiguous=claim.category in ("employer", "job title", "institution"))
    else:
        toks = [w for term in claim.terms for w in term.split() if w]
        gap = token_gap_detail(toks, ctx)
    if claim.category == "job-description term":
        return f"appears in the job description; {gap}" if gap else "appears in the job description but in none of the candidate's sources"
    if claim.category in ("job-description phrase", "listed term"):
        return gap or f"no single source line contains all of: {', '.join(claim.terms)}"
    return gap


def check_folder(
    folder: Path,
    sources: list[Path],
    base_resume: Path | None = None,
    terms_files: list[Path] | None = None,
) -> tuple[list[Finding], Corpus]:
    corpus = build_corpus(sources, folder / CONFIRMED_FILE, base_resume)
    jd_path = next((folder / n for n in JD_FILES if (folder / n).exists()), None)
    jd_text = jd_path.read_text(encoding="utf-8", errors="replace") if jd_path else ""
    docs = variant_documents(folder)
    if terms_files is None:
        terms_files = [p / TERMS_FILE for p in sources if p.is_dir()] + [folder / TERMS_FILE]
    stop = function_words(corpus)
    ctx = Context(
        corpus=corpus,
        jd_norm=norm(jd_text),
        jd_grams=jd_ngrams(jd_text) if jd_text else set(),
        stop=stop,
        user_terms=read_user_terms(terms_files),
        # "you"/"your" mark a letter sentence as being about the employer.
        employer_words=(employer_words(folder) | {"you", "your", "yours"}) - stop,
    )

    findings: list[Finding] = []
    for doc in docs:
        try:
            claims = tex_claims(doc, ctx) if doc.suffix == ".tex" else draft_claims(doc, ctx)
        except ValueError as exc:
            findings.append(Finding("FAIL", doc.name, "parse", str(exc)))
            continue
        seen: set[tuple[str, str]] = set()
        for claim in claims:
            key = (claim.category, " ".join(claim.terms))
            if key in seen or not claim.terms or not all(claim.terms):
                continue
            seen.add(key)
            results = [corpus.find(t) for t in [claim.terms, *claim.alternatives]]
            found = "source" if "source" in results else ("confirmed" if "confirmed" in results else None)
            if found == "source":
                continue
            if found == "confirmed":
                findings.append(Finding("CONFIRMED", doc.name, claim.category, claim.text))
                continue
            if claim.level == "REVIEW":
                findings.append(Finding("REVIEW", doc.name, claim.category, claim.text))
                continue
            level = claim.level
            if (
                level == "FAIL"
                and claim.category == "credential"
                and not (ctx.jd_norm and contains(ctx.jd_norm, claim.terms[0]))
                and has_partial_source_match(claim.terms, ctx)
            ):
                level = "WARN"
                gap = missing_detail(claim, ctx)
                detail = f"partially matches a source ({gap}); verify wording/abbreviation"
            else:
                detail = missing_detail(claim, ctx)
            findings.append(Finding(level, doc.name, claim.category, claim.text, detail))
    return findings, corpus


def no_variant_message(name: str) -> str:
    """What to do when a check runs before the variant exists (agents sometimes run it first)."""
    return (
        f"No variant '{name}' yet. This check runs LAST, on a finished variant. Start with:\n"
        "  1. python3 scripts/ingest_background.py --list   (lists the user's files in background/; it is\n"
        "     gitignored, so file-search tools may show it as empty)\n"
        f"  2. ./build.sh --new {name}   (then tailor the files in variants/{name}/)\n"
        f"  3. ./build.sh {name}, then ./build.sh --verify {name}\n"
        "See skills/tailor-application/SKILL.md for the full workflow."
    )


def unresolved_message(folder_name: str, fails: int, warns: int) -> str:
    warn_note = f" ({warns} advisory [WARN] also listed)" if warns else ""
    return (
        f"PROVENANCE_FAILED: {fails} unsupported [FAIL] claim(s){warn_note}. For each [FAIL]: remove it, or ask "
        f"the user; if they confirm it in their own words, record the quote with the date in {folder_name}/{CONFIRMED_FILE}. "
        "Never edit sources or reword a claim just to pass."
    )


def probe_phrases(folder: Path, sources: list[Path], base_resume: Path | None, phrases: list[str]) -> int:
    """Pre-check candidate phrases against the variant's corpus without building PDFs."""
    corpus = build_corpus(sources, folder / CONFIRMED_FILE, base_resume)
    ctx = Context(corpus=corpus, stop=function_words(corpus))
    print(f"=== Provenance Probe: {folder.name} ({len(corpus.files)} source files) ===")
    missing_count = 0
    for phrase in phrases:
        words = [w for w in norm(phrase).split() if w not in ctx.stop] or norm(phrase).split()
        if not words:
            print(f"  [PASS] {phrase!r} (no content tokens)")
            continue
        found = corpus.find(words)
        if found == "source":
            print(f"  [PASS] {phrase!r} (tokens {words} co-occur in a 3-line source window)")
        elif found == "confirmed":
            print(f"  [CONFIRMED] {phrase!r} (supported by {CONFIRMED_FILE})")
        else:
            missing_count += 1
            print(f"  [MISSING] {phrase!r} ({token_gap_detail(words, ctx)})")
    return 1 if missing_count else 0


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", help="Variant folder or slug (e.g., acme-backend-engineer)")
    parser.add_argument(
        "--sources",
        nargs="+",
        type=Path,
        default=[],
        help="Extra source files/folders (e.g., ~/Documents/Career); also read from <variant>/sources.txt",
    )
    parser.add_argument(
        "--probe",
        action="append",
        default=[],
        metavar="PHRASE",
        help="Pre-check a skill/subtitle/phrase against sources (repeatable) and report missing tokens",
    )
    args = parser.parse_args()

    folder = Path(args.folder)
    if not folder.is_dir():
        folder = repo_root / "variants" / args.folder
    if not folder.is_dir():
        print(f"ERROR: {no_variant_message(args.folder)}", file=sys.stderr)
        return 2

    sources = default_sources(repo_root, folder, args.sources)
    base = base_resume_path(repo_root)
    if args.probe:
        return probe_phrases(folder, sources, base, args.probe)

    findings, corpus = check_folder(folder, sources, base)
    print(f"=== Provenance Check: {folder.name} ({len(corpus.files)} source files) ===")
    for path, reason in corpus.excluded:
        print(f"  [INFO] Not used as evidence ({reason}): {path}")
    order = {"FAIL": 0, "WARN": 1, "REVIEW": 2, "CONFIRMED": 3}
    for f in sorted(findings, key=lambda f: order[f.level]):
        detail = f" ({f.detail})" if f.detail else ""
        if f.level == "CONFIRMED":
            print(f"  [CONFIRM WITH USER] {f.doc}: {f.category} supported only by {CONFIRMED_FILE}: {f.claim!r}")
        elif f.level == "REVIEW":
            print(f"  [REVIEW] {f.doc}: job-description wording used about the employer (fine if so): {f.claim!r}")
        else:
            print(f"  [{f.level}] {f.doc}: {f.category} not found in any source: {f.claim!r}{detail}")
    fails = sum(f.level == "FAIL" for f in findings)
    warns = sum(f.level == "WARN" for f in findings)
    confirmed = sum(f.level == "CONFIRMED" for f in findings)
    if fails:
        print(unresolved_message(folder.name, fails, warns))
        return 1
    parts = []
    if warns:
        parts.append(f"{warns} advisory [WARN] to check with your judgment/user")
    if confirmed:
        parts.append(f"{confirmed} claim(s) rest only on {CONFIRMED_FILE} (show to user)")
    suffix = f" ({'; '.join(parts)}; do not loop—reply to the user with any open questions)" if parts else ""
    print(f"PASS: no unsupported [FAIL] claims{suffix}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
