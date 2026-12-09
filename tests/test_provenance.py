"""check_provenance.py: claims in a variant must trace to the candidate's own sources.

The checker has no built-in vocabulary for any field or country. These fixtures are invented: a
made-up "Blue Badge accreditation" stands in for any credential, and XYZOPS / QRT-9 for any
job-description jargon a model might copy onto a resume.
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

import _support as S
from _support import ScratchRepo
from check_provenance import check_folder, distinctive_tokens, norm, sentences

SOURCE_RESUME = """Pat Example
Senior Data Engineer | Contoso | March 2021 - Present
- Built pipelines used by 45,000 analysts; cut query costs 30%.
Held a Blue Badge accreditation from 2015 to 2019; it has since lapsed.
B.S. in Statistics, State University
Skills: SQL, Airflow, Python
Active member of the local data user group.
"""

JD = """Northwind is hiring a Data Engineer for its XYZOPS platform.
Active Blue Badge accreditation required.
Experience with QRT-9 tooling is a plus.
"""


def variant_tex(summary: str = "Data engineer.", title: str = "Senior Data Engineer", org: str = "Contoso",
                extra_items: str = "", degree: str = "B.S. in Statistics", subtitle: str = "Data Engineer",
                skills: str = "SQL, Airflow") -> str:
    return S.PREAMBLE + rf"""\documentclass{{ats-resume}}
\resumename{{Pat Example}}
\resumesubtitle{{{subtitle}}}
\resumecontact{{pat@example.org}}
\begin{{document}}
\makeheader
\resumesection{{Summary}}
{summary}

\resumesection{{Skills}}
\skillrow{{Tools}}{{{skills}}}

\resumesection{{Experience}}
\resumeentry{{{title}}}{{{org}}}{{March 2021 -- Present}}
\begin{{resumelist}}
  \item Built pipelines used by 45,000 analysts.
  {extra_items}
\end{{resumelist}}

\resumesection{{Education}}
\detailentry{{{degree}}}{{State University}}{{}}
\end{{document}}
"""


def letter_tex(body: str) -> str:
    return S.PREAMBLE + rf"""\documentclass[coverletter]{{ats-resume}}
\resumename{{Pat Example}}
\resumesubtitle{{Data Engineer}}
\resumecontact{{pat@example.org}}
\begin{{document}}
\makeheader
\letterdate{{December 1, 2026}}
\letterrecipient{{Hiring Team\\Northwind}}
\letteropening{{Dear Hiring Team,}}

{body}

