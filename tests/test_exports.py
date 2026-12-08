"""Markdown/plain-text exporters and the .tex linter (no TeX install needed)."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

import _support as S
from export_md import convert_tex_to_markdown, is_cover_letter, parse_document
from export_txt import clean_inline_text, convert_tex_to_text, short_url
from lint_tex import latex_residue, lint_tex_source, markdown_residue, output_residue


class MarkdownExportTest(unittest.TestCase):
    def test_sample_exports_match_committed_markdown(self):
        # The parser/renderer split must not change Markdown output (dates aside: \today).
        for tex in (S.SAMPLE_RESUME, S.SAMPLE_LETTER, S.REPO_ROOT / "resume.tex"):
            with self.subTest(tex=tex.name):
                committed = tex.with_suffix(".md").read_text(encoding="utf-8")
                fresh = convert_tex_to_markdown(tex.read_text(encoding="utf-8"))
                date_re = re.compile(r"^[A-Z][a-z]+ \d{1,2}, \d{4}$", re.MULTILINE)
                self.assertEqual(date_re.sub("<date>", fresh), date_re.sub("<date>", committed))

    def test_parse_document_blocks(self):
        header, blocks = parse_document(S.RISKY_RESUME)
        self.assertEqual(header["resumename"], "Pat Example")
        kinds = [k for k, _ in blocks]
        self.assertEqual(kinds.count("resumerole"), 2)
        self.assertEqual(kinds.count("resumeentry"), 2)
        self.assertIn("para", kinds)
        self.assertIn("item", kinds)

    def test_is_cover_letter(self):
        self.assertTrue(is_cover_letter(S.COVER_LETTER))
        self.assertFalse(is_cover_letter(S.RISKY_RESUME))
        self.assertFalse(is_cover_letter("% \\documentclass[coverletter]{ats-resume}\n\\documentclass{ats-resume}"))

    def test_markdown_escapes_have_no_latex_residue(self):
        md = convert_tex_to_markdown(S.RISKY_RESUME.replace("15 years", r"15 years, 100\% \$ \# \_"))
        self.assertEqual(latex_residue(md), [])


class PlainTextExportTest(unittest.TestCase):
    def setUp(self):
        self.resume = convert_tex_to_text(S.RISKY_RESUME)
        self.letter = convert_tex_to_text(S.COVER_LETTER)

    def test_no_markup_residue(self):
        for text in (self.resume, self.letter, convert_tex_to_text(S.SAMPLE_RESUME.read_text(encoding="utf-8"))):
            self.assertEqual(latex_residue(text), [])
            self.assertEqual(markdown_residue(text), [])

    def test_resume_layout(self):
        lines = self.resume.splitlines()
        # Contact details on separate lines.
        self.assertEqual(lines[:5], [
            "Pat Example",
            "Data Engineer & Analytics Lead",
            "pat@example.org",
            "github.com/patexample",
            "Portland, OR",
        ])
        # Plain-caps headings with no blank line directly below.
        idx = lines.index("EXPERIENCE")
        self.assertNotEqual(lines[idx + 1], "")
        # One "Title | Company | Dates" line per role, company repeated for each role.
        self.assertIn("Senior Data Engineer (promoted 2023) | Contoso, Inc & Fabrikam, LLC | March 2021 – Present", lines)
        self.assertIn("Data Engineer | Contoso, Inc & Fabrikam, LLC | June 2019 – March 2021", lines)
        self.assertIn("Engineer | Old Co | June 2001 – May 2008", lines)
        self.assertIn("B.S. in Statistics | State University", lines)
        self.assertIn("- Rebuilt the data catalog.", lines)

    def test_company_without_roles_still_listed(self):
        tex = S.RISKY_RESUME.replace(r"\resumesection{Education}", r"\resumecompany{Solo LLC}{2005 -- 2006}" + "\n" + r"\resumesection{Education}")
        self.assertIn("Solo LLC | 2005 – 2006", convert_tex_to_text(tex).splitlines())

    def test_links_become_short_urls_without_nested_parens(self):
        self.assertIn("See my portfolio (github.com/patexample/portfolio).", self.resume)
        self.assertIn("(see the ETL repo, github.com/patexample/etl)", self.resume)
        self.assertNotIn("https://", self.resume)

    def test_short_url(self):
        self.assertEqual(short_url("https://www.github.com/example-user/repo/"), "github.com/example-user/repo")
        self.assertEqual(
            short_url("https://apps.apple.com/us/app/name/id123?mt=8&uo=4"), "apps.apple.com/us/app/name/id123"
        )
        self.assertIsNone(short_url("https://example.com/" + "x" * 80))
        self.assertEqual(short_url("mailto:a@b.co"), "a@b.co")

    def test_link_edge_cases(self):
        self.assertEqual(clean_inline_text(r"\href{https://example.com/" + "y" * 80 + "}{Long link}"), "Long link")
        self.assertEqual(clean_inline_text(r"\href{https://github.com/example-user}{github.com/example-user}"), "github.com/example-user")
        self.assertEqual(clean_inline_text(r"\href{mailto:a@b.co}{a@b.co}"), "a@b.co")

    def test_inline_cleanup(self):
        self.assertEqual(clean_inline_text(r"Pat\textbf{ bold} 2019--2020 a---b 5\% x~y"), "Pat bold 2019–2020 a — b 5% x y")
        self.assertEqual(clean_inline_text("``quoted'' it’s 2019--2020 a---b", ascii_only=True), "\"quoted\" it's 2019-2020 a - b")

    def test_cover_letter_full_and_body_only(self):
        self.assertTrue(self.letter.startswith("Pat Example\n"))
        self.assertIn("Data Team\nExample Corp", self.letter)
        body = convert_tex_to_text(S.COVER_LETTER, body_only=True)
        self.assertTrue(body.startswith("Hello Data Team,"))
        self.assertNotIn("Example Corp", body)
        self.assertTrue(body.rstrip().endswith("Sincerely,\nPat Example"))

    def test_export_txt_cli_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tex = S.write(Path(tmp) / "letter.tex", S.COVER_LETTER)
            res = S.script("export_txt.py", str(tex), "--body-only", "--ascii")
            self.assertEqual(res.returncode, 0, res.stderr)
            out = tex.with_suffix(".txt").read_text(encoding="utf-8")
            self.assertTrue(out.startswith("Hello Data Team,"))
            self.assertNotIn("—", out)


class LintTest(unittest.TestCase):
    def test_valid_sources_pass(self):
        for tex in (S.SAMPLE_RESUME, S.SAMPLE_LETTER):
            self.assertEqual(lint_tex_source(tex.read_text(encoding="utf-8")), [], tex.name)
        self.assertEqual(lint_tex_source(S.RISKY_RESUME), [])

    def test_truncated_end_document(self):
        problems = lint_tex_source(S.RISKY_RESUME.replace(r"\end{document}", r"\end{document"))
        self.assertTrue(any("unterminated \\end{document" in p for p in problems), problems)

    def test_unbalanced_braces_and_environments(self):
        self.assertTrue(any("unclosed '{'" in p for p in lint_tex_source(S.RISKY_RESUME.replace(r"\item Shipped", r"\item {Shipped"))))
        self.assertTrue(any("unmatched '}'" in p for p in lint_tex_source(S.RISKY_RESUME.replace(r"\item Shipped", r"\item }Shipped"))))
        problems = lint_tex_source(S.RISKY_RESUME.replace(r"\resumeentry{Engineer}", r"\begin{resumelist}\resumeentry{Engineer}"))
        self.assertTrue(any("never closed" in p or "does not match" in p for p in problems), problems)

    def test_escaped_braces_and_comments_ignored(self):
        tex = S.RISKY_RESUME.replace("Engineer with", r"Engineer \{literal\} with % stray { in a comment" + "\n")
        self.assertNotEqual(tex, S.RISKY_RESUME)
        self.assertEqual(lint_tex_source(tex), [])

    def test_exporters_refuse_broken_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            tex = S.write(Path(tmp) / "broken.tex", S.RISKY_RESUME.replace(r"\end{document}", r"\end{document"))
            for name in ("export_md.py", "export_txt.py", "lint_tex.py"):
                with self.subTest(script=name):
                    res = S.script(name, str(tex))
                    self.assertEqual(res.returncode, 1)
                    self.assertIn("LINT_FAILED", res.stderr)
            self.assertFalse(tex.with_suffix(".md").exists())

    def test_residue_detection(self):
        self.assertEqual(latex_residue(r"a \end{document and \textbf{x} 5\%"), ["\\end", "{document", "\\textbf", "\\%"])
        found = " ".join(markdown_residue("**bold** and *it* and [x](https://y.z)\n## Head\n`code`"))
        for kind in ("bold", "italics", "link", "heading", "code"):
            self.assertIn(kind, found)
        self.assertEqual(markdown_residue("5 * 3 * 2 and C++ and a - b"), [])

    def test_output_residue_by_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = S.write(Path(tmp) / "a.md", "**fine in markdown**\n")
            txt = S.write(Path(tmp) / "a.txt", "**not fine in text**\n")
            self.assertEqual(output_residue(md), [])
            self.assertTrue(output_residue(txt))


if __name__ == "__main__":
    unittest.main()
