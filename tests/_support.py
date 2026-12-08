"""Shared helpers for the test suite: import paths, fixtures, and tool detection.

Run the suite from the repo root with `make test` or `python3 -m unittest discover -s tests`.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"
SAMPLE_DIR = REPO_ROOT / "variants" / "sample-sre-platform"
SAMPLE_RESUME = SAMPLE_DIR / "jane-filetrader-resume.tex"
SAMPLE_LETTER = SAMPLE_DIR / "jane-filetrader-cover-letter.tex"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

# build.sh adds these to PATH too; mirror it so tool detection matches what the build sees.
_EXTRA_BINS = ("/Library/TeX/texbin", "/opt/homebrew/bin", "/usr/local/bin")
TOOL_PATH = os.pathsep.join([os.environ.get("PATH", ""), *_EXTRA_BINS])


def have(tool: str) -> bool:
    return shutil.which(tool, path=TOOL_PATH) is not None


HAVE_PDFTOTEXT = have("pdftotext")
HAVE_LUALATEX = have("lualatex")
HAVE_TYPST = have("typst")


def run(cmd: list[str], cwd: Path = REPO_ROOT, **kwargs) -> subprocess.CompletedProcess[str]:
    """Run a command with the build PATH, capturing text output."""
    env = dict(os.environ, PATH=TOOL_PATH)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, **kwargs)


def script(name: str, *args: str, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return run([sys.executable, str(SCRIPTS / name), *args], cwd=cwd)


PREAMBLE = r"""% !TEX program = lualatex
\ifdefined\directlua
  \DocumentMetadata{tagging=on, pdfstandard=ua-2, lang=en-US}
\fi
"""

# A resume that exercises every field-parsing risk check_ats.py warns about.
RISKY_RESUME = PREAMBLE + r"""\documentclass{ats-resume}
\resumename{Pat Example}
\resumesubtitle{Data Engineer \& Analytics Lead}
\resumecontact{%
  \href{mailto:pat@example.org}{pat@example.org}\resumesep
  \href{https://github.com/patexample}{github.com/patexample}\resumesep
  Portland, OR%
}
\begin{document}
\makeheader
\resumesection{Summary}
Engineer with 15 years of experience. See \href{https://github.com/patexample/portfolio}{my portfolio}.

\resumesection{Experience}
\resumecompany{Contoso, Inc \& Fabrikam, LLC}{March 2021 -- Present}
\resumerole{Senior Data Engineer (promoted 2023)}{March 2021 -- Present}
\begin{resumelist}
  \item Built \textbf{ETL} jobs (see \href{https://github.com/patexample/etl}{the ETL repo}).
\end{resumelist}
\resumerole{Data Engineer}{June 2019 -- March 2021}
\begin{resumelist}
  \item Rebuilt the \textit{data catalog}.
\end{resumelist}
\resumeentry{Principal Data Platform Engineer and Analytics Infrastructure Strategist for Partner APIs}{Some Very Long Company Name Incorporated Worldwide}{October 2009 -- November 2020}
\begin{resumelist}
  \item Shipped the metrics warehouse.
\end{resumelist}
\resumeentry{Engineer}{Old Co}{June 2001 -- May 2008}

\resumesection{Education}
\detailentry{B.S. in Statistics}{State University}{}
\end{document}
"""

LETTER_BODY = (
    "I moved to Denver last spring and have followed this team's work on streaming pipelines "
    "since your public conference talk."
)

COVER_LETTER = PREAMBLE + r"""\documentclass[coverletter]{ats-resume}
\resumename{Pat Example}
\resumesubtitle{Data Engineer}
\resumecontact{\href{mailto:pat@example.org}{pat@example.org}\resumesep Portland, OR}
\begin{document}
\makeheader
\letterdate{\today}
\letterrecipient{Data Team\\Example Corp}
\letteropening{Hello Data Team,}

""" + LETTER_BODY + r""" I am thrilled and passionate --- truly --- about data --- and more --- and more.

\letterclosing{Sincerely,}{Pat Example}
\end{document}
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def set_mtime(path: Path, epoch: float) -> None:
    os.utime(path, (epoch, epoch))


def typst_version() -> tuple[int, int]:
    """(major, minor) of the installed typst, or (0, 0)."""
    if not HAVE_TYPST:
        return (0, 0)
    m = re.search(r"(\d+)\.(\d+)", run(["typst", "--version"]).stdout)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def source_sans_dirs() -> list[str]:
    """Font folders build.sh searches for Source Sans 3 (repo fonts/ plus TeX Live)."""
    dirs = [REPO_ROOT / "fonts", *Path("/usr/local/texlive").glob("*/texmf-dist/fonts/opentype/adobe/sourcesans")]
    dirs += list(Path("/usr/share").glob("texmf*/fonts/opentype/adobe/sourcesans"))
    dirs.append(Path("/usr/share/fonts/opentype/sourcesans"))
    return [str(d) for d in dirs if d.is_dir()]


def typst_has_source_sans() -> bool:
    if not HAVE_TYPST:
        return False
    args = [a for d in source_sans_dirs() for a in ("--font-path", d)]
    return "Source Sans 3" in run(["typst", "fonts", *args]).stdout.splitlines()


class ScratchRepo(unittest.TestCase):
    """A throwaway copy of the toolkit (scripts, build.sh, class, base resume) per test.

    Scripts locate the repo from their own path, so this keeps tests out of the real variants/.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("build.sh", "ats-resume.cls", "resume.tex"):
            shutil.copy2(REPO_ROOT / name, self.root / name)
        (self.root / "variants").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, *args: str, env: dict[str, str] | None = None, timeout: int = 300):
        extra = {"env": dict(os.environ, PATH=TOOL_PATH, **(env or {}))}
        return subprocess.run(
            ["bash", str(self.root / "build.sh"), *args],
            cwd=self.root, capture_output=True, text=True, timeout=timeout, **extra,
        )

    def py(self, name: str, *args: str):
        """Run a script from the scratch repo's own scripts/ copy."""
        return run([sys.executable, str(self.root / "scripts" / name), *args], cwd=self.root)

    def make_variant(self, slug: str = "acme-docs") -> Path:
        """A tailored variant with real (non-placeholder) content and fresh exports.

        The fixture also becomes the scratch repo's base resume, so provenance has a real source.
        """
        write(self.root / "resume.local.tex", RISKY_RESUME)
        folder = self.root / "variants" / slug
        tailored = RISKY_RESUME.replace("Engineer with 15 years", "Streaming data engineer with 15 years")
        write(folder / "pat-example-resume.tex", tailored)
        write(folder / "pat-example-cover-letter.tex", COVER_LETTER)
        for tex in folder.glob("*.tex"):
            assert self.py("export_md.py", str(tex)).returncode == 0
            assert self.py("export_txt.py", str(tex)).returncode == 0
        return folder
