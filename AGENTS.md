# AGENTS.md

Guide for AI coding assistants helping a user tailor resumes and cover letters in this repository.

## Start Here

1. Run `python3 scripts/ingest_background.py --list` first. `background/` is gitignored (so personal files never get committed), which means glob/file-search tools often show it as empty or holding only `README.md`. Trust this command's output, not the file browser.
2. Mine the user's files and base resume for their name, roles, and history. **Do not ask the user to type their work history into chat** when files exist; ask only about gaps the files don't answer. If there are no files, ask for the folder that holds them (or to copy them into `background/`) before anything else.
3. `--provenance` and `--verify` check a *finished* variant: run them last, after `./build.sh --new <slug>` and tailoring, never as a first step.

## Hard Guardrails (Read First)

- **Never overwrite `resume.tex`** (or `resume.local.tex`) when tailoring for a specific job—always branch into `variants/<slug>/`.
- **Never fabricate** titles, dates, metrics, tools, or claims; if something is missing, ask the user. Credentials, licenses, legal or work status, and anything the job description lists as required must appear in a source in those terms (status words like "active" or "current" included). Never copy job-description terms onto the resume unless the sources show them. `./build.sh --verify` fails on `[FAIL]` claims (`check_provenance.py`) and prints advisory `[WARN]` lines for your judgment; fix any `[FAIL]` claim, never the sources.
- **One tailoring pass per user turn (never loop):** Tailor once, run `./build.sh <slug>` and `./build.sh --verify <slug>`, then stop and reply to the user with the results and any `[WARN]`, `[CONFIRM WITH USER]`, or gap questions. **Never** simulate user follow-up messages, **never** restart from Step 0 after `--verify` exits `0`, and **never** loop trying to silence every advisory `[WARN]`.
- **If `./build.sh` prints `SANDBOX_BLOCKED` or `MISSING_PDF_ENGINE`, STOP trying workarounds and ASK THE USER:**
  - Do **NOT** try to debug/patch `luaotfload`, probe system directories, or switch to `pdflatex`/`xelatex`.
  - Do **NOT** run `brew install`, `apt install`, `winget`, or `cargo install` without explicit user approval—**instead, ask the user** if they want you to install Typst (~30 MB), install TeX Live, run `./build.sh` outside the sandbox, or leave the `.tex`/`.md` files for Overleaf.
  - Export Markdown (`python3 scripts/export_md.py <file>.tex`) so text review can still happen.
- **Whenever you are blocked on permissions, missing tools, or missing facts, ask the user directly** rather than silently skipping steps or guessing.

## Repository Layout

- `ats-resume.cls` — Single-column, ATS-parseable and PDF/UA-2 accessible LaTeX class. Supports resumes (`\documentclass{ats-resume}`) and matching cover letters (`\documentclass[coverletter]{ats-resume}`).
- `resume.tex` — The user's canonical base resume. **Never overwrite `resume.tex` when tailoring for a specific job.**
- `resume.local.tex` — Optional, gitignored base resume for "variant-only" mode (public forks that keep `resume.tex` as the sample). When present, `--new`, `--cover-letter`, `--verify`, and the default `./build.sh` target use it instead of `resume.tex`.
- `variants/` — Tailored job-specific folders (`variants/<slug>/<candidate>-resume.tex`, `<candidate>-cover-letter.tex`, job description, and assessment). Personal variants are gitignored so private applications stay out of git.
- `background/` — User's raw career materials (past resumes, cover letters, performance reviews, project notes, job descriptions; personal files are gitignored).
- `skills/tailor-application/SKILL.md` — End-to-end ethical tailoring skill (read and follow this whenever tailoring a resume/cover letter for a job description).
- `scripts/ingest_background.py` — Extracts readable text from `.md`, `.txt`, `.tex`, `.pdf`, `.docx`, and `.odt` files in `background/`. `--list` sorts by document date (from filename/text) and tags `[GENERATED]` (earlier toolkit/AI output: leads to re-confirm, not sources) and `[SENSITIVE?]` files.
- `scripts/new_variant.py` — Branches `resume.tex` into `variants/<slug>/<candidate>-resume.tex` without overwriting existing files (`--name "Full Name"` sets `<candidate>` when the base resume still holds the sample persona).
- `scripts/new_cover_letter.py` — Generates a matching `\documentclass[coverletter]{ats-resume}` file at `variants/<slug>/<candidate>-cover-letter.tex` inheriting `\resumename`, `\resumesubtitle`, and `\resumecontact`.
- `scripts/export_md.py` — Exports any `.tex` file using `ats-resume.cls` to clean Markdown.
- `scripts/export_txt.py` — Exports plain text (no Markdown, short URLs, one `Title | Company | Dates` line per role) for paste-in application form fields; `--body-only` starts a cover letter at the greeting, `--ascii` uses straight quotes and hyphens.
- `scripts/lint_tex.py` — Catches truncated/unbalanced `.tex` (e.g., `\end{document` missing `}`) before export or compile, and LaTeX/Markdown residue in exported `.md`/`.txt` (`--output`).
- `scripts/check_letter.py` — Cover-letter advisories: body word count (300–450), em-dash count, cliché phrases, `\today` dates.
- `scripts/check_provenance.py` — Checks claims in a variant against the base resume, `background/`, folders listed in `variants/<slug>/sources.txt`, and user confirmations in `variants/<slug>/confirmed.md`. Field-neutral (no built-in vocabulary): unsourced employers, titles, Education/credential entries, and job-description terms or phrases copied onto the resume fail (`[FAIL]`, exit 1); skills, numbers, dates, and partially matched credentials emit advisory `[WARN]` lines (exit 0) for model/user judgment. `[GENERATED]` files are never evidence. Users may list extra must-never-stretch terms in `background/provenance-terms.txt` (none ship).
- `scripts/check_overlap.py` — Flags repeated sentences and long shared phrases across a variant's resume, cover letter, and application-answer drafts.
- `scripts/export_typst.py` — Converts any `.tex` file using `ats-resume.cls` to Typst (`.typ`) as a lightweight fallback when TeX Live is missing or sandbox-restricted.
- `tests/` — Toolkit test suite (stdlib `unittest`). Run `make test` (or `python3 -m unittest discover -s tests`) after changing anything in `scripts/` or `build.sh`; tests run in throwaway copies and never touch `variants/` or `background/`.
- `scripts/check_ats.py` — Verifies PDF text extraction, PDF/UA tagging, zero PUA glyphs, zero ligature splits, zero broken hyphens, and advisories for entries that ended outside the 15-year window and risky fields (years in titles, commas or two orgs in the org field, wrapped title/org/date lines). `--fields` prints what a field parser sees per entry; `--keywords <jd.txt>` reports JD term coverage.
- `scripts/verify_variant.py` — Confirms variant files exist, each export is newer than its own `.tex`, exports carry no markup residue, no placeholders remain, and warns on stale `\today` dates and repeated text across documents.

