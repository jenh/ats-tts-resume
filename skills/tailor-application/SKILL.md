---
name: tailor-application
description: End-to-end ethical tailoring workflow that prompts for a user's career resources folder and target job description, ingests past resumes/reviews/letters, builds an ATS/TTS-verified 1-page resume and matching cover letter in variants/, and runs an ethical JD alignment and provenance post-check. Use whenever a user wants to tailor a resume or cover letter for a job description.
---

# Tailor Application (Ethical ATS & TTS Workflow)

Turn a user's real career history and a target job description into a tailored, ATS-parseable, PDF/UA-2 accessible resume and cover letter inside `variants/<slug>/` — **without fabricating experience, padding metrics, or overwriting `resume.tex`**.

Automated hiring filters punish qualified candidates for mismatched terminology, broken PDF text extraction, and buried signal. This skill helps candidates present their **actual** work in the clearest, most ATS-legible way possible, then double-checks alignment and prompts for any missing real-world details until the package is submission-ready.

## Hard Ethical & Truthfulness Rules

1. **Zero fabrication:** Every job title, company, date, metric, tool, project, and responsibility in the generated `.tex` files MUST trace directly to a verified file in the user's resources folder, `resume.tex`, or explicit user answers in the current conversation.
2. **Translate terminology, never invent capability:** If the candidate wrote *"built prompt-testing scripts"* and the JD asks for *"LLM evaluation,"* using *"prompt evaluation"* is accurate translation. Adding a specific product, language, or API the candidate never used is fabrication — **never do it**.
3. **Surface gaps instead of hiding them:** When the JD requires something missing or unverified in the candidate's files, ask the user before editing rather than guessing.
4. **Preserve the candidate's real voice:** Read past cover letters or writing samples in the user's resources folder before drafting a cover letter. Avoid generic AI filler (*"thrilled to apply"*, *"passionate self-starter"*, *"tapestry"*, *"leverage synergies"*).

## Step-by-Step Workflow

### 0. Interactive Intake, Privacy Check & Base-Resume Check

If the user has not already supplied both inputs, **prompt them before starting**:
1. **Resources directory:** Ask for the path to the folder containing their past resumes, cover letters, performance reviews, brag docs, or project notes (defaulting to `background/` — and `archive/` if present — if they already placed files in the repo).
2. **Target job description:** Ask them to paste the job description or provide a file path.

Once received:
- Run `python3 scripts/ingest_background.py --list <resources_dir>` to inspect the file list **before** dumping contents into context.
  - **If the sandbox blocks reading `<resources_dir>`:** Explain *why* (the sandbox restricts reads to the repository workspace), and ask the user either to grant read access to `<resources_dir>` or copy the non-sensitive files into `background/` inside the workspace.
- **Privacy & sensitive-file check:** If `--list` surfaces offer letters, compensation docs, tax/HR files, or confidential internal reviews—or if the user has sensitive PII/NDA material—flag it and recommend either running with a **local model** (e.g., `llama.cpp`, Ollama, LM Studio) / **zero-data-retention endpoint**, or skipping sensitive files and ingesting only specific safe files (`python3 scripts/ingest_background.py <file1> <file2>`).
- Read `resume.tex` and check whether it still contains a sample placeholder persona (such as `Jane Filetrader` or `Alex Rivera`):
  - If `resume.tex` is still a placeholder, extract their real background first (`python3 scripts/ingest_background.py <resources_dir>`), synthesize a clean canonical `resume.tex`, ask the user to confirm any missing contact/date/metric details, and verify `./build.sh` passes before branching any job variants.

### 1. Ingest Candidate History & JD (Low-Token Selective Pass)

- From the `--list` output (sorted newest-first with `[SKIP>` / `[DUP]` tags), read **only the 1–3 highest-signal files** (`python3 scripts/ingest_background.py <file1> <file2>`) — typically the newest resume, LinkedIn export (`Profile.pdf` or `.zip`/`.csv`), most recent performance review/brag doc, and 1 past cover letter/writing sample for voice. Do **not** dump an entire large archive into context.
- If a specific JD requirement isn't covered by those top files, run targeted keyword search across the folder instead of dumping full files:
  `python3 scripts/ingest_background.py <resources_dir> --search <term1> <term2>`
- **Consent-gated public link & GitHub discovery:** Scan `resume.tex` and the ingested files for public profile or portfolio links (`github.com/<user>`, personal websites, Substack, blogs). **Never crawl external URLs silently**—explicitly ask the user for consent first (for example: *"I noticed `github.com/<user>` and `<site>` on your resume—can I check those for matching projects or writing samples you haven't listed on older resumes?"*).
  - Only if the user consents: use `python3 scripts/ingest_background.py --github <user> --fetch-readmes` (or fetch/read approved personal sites/Substack). If the sandbox prints `NETWORK_BLOCKED`, ask the user for network permission or ask them to run `--github <user> --save background/github-<user>.md` locally.
