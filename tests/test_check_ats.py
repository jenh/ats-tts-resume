"""check_ats.py: date window, field-parsing heuristics, keywords, and real-PDF integration."""

from __future__ import annotations

import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

import _support as S
from check_ats import DATE_RANGE_RE, check_resume, field_warnings, keyword_terms, parse_entries


def entry(kind="entry", title="Engineer", org="Acme", dates="June 2018 – May 2020"):
    return {"kind": kind, "title": title, "org": org, "dates": dates}


class DateRangeTest(unittest.TestCase):
    def test_formats(self):
        cases = {
            "March 2022 – Present": ("2022", None, "Present"),
            "2019 - 2021": ("2019", "2021", None),
            "Jan. 2020 to Dec 2023": ("2020", "2023", None),
            "Summer 2018 — Fall 2019": ("2018", "2019", None),
            "Sept 2015 – current": ("2015", None, "current"),
        }
        for text, (start, end, present) in cases.items():
            with self.subTest(text=text):
                m = DATE_RANGE_RE.search(text)
                self.assertIsNotNone(m)
                self.assertEqual((m.group("start"), m.group("end"), m.group("present")), (start, end, present))

    def test_not_a_range(self):
        self.assertIsNone(DATE_RANGE_RE.search("Promoted in 2023 for excellent work"))


class DateWindowTest(unittest.TestCase):
    def window_warnings(self, entries, year=2026):
        return [w for w in field_warnings(entries, "", year) if "ended more than" in w]

    def test_long_role_that_ended_recently_is_not_flagged(self):
        # Regression: a long role that ended recently used to warn because its start year was old.
        self.assertEqual(self.window_warnings([entry(dates="October 2009 – November 2020")]), [])

    def test_role_that_ended_before_window_is_flagged_by_name(self):
        warnings = self.window_warnings([entry(title="Engineer", org="Old Co", dates="June 2001 – May 2008")])
        self.assertEqual(len(warnings), 1)
        self.assertIn("Engineer | Old Co (June 2001 – May 2008)", warnings[0])

    def test_present_never_flagged(self):
        self.assertEqual(self.window_warnings([entry(dates="May 1995 – Present")]), [])

    def test_cutoff_boundary(self):
        self.assertEqual(self.window_warnings([entry(dates="2005 – 2011")], year=2026), [])
        self.assertEqual(len(self.window_warnings([entry(dates="2005 – 2010")], year=2026)), 1)

    def test_default_year_is_today(self):
        # No hard-coded year: the window is measured from today.
        if not S.HAVE_PDFTOTEXT:
            self.skipTest("pdftotext not installed")
        out = io.StringIO()
        with redirect_stdout(out):
            check_resume(S.SAMPLE_RESUME.with_suffix(".pdf"))
        self.assertNotIn("ended more than", out.getvalue())
        self.assertIsInstance(date.today().year, int)


class FieldWarningTest(unittest.TestCase):
    def test_year_in_title(self):
        w = field_warnings([entry(kind="role", title="Senior Data Engineer (promoted 2023)")], "", 2026)
        self.assertTrue(any("Year inside a title" in x for x in w), w)

    def test_year_in_company_header_is_not_a_title(self):
        w = field_warnings([entry(kind="company", title="", org="Acme 2000")], "", 2026)
        self.assertFalse(any("Year inside a title" in x for x in w))

    def test_comma_and_two_orgs(self):
        w = field_warnings([entry(kind="company", title="", org="Contoso, Inc & Fabrikam, LLC")], "", 2026)
        self.assertTrue(any("truncate it to 'Contoso'" in x for x in w), w)
        self.assertTrue(any("two organizations" in x for x in w), w)

    def test_single_org_with_ampersand_is_fine(self):
        self.assertEqual(field_warnings([entry(org="Ernst & Young")], "", 2026), [])
        self.assertEqual(field_warnings([entry(org="Procter and Gamble")], "", 2026), [])

    def test_wrapped_entry_line(self):
        e = entry(title="Principal Engineer", org="Big Company", dates="October 2009 – November 2020")
        one_line = "Principal Engineer — Big Company | October 2009 – November 2020\n"
        wrapped = "Principal Engineer — Big\nCompany | October 2009 – November 2020\n"
        self.assertFalse(any("wraps" in x for x in field_warnings([e], one_line, 2026)))
        self.assertTrue(any("wraps" in x for x in field_warnings([e], wrapped, 2026)))

    def test_wrapped_date_range_without_tex(self):
        # The end of a date range pushed onto the next line.
        text = "Data Analyst | March 2019\n– June 2023\n"
        self.assertTrue(any("Date range wrapped" in x for x in field_warnings([], text, 2026)))