\letterclosing{{Sincerely,}}{{Pat Example}}
\end{{document}}
"""


class ProvenanceCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.sources = self.dir / "career"
        self.variant = self.dir / "northwind-data-engineer"
        S.write(self.sources / "pat-resume-2024.txt", SOURCE_RESUME)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, tex: str | None = None, jd: str | None = JD, **files: str):
        S.write(self.variant / "pat-resume.tex", tex or variant_tex())
        if jd is not None:
            S.write(self.variant / "job_description.txt", jd)
        for name, text in files.items():
            S.write(self.variant / name.replace("__", "."), text)
        return check_folder(self.variant, [self.sources])

    @staticmethod
    def of(findings, level: str, doc: str | None = None) -> list:
        return [f for f in findings if f.level == level and (doc is None or f.doc == doc)]


class JobDescriptionEchoTest(ProvenanceCase):
    """A model copies job-description jargon onto the resume as if it were the candidate's experience."""

    def test_acronym_in_skills_fails(self):
        findings, _ = self.check(variant_tex(skills="SQL, Airflow, XYZOPS"))
        fails = self.of(findings, "FAIL")
        self.assertEqual([(f.category, f.claim) for f in fails], [("job-description term", "XYZOPS")])
        self.assertIn("job description", fails[0].detail)

    def test_term_in_prose_section_fails(self):
        findings, _ = self.check(variant_tex(summary="Data engineer; maintained QRT-9 tooling for earlier programs."))
        self.assertIn("job-description term", {f.category for f in self.of(findings, "FAIL")})

    def test_same_term_outside_job_description_only_warns(self):
        findings, _ = self.check(variant_tex(skills="SQL, Airflow, XYZOPS"), jd="Northwind is hiring a Data Engineer.")
        self.assertEqual(self.of(findings, "FAIL"), [])
        self.assertEqual([f.claim for f in self.of(findings, "WARN")], ["XYZOPS"])

    def test_term_in_sources_passes(self):
        S.write(self.sources / "project-notes.md", "Migrated reporting jobs onto XYZOPS in 2023.")
        findings, _ = self.check(variant_tex(skills="SQL, Airflow, XYZOPS"))
        self.assertEqual(self.of(findings, "FAIL") + self.of(findings, "WARN"), [])

    def test_letter_about_the_employer_is_review_not_blocking(self):
        self.check()
        S.write(self.variant / "pat-cover-letter.tex", letter_tex("I would like to help Northwind grow its XYZOPS platform."))
        findings, _ = check_folder(self.variant, [self.sources])
        letter_findings = [f for f in findings if f.doc == "pat-cover-letter.tex"]
        self.assertTrue(letter_findings)
        self.assertEqual({f.level for f in letter_findings}, {"REVIEW"})

    def test_custom_named_cover_letter_uses_documentclass_not_filename(self):
        self.check()
        tex = letter_tex("I would like to help Northwind grow its XYZOPS platform.").replace(
            r"\resumesubtitle{Data Engineer}",
            r"\resumesubtitle{Principal Reliability Architect}",
        )
        S.write(self.variant / "custom-note.tex", tex)
        findings, _ = check_folder(self.variant, [self.sources])
        letter_findings = [f for f in findings if f.doc == "custom-note.tex"]
        self.assertTrue(letter_findings)
        self.assertEqual({f.level for f in letter_findings}, {"REVIEW"})

    def test_letter_claiming_it_as_experience_warns(self):
        self.check()
        S.write(self.variant / "pat-cover-letter.tex", letter_tex("My XYZOPS experience prepared me well."))
        findings, _ = check_folder(self.variant, [self.sources])
        self.assertTrue(self.of(findings, "WARN", "pat-cover-letter.tex"))

    def test_required_phrase_needs_its_qualifier_in_one_source_line(self):
        # The source says the accreditation lapsed; "active" must not be added, even though "active"
        # appears on another source line.
        findings, _ = self.check(variant_tex(summary="Data engineer with active Blue Badge accreditation."))
        fails = self.of(findings, "FAIL")
        self.assertEqual([f.category for f in fails], ["job-description phrase"])
        self.assertIn("active", fails[0].detail)

    def test_truthful_wording_passes(self):
        findings, _ = self.check(variant_tex(summary="Data engineer; held a Blue Badge accreditation (lapsed)."))
        self.assertEqual(self.of(findings, "FAIL") + self.of(findings, "WARN"), [])

    def test_folder_name_and_recipient_are_exempt(self):
        findings, _ = self.check(variant_tex(summary="Data engineer ready to join Northwind."))
        self.assertEqual(self.of(findings, "FAIL") + self.of(findings, "WARN"), [])


