"""Variant creation (--name, resume.local.tex), --verify freshness/residue, and build.sh behavior.

Each test copies the toolkit (scripts, build.sh, class, base resume) into a throwaway repo, since
these scripts locate the repo from their own path. Nothing is written into the real variants/.
"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

import _support as S
from _support import ScratchRepo

DAY = 24 * 3600


class NewVariantTest(ScratchRepo):
    def test_sample_persona_warns_and_name_flag_overrides(self):
        res = self.build("--new", "one")
        self.assertIn("sample persona 'Jane Filetrader'", res.stderr)
        self.assertTrue((self.root / "variants/one/jane-filetrader-resume.tex").exists())

        res = self.build("--new", "two", "--name", "Robin Doe")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertNotIn("sample persona", res.stderr)
        self.assertTrue((self.root / "variants/two/robin-doe-resume.tex").exists())

        res = self.build("--cover-letter", "two", "--name", "Robin Doe")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((self.root / "variants/two/robin-doe-cover-letter.tex").exists())

    def test_resume_local_tex_is_preferred(self):
        S.write(self.root / "resume.local.tex", S.RISKY_RESUME)
        res = self.build("--new", "acme")
        self.assertEqual(res.returncode, 0, res.stderr)
        created = self.root / "variants/acme/pat-example-resume.tex"
        self.assertIn("branched from resume.local.tex", created.read_text(encoding="utf-8"))
        res = self.build("--cover-letter", "acme")
        self.assertIn("Pat Example", (self.root / "variants/acme/pat-example-cover-letter.tex").read_text(encoding="utf-8"))

    def test_refuses_to_overwrite(self):
        self.build("--new", "acme", "--name", "Pat")
        res = self.build("--new", "acme", "--name", "Pat")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("refusing to overwrite", res.stderr)

    def test_cover_letter_source_outside_repo(self):
        with tempfile.TemporaryDirectory() as other:
            src = S.write(Path(other) / "elsewhere.tex", S.RISKY_RESUME)
            res = self.py("new_cover_letter.py", "acme", "--source", str(src))
            self.assertEqual(res.returncode, 0, res.stderr)


class VerifyTest(ScratchRepo):
    def verify(self, *args: str):
        return self.py("verify_variant.py", *args)

    def test_fresh_variant_passes(self):
        self.make_variant()
        res = self.verify("acme-docs", "--max-age-minutes", "15")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("PASS", res.stdout)

    def test_untouched_cover_letter_is_info_not_failure(self):
        # Regression: editing only the resume used to fail on the "stale" cover letter.
        folder = self.make_variant()
        old = time.time() - 2 * DAY
        for f in folder.glob("pat-example-cover-letter.*"):
            S.set_mtime(f, old)
        res = self.verify("acme-docs", "--max-age-minutes", "15")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[INFO] pat-example-cover-letter.tex not modified", res.stdout)

    def test_nothing_edited_recently_fails(self):
        folder = self.make_variant()
        old = time.time() - 2 * DAY
        for f in folder.iterdir():
            S.set_mtime(f, old)
        res = self.verify("acme-docs", "--max-age-minutes", "15")
        self.assertEqual(res.returncode, 1)
        self.assertIn("No .tex in acme-docs was modified", res.stderr)

    def test_export_older_than_source_fails(self):
        folder = self.make_variant()
        S.set_mtime(folder / "pat-example-resume.txt", time.time() - DAY)
        res = self.verify("acme-docs")
        self.assertEqual(res.returncode, 1)
        self.assertIn("pat-example-resume.txt is older than pat-example-resume.tex", res.stderr)

    def test_markup_residue_fails(self):
        folder = self.make_variant()
        with (folder / "pat-example-resume.md").open("a", encoding="utf-8") as fh:
            fh.write("\\end{document\n")
        with (folder / "pat-example-resume.txt").open("a", encoding="utf-8") as fh:
            fh.write("**bold** [x](https://y.z)\n")
        res = self.verify("acme-docs")
        self.assertEqual(res.returncode, 1)
        self.assertIn("pat-example-resume.md: LaTeX residue", res.stderr)
        self.assertIn("Markdown residue (bold", res.stderr)
        self.assertIn("Markdown residue (link", res.stderr)

    def test_broken_source_fails(self):
        folder = self.make_variant()
        tex = folder / "pat-example-resume.tex"
        tex.write_text(S.RISKY_RESUME.replace(r"\end{document}", r"\end{document"), encoding="utf-8")
        res = self.verify("acme-docs")
        self.assertEqual(res.returncode, 1)
        self.assertIn("unterminated \\end{document", res.stderr)

    def test_stale_today_and_overlap_warnings(self):
        folder = self.make_variant()
        S.write(folder / "pat-example-cover-letter.pdf", "not really a pdf")
        S.set_mtime(folder / "pat-example-cover-letter.pdf", time.time() + 60)  # newer than source...
        S.write(folder / "why-acme.md", S.LETTER_BODY)
        res = self.verify("acme-docs")
        self.assertNotIn("its date is stale", res.stdout)  # ...and built today
        self.assertIn("Repeated text across documents: pat-example-cover-letter.tex <-> why-acme.md", res.stdout)

        S.set_mtime(folder / "pat-example-cover-letter.tex", time.time() - 3 * DAY)
        S.set_mtime(folder / "pat-example-cover-letter.pdf", time.time() - 2 * DAY)
        res = self.verify("acme-docs")
        self.assertIn("pat-example-cover-letter.pdf uses \\today", res.stdout)

    def test_placeholders_and_unedited_copy_fail(self):
        self.build("--new", "copy", "--name", "Pat")
        res = self.verify("copy")
        self.assertEqual(res.returncode, 1)
        self.assertIn("unedited placeholder text: 'Jane Filetrader'", res.stderr)
        self.assertIn("identical to resume.tex", res.stderr)

    def test_folder_outside_repo(self):
        with tempfile.TemporaryDirectory() as other:
            S.write(Path(other) / "pat-resume.tex", S.RISKY_RESUME)
            res = self.verify(other)
            self.assertIn("Variant Disk Check", res.stdout)
            self.assertNotIn("Traceback", res.stderr)


class BuildScriptTest(ScratchRepo):
    def test_shell_syntax(self):
        self.assertEqual(S.run(["bash", "-n", str(S.REPO_ROOT / "build.sh")]).returncode, 0)

    def test_help_lists_new_commands(self):
        out = self.build("--help").stdout
        for flag in ("--txt", "--overlap", "--name", "--max-age-minutes"):
            self.assertIn(flag, out)

    def test_lint_stops_build_before_engine(self):
        S.write(self.root / "variants/bad/x-resume.tex", S.RISKY_RESUME.replace(r"\end{document}", r"\end{document"))
        res = self.build("bad")
        self.assertEqual(res.returncode, 1)
        self.assertIn("LINT_FAILED", res.stderr)
        self.assertFalse((self.root / "variants/bad/x-resume.pdf").exists())
        self.assertFalse((self.root / "variants/bad/x-resume.md").exists())

    def test_txt_command_with_options(self):
        folder = self.make_variant()
        out = self.root / "body.txt"
        res = self.build("--txt", "variants/acme-docs/pat-example-cover-letter.tex", "--body-only", "--ascii", "-o", str(out))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(out.read_text(encoding="utf-8").startswith("Hello Data Team,"))
        res = self.build("--txt", "acme-docs")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((folder / "pat-example-resume.txt").exists())

    def test_txt_output_flag_guards(self):
        self.make_variant()
        res = self.build("--txt", "acme-docs", "-o", str(self.root / "out.txt"))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("single .tex target", res.stderr)
        res = self.build("--txt", "acme-docs", "-o")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("requires an output file path", res.stderr)

    def test_overlap_command(self):
        folder = self.make_variant()
        S.write(folder / "why-acme.md", S.LETTER_BODY)
        res = self.build("--overlap", "acme-docs")
        self.assertEqual(res.returncode, 0)
        self.assertIn("[WARN] Repeated text", res.stdout)

    @unittest.skipUnless(S.HAVE_LUALATEX and S.HAVE_PDFTOTEXT, "needs lualatex and pdftotext")
    def test_full_lualatex_build(self):
        self.make_variant()
        res = self.build("acme-docs")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("=== Cover Letter Check: pat-example-cover-letter.tex", res.stdout)
        self.assertEqual(res.stdout.count("Tagged PDF (TTS/PDF-UA): YES"), 2)
        for stem in ("pat-example-resume", "pat-example-cover-letter"):
            for ext in (".pdf", ".md", ".txt"):
                self.assertTrue((self.root / "variants/acme-docs" / f"{stem}{ext}").exists(), stem + ext)
        verify = self.py("verify_variant.py", "acme-docs", "--require-pdf", "--max-age-minutes", "15")
        self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)

if __name__ == "__main__":
    unittest.main()
