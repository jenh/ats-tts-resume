# ATS & TTS Friendly LaTeX Resume Template

A clean, single-column LaTeX resume template built from scratch to pass strict Applicant Tracking Systems (Greenhouse, Workday, Lever, iCIMS) **and** read accurately in screen readers and Text-to-Speech (TTS) tools.

---

## Why Many LaTeX Resumes Fail ATS & TTS

1. **Icon fonts (`fontawesome`)**: Private-use Unicode glyphs (like phone/envelope/GitHub icons) extract as missing squares (`□`) or garbage characters, breaking contact parsing and screen readers.
2. **Multi-column layouts & `tabular*` blocks**: Tables and right-aligned columns often scramble reading order when PDF text is extracted.
3. **Automatic line-break hyphenation**: Words split across lines (e.g., `subpro-\ncessor`) fail exact keyword matching and break speech synthesis.
4. **PDF ligatures (`fi`, `fl`, `ffi`)**: Default OpenType/Type1 ligatures can extract as `U+FB01`/`U+FB02` instead of ASCII `fi`/`fl`, breaking searches for words like *configuration*, *workflow*, or *offline*.
5. **Running footers/headers**: Multi-page footers get injected straight into the middle of your Work Experience text stream.
6. **Overly long timelines**: Listing 20+ years of dated jobs or old graduation years bloats the resume and can trip automated experience-window filters.

### How This Template Fixes All Six

- Single-column, strict left-to-right linear flow (even dates sit inline with `|`, never in tables or `\hfill` right columns).
- Zero icon fonts—clean text + `|` separators.
- Line-break hyphenation disabled (`\usepackage[none]{hyphenat}`).
- `fi`/`fl` ligatures disabled (`Ligatures={NoCommon,NoRare}` in LuaLaTeX/XeLaTeX, `\DisableLigatures` + `cmap` in pdfLaTeX).
- No running headers/footers in the content stream (`\pagestyle{empty}`).
- **Native PDF/UA-2 tagging** when compiled with `lualatex` (TeX Live 2025/2026+), giving screen readers and TTS real headings (`<H2>`), paragraphs, and semantic lists.

---

## Files

- [`ats-resume.cls`](ats-resume.cls) — The reusable resume document class.
- [`resume.tex`](resume.tex) — Clean sample resume (Jane Filetrader) to copy and customize.
- [`resume.pdf`](resume.pdf) & [`resume.md`](resume.md) — Compiled PDF/UA-2 resume and matching Markdown export.
- [`scripts/export_md.py`](scripts/export_md.py) — Exports any `ats-resume.cls` `.tex` file to clean Markdown automatically.
- [`scripts/check_ats.py`](scripts/check_ats.py) — Automated PDF verification script (`pdftotext` + `qpdf` tagging check + date-window advisory).
- [`build.sh`](build.sh) / [`Makefile`](Makefile) — Build, Markdown export, and verification helpers.
- [`credits.md`](credits.md) — Credits, fonts, packages, and tools attribution.

---

## Quick Start

### Option 1: Local Build (macOS / Linux)

Requires TeX Live (2025+ recommended for `lualatex` PDF tagging) and Python 3 (`pdftotext` and `qpdf` recommended for verification):

```bash
./build.sh            # Builds resume.pdf, exports resume.md, and runs ATS/TTS checks
```

If you have `make` installed, `make all` runs the same build, export, and verification steps.

To inspect the exact plain text an ATS sees:

```bash
python3 scripts/check_ats.py --dump-text resume.pdf
```

### Option 2: VS Code, TeXstudio, or TeXShop (Local Editors)

[`resume.tex`](resume.tex) includes `% !TEX program = lualatex` at line 1, so local LaTeX editors pick up `lualatex` automatically:

- **VS Code**: Install the **LaTeX Workshop** extension (`James-Yu.latex-workshop`) for live PDF preview and automatic builds on save.
- **TeXstudio / TeXShop**: Open [`resume.tex`](resume.tex) and build as usual (`LuaLaTeX` is selected automatically).

### Option 3: Overleaf (Zero Local Install)

1. Create a blank project on Overleaf.
2. Upload [`ats-resume.cls`](ats-resume.cls) and [`resume.tex`](resume.tex).
3. In Overleaf **Menu -> Compiler**, choose **LuaLaTeX** (for tagged PDF/UA-2 output) or leave **pdfLaTeX** (works out of the box too).
4. Edit your info and download the PDF.

---

## Tips Before Submitting to Greenhouse / Workday

- **Recent experience window**: Keep dated roles focused on the last **10–15 years**; summarize earlier roles in an undated **Earlier Career Highlights** section (included in [`resume.tex`](resume.tex)) and keep graduation years optional.
- **Standard headings**: Stick to `Summary`, `Skills`, `Experience`, `Education`, `Certifications`, and `Publications & Patents`.
- **Plain acronyms**: Write `LaTeX` as plain text, not `\LaTeX` (which extracts as `LATEX` or spaced letters).
- **Verify every export**: Run `python3 scripts/check_ats.py resume.pdf` before uploading.
