"""check_letter.py, check_overlap.py, and ingest_background.py --list tagging."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _support as S
from check_letter import check_letter, letter_body
from check_overlap import collect_documents, find_overlaps
from ingest_background import date_hint, generated_reason, iter_sources, sensitive_reasons


class LetterCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def warnings_for(self, tex: str) -> list[str]:
        return check_letter(S.write(self.dir / "letter.tex", tex))

    def test_flags_short_dashes_cliches_and_today(self):
        joined = "\n".join(self.warnings_for(S.COVER_LETTER))
        self.assertIn("words (target 300-450", joined)
        self.assertIn("4 em dashes", joined)
        self.assertIn("'thrilled'", joined)
        self.assertIn("'passionate'", joined)
        self.assertIn("\\today", joined)

    def test_body_excludes_letterhead_and_signoff(self):
        body = letter_body(S.COVER_LETTER)
        for header_text in ("Pat Example", "pat@example.org", "Example Corp", "Sincerely"):
            self.assertNotIn(header_text, body)
        self.assertIn("streaming pipelines", body)

    def test_clean_letter_passes(self):
        words = " ".join(["Concrete sentence about shipped docs work."] * 60)  # 360 words
        tex = (
            S.COVER_LETTER.replace(r"\letterdate{\today}", r"\letterdate{December 8, 2026}")
            .split(r"\letteropening")[0]
            + r"\letteropening{Hello,}" + "\n\n" + words + "\n\n" + r"\letterclosing{Thanks,}{Pat}" + "\n\\end{document}\n"
        )
        self.assertEqual(self.warnings_for(tex), [])

    def test_commented_today_is_ignored(self):
        tex = S.COVER_LETTER.replace(r"\letterdate{\today}", "% \\letterdate{\\today}\n\\letterdate{May 1, 2026}")
        self.assertFalse(any("\\today" in w for w in self.warnings_for(tex)))

    def test_cli_skips_resumes(self):
        res = S.script("check_letter.py", str(S.SAMPLE_RESUME))
        self.assertEqual(res.returncode, 0)
        self.assertIn("Skipping", res.stdout)


class OverlapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        S.write(self.dir / "pat-cover-letter.tex", S.COVER_LETTER)
        S.write(self.dir / "pat-resume.tex", S.RISKY_RESUME)

    def tearDown(self):
        self.tmp.cleanup()

    def test_letter_and_answer_draft_share_opening(self):
        # A cover letter and an answer draft that open with the same sentence.
        S.write(self.dir / "why-example.md", f"# Why Example?\n\n{S.LETTER_BODY} Also, **docs** matter.\n")
        findings = find_overlaps(self.dir)
        self.assertTrue(any("pat-cover-letter.tex <-> why-example.md" in f and "moved to denver" in f for f in findings), findings)

    def test_header_and_skipped_files_do_not_count(self):
        # Same name/contact in both .tex headers, and a JD that quotes the letter: no findings.
        S.write(self.dir / "job_description.txt", S.LETTER_BODY)
        S.write(self.dir / "assessment.md", S.LETTER_BODY)
        self.assertEqual(find_overlaps(self.dir), [])

    def test_exports_of_tex_are_not_separate_documents(self):
        S.write(self.dir / "pat-cover-letter.txt", S.LETTER_BODY)
        S.write(self.dir / "pat-cover-letter-body.txt", S.LETTER_BODY)
        self.assertEqual(set(collect_documents(self.dir)), {"pat-cover-letter.tex", "pat-resume.tex"})

    def test_matches_do_not_cross_lines(self):
        S.write(self.dir / "a.txt", "one two three four five six\nseven eight nine ten eleven twelve\n")
        S.write(self.dir / "b.txt", "zero four five six seven eight nine ten eleven\n")
        self.assertFalse(any("a.txt <-> b.txt" in f for f in find_overlaps(self.dir)))


class IngestTagsTest(unittest.TestCase):
    def test_date_hint_sources(self):
        p = Path("x")
        self.assertEqual(date_hint(Path("Resume_20240629.pdf"), "")[1], "2024-06-29 (filename)")
        self.assertEqual(date_hint(Path("review-2023-07.md"), "")[1], "2023-07 (filename)")
        self.assertEqual(date_hint(Path("2023 Assessment.docx"), "")[1], "2023 (filename)")
        self.assertEqual(date_hint(p, "Updated June 29, 2024\nstuff")[1], "2024-06-29 (text)")
        self.assertEqual(date_hint(p, "Engineer 2015 - 2019\nAnalyst 2012")[1], "~2019 (latest year in text)")
        self.assertIsNone(date_hint(p, "no dates here"))
        self.assertIsNone(date_hint(Path("notes-3000.md"), ""))

    def test_generated_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            self.assertEqual(generated_reason(d / "assessment.md", "# Assessment\nStrong Match"), "toolkit header")
            self.assertEqual(generated_reason(d / "x.tex", "% Tailored variant: acme\n\\documentclass{ats-resume}"), "toolkit header")
            S.write(d / "jane-resume.tex", "% Tailored variant: acme\n")
            self.assertEqual(generated_reason(d / "jane-resume.pdf", "plain pdf text"), "export of jane-resume.tex")
            self.assertEqual(generated_reason(d / "acme-dossier.md", "notes"), "filename?")
            self.assertIsNone(generated_reason(d / "resume-2019.pdf", "Jane Doe resume"))

    def test_sensitive_detection(self):
        self.assertIn("text:base salary", sensitive_reasons(Path("acme.txt"), "Your base salary will be"))
        self.assertTrue(any(r.startswith("name:") for r in sensitive_reasons(Path("2023_perf_review.pdf"), "")))
        self.assertTrue(sensitive_reasons(Path("W-2 2022.pdf"), ""))
        self.assertTrue(sensitive_reasons(Path("SF86.pdf"), ""))
        self.assertEqual(sensitive_reasons(Path("resume.pdf"), "Built streaming pipelines"), [])

    def test_list_output_sorted_by_document_date_with_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            S.write(d / "old" / "resume-2015.txt", "Engineer 2012 - 2015")
            S.write(d / "Resume_20240629.txt", "Engineer")
            S.write(d / "assessment.md", "# Assessment\nStrong Match ... True Gap")
            S.write(d / "offer.txt", "We are pleased to offer you a base salary")
            res = S.script("ingest_background.py", "--list", str(d))
            self.assertEqual(res.returncode, 0, res.stderr)
            rows = [line for line in res.stdout.splitlines() if not line.startswith("#")]
            dated = [r for r in rows if "(filename)" in r]
            self.assertIn("Resume_20240629.txt", dated[0])  # newest document first, despite equal mtimes
            self.assertIn("resume-2015.txt", dated[1])
            self.assertIn("[GENERATED: toolkit header]", next(r for r in rows if "assessment.md" in r))
            self.assertIn("[SENSITIVE?", next(r for r in rows if "offer.txt" in r))

    def test_dump_mode_marks_generated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            S.write(Path(tmp) / "assessment.md", "# Assessment\nled the migration")
            res = S.script("ingest_background.py", tmp)
            self.assertIn("[GENERATED: toolkit header; re-confirm its claims with the user]", res.stdout)

    def test_follows_symlinked_subdirectories_and_skips_cycles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "external_career"
            bg = root / "background"
            bg.mkdir()
            S.write(real / "career.txt", "Built Kubernetes platforms.")
            (bg / "nested").symlink_to(real, target_is_directory=True)
            (real / "loop").symlink_to(bg, target_is_directory=True)

            found = iter_sources([bg])
            self.assertEqual([p.name for p in found], ["career.txt"])
            res = S.script("ingest_background.py", "--list", str(bg))
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("career.txt", res.stdout)


if __name__ == "__main__":
    unittest.main()
