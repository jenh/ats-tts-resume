%% ats-resume.cls
%% Single-column, ATS-parseable and TTS/PDF-UA accessible LaTeX resume class.
%%
%% Design principles:
%%   1. Single-column linear reading order (no tabular*, no multicol).
%%   2. Zero private-use icon fonts (FontAwesome PUA glyphs break ATS & TTS).
%%   3. No mid-word line-break hyphenation (preserves keyword matching & speech).
%%   4. Common ligatures (fi, fl, ffi, ffl) disabled so PDF text stays pure ASCII.
%%   5. No running headers/footers injected mid-stream across pages.
%%   6. Native PDF/UA-2 tagging when compiled with LuaLaTeX (TeX Live 2025+).

\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{ats-resume}[2026/12/04 v1.0 ATS and TTS friendly resume class]

\DeclareOption*{\PassOptionsToClass{\CurrentOption}{article}}
\ProcessOptions\relax
\LoadClass[10pt,letterpaper]{article}

\RequirePackage{iftex}
\RequirePackage[top=0.5in,bottom=0.5in,left=0.6in,right=0.6in]{geometry}
\RequirePackage[none]{hyphenat}
\RequirePackage{xcolor}
\RequirePackage{titlesec}
\RequirePackage[hidelinks,unicode]{hyperref}

% Avoid tagpdf luamml warning when math packages are not used.
\ifdefined\tagpdfsetup
  \tagpdfsetup{math/mathml/luamml/load=false}
\fi

% Fonts & ligature suppression for clean text extraction across all engines.
\ifLuaTeX
  \RequirePackage{fontspec}
  \RequirePackage[default,opentype]{sourcesans}
  \defaultfontfeatures{Ligatures={NoCommon,NoRare}}
\else\ifXeTeX
  \RequirePackage{fontspec}
  \RequirePackage[default,opentype]{sourcesans}
  \defaultfontfeatures{Ligatures={NoCommon,NoRare}}
\else
  \RequirePackage{cmap}
  \RequirePackage[T1]{fontenc}
  \RequirePackage[utf8]{inputenc}
  \RequirePackage[default]{sourcesans}
  \RequirePackage{microtype}
  \DisableLigatures[f]{encoding=*,family=*}
\fi\fi

% Palette (high-contrast, print-safe, screen-reader neutral).
\definecolor{resaccent}{HTML}{0F3D6E}
\definecolor{restext}{HTML}{1F2933}
\definecolor{resmuted}{HTML}{4A5568}
\definecolor{resrule}{HTML}{CBD5E1}

\color{restext}
\pagestyle{empty}
\raggedright
\setlength{\parindent}{0pt}
\setlength{\parskip}{3pt}
\emergencystretch=2em

% Tight, readable list spacing compatible with TeX Live 2026 latex-lab tagging.
\AtBeginDocument{%
  \setlength{\leftmargini}{1.2em}%
}
\newenvironment{resumelist}{%
  \begin{itemize}%
    \setlength{\itemsep}{2pt}%
    \setlength{\parskip}{0pt}%
    \setlength{\parsep}{0pt}%
    \setlength{\topsep}{2pt}%
    \setlength{\partopsep}{0pt}%
}{%
  \end{itemize}%
}

% Section headings: standard \section* so PDF tagging emits proper <H2> tags.
\titleformat{\section}
  {\fontsize{11.5}{14}\selectfont\bfseries\color{resaccent}\filright}
  {}
  {0em}
  {\MakeUppercase}
  [\vspace{1.5pt}{\color{resrule}\hrule height 0.6pt}]
\titlespacing*{\section}{0pt}{8pt}{4pt}

\newcommand{\resumesection}[1]{\section*{#1}}

% Header fields.
\newcommand{\@resumename}{}
\newcommand{\@resumesubtitle}{}
\newcommand{\@resumecontact}{}

\newcommand{\resumename}[1]{%
  \renewcommand{\@resumename}{#1}%
  \hypersetup{pdftitle={#1 - Resume},pdfauthor={#1}}%
}
\newcommand{\resumesubtitle}[1]{\renewcommand{\@resumesubtitle}{#1}}
\newcommand{\resumecontact}[1]{\renewcommand{\@resumecontact}{#1}}

\newcommand{\resumesep}{\ \textbar{}\ }

\newcommand{\makeheader}{%
  {\fontsize{20}{24}\selectfont\bfseries\color{resaccent}\@resumename}\par
  \ifx\@resumesubtitle\@empty\else
    \vspace{1pt}%
    {\fontsize{10.5}{13}\selectfont\bfseries\color{resmuted}\@resumesubtitle}\par
  \fi
  \ifx\@resumecontact\@empty\else
    \vspace{2pt}%
    {\fontsize{9.5}{12}\selectfont\color{resmuted}\@resumecontact}\par
  \fi
  \vspace{4pt}%
}

% Experience entries in strict linear reading order (never split into columns).
% Usage: \resumeentry{Role Title}{Company / Organization}{Date Range}
\newcommand{\resumeentry}[3]{%
  \vspace{4pt}%
  {\bfseries #1} --- #2 \resumesep {\color{resmuted}#3}\par
}

% Multi-role company header + sub-roles (useful when promoted within one company).
% Usage: \resumecompany{Company Name}{Overall Dates} followed by \resumerole{Role}{Dates}
\newcommand{\resumecompany}[2]{%
  \vspace{5pt}%
  {\fontsize{10.5}{13}\selectfont\bfseries\color{resaccent}#1} \resumesep {\color{resmuted}#2}\par
}

\newcommand{\resumerole}[2]{%
  \vspace{3pt}%
  {\bfseries #1} \resumesep {\color{resmuted}#2}\par
}

% Skills row: clean linear "Category: items" (no tables).
\newcommand{\skillrow}[2]{%
  {\bfseries #1:} #2\par
}

% Publication / Project / Education entry without tables.
% Usage: \detailentry{Title}{Subtitle or Publisher}{Optional Date (pass empty {} to omit)}
\newcommand{\detailentry}[3]{%
  \vspace{2pt}%
  {\bfseries #1}%
  \if\relax\detokenize{#2}\relax\else\ --- #2\fi
  \if\relax\detokenize{#3}\relax\else \resumesep {\color{resmuted}#3}\fi
  \par
}

\endinput
