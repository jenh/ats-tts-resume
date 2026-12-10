# ATS & TTS Resume Toolkit

A LaTeX/Typst resume and cover letter template paired with an AI agent skill ([`tailor-application`](skills/tailor-application/SKILL.md)) for building tailored job applications from your real career history.

## What It Does

- **One archive, unlimited tailored variants:** Drop your past resumes, notes, and writing samples into `background/`, then ask your AI coding agent to tailor an application for any job description. Your base resume stays untouched while each role gets its own folder in `variants/` with a tailored 1-page resume, matching cover letter, and gap analysis.

- **Every format application portals ask for:** Every build outputs a single-column, screen-reader-tagged PDF (via `lualatex`, lightweight `typst`, or Overleaf), a Markdown copy, and plain text (`.txt`) formatted for paste-in form fields.

- **Built-in ATS and honesty checks:** Deterministic local scripts verify that your PDF extracts cleanly (`check_ats.py`), catch AI clichés and repeated sentences across your resume and cover letter (`check_letter.py`, `check_overlap.py`), and cross-check claims against your `background/` files (`check_provenance.py`) to ensure that nothing gets invented.

- **Works with zero AI, too:** Skip the agent workflow entirely if you just want a clean, ATS-safe LaTeX/Typst template and PDF verification tool.

---

## Quick Start

### Option 1: AI Agent Quickstart (Recommended)

Works out of the box with AI coding assistants that read [`AGENTS.md`](AGENTS.md) and [`skills/tailor-application/SKILL.md`](skills/tailor-application/SKILL.md) (Antigravity, Claude Code, Codex, Gemini CLI, Cursor, etc.):

1. **Put your data in [`background/`](background/) (the one required step):** Drop past resumes, cover letters, and project notes into [`background/`](background/) (`.pdf`, `.docx`, `.odt`, `.zip`/`.csv`, `.md`, `.txt`, `.tex` — gitignored so personal files stay on your machine), or leave them in an existing folder like `~/Documents/Career`.

   > **WARNING — Confidential & proprietary data:** Career folders often contain sensitive PII, offer/compensation letters, NDA material, or performance reviews with proprietary employer metrics or customer names. Omit or redact confidential files before putting them in `background/`—or run with a **local model** (`llama.cpp`, Ollama, LM Studio) or a **zero-data-retention / non-training** cloud endpoint. The skill does instruct your model to ignore and omit these files--but better to be safe!

   - **Exporting LinkedIn:** LinkedIn blocks LLM web search tools, so export your own data cleanly: either open your profile → **`Resources`** (or **`More`**) → **`Save to PDF`** and drop `Profile.pdf` into `background/`, or go to **Settings & Privacy → Data privacy → Get a copy of your data** (Positions, Profile, Projects, Certifications, Skills) and drop the `.zip` / `.csv` files into `background/`.

   - **Public projects & writing:** If your resume links to GitHub, a personal website, or Substack, the skill will ask your permission before checking them for relevant projects or writing you forgot to put on older resumes.

2. **Open this folder in your AI agent and ask your LLM to tailor your resume** with a prompt like:

   ```text
   Follow skills/tailor-application/SKILL.md to tailor a resume and cover letter for this job description.
   My career materials are in: background/
   Job description:
   <paste job description or file path>
   ```

   > **TIP:** You can also add the job description to the `background/` directory and your AI agent should find it.

3. **Answer any gap questions:** The agent maps requirements against your real files, asks about missing details instead of inventing claims, builds PDF/UA-2 files in `variants/<company-role>/`, and runs an ATS + provenance check. Anything true that isn't in your files goes in `variants/<company-role>/confirmed.md`, in your own words. If your career files live outside the repo, list that folder in `variants/<company-role>/sources.txt`.

4. **Verify files on disk:** Run `./build.sh --verify <company-role> --max-age-minutes 60` (or inspect `variants/<company-role>/`) to confirm the variant was edited this session and every `.pdf`/`.md`/`.txt` is newer than its `.tex` source.

