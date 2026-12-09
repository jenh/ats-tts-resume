"""The Typst path: what users without TeX Live get.

- export_typst.py conversion and escaping (no tools needed)
- build.sh choosing Typst automatically when lualatex is missing or fails
- MISSING_PDF_ENGINE guidance when neither engine exists
- Typst PDFs passing the same ATS checks (1 page, PASS, tagged) as LuaLaTeX
- the Source Sans 3 warning when the font is missing, as on a machine without TeX Live
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import _support as S
from _support import ScratchRepo
from export_typst import clean_inline_typst, convert_tex_to_typst, escape_typst_content

NEEDS_TYPST = unittest.skipUnless(S.HAVE_TYPST and S.HAVE_PDFTOTEXT, "needs typst and pdftotext")
SPECIALS = r"C\#, \$5, 100\%, a\_b, @handle, 2*3*4, [draft], <tag>, R\&D"
SPECIALS_PLAIN = ["C#", "$5", "100%", "a_b", "@handle", "2*3*4", "[draft]", "<tag>", "R&D"]


def pdf_text(pdf: Path) -> str:
    return S.run(["pdftotext", str(pdf), "-"]).stdout


class TypstConversionTest(unittest.TestCase):
    """Pure conversion checks: run everywhere, even without typst installed."""

    def test_escapes_typst_markup_characters(self):
        escaped = escape_typst_content("#$*_<>@[]`\\")
        self.assertEqual(escaped, "\\#\\$\\*\\_\\<\\>\\@\\[\\]\\`\\\\")

    def test_inline_commands(self):
        out = clean_inline_typst(r"\textbf{Bold} and \textit{it} at \href{https://ex.com/a?b=1}{site} 2019--2020")
        self.assertIn("#strong[Bold]", out)
        self.assertIn("#emph[it]", out)
        self.assertIn('#link("https://ex.com/a?b=1")[site]', out)
        self.assertIn("2019–2020", out)

    def test_special_characters_are_escaped_not_interpreted(self):
        out = clean_inline_typst(SPECIALS)
        for raw, escaped in (("@handle", "\\@handle"), ("2*3*4", "2\\*3\\*4"), ("<tag>", "\\<tag\\>"), ("$5", "\\$5")):
            self.assertIn(escaped, out, raw)

    def test_resume_structure(self):
        typ = convert_tex_to_typst(S.RISKY_RESUME, source_name="r.tex")
        self.assertIn('#set document(title: "Pat Example - Resume", author: "Pat Example")', typ)
        self.assertIn("= Pat Example", typ)
        self.assertIn("== Experience", typ)
        self.assertIn("#strong[Senior Data Engineer (promoted 2023)]", typ)
        self.assertIn("- Shipped the metrics warehouse.", typ)
        self.assertIn('lang: "en"', typ)
        self.assertIn("hyphenate: false", typ)
        self.assertIn("ligatures: false", typ)

    def test_cover_letter_structure(self):
        typ = convert_tex_to_typst(S.COVER_LETTER)
        self.assertIn('title: "Pat Example - Cover Letter"', typ)
        self.assertIn("Data Team \\\nExample Corp", typ)
        self.assertIn("#strong[Hello Data Team,]", typ)
        self.assertNotIn("\\today", typ)

    def test_no_latex_left_in_typst_source(self):
        for tex in (S.RISKY_RESUME, S.COVER_LETTER, S.SAMPLE_RESUME.read_text(encoding="utf-8")):
            typ = convert_tex_to_typst(tex)
            body = typ.split("#show heading.where(level: 2)", 1)[1]
            self.assertIsNone(re.search(r"(?<!\\)\\[A-Za-z]{2,}", body), re.search(r"(?<!\\)\\[A-Za-z]{2,}", body))


@NEEDS_TYPST
class TypstCompileTest(unittest.TestCase):
    def test_special_characters_survive_into_the_pdf(self):
        tex = S.RISKY_RESUME.replace("Shipped the metrics warehouse.", f"Shipped {SPECIALS}.")
        with tempfile.TemporaryDirectory() as tmp:
            typ = S.write(Path(tmp) / "r.typ", convert_tex_to_typst(tex))
            res = S.run(["typst", "compile", str(typ), str(Path(tmp) / "r.pdf")])
            self.assertEqual(res.returncode, 0, res.stderr)
            text = re.sub(r"\s+", " ", pdf_text(Path(tmp) / "r.pdf"))
        for plain in SPECIALS_PLAIN:
            self.assertIn(plain, text)


@NEEDS_TYPST
class TypstBuildTest(ScratchRepo):
    """build.sh engine selection and output quality on the Typst path."""

    NO_LUALATEX = {"LATEX": "lualatex-not-installed"}

    def add(self, slug: str, *texs: Path) -> Path:
        folder = self.root / "variants" / slug
        folder.mkdir(parents=True, exist_ok=True)
        for tex in texs:
            shutil.copy2(tex, folder / tex.name)
        return folder

    def assert_typst_outputs(self, res, folder: Path, stems: list[str]) -> None:
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        for stem in stems:
            for ext in (".typ", ".pdf", ".md", ".txt"):
                self.assertTrue((folder / f"{stem}{ext}").exists(), f"{stem}{ext}")
        self.assertEqual(res.stdout.count("PASS: Clean text extraction"), len(stems))

    def test_falls_back_when_lualatex_missing(self):
        # The common case for people without TeX Live: plain `./build.sh <slug>` just works.
        folder = self.add("acme", S.SAMPLE_RESUME, S.SAMPLE_LETTER)
        res = self.build("acme", env=self.NO_LUALATEX)
        self.assertIn("lualatex-not-installed not found; falling back to Typst", res.stdout)
        self.assertIn("Typst fallback: page count and line wrapping are approximate", res.stdout)
        self.assert_typst_outputs(res, folder, [S.SAMPLE_RESUME.stem, S.SAMPLE_LETTER.stem])
        self.assertIn("=== Cover Letter Check", res.stdout)

    def test_falls_back_when_lualatex_fails(self):
        # e.g. a sandbox blocking luaotfload's cache: lualatex exists but exits non-zero.
        folder = self.add("acme", S.SAMPLE_RESUME)
        res = self.build("acme", env={"LATEX": "false"})
        self.assertIn("false failed (likely sandboxed font-cache restrictions); falling back to Typst", res.stdout)
        self.assert_typst_outputs(res, folder, [S.SAMPLE_RESUME.stem])

    def test_missing_both_engines(self):
        self.add("acme", S.SAMPLE_RESUME)
        for args in (("acme",), ("--typst", "acme")):
            with self.subTest(args=args):
                res = self.build(*args, env={**self.NO_LUALATEX, "TYPST": "typst-not-installed"})
                self.assertEqual(res.returncode, 1)
                self.assertIn("MISSING_PDF_ENGINE", res.stderr)
                self.assertIn("ASK THE USER", res.stderr)

    def test_lint_still_runs_before_typst(self):
        S.write(self.root / "variants/bad/x-resume.tex", S.RISKY_RESUME.replace(r"\end{document}", r"\end{document"))
        res = self.build("--typst", "bad")
        self.assertEqual(res.returncode, 1)
        self.assertIn("LINT_FAILED", res.stderr)
        self.assertFalse((self.root / "variants/bad/x-resume.typ").exists())

    def test_sample_matches_lualatex_quality(self):
        folder = self.add("acme", S.SAMPLE_RESUME, S.SAMPLE_LETTER)
        res = self.build("--typst", "acme")
        self.assert_typst_outputs(res, folder, [S.SAMPLE_RESUME.stem, S.SAMPLE_LETTER.stem])
        if S.typst_has_source_sans():
            # With the right font, Typst keeps the LuaLaTeX page count.
            self.assertEqual(res.stdout.count("Pages: 1 |"), 2, res.stdout)
        if S.typst_version() >= (0, 14):
            # Typst tags PDFs by default from 0.14 on.
            self.assertEqual(res.stdout.count("Tagged PDF (TTS/PDF-UA): YES"), 2, res.stdout)
        text = pdf_text(folder / f"{S.SAMPLE_RESUME.stem}.pdf")
        self.assertIn("Staff Software Engineer | April 2024 – Present", text)
        self.assertNotIn("ﬁ", text)  # no fi ligature glyphs

    def test_field_advisories_on_typst_pdf(self):
        folder = self.root / "variants/acme"
        S.write(folder / "pat-example-resume.tex", S.RISKY_RESUME)
        res = self.build("--typst", "acme")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Year inside a title", res.stdout)
        self.assertIn("truncate it to 'Contoso'", res.stdout)
        self.assertIn("Engineer | Old Co (June 2001 – May 2008)", res.stdout)

    def test_font_warning_matches_font_availability(self):
        S.write(self.root / "variants/t/pat-example-resume.tex", S.RISKY_RESUME)
        res = self.build("--typst", "t")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual('cannot find the "Source Sans 3" font' in res.stderr, not S.typst_has_source_sans())

    def test_missing_font_warns_and_still_builds(self):
        # Simulate a machine without TeX Live: a typst wrapper that drops --font-path and hides
        # Source Sans 3 from `typst fonts`.
        real = shutil.which("typst", path=S.TOOL_PATH)
        shim = S.write(self.root / "bin" / "typst-no-source-sans", f"""#!/usr/bin/env bash
