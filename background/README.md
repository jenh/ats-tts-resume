# Career Background Folder (`background/`)

Drop your raw career materials here so an AI assistant (via `skills/tailor-application/SKILL.md`) can tailor resumes and cover letters grounded in your real experience.

Personal files in this folder are **gitignored** (except this `README.md`) so your private career history stays local.

## Helpful Things to Drop Here

- Past resumes (`.pdf`, `.docx`, `.odt`, `.md`, `.tex`, `.txt`)
- Past cover letters and writing samples (so generated letters match your real voice)
- Performance reviews, peer feedback, and brag docs
- Project notes, architecture docs, or metric summaries
- Target job descriptions (for example, `background/acme-role-jd.txt`)

Run `python3 scripts/ingest_background.py --list` to verify which files are readable.

## Privacy & Sensitive Materials

Career folders often include sensitive details (PII like home addresses or phone numbers, compensation/offer letters, or confidential performance reviews and customer names):

- **Use a local or secured model:** If your files contain sensitive or proprietary information, run the workflow with a **local model** (for example, via `llama.cpp`, Ollama, or LM Studio) or a **zero-data-retention / non-training cloud endpoint**.
- **Keep sensitive files out of scope:** Omit HR/compensation documents and NDA-protected internal docs from this folder, or pass only specific safe files directly (`python3 scripts/ingest_background.py path/to/resume.pdf path/to/notes.md`).