class SourceRulesTest(ProvenanceCase):
    def test_supported_variant_passes(self):
        findings, corpus = self.check()
        self.assertEqual(self.of(findings, "FAIL") + self.of(findings, "WARN"), [], findings)
        self.assertEqual(len(corpus.files), 1)

    def test_invented_entries_fail(self):
        findings, _ = self.check(variant_tex(title="Principal Data Engineer", org="Globex", degree="M.S. in Computer Science"))
        self.assertEqual({f.category for f in self.of(findings, "FAIL")}, {"job title", "employer", "credential"})

    def test_soft_claims_warn(self):
        findings, _ = self.check(variant_tex(skills="SQL, Terraform", extra_items=r"\item Grew adoption 300\%."))
        warned = {(f.category, f.claim) for f in self.of(findings, "WARN")}
        self.assertIn(("skill", "Terraform"), warned)
        self.assertIn(("number", "300%"), warned)
        self.assertEqual(self.of(findings, "FAIL"), [])

    def test_generated_files_cannot_vouch_for_a_claim(self):
        S.write(self.sources / "assessment.md", "# Assessment\nStrong Match: XYZOPS platform owner.\nTrue Gap: none")
        S.write(self.sources / "old-variant.tex", "% Tailored variant: acme\n\\documentclass{ats-resume}\nXYZOPS")
        findings, corpus = self.check(variant_tex(skills="SQL, XYZOPS"))
        self.assertEqual([f.claim for f in self.of(findings, "FAIL")], ["XYZOPS"])
        self.assertEqual({p.name for p, _ in corpus.excluded}, {"assessment.md", "old-variant.tex"})

    def test_answer_drafts_are_checked_too(self):
        findings, _ = self.check(why__northwind__md="I ran the QRT-9 rollout for two years.")
        self.assertTrue(self.of(findings, "WARN", "why.northwind.md"))

    def test_confirmed_md_is_listed_not_failed(self):
        findings, _ = self.check(
            variant_tex(skills="SQL, XYZOPS"),
            confirmed__md='2026-12-01, user: "I used XYZOPS daily at my last job; it never made my resume."',
        )
        self.assertEqual([(f.level, f.claim) for f in findings], [("CONFIRMED", "XYZOPS")])

    def test_dates_supported_by_title_or_employer(self):
        findings, _ = self.check()
        self.assertEqual([f for f in findings if f.category == "dates"], [])
        findings, _ = self.check(variant_tex().replace("March 2021", "March 2017"))
        self.assertIn("WARN", [f.level for f in findings if f.category == "dates"])

    def test_non_english_sources_work_the_same(self):
        S.write(self.sources / "lebenslauf.txt", "Datenplattform für Fabrikam aufgebaut, mit Kafka und Flink.")
        findings, _ = self.check(variant_tex(summary="Datenplattform für Fabrikam aufgebaut, mit Kafka und Flink."))
        self.assertEqual(self.of(findings, "FAIL") + self.of(findings, "WARN"), [])
        findings, _ = self.check(variant_tex(summary="Datenplattform für Fabrikam aufgebaut, mit Kafka und Pulsar."))
        self.assertEqual([f.claim.split(":")[0] for f in self.of(findings, "WARN")], ["Pulsar"])

    def test_plus_numbers_and_dotted_degrees_match(self):
        S.write(
            self.sources / "extra.txt",
            "Served 35+ million users worldwide.\nB.S. in Information Security, State University.\n",
        )
        tex = variant_tex(
            summary="Served 35 million users worldwide.",
            degree="BS in Information Security",
        )
        findings, _ = self.check(tex)
        self.assertEqual(self.of(findings, "FAIL") + self.of(findings, "WARN"), [], findings)

    def test_partial_credential_rewording_warns_instead_of_failing(self):
        S.write(self.sources / "edu.txt", "B.S. in Information Security, State University\n")
        for cred in ("Bachelors of Science in Information Security", "B.S. in Infosec"):
            with self.subTest(cred=cred):
                findings, _ = self.check(variant_tex(degree=cred))
                self.assertEqual(self.of(findings, "FAIL"), [], findings)
                self.assertEqual([f.category for f in self.of(findings, "WARN")], ["credential"])
        # Unrelated field ("Computer Science" vs "Statistics" / "Information Security") still fails.
        findings, _ = self.check(variant_tex(degree="B.S. in Computer Science"))
        self.assertEqual([f.category for f in self.of(findings, "FAIL")], ["credential"])


class UserTermsTest(ProvenanceCase):
    """Optional background/provenance-terms.txt: the user's own list of terms that must never be stretched."""

    def test_listed_term_needs_neighbors_in_a_source(self):
        S.write(self.sources / "provenance-terms.txt", "# terms I never want stretched\nblue badge\n")
        findings, _ = self.check(variant_tex(summary="Holds a current blue badge."), jd=None)
        self.assertEqual([f.category for f in self.of(findings, "FAIL")], ["listed term"])
        findings, _ = self.check(variant_tex(summary="Held a Blue Badge accreditation."), jd=None)
        self.assertEqual(self.of(findings, "FAIL"), [])

    def test_toolkit_ships_no_terms(self):
        self.assertEqual(list(S.REPO_ROOT.rglob("provenance-terms.txt")), [])


class SampleTest(unittest.TestCase):
    def test_sample_variant_passes_with_confirmations(self):
        findings, _ = check_folder(S.SAMPLE_DIR, [], S.REPO_ROOT / "resume.tex")
        self.assertEqual([f for f in findings if f.level in ("FAIL", "WARN")], [])
        self.assertTrue([f for f in findings if f.level == "CONFIRMED"])


class AgentDocsOrderTest(unittest.TestCase):
    def test_docs_say_list_files_before_any_check(self):
        for doc in ("AGENTS.md", "skills/tailor-application/SKILL.md"):
            text = (S.REPO_ROOT / doc).read_text(encoding="utf-8")
            first_list = text.index("ingest_background.py --list")
            for check in ("--verify", "--provenance", "check_provenance"):
                if check in text:
                    self.assertLess(first_list, text.index(check), f"{doc}: {check} is mentioned before --list")
            self.assertIn("gitignored", text[: first_list + 400])