5. *(Optional)* To invoke `/tailor-application` globally across all projects, copy or symlink `skills/tailor-application` into your global skills directory (for example, `~/.claude/skills/` or `~/.gemini/skills/`). Workspace discovery via `.agents/skills/` and `AGENTS.md` already works out of the box.

#### How `skills/tailor-application/SKILL.md` Works

1. **Intake, Privacy & AI-Policy Check (Step 0):** Runs `python3 scripts/ingest_background.py --list` first (trusting it over glob search because `background/` is gitignored), sorts files by document date, and tags `[GENERATED]` outputs (leads to re-confirm, never primary evidence) and `[SENSITIVE?]` HR/compensation/review docs before reading them. Checks for any employer candidate AI-use policy and defaults to "you draft, agent refines" if requested.

2. **Selective Ingestion (Step 1):** Reads only the 1–3 newest non-generated career files (plus targeted `--search <term>` lookups) rather than dumping an entire archive into context. Asks your consent before checking public GitHub repos (`--github`) or personal URLs.

3. **Requirements-to-Evidence Mapping (Step 2):** Saves the target JD to `variants/<slug>/job_description.txt` and builds `variants/<slug>/assessment.md`, sorting requirements into **Strong Match**, **Terminology / Framing Gap**, and **True Gap** (with `## Questions for the user` kept off the resume).

4. **Branch, Tailor & Pre-Check (Steps 3–5):** Branches `variants/<slug>/<candidate>-resume.tex` and `<candidate>-cover-letter.tex` without modifying `resume.tex` or `resume.local.tex`. Enforces single-column `ats-resume.cls` macros, supports pre-checking phrases with `check_provenance.py <slug> --probe "phrase"`, and drafts a voice-matched 300–450 word cover letter checked by `check_letter.py` and `check_overlap.py`.

5. **Build & Provenance Gate (Steps 6–7):** Runs `./build.sh <slug>` (linting `.tex`, compiling `lualatex` or Typst fallback, exporting `.md` and `.txt`, and running `check_ats.py`), then `./build.sh --verify <slug>`. Invented employers, titles, credentials, or JD terms copied onto the resume `[FAIL]` and block; benign phrasing differences (`[WARN]`) and user quotes in `confirmed.md` (`[CONFIRM WITH USER]`) are listed once for your judgment so the agent stops and hands back cleanly.

> **IMPORTANT: Model & privacy recommendations:**
>
> - Use a **coding-capable model with file and shell tools enabled**—fast or chat-only models may skip writing files or hallucinate tool completion.
>
> - **PII & confidential files:** Career archives often contain sensitive PII, compensation/offer letters, or proprietary performance-review details. Keep sensitive HR/NDA files out of your `background/` directory (or redact them) and prefer a **local model** (`llama.cpp`, Ollama, LM Studio) or a **zero-data-retention / non-training endpoint**.
>
> - **Fork privacy:** `background/` and `variants/` (except the `sample-sre-platform/` sample) are gitignored, **but** `resume.tex`/`resume.pdf`/`resume.md`/`resume.txt` are tracked—if you fork this repo, either switch your fork to private before putting your own personal info into `resume.tex`, or use **variant-only mode**: keep `resume.tex` as the sample and put your real base resume in `resume.local.tex` (gitignored). `--new`, `--cover-letter`, `--verify`, and `./build.sh` pick it up automatically.

### Option 2: Local Build (macOS / Linux / Windows)

You have two local PDF engine choices, plus Python 3 (`pdftotext` and `qpdf` recommended for verification). On Windows, run `build.sh` via **WSL** or **Git Bash**:

