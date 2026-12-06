# Credits & Assets

## Template & Tooling

- **Authorship**: Original LaTeX class (`ats-resume.cls`), sample template, build scripts, Markdown exporter, and automated ATS/TTS verifier created with **Antigravity** (Google DeepMind, Gemini 4 Hydrogen).
- **License**: Released under the [MIT License](LICENSE).

## Open-Source Fonts, Packages & Tools

- **Source Sans 3 (`sourcesans` LaTeX package)** — Adobe Systems Incorporated, licensed under the SIL Open Font License (OFL 1.1). Bundled with TeX Live.
- **LaTeX2e & `latex-lab` / `tagpdf` PDF/UA-2 support** — The LaTeX Project, licensed under the LaTeX Project Public License (LPPL 1.3c).
- **Supporting LaTeX packages** — `geometry`, `hyphenat`, `xcolor`, `titlesec`, `hyperref`, `fontspec`, `iftex`, `cmap`, `microtype` (TeX Live distribution).
- **Verification tooling** — Poppler (`pdftotext`) and `qpdf` (Apache 2.0) for automated PDF text extraction and PDF structure-tree inspection.
- **Optional lightweight PDF fallback** — [Typst](https://typst.app/) (Apache 2.0), used via `scripts/export_typst.py` when TeX Live is unavailable or restricted.
