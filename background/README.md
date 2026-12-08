# Career Background Folder (`background/`)

Drop your raw career materials here so an AI assistant (via `skills/tailor-application/SKILL.md`) can tailor resumes and cover letters grounded in your real experience.

Personal files in this folder are **gitignored** (except this `README.md`) so your private career history stays local.

> **AI assistants:** this folder may look empty to your file-search tools because its contents are gitignored. Run `python3 scripts/ingest_background.py --list` to see what is actually here, and use these files instead of asking the user to retype their history.

## Helpful Things to Drop Here

- Past resumes (`.pdf`, `.docx`, `.odt`, `.md`, `.tex`, `.txt`)
- LinkedIn exports (`Profile.pdf` or the `.zip`/`.csv` files from LinkedIn's data archive)
- Past cover letters and writing samples (so generated letters match your real voice)
- Performance reviews, peer feedback, and brag docs
- Project notes, architecture docs, or metric summaries
- Target job descriptions (for example, `background/acme-role-jd.txt`)

Run `python3 scripts/ingest_background.py --list` to verify which files are readable.

## Exporting LinkedIn (No Scraping Required)

LinkedIn blocks automated scraping, so export your own data cleanly and drop it here:

1. **Fastest (10 seconds):** Open your LinkedIn profile → click **`Resources`** (or **`More`**) → **`Save to PDF`** → move `Profile.pdf` into `background/`.
2. **Complete history (full projects, certs, skills, and descriptions):** Open **Settings & Privacy** → **Data privacy** → **Get a copy of your data** → choose *Positions, Profile, Projects, Certifications, Skills, Education, Recommendations* → drop the downloaded `.zip` (or extracted `.csv` files) straight into `background/`.

## Caching Public GitHub Repositories

To surface open-source tools or side projects missing from older resumes, you can also cache your public GitHub repos locally (gitignored here):

```bash
python3 scripts/ingest_background.py --github <your-github-username> --fetch-readmes --save background/github-<your-github-username>.md
```

## Privacy & Sensitive Materials

Career folders often include sensitive details (PII like home addresses or phone numbers, compensation/offer letters, or confidential performance reviews and customer names):

- **Use a local or secured model:** If your files contain sensitive or proprietary information, run the workflow with a **local model** (for example, via `llama.cpp`, Ollama, or LM Studio) or a **zero-data-retention / non-training cloud endpoint**.
- **Keep sensitive files out of scope:** Omit HR/compensation documents and NDA-protected internal docs from this folder, or pass only specific safe files directly (`python3 scripts/ingest_background.py path/to/resume.pdf path/to/notes.md`).