- **Full TeX Live (`lualatex`, canonical PDF/UA-2 output):**
  - macOS: `brew install --cask mactex-no-gui` (plus `poppler` and `qpdf`)
  - Ubuntu/Debian: `sudo apt install texlive-luatex texlive-fonts-extra texlive-latex-extra poppler-utils qpdf`
  - Windows: [TeX Live](https://tug.org/texlive/) or [MiKTeX](https://miktex.org/)

- **Lightweight Fallback ([Typst](https://typst.app/), ~30 MB, works on macOS, Linux, and Windows — no TeX Live required):**
  - macOS: `brew install typst`
  - Linux: `sudo snap install typst`, `sudo pacman -S typst` (Arch), `brew install typst` (Linuxbrew), `cargo install --locked typst-cli`, or grab a binary from [Typst Releases](https://github.com/typst/typst/releases)
  - Windows: `winget install Typst.Typst` (run `build.sh` via WSL or Git Bash), or grab a binary from [Typst Releases](https://github.com/typst/typst/releases)
  - Converts `.tex` to Typst via `scripts/export_typst.py` automatically when `lualatex` is unavailable (or pass `--typst`). Great for fast local builds without a multi-GB TeX install; compile once with `lualatex` or Overleaf if you want canonical PDF/UA-2 tagging.
  - **Font:** Typst needs [Source Sans 3](https://github.com/adobe-fonts/source-sans) (SIL Open Font License) to match LuaLaTeX's line breaks and page count. `build.sh` looks in `fonts/`, TeX Live, and system fonts, and warns if it's missing (the wider fallback font can push a 1-page resume onto 2 pages). Drop the `.otf` files into `fonts/` to fix it.
  - If `typst` (or `lualatex`) isn't on your `PATH`, point the build at it: `TYPST=/path/to/typst ./build.sh` (or `LATEX=/path/to/lualatex`).

```bash
./build.sh            # Builds resume.pdf (lualatex, or Typst fallback if TeX is absent)
./build.sh --typst    # Forces the lightweight tex -> typst -> pdf path
```

If you have `make` installed, `make all` runs the same build, export, and verification steps.

#### Tailoring for Specific Jobs (`variants/`)

Keep `resume.tex` (or `resume.local.tex`) as your clean base resume and branch job-specific versions into `variants/`:

```bash
./build.sh --new company-role              # Creates variants/company-role/<name>-resume.tex
./build.sh --cover-letter company-role     # Creates variants/company-role/<name>-cover-letter.tex
./build.sh company-role                    # Builds .pdf + .md + .txt for all .tex files in variants/company-role/
./build.sh --verify company-role           # Checks exports are fresh, no placeholders or leftover markup
./build.sh --overlap company-role          # Flags sentences repeated across resume, letter, and answer drafts
./build.sh --provenance company-role       # Checks every claim traces to your base resume or background/ files
./build.sh --variants                      # Builds all variants & cover letters in variants/
./build.sh --all                           # Builds resume + all variants
```

Each variant gets its own folder (`variants/<company-role>/`) and names the output PDFs after `\resumename` (for example, `jane-filetrader-resume.pdf` and `jane-filetrader-cover-letter.pdf`) so your uploaded files never leak company slugs or customization notes.

If your base resume still holds the sample persona, pass `--name "Your Name"` (or keep your real resume in `resume.local.tex`). Pass `--flat` if you prefer single files directly inside `variants/`, or use `make new NAME=company-role [CANDIDATE="Your Name"]`, `make cover-letter NAME=company-role`, and `make variants`.

#### Plain Text for Application Forms (`.txt`)

Application forms often have paste-in fields ("Paste resume", "Cover letter", "Additional information") that take plain text, where Markdown's `**bold**` and `[links](...)` show up literally. Every build also writes a `.txt` next to the `.md`, with plain-caps headings, `- ` bullets, one `Title | Company | Dates` line per role, contact details on separate lines, and short readable URLs (`github.com/you/repo`) in place of full links:

```bash
./build.sh --txt variants/company-role/<name>-cover-letter.tex --body-only   # Start at the greeting (forms collect name/date)
./build.sh --txt company-role --ascii                                       # Straight quotes and '-' dashes for picky fields
```

#### Matching Cover Letters (`[coverletter]`)

`ats-resume.cls` includes a built-in `\documentclass[coverletter]{ats-resume}` mode with the same Source Sans 3 typography, blue accent header, disabled ligatures/hyphenation, and PDF/UA-2 tagging (`\letterdate`, `\letterrecipient`, `\letteropening`, `resumelist`, and `\letterclosing`).

Running `./build.sh --cover-letter <company-role>` automatically inherits `\resumename`, `\resumesubtitle`, and `\resumecontact` from your tailored variant (or `resume.tex`) and exports `.pdf`, `.md`, and `.txt` (see [`sample-sre-platform/`](variants/sample-sre-platform/)).

#### Verify Any PDF Yourself (`check_ats.py`, No AI Required)

Want to use the toolkit purely deterministically—or audit an existing PDF from Word, Google Docs, or Overleaf? Run `check_ats.py` directly:

```bash
python3 scripts/check_ats.py path/to/any-resume.pdf              # Checks PUA glyphs, ligatures, hyphen splits, PDF/UA tags & date windows
python3 scripts/check_ats.py --dump-text path/to/any-resume.pdf  # Prints the exact plain text an ATS extracts
python3 scripts/check_ats.py --fields path/to/any-resume.pdf     # Shows the title/org/dates a field parser would pick out
python3 scripts/check_ats.py path/to/any-resume.pdf --keywords job_description.txt  # Which top JD terms appear
```

Beyond text extraction, `check_ats.py` warns about fields that parse badly: a year inside a job title (read as a start date), commas or two companies in the organization field (truncated by comma-splitting parsers), and title/company/date lines that wrap onto two lines.

### Option 3: VS Code, TeXstudio, or TeXShop (Local Editors)

[`resume.tex`](resume.tex) includes `% !TEX program = lualatex` at line 1, so local LaTeX editors pick up `lualatex` automatically:

- **VS Code**: Install the **LaTeX Workshop** extension (`James-Yu.latex-workshop`) for live PDF preview and automatic builds on save.
- **TeXstudio / TeXShop**: Open [`resume.tex`](resume.tex) and build as usual (`LuaLaTeX` is selected automatically).

### Option 4: Overleaf (Zero Local Install)

1. Create a blank project on Overleaf.
2. Upload [`ats-resume.cls`](ats-resume.cls) and [`resume.tex`](resume.tex) (or a tailored resume / `[coverletter]` `.tex` from `variants/`).
3. In Overleaf **Menu -> Compiler**, choose **LuaLaTeX** (for tagged PDF/UA-2 output) or leave **pdfLaTeX** (works out of the box too).
4. Edit your info and download the PDF.

---

## Tips Before Submitting to Greenhouse / Workday

- **Recent experience window**: Keep dated roles focused on the last **10–15 years**; summarize earlier roles in an undated **Earlier Career Highlights** section (included in [`resume.tex`](resume.tex)) and keep graduation years optional. `check_ats.py` flags roles that *ended* before the window.

- **Paste-in fields**: Use the generated `.txt` (not `.md`) for plain-text form fields.

- **Check the employer's AI policy**: Some employers publish guidance for candidates using AI tools (for example, drafting first and using AI only to refine). The tailoring skill checks for one and follows it.

- **Standard headings**: Stick to `Summary`, `Skills`, `Experience`, `Education`, `Certifications`, and `Publications & Patents`.

- **Plain acronyms**: Write `LaTeX` as plain text, not `\LaTeX` (which extracts as `LATEX` or spaced letters).

- **Verify every export**: Run `python3 scripts/check_ats.py resume.pdf` before uploading.

---

## Why Many LaTeX Resumes Fail ATS & TTS

Common PDF extraction bugs in traditional LaTeX templates:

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

### Core Template & Folders

- [`ats-resume.cls`](ats-resume.cls) — Reusable document class for resumes (`\documentclass{ats-resume}`) and matching cover letters (`\documentclass[coverletter]{ats-resume}`).
- [`resume.tex`](resume.tex) — Base sample resume (Jane Filetrader) to copy and customize.
- [`resume.pdf`](resume.pdf), [`resume.md`](resume.md) & [`resume.txt`](resume.txt) — Compiled PDF/UA-2 resume, Markdown export, and plain-text export.
- [`variants/`](variants/) — Per-application folders in `variants/<slug>/<candidate>-resume.tex` and `<candidate>-cover-letter.tex` (includes the [`sample-sre-platform/`](variants/sample-sre-platform/) sample variant; all personal variants are gitignored).
- [`background/`](background/) — Drop past resumes, cover letters, performance reviews, and project notes here for AI-assisted tailoring (gitignored except `README.md`).

### Agent Skill & Build Scripts

- [`skills/tailor-application/SKILL.md`](skills/tailor-application/SKILL.md) (linked from [`.agents/skills/`](.agents/skills/)) — End-to-end ethical tailoring skill that maps a job description against `background/` and builds a verified resume + cover letter.
- [`AGENTS.md`](AGENTS.md) — Instructions for AI coding assistants tailoring resumes and cover letters.
- [`build.sh`](build.sh) / [`Makefile`](Makefile) — Build, Markdown/plain-text export, and verification helpers.
- [`scripts/ingest_background.py`](scripts/ingest_background.py) — Extracts plain text from `.pdf`, `.docx`, `.odt`, `.zip`/`.csv` (LinkedIn exports), `.md`, `.tex`, and `.txt` files, and optionally fetches public GitHub repos (`--github`, `--list`, `--search`, deduplication, and size/token caps). `--list` sorts by document date and tags `[GENERATED]` and `[SENSITIVE?]` files.
- [`scripts/new_variant.py`](scripts/new_variant.py) — Creates a new tailored `.tex` file in `variants/` from `resume.tex` (or `resume.local.tex`).
- [`scripts/new_cover_letter.py`](scripts/new_cover_letter.py) — Creates a matching `[coverletter]` `.tex` file in `variants/` inheriting your header.
- [`scripts/export_md.py`](scripts/export_md.py) — Exports any `ats-resume.cls` `.tex` file to clean Markdown automatically.
- [`scripts/export_txt.py`](scripts/export_txt.py) — Exports plain text with no Markdown, for pasting into application form fields.
- [`scripts/export_typst.py`](scripts/export_typst.py) — Converts any `ats-resume.cls` `.tex` file to Typst (`.typ`) as a lightweight fallback when TeX Live is unavailable.
- [`scripts/lint_tex.py`](scripts/lint_tex.py) — Catches truncated or unbalanced `.tex` sources and markup left in exports.
- [`scripts/check_provenance.py`](scripts/check_provenance.py) — Checks that every claim in a tailored variant traces to your real files. Invented employers, titles, credentials, or job-description jargon copied onto your resume fail the build; it has no built-in vocabulary, so it works for any field or language.
- [`scripts/check_letter.py`](scripts/check_letter.py) / [`scripts/check_overlap.py`](scripts/check_overlap.py) — Cover-letter advisories (length, em dashes, clichés, `\today`) and repeated text across a variant's documents.
- [`scripts/check_ats.py`](scripts/check_ats.py) — Automated PDF verification script (`pdftotext` + `qpdf` tagging check, date-window and field-parsing advisories, optional JD keyword coverage).
- [`scripts/verify_variant.py`](scripts/verify_variant.py) — Verifies on disk that a tailored variant exists, is edited, and has up-to-date exports.

### Tests & Docs

- [`tests/`](tests/) — Toolkit test suite (`make test` or `python3 -m unittest discover -s tests`). Uses only the Python standard library; tests that compile PDFs skip automatically when `lualatex`, `typst`, or `pdftotext` aren't installed.
- [`ROADMAP.md`](ROADMAP.md) — Planned improvements and upcoming bilingual/linting features.
- [`credits.md`](credits.md) — Credits, fonts, packages, and tools attribution.