class ParseEntriesTest(unittest.TestCase):
    def test_from_tex_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            tex = S.write(Path(tmp) / "r.tex", S.RISKY_RESUME)
            entries, source = parse_entries(tex, "")
        self.assertEqual(source, "tex")
        roles = [e for e in entries if e["kind"] == "role"]
        self.assertEqual([r["org"] for r in roles], ["Contoso, Inc & Fabrikam, LLC"] * 2)
        self.assertEqual(roles[0]["title"], "Senior Data Engineer (promoted 2023)")

    def test_pdf_text_fallback(self):
        text = "Software Engineer — Northstar Labs | June 2018 – February 2022\nSome bullet\n"
        entries, source = parse_entries(None, text)
        self.assertEqual(source, "pdf")
        self.assertEqual((entries[0]["title"], entries[0]["org"]), ("Software Engineer", "Northstar Labs"))


class KeywordTest(unittest.TestCase):
    JD = (
        "Senior Site Reliability Engineer. You will own Kubernetes reliability, incident response, and observability.\n"
        "Requirements: Kubernetes; Terraform; incident response leadership; SLO design; capacity planning.\n"
        "Nice to have: capacity planning at scale, SLO design reviews."
    )

    def test_repeated_phrases_rank_first_and_never_span_punctuation(self):
        terms = keyword_terms(self.JD, 30)
        self.assertEqual(set(terms[:3]), {"capacity planning", "incident response", "slo design"})
        for bad in ("kubernetes terraform", "platform requirements", "nice"):
            self.assertNotIn(bad, terms)
        self.assertIn("kubernetes", terms)


@unittest.skipUnless(S.HAVE_LUALATEX and S.HAVE_PDFTOTEXT, "needs lualatex and pdftotext")
class RealPdfTest(unittest.TestCase):
    """Compile the risky fixture with build.sh and check the advisories a user would see."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.tex = S.write(cls.tmp / "pat-example-resume.tex", S.RISKY_RESUME)
        cls.build = S.run(["bash", str(S.REPO_ROOT / "build.sh"), str(cls.tex)], timeout=300)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_build_outputs(self):
        self.assertEqual(self.build.returncode, 0, self.build.stdout + self.build.stderr)
        for ext in (".pdf", ".md", ".txt"):
            self.assertTrue(self.tex.with_suffix(ext).exists(), ext)
        self.assertIn("Tagged PDF (TTS/PDF-UA): YES", self.build.stdout)
        self.assertIn("PASS", self.build.stdout)

    def test_advisories(self):
        out = self.build.stdout
        self.assertIn("Year inside a title", out)
        self.assertIn("truncate it to 'Contoso'", out)
        self.assertIn("Entry line wraps across lines ('Principal Data Platform Engineer", out)
        self.assertIn("Engineer | Old Co (June 2001 – May 2008)", out)
        self.assertNotIn("(October 2009 – November 2020) -", out)

    def test_fields_flag(self):
        res = S.script("check_ats.py", str(self.tex.with_suffix(".pdf")), "--fields")
        self.assertIn("Parsed fields (structure from pat-example-resume.tex)", res.stdout)
        self.assertIn("title: Data Engineer | org: Contoso, Inc & Fabrikam, LLC | start: 2019 | end: 2021", res.stdout)

    def test_keywords_flag(self):
        jd = S.write(self.tmp / "job_description.txt", "ETL jobs and data catalog. ETL jobs, data catalog, Kubernetes.")
        res = S.script("check_ats.py", str(self.tex.with_suffix(".pdf")), "--keywords", str(jd))
        self.assertRegex(res.stdout, r"Present: .*etl jobs")
        self.assertRegex(res.stdout, r"Missing: .*kubernetes")

    def test_cover_letter_skips_resume_field_checks(self):
        res = S.script("check_ats.py", str(S.SAMPLE_LETTER.with_suffix(".pdf")))
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertNotIn("ended more than", res.stdout)


if __name__ == "__main__":
    unittest.main()