- **Missing recent history?** If their older resumes omit recent roles or projects, remind them they can drop a LinkedIn export into `background/` (**Profile → `Resources` / `More` → `Save to PDF`**, or **Settings & Privacy → Data privacy → Get a copy of your data** `.zip`).
- Read the full target job description carefully, separating **Minimum / Must-Have** requirements from **Preferred / Nice-to-Have** signals.

### 2. Build a Requirements-to-Evidence Assessment

Create `variants/<slug>/assessment.md` (and save the raw JD as `variants/<slug>/job_description.txt`) mapping every major JD requirement into three buckets:

- **Strong Match (Verified):** Exact source file/quote proving the candidate did this.
- **Terminology / Framing Gap (Fixable Truthfully):** Candidate did the work, but their base resume buries it, uses different wording, or omits verified details sitting in their resources folder.
- **True Gap / Needs Confirmation:** Missing from all source files. List crisp questions for the user before assuming anything.

> [!IMPORTANT]
> If critical JD requirements are unverified or missing from all files, ask the user those targeted questions now (or flag them clearly for the post-check loop) rather than filling gaps with assumptions.

### 3. Branch Variant Files (Never Overwrite `resume.tex`)

Choose a short kebab-case slug `<slug>` (e.g., `acme-staff-backend`):

```bash
./build.sh --new <slug>
./build.sh --cover-letter <slug>
```

This creates `variants/<slug>/<candidate>-resume.tex` and `variants/<slug>/<candidate>-cover-letter.tex`, naming the compiled PDFs after `\resumename` so uploaded filenames show no evidence of per-employer customization. (Pass `--flat` only if the user explicitly wants flat files directly under `variants/`.)

### 4. Tailor the Resume (`variants/<slug>/<candidate>-resume.tex`)

1. **Re-anchor Summary & Subtitle:** Lead with the candidate's real role identity that aligns closest to the JD, using verified domain terms from their history.
2. **Align Skills Order:** Reorder skill rows so the categories and verified tools most relevant to the JD appear first. Only include tools verified in their sources.
3. **Prioritize & Reframe Bullets:** Move the most relevant verified achievements to the top of each role. Pull concrete metrics, APIs, systems, or leadership outcomes from their resources folder that were left off `resume.tex`.
4. **Respect ATS & TTS Layout Rules:**
   - Use only `ats-resume.cls` linear macros (`\resumecompany`, `\resumerole`, `\resumeentry`, `\skillrow`, `\detailentry`, `resumelist`).
   - Never introduce icon fonts (`fontawesome`), `tabular*`, `multicol`, or manual `\hfill` date columns.
   - Write `LaTeX` as plain text (never `\LaTeX`).
   - Keep dated roles focused on the last 10–15 years; summarize older experience in an undated `Earlier Career Highlights` section to avoid age/experience-window filter warnings.

### 5. Draft the Matching Cover Letter (`variants/<slug>/<candidate>-cover-letter.tex`)

1. Match the tone of the user's real cover letters or writing samples found in `<resources_dir>`. Keep it direct, specific, and concrete — around 300–450 words so it fits cleanly on 1 page.
2. Connect 2–3 specific, verified stories from `<resources_dir>` to the JD's hardest problems (why this team, what you've built that maps directly, and one honest angle on how you work).
3. Use `ats-resume.cls` cover-letter macros: `\letterdate{\today}`, `\letterrecipient{...}`, `\letteropening{...}`, `resumelist` (optional), and `\letterclosing{...}{...}`.

### 6. Build & Technical Verification

Always run the build and verification pipeline via `./build.sh` (rather than `make` or raw `lualatex`, since `build.sh` auto-configures `PATH`, `TEXINPUTS`, a writable `TEXMFVAR` cache inside sandboxes, and an automatic `tex -> typst -> pdf` fallback if `typst` is installed and `lualatex` is unavailable). To save time and turns, build and verify in one command (or pass a single `.tex` path when tightening a 1-page overflow):

```bash
./build.sh <slug> && ./build.sh --verify <slug> --max-age-minutes 15
```

**If `./build.sh` automatically fell back to Typst:**
- Report the `check_ats.py` results honestly (`Pages`, `PASS`, and `Tagged PDF: YES/NO` — noting that Typst output came from `tex -> typst -> pdf`, not `lualatex`), and let the user choose whether to keep the lightweight Typst PDF or build once with `lualatex` / Overleaf for canonical PDF/UA-2 tagging and exact LaTeX line metrics.

