# AGENTS.md

Guide for AI coding assistants helping a user tailor resumes and cover letters in this repository.

## Hard Guardrails (Read First)

- **Never overwrite `resume.tex`** when tailoring for a specific job—always branch into `variants/<slug>/`.
- **Never fabricate** titles, dates, metrics, tools, or claims; if something is missing, ask the user.
- **If `./build.sh` prints `SANDBOX_BLOCKED` or `MISSING_PDF_ENGINE`, STOP trying workarounds and ASK THE USER:**
  - Do **NOT** try to debug/patch `luaotfload`, probe system directories, or switch to `pdflatex`/`xelatex`.
  - Do **NOT** run `brew install`, `apt install`, `winget`, or `cargo install` without explicit user approval—**instead, ask the user** if they want you to install Typst (~30 MB), install TeX Live, run `./build.sh` outside the sandbox, or leave the `.tex`/`.md` files for Overleaf.
  - Export Markdown (`python3 scripts/export_md.py <file>.tex`) so text review can still happen.
- **Whenever you are blocked on permissions, missing tools, or missing facts, ask the user directly** rather than silently skipping steps or guessing.

## Repository Layout

- `ats-resume.cls` — Single-column, ATS-parseable and PDF/UA-2 accessible LaTeX class. Supports resumes (`\documentclass{ats-resume}`) and matching cover letters (`\documentclass[coverletter]{ats-resume}`).
- `resume.tex` — The user's canonical base resume. **Never overwrite `resume.tex` when tailoring for a specific job.**
- `variants/` — Tailored job-specific folders (`variants/<slug>/<candidate>-resume.tex`, `<candidate>-cover-letter.tex`, job description, and assessment). Personal variants are gitignored so private applications stay out of git.
- `background/` — User's raw career materials (past resumes, cover letters, performance reviews, project notes, job descriptions; personal files are gitignored).
- `skills/tailor-application/SKILL.md` — End-to-end ethical tailoring skill (read and follow this whenever tailoring a resume/cover letter for a job description).
- `scripts/ingest_background.py` — Extracts readable text from `.md`, `.txt`, `.tex`, `.pdf`, `.docx`, and `.odt` files in `background/`.
- `scripts/new_variant.py` — Branches `resume.tex` into `variants/<slug>/<candidate>-resume.tex` without overwriting existing files.
- `scripts/new_cover_letter.py` — Generates a matching `\documentclass[coverletter]{ats-resume}` file at `variants/<slug>/<candidate>-cover-letter.tex` inheriting `\resumename`, `\resumesubtitle`, and `\resumecontact`.
- `scripts/export_md.py` — Exports any `.tex` file using `ats-resume.cls` to clean Markdown.
- `scripts/export_typst.py` — Converts any `.tex` file using `ats-resume.cls` to Typst (`.typ`) as a lightweight fallback when TeX Live is missing or sandbox-restricted.
- `scripts/check_ats.py` — Verifies PDF text extraction, PDF/UA tagging, zero PUA glyphs, zero ligature splits, zero broken hyphens, and date-window advisories.

## Commands

```bash
./build.sh                                   # Build root resume.pdf + resume.md + ATS check
./build.sh --new <slug>                      # Create variants/<slug>/<candidate>-resume.tex
./build.sh --cover-letter <slug>             # Create variants/<slug>/<candidate>-cover-letter.tex
./build.sh <slug>                            # Build resume + cover letter inside variants/<slug>/
./build.sh variants/<slug>/<file>.tex        # Compile PDF/UA-2, export .md, run ATS checks
./build.sh --typst <slug>                    # Build via lightweight tex -> typst -> pdf fallback
./build.sh --verify <slug>                   # Confirm files on disk exist & are not placeholders
./build.sh --variants                        # Build and verify everything in variants/
./build.sh --all                             # Build root resume + all variants
python3 scripts/check_ats.py --dump-text <file>.pdf
```

Prefer `./build.sh` over `make` inside sandboxed agent environments (`build.sh` handles TeX `PATH` and writable `TEXMFVAR` cache fallback automatically, whereas macOS `/usr/bin/make` can fail on `xcode-select` inside sandboxes). Pass `--flat` to `--new` or `--cover-letter` if you prefer flat `variants/<slug>.tex` files instead of per-application folders.

## First-Time Setup for New Users

If `resume.tex` still contains the sample placeholder persona (`Jane Filetrader`):
1. Help the user replace `resume.tex` with their own canonical background, contact details, experience, and education before creating job variants.
2. Verify `resume.tex` builds cleanly with `./build.sh`.

## Tailoring Workflow

When a user drops a job description and asks for a tailored resume or cover letter, **read and follow [`skills/tailor-application/SKILL.md`](skills/tailor-application/SKILL.md)**:

1. If the user has not provided both a job description and a career resources folder (or populated `background/`), prompt them for both before starting.
2. Read `resume.tex` (replacing placeholder sample info first if needed) and ingest their resources folder using `python3 scripts/ingest_background.py --list <folder>` (defaults to `background/`).
3. Map JD requirements against verified evidence (`Strong Match`, `Terminology/Framing Gap`, `True Gap`). **Never invent experience, metrics, or tools**—ask the user if something important is missing or undersold.
4. Branch a job-specific folder instead of editing `resume.tex`:
   - Resume: `./build.sh --new <company-role>`
   - Cover letter (when requested): `./build.sh --cover-letter <company-role>`
5. Edit inside `variants/<company-role>/` while preserving ATS/TTS rules:
   - Use only `ats-resume.cls` linear macros (`\resumecompany`, `\resumerole`, `\resumeentry`, `\skillrow`, `\detailentry`, `resumelist`; `\letterdate`, `\letterrecipient`, `\letteropening`, `\letterclosing` for cover letters).
   - Never add icon fonts (`fontawesome`), `tabular*`, `multicol`, or right-aligned `\hfill` date columns.
   - Write `LaTeX` as plain text (never `\LaTeX`).
6. Build with `./build.sh <company-role>` and confirm:
   - `Pages: 1` (unless multi-page was explicitly requested).
   - `Tagged PDF (TTS/PDF-UA): YES`.
   - `PASS` (zero failures).
7. If a tailored resume spills onto page 2 by a few lines, inspect `python3 scripts/check_ats.py --dump-text variants/<company-role>/<file>.pdf` and tighten copy rather than shrinking margins or font sizes.
8. Run the Step 7 provenance and JD alignment post-check in `skills/tailor-application/SKILL.md`, and prompt the user for any missing real-world details that could strengthen uncovered JD requirements.
