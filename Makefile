LATEX ?= lualatex
LATEX_FLAGS = -interaction=nonstopmode -halt-on-error
PYTHON ?= python3
TEXINPUTS_ENV = TEXINPUTS="$(CURDIR):$${TEXINPUTS:-}"

VARIANT_TEX := $(wildcard variants/*.tex variants/*/*.tex)
VARIANT_PDF := $(VARIANT_TEX:.tex=.pdf)
VARIANT_MD  := $(VARIANT_TEX:.tex=.md)
VARIANT_TXT := $(VARIANT_TEX:.tex=.txt)

.PHONY: all resume variants markdown text check test new cover-letter clean

all: resume markdown text check

resume: resume.pdf resume.md resume.txt

variants: $(VARIANT_PDF) $(VARIANT_MD) $(VARIANT_TXT)
ifeq ($(strip $(VARIANT_TEX)),)
	@echo "No variants found in variants/. Create one with: make new NAME=company-role"
endif

markdown: resume.md $(VARIANT_MD)

text: resume.txt $(VARIANT_TXT)

resume.pdf: resume.tex ats-resume.cls
	$(LATEX) $(LATEX_FLAGS) resume.tex
	$(LATEX) $(LATEX_FLAGS) resume.tex

variants/%.pdf: variants/%.tex ats-resume.cls
	$(TEXINPUTS_ENV) $(LATEX) $(LATEX_FLAGS) -output-directory="$(dir $@)" $<
	$(TEXINPUTS_ENV) $(LATEX) $(LATEX_FLAGS) -output-directory="$(dir $@)" $<
	$(PYTHON) scripts/check_ats.py $@

%.md: %.tex scripts/export_md.py
	$(PYTHON) scripts/export_md.py $<

%.txt: %.tex scripts/export_txt.py scripts/export_md.py
	$(PYTHON) scripts/export_txt.py $<

check: resume.pdf
	$(PYTHON) scripts/check_ats.py resume.pdf

# Unit + integration tests (stdlib unittest; PDF tests skip if lualatex/typst/pdftotext are missing).
test:
	$(PYTHON) -m unittest discover -s tests -v

new:
	@test -n "$(NAME)" || (echo "Usage: make new NAME=company-role" >&2; exit 1)
	$(PYTHON) scripts/new_variant.py "$(NAME)" $(if $(CANDIDATE),--name "$(CANDIDATE)")

cover-letter:
	@test -n "$(NAME)" || (echo "Usage: make cover-letter NAME=company-role" >&2; exit 1)
	$(PYTHON) scripts/new_cover_letter.py "$(NAME)" $(if $(CANDIDATE),--name "$(CANDIDATE)")

clean:
	rm -f *.aux *.log *.out *.toc *.fls *.fdb_latexmk *.synctex.gz resume.pdf resume.md resume.txt
	rm -f variants/*.aux variants/*.log variants/*.out variants/*.toc variants/*.fls variants/*.fdb_latexmk variants/*.synctex.gz
	rm -f variants/*/*.aux variants/*/*.log variants/*/*.out variants/*/*.toc variants/*/*.fls variants/*/*.fdb_latexmk variants/*/*.synctex.gz