**If `./build.sh` fails completely** (prints `SANDBOX_BLOCKED` or `MISSING_PDF_ENGINE`):
- **STOP troubleshooting immediately:** Do **NOT** probe or patch `luaotfload`, do **NOT** try `pdflatex`/`xelatex`, and do **NOT** install `typst` or TeX Live (`brew`/`apt`/`winget`/`cargo`) without explicit user approval.
- **Never claim `Pages: 1`, `Tagged PDF: YES`, or `PASS`**.
- **Still export Markdown** (`python3 scripts/export_md.py variants/<slug>/*.tex`) so Step 7 text/provenance checks can proceed.
- **If `lualatex` is missing** (no TeX Live installed, and `typst` is not installed): give the user an explicit choice before installing anything:
  1. **Lightweight PDF generation (`Typst`, ~30 MB):** Install `typst` (`brew install typst` on macOS/Linux, `winget install Typst.Typst` on Windows) and run `./build.sh --typst <slug>` (`tex -> typst -> pdf`).
  2. **Full TeX Live install (`lualatex`):** Install TeX Live (`brew install --cask mactex-no-gui` on macOS, `sudo apt install texlive-luatex texlive-fonts-extra texlive-latex-extra` on Debian/Ubuntu, or TeX Live / MiKTeX on Windows) for canonical PDF/UA-2 tagged output.
  3. **Zero local install (Overleaf):** Keep the `.tex` + exported `.md` locally and upload `ats-resume.cls` + the tailored `.tex` to Overleaf (Compiler -> **LuaLaTeX**).
- **If `lualatex` is installed but blocked by the sandbox** (for example, `luaotfload | load : FATAL ERROR ... no writeable cache path` or subdirectory write errors):
  1. Explain *why*: `lualatex`'s `luaotfload` font loader *must* write its OpenType font index into a `luatex-cache/` subdirectory inside `TEXMFVAR` (e.g., `~/Library/texlive/...` on macOS, `~/.texlive*/texmf-var` on Linux, or `/tmp/texmf-var`) and write PDFs into `variants/<slug>/`, so a CWD-only or read-only-cache sandbox blocks `lualatex`.
  2. Offer the simplest paths first, and let the user choose:
     - **Run without TeX at all:** Use the lightweight Typst fallback (`./build.sh --typst <slug>` after `brew install typst` / `winget install Typst.Typst`), or keep the generated `.tex` + exported `.md` and compile in Overleaf (Compiler -> **LuaLaTeX**) with zero local TeX permissions needed.
     - **Or enable `lualatex`:** Grant unsandboxed / subdirectory-write permission (for `TEXMFVAR` + `variants/<slug>/`) so you can re-run `./build.sh <slug>`, or run `./build.sh <slug>` in their own terminal and paste back the output.

Once `./build.sh <slug>` succeeds, confirm all technical checks pass:
- `Pages: 1` on both resume and cover letter (unless the user explicitly requested a multi-page CV).
- `Tagged PDF (TTS/PDF-UA): YES`.
- `PASS` (zero PUA icons, zero ligature splits, zero broken line-break hyphens).
- Inspect `python3 scripts/check_ats.py --dump-text variants/<slug>/<candidate>-resume.pdf` if the PDF spills onto page 2 by a few lines; tighten prose rather than shrinking margins or font sizes.
- Review any `[WARN]` advisories (e.g., dates older than 15 years) and confirm with the user whether to summarize older roles under `Earlier Career Highlights`.

### 7. Post-Generation Provenance & JD Alignment Gate

Before handing back the final files, run a strict quality audit on the **actual generated output** (`variants/<slug>/<candidate>-resume.md`, `variants/<slug>/<candidate>-cover-letter.md`, and the `--dump-text` PDF extraction):

1. **Provenance Audit (Zero-Hallucination Check):** Verify every title, company, date, metric, tool, and achievement in the exported text maps back to a verified source file or an explicit user confirmation in chat. Remove or rewrite anything unverified.
2. **JD Coverage & ATS Keyword Check:** Re-read every *Must-Have / Minimum Qualification* and high-signal *Preferred Qualification* in `variants/<slug>/job_description.txt` against the PDF's extracted text:
   - Did any verified skill or achievement from `<resources_dir>` get accidentally cut during 1-page trimming?
   - Does the extracted PDF text use the JD's exact verified terminology (where truthful) instead of vague synonyms?
   - Does the cover letter complement the resume with concrete stories rather than repeating bullet lists, and is it free of AI clichés?
3. **Interactive Gap Prompt:** If any high-value JD requirements are still uncovered—or could be sharpened with real numbers, project names, or tools the user might have left out of `<resources_dir>`—present a short, specific list of follow-up questions to the user (e.g., *"I left X off because it wasn't in your files—have you worked with X, or do you have a metric for Y?"*).
4. **Iterate if Confirmed:** Whenever the user supplies new verified facts, update `variants/<slug>/` (and `assessment.md`), re-run `./build.sh <slug>`, and confirm `Pages: 1` + `PASS` again.

## Output Checklist

Before replying, run `./build.sh --verify <slug> --max-age-minutes 15` (which prints timestamps, verifies every file on disk was freshly updated, and confirms no sample/template placeholders or unedited copies of `resume.tex` remain), then present to the user:
1. Clickable links to `variants/<slug>/<candidate>-resume.tex`, `.pdf` (if compiled), `.md`, the matching cover letter files, and `variants/<slug>/assessment.md`.
2. A concise summary of what verified details were pulled from `<resources_dir>`, the exact `check_ats.py` results, and any remaining JD gaps or targeted follow-up questions to make the application even stronger.