class HelperTest(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(norm("R&D: 45,000 users, Größe"), "r and d 45000 users größe")
        self.assertEqual(norm("35+ million users in C++"), "35 million users in c++")
        self.assertEqual(norm("B.S. in Infosec (99.99%)"), "bs in infosec 99.99")

    def test_sentences_keep_abbreviations(self):
        self.assertEqual(sentences("U.S. office. B.S. in Math. Done"), ["U.S. office.", "B.S. in Math.", "Done"])

    def test_distinctive_tokens(self):
        text = "Built XYZOPS jobs. Later used QRT-9 with Contoso tools and Kafka.\nBuilt more jobs with kafka."
        self.assertEqual(distinctive_tokens(text), ["XYZOPS", "QRT-9", "Contoso"])  # sentence starts and kafka/Kafka ignored


class CliAndVerifyTest(ScratchRepo):
    def test_warning_is_advisory_and_cleared_by_confirmed(self):
        folder = self.make_variant()
        tex = folder / "pat-example-resume.tex"
        tex.write_text(tex.read_text(encoding="utf-8").replace("Streaming data engineer", "Engineer who uses Terraform and"), encoding="utf-8")
        for script in ("export_md.py", "export_txt.py"):
            self.py(script, str(tex))

        res = self.py("check_provenance.py", "acme-docs")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[WARN] pat-example-resume.tex: term not found in any source", res.stdout)
        self.assertIn("PASS: no unsupported [FAIL] claims", res.stdout)
        res = self.py("verify_variant.py", "acme-docs")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("[WARN] PROVENANCE WARN: pat-example-resume.tex", res.stdout)
        self.assertIn("Summary: 0 blocking ([FAIL]),", res.stdout)
        self.assertIn("missing from sources: terraform", res.stdout)

        S.write(folder / "confirmed.md", '2026-12-01, Pat: "I use Terraform at work every week."\n')
        res = self.py("verify_variant.py", "acme-docs")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("rest only on confirmed.md", res.stdout)
        self.assertNotIn("PROVENANCE WARN", res.stdout)

    def test_checks_run_first_point_to_the_workflow(self):
        # A weak model ran the provenance check before doing anything else and got a bare "not found".
        for res in (self.py("check_provenance.py", "acme-docs"), self.py("verify_variant.py", "acme-docs"),
                    self.build("--provenance", "acme-docs"), self.build("--verify", "acme-docs")):
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("No variant 'acme-docs' yet", res.stderr)
            self.assertIn("ingest_background.py --list", res.stderr)
            self.assertIn("./build.sh --new acme-docs", res.stderr)
        for flag in ("--provenance", "--verify"):
            res = self.build(flag)
            self.assertIn("run it last", res.stderr)

    def test_gitignored_background_is_found_and_empty_one_explains_next_step(self):
        res = self.py("ingest_background.py", "--list")
        self.assertEqual(res.returncode, 1)
        self.assertIn("ask the user where their career files are", res.stderr)
        self.assertIn("only if they have no files", res.stderr)
        # Files that file-search tools hide (background/* is gitignored) are still listed.
        S.write(self.root / "background" / "README.md", "# Career Background Folder\n")
        S.write(self.root / "background" / "robin-resume-2024.txt", "Robin Doe\nAnalyst | Fabrikam | 2020 - Present\n")
        res = self.py("ingest_background.py", "--list")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("robin-resume-2024.txt", res.stdout)
        self.assertNotIn("README.md", res.stdout)

    def test_sources_outside_the_repo(self):
        folder = self.make_variant()
        tex = folder / "pat-example-resume.tex"
        tex.write_text(tex.read_text(encoding="utf-8").replace("Old Co", "Globex"), encoding="utf-8")
        for script in ("export_md.py", "export_txt.py"):
            self.py(script, str(tex))
        self.assertEqual(self.build("--provenance", "acme-docs").returncode, 1)
        career = S.write(self.root.parent / f"{self.root.name}-career" / "notes.txt", "Worked at Globex in 2005.")
        try:
            res = self.py("verify_variant.py", "acme-docs", "--sources", str(career.parent))
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            S.write(folder / "sources.txt", f"# career folder\n{career.parent}\n")
            self.assertEqual(self.build("--provenance", "acme-docs").returncode, 0)
        finally:
            career.unlink()
            career.parent.rmdir()

    def test_symlinked_background_and_probe_flag(self):
        folder = self.make_variant()
        external = self.root.parent / f"{self.root.name}-symlink-career"
        try:
            S.write(external / "notes.txt", "Built fio benchmarking suite.\nConfigured I/O tracing.\n")
            bg = self.root / "background"
            bg.mkdir()
            (bg / "background").symlink_to(external, target_is_directory=True)

            ok = self.py("check_provenance.py", "acme-docs", "--probe", "fio benchmarking")
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("[PASS] 'fio benchmarking'", ok.stdout)

            split = self.py("check_provenance.py", "acme-docs", "--probe", "fio tracing")
            self.assertEqual(split.returncode, 0, split.stdout)  # adjacent lines in 3-line window

            far = self.py("check_provenance.py", "acme-docs", "--probe", "fio observability")
            self.assertEqual(far.returncode, 1, far.stdout)
            self.assertIn("missing from sources: observability", far.stdout)
        finally:
            shutil.rmtree(external, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