## Commands

```bash
./build.sh                                   # Build root resume.pdf + .md + .txt + ATS check
./build.sh --new <slug> [--name "Full Name"] # Create variants/<slug>/<candidate>-resume.tex
./build.sh --cover-letter <slug> [--name "Full Name"]  # Create variants/<slug>/<candidate>-cover-letter.tex
./build.sh <slug>                            # Build resume + cover letter inside variants/<slug>/
./build.sh variants/<slug>/<file>.tex        # Lint, compile PDF/UA-2, export .md + .txt, run ATS (+ letter) checks
./build.sh --typst <slug>                    # Build via lightweight tex -> typst -> pdf fallback
./build.sh --txt <target> [--body-only] [--ascii]  # Re-export plain text for application form fields
./build.sh --overlap <slug>                  # Repeated sentences across resume/letter/answer drafts
./build.sh --provenance <slug> [--sources DIR...]  # Every claim traces to a real source (also part of --verify)
./build.sh --verify <slug> [--max-age-minutes N]   # Files exist, exports fresh vs. source, no placeholders/residue
./build.sh --variants                        # Build and verify everything in variants/
./build.sh --all                             # Build root resume + all variants
python3 scripts/check_ats.py --dump-text <file>.pdf
python3 scripts/check_ats.py --fields <file>.pdf                       # Parsed title/org/dates per entry
python3 scripts/check_ats.py <file>.pdf --keywords variants/<slug>/job_description.txt
```

Prefer `./build.sh` over `make` inside sandboxed agent environments (`build.sh` handles TeX `PATH` and writable `TEXMFVAR` cache fallback automatically, whereas macOS `/usr/bin/make` can fail on `xcode-select` inside sandboxes). Pass `--flat` to `--new` or `--cover-letter` if you prefer flat `variants/<slug>.tex` files instead of per-application folders.

## First-Time Setup for New Users

If `resume.tex` still contains the sample placeholder persona (`Jane Filetrader`):
1. Help the user replace `resume.tex` with their own canonical background, contact details, experience, and education before creating job variants—or, if they want to keep their real data out of the tracked template (public fork), put it in the gitignored `resume.local.tex` instead ("variant-only" mode), or pass `--name "Full Name"` to `--new` / `--cover-letter`.
2. Verify the base resume builds cleanly with `./build.sh`.

## Tailoring Workflow

When a user drops a job description and asks for a tailored resume or cover letter, **read and follow [`skills/tailor-application/SKILL.md`](skills/tailor-application/SKILL.md)**:

1. Run `python3 scripts/ingest_background.py --list` (see Start Here). Ask the user only for what is missing: the job description, or the folder holding their career files if `--list` finds none.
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
   - Field advisories (year in a title, comma/two orgs in the org field, wrapped title/org/date lines) and cover-letter advisories are resolved or explained to the user.
7. If a tailored resume spills onto page 2 by a few lines, inspect `python3 scripts/check_ats.py --dump-text variants/<company-role>/<file>.pdf` and tighten copy rather than shrinking margins or font sizes.
8. Run the Step 7 provenance and JD alignment post-check in `skills/tailor-application/SKILL.md`, and prompt the user for any missing real-world details that could strengthen uncovered JD requirements.
9. Check the target employer's candidate AI-use guidance (if any), tell the user what it says, and default to "user drafts, agent refines" when the policy asks for it (see SKILL.md Step 0).