args=(); skip=0
for a in "$@"; do
  if [[ $skip == 1 ]]; then skip=0; continue; fi
  if [[ "$a" == --font-path ]]; then skip=1; continue; fi
  args+=("$a")
done
if [[ "${{args[0]}}" == fonts ]]; then "{real}" "${{args[@]}}" | grep -vx "Source Sans 3"; exit 0; fi
exec "{real}" "${{args[@]}}"
""")
        os.chmod(shim, 0o755)
        S.write(self.root / "variants/t/pat-example-resume.tex", S.RISKY_RESUME)
        res = self.build("--typst", "t", env={"TYPST": str(shim)})
        self.assertIn('cannot find the "Source Sans 3" font', res.stderr)
        self.assertIn("may spill onto 2 pages", res.stderr)
        self.assertIn(str(self.root / "fonts"), res.stderr)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("PASS: Clean text extraction", res.stdout)

    def test_repo_fonts_folder_is_searched(self):
        dirs = [d for d in S.source_sans_dirs() if "texlive" in d or "texmf" in d]
        if not dirs:
            self.skipTest("no Source Sans 3 font files on this machine to copy into fonts/")
        fonts = self.root / "fonts"
        fonts.mkdir()
        for otf in Path(dirs[0]).glob("SourceSans3-*.otf"):
            shutil.copy2(otf, fonts / otf.name)
        # Hide TeX Live from the wrapper by passing only the repo fonts/ path through.
        real = shutil.which("typst", path=S.TOOL_PATH)
        shim = S.write(self.root / "bin" / "typst-repo-fonts-only", f"""#!/usr/bin/env bash
args=(); skip=0; keep=""
for a in "$@"; do
  if [[ $skip == 1 ]]; then skip=0; [[ "$a" == "{fonts}" ]] && args+=(--font-path "$a"); continue; fi
  if [[ "$a" == --font-path ]]; then skip=1; continue; fi
  args+=("$a")
done
exec "{real}" "${{args[@]}}"
""")
        os.chmod(shim, 0o755)
        S.write(self.root / "variants/t/pat-example-resume.tex", S.RISKY_RESUME)
        res = self.build("--typst", "t", env={"TYPST": str(shim)})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertNotIn("cannot find", res.stderr)


if __name__ == "__main__":
    unittest.main()
