LATEX ?= lualatex
LATEX_FLAGS = -interaction=nonstopmode -halt-on-error
PYTHON ?= python3

.PHONY: all resume markdown check clean

all: resume markdown check

resume: resume.pdf resume.md

markdown: resume.md

resume.pdf: resume.tex ats-resume.cls
	$(LATEX) $(LATEX_FLAGS) resume.tex
	$(LATEX) $(LATEX_FLAGS) resume.tex

%.md: %.tex scripts/export_md.py
	$(PYTHON) scripts/export_md.py $<

check: resume.pdf
	$(PYTHON) scripts/check_ats.py resume.pdf

clean:
	rm -f *.aux *.log *.out *.toc *.fls *.fdb_latexmk *.pdf *.md
