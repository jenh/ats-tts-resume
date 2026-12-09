#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${ROOT_DIR}"

IS_WINDOWS_BASH=0
case "$(uname -s 2>/dev/null || true)" in
  MINGW*|MSYS*|CYGWIN*) IS_WINDOWS_BASH=1 ;;
esac

# Ensure common TeX Live, MiKTeX, Homebrew, and user binary paths are on PATH in minimal agent shells.
extra_bins=(
  /Library/TeX/texbin
  /opt/homebrew/bin
  /usr/local/bin
  /home/linuxbrew/.linuxbrew/bin
  "${HOME}/.local/bin"
)
shopt -s nullglob
for tex_bin in /usr/local/texlive/*/bin/* "${HOME}"/texlive/*/bin/*; do
  extra_bins+=("${tex_bin}")
done
if [[ "${IS_WINDOWS_BASH}" -eq 1 ]]; then
  for win_bin in /c/texlive/*/bin/windows /c/texlive/*/bin/win32 "/c/Program Files/MiKTeX/miktex/bin/x64"; do
    extra_bins+=("${win_bin}")
  done
  if [[ -n "${LOCALAPPDATA:-}" ]] && command -v cygpath >/dev/null 2>&1; then
    extra_bins+=("$(cygpath -u "${LOCALAPPDATA}")/Programs/MiKTeX/miktex/bin/x64")
  fi
fi
shopt -u nullglob

for extra_bin in "${extra_bins[@]}"; do
  if [[ -d "${extra_bin}" && ":${PATH}:" != *":${extra_bin}:"* ]]; then
    PATH="${PATH}:${extra_bin}"
  fi
done
export PATH

if [[ -z "${PYTHON:-}" ]]; then
  if command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
  elif command -v python >/dev/null 2>&1; then
    PYTHON="python"
  else
    echo "ERROR: Python 3 not found on PATH." >&2
    exit 1
  fi
fi

# Inside sandboxed environments, TeX Live's default TEXMFVAR (~Library/texlive/... or ~/.texlive...)
# may not be writable; fall back to /tmp (or repo-local .texmf-var) so luaotfload can write its cache.
if [[ -z "${TEXMFVAR:-}" ]] && command -v kpsewhich >/dev/null 2>&1; then
  default_texmfvar="$(kpsewhich -var-value=TEXMFVAR 2>/dev/null || true)"
  if [[ -n "${default_texmfvar}" ]]; then
    if ! (mkdir -p "${default_texmfvar}" 2>/dev/null && touch "${default_texmfvar}/.write_check_$$" 2>/dev/null && rm -f "${default_texmfvar}/.write_check_$$"); then
      tmp_texmfvar="${TMPDIR:-/tmp}/texmf-var"
      if mkdir -p "${tmp_texmfvar}" 2>/dev/null && touch "${tmp_texmfvar}/.write_check_$$" 2>/dev/null && rm -f "${tmp_texmfvar}/.write_check_$$"; then
        TEXMFVAR="${tmp_texmfvar}"
      else
        TEXMFVAR="${ROOT_DIR}/.texmf-var"
        mkdir -p "${TEXMFVAR}"
      fi
      if [[ "${IS_WINDOWS_BASH}" -eq 1 ]] && command -v cygpath >/dev/null 2>&1; then
        TEXMFVAR="$(cygpath -m "${TEXMFVAR}")"
      fi
      export TEXMFVAR
    fi
  fi
fi

TEXINPUTS_ROOT="${ROOT_DIR}"
TEXINPUTS_SEP=":"
if [[ "${IS_WINDOWS_BASH}" -eq 1 ]] && command -v cygpath >/dev/null 2>&1; then
  TEXINPUTS_ROOT="$(cygpath -m "${ROOT_DIR}")"
  TEXINPUTS_SEP=";"
fi

LATEX="${LATEX:-lualatex}"
TYPST="${TYPST:-typst}"
LATEX_FLAGS="-interaction=nonstopmode -halt-on-error"
ENGINE="${ENGINE:-auto}"
DEFAULT_TARGETS=("resume.tex")
# Variant-only mode: keep your real base resume in an untracked resume.local.tex.
if [[ -f "resume.local.tex" ]]; then
  DEFAULT_TARGETS=("resume.local.tex")
fi

usage() {
  cat <<'EOF'
Usage:
  ./build.sh                       Build default root target (resume)
  ./build.sh <target> [...]        Build .tex files or a variant folder in variants/
  ./build.sh --variants            Build all .tex files under variants/
  ./build.sh --all                 Build default root target and all variants
  ./build.sh --typst <target>      Build via lightweight tex->typst->pdf fallback
  ./build.sh --verify <slug> [--max-age-minutes N] [--sources DIR...]
                                   Verify files, freshness, residue, and claim provenance
  ./build.sh --txt <target> [--body-only] [--ascii]
                                   Re-export plain text for paste-in form fields (no PDF build)
  ./build.sh --overlap <slug>      Report repeated sentences across the variant's documents
  ./build.sh --provenance <slug> [--sources DIR...]
                                   Check every claim traces to the base resume, background/, or confirmed.md
  ./build.sh --new <name> [--flat] [--name "Your Name"]
                                   Create variants/<name>/<candidate>-resume.tex
  ./build.sh --cover-letter <name> [--flat] [--name "Your Name"]
                                   Create variants/<name>/<candidate>-cover-letter.tex
EOF
}

collect_variants() {
  local found=()
  shopt -s nullglob
  for f in variants/*.tex variants/*/*.tex; do
    found+=("$f")
  done
  shopt -u nullglob
  if [[ "${#found[@]}" -gt 0 ]]; then
    printf '%s\n' "${found[@]}"
  fi
}

resolve_target() {
  local raw="$1"
  local file_candidates=(
    "${raw}"
    "${raw%.tex}.tex"
    "variants/${raw}"
    "variants/${raw%.tex}.tex"
  )
  for c in "${file_candidates[@]}"; do
    if [[ -f "${c}" ]]; then
      printf '%s\n' "${c}"
      return 0
    fi
  done

  local dir_candidates=(
    "${raw}"
    "variants/${raw}"
  )
  for d in "${dir_candidates[@]}"; do
    if [[ -d "${d}" ]]; then
      shopt -s nullglob
      local dir_tex=("${d%/}"/*.tex)
      shopt -u nullglob
      if [[ "${#dir_tex[@]}" -gt 0 ]]; then
        printf '%s\n' "${dir_tex[@]}"
        return 0
      fi
    fi
  done

  echo "ERROR: Target not found: ${raw}" >&2
  return 1
}

print_missing_engine_guidance() {
  cat >&2 <<'EOF'
MISSING_PDF_ENGINE: Neither working lualatex nor typst is available on PATH.
ACTION FOR AI ASSISTANT: STOP trying commands and ASK THE USER for permission before installing anything.
Export Markdown (`python3 scripts/export_md.py <file>.tex`) first, then explicitly ask the user which option they want you to run:
  1) Install lightweight Typst (~30 MB: `brew install typst` / `winget install Typst.Typst`) and build with `./build.sh --typst`
  2) Install full TeX Live (`lualatex` for canonical PDF/UA-2 tagging)
  3) Skip local PDF generation and leave `.tex` + `.md` ready for Overleaf (LuaLaTeX)
EOF
}

print_sandbox_guidance() {
  local stem="$1"
  cat >&2 <<EOF
SANDBOX_BLOCKED: ${LATEX} could not write its luaotfload font cache or output PDF inside this sandbox (see ${stem}.log).
ACTION FOR AI ASSISTANT: STOP troubleshooting lualatex/luaotfload and ASK THE USER directly how they want to proceed.
Run 'python3 scripts/export_md.py ${stem}.tex' first, explain why lualatex failed (luaotfload requires writing a luatex-cache/ subdirectory), and explicitly ask the user whether they want you to:
  1) Install/use lightweight Typst (~30 MB: ask permission to run brew/winget install typst, then ./build.sh --typst) or leave .tex/.md for Overleaf
  2) Run ./build.sh outside the sandbox / with write permission for TEXMFVAR + variants/, or let them run it in their local terminal
EOF
}

is_cover_letter() {
  grep -qE '^[^%]*\\documentclass\[[^]]*coverletter' "$1"
}

# Markdown + plain-text exports, then ATS checks (and letter advisories for cover letters).
export_and_check() {
  local tex_path="$1"
  local stem="${tex_path%.tex}"
  "${PYTHON}" "${ROOT_DIR}/scripts/export_md.py" "${tex_path}"
  "${PYTHON}" "${ROOT_DIR}/scripts/export_txt.py" "${tex_path}"
  if is_cover_letter "${tex_path}"; then
    "${PYTHON}" "${ROOT_DIR}/scripts/check_letter.py" "${tex_path}"
  fi
  "${PYTHON}" "${ROOT_DIR}/scripts/check_ats.py" "${stem}.pdf"
}

build_with_typst() {
  local tex_path="$1"
  local stem="${tex_path%.tex}"
  local typ_path="${stem}.typ"
  if ! command -v "${TYPST}" >/dev/null 2>&1; then
    print_missing_engine_guidance
    return 1
  fi
  local typst_font_args=()
  shopt -s nullglob
  # fonts/ (repo-local, e.g. Source Sans 3 OTFs, SIL Open Font License) is searched first.
  for fdir in "${ROOT_DIR}/fonts" /usr/local/texlive/*/texmf-dist/fonts/opentype/adobe/sourcesans /usr/share/texmf*/fonts/opentype/adobe/sourcesans /usr/share/fonts/opentype/sourcesans; do
    if [[ -d "${fdir}" ]]; then
      typst_font_args+=(--font-path "${fdir}")
    fi
  done
  shopt -u nullglob
  # Capture first: piping into `grep -q` can SIGPIPE typst, which pipefail reports as "not found".
  local typst_fonts_list
  typst_fonts_list="$("${TYPST}" fonts "${typst_font_args[@]+"${typst_font_args[@]}"}" 2>/dev/null || true)"
  if ! grep -qx "Source Sans 3" <<< "${typst_fonts_list}"; then
    cat >&2 <<FONTWARN
[WARN] Typst cannot find the "Source Sans 3" font, so it will substitute a wider fallback (Helvetica Neue/Arial).
       Page count and line wrapping will differ from LuaLaTeX: a 1-page resume may spill onto 2 pages.
       Fix: put the Source Sans 3 .otf/.ttf files (SIL Open Font License, github.com/adobe-fonts/source-sans)
       in ${ROOT_DIR}/fonts/, or install them system-wide, then rebuild.
FONTWARN
  fi
  echo "==> Building ${stem}.pdf with Typst fallback (${typ_path})..."
  "${PYTHON}" "${ROOT_DIR}/scripts/export_typst.py" "${tex_path}" -o "${typ_path}"
  "${TYPST}" compile "${typst_font_args[@]+"${typst_font_args[@]}"}" "${typ_path}" "${stem}.pdf"
  export_and_check "${tex_path}"
  echo "[INFO] Typst fallback: page count and line wrapping are approximate; rebuild with lualatex (or Overleaf) before submitting."
}

build_tex() {
  local tex_path="$1"
  local out_dir
  local stem
  local texinputs_val="${TEXINPUTS_ROOT}${TEXINPUTS_SEP}${TEXINPUTS:-}"
  out_dir="$(dirname "${tex_path}")"
  stem="${tex_path%.tex}"

  # Catch truncated/unbalanced sources (e.g. a missing '}' in \end{document}) before any engine runs.
  "${PYTHON}" "${ROOT_DIR}/scripts/lint_tex.py" "${tex_path}" >/dev/null

  if [[ "${ENGINE}" == "typst" ]]; then
    build_with_typst "${tex_path}"
    return $?
  fi

  if ! command -v "${LATEX}" >/dev/null 2>&1; then
    if [[ "${ENGINE}" == "auto" ]] && command -v "${TYPST}" >/dev/null 2>&1; then
      echo "==> ${LATEX} not found; falling back to Typst (tex -> typst -> pdf)..."
      build_with_typst "${tex_path}"
      return $?
    fi
    print_missing_engine_guidance
    return 1
  fi

  echo "==> Building ${stem}.pdf with ${LATEX}..."
  if ! (TEXINPUTS="${texinputs_val}" "${LATEX}" ${LATEX_FLAGS} -output-directory="${out_dir}" "${tex_path}" >/dev/null \
     && TEXINPUTS="${texinputs_val}" "${LATEX}" ${LATEX_FLAGS} -output-directory="${out_dir}" "${tex_path}" >/dev/null); then
    if [[ "${ENGINE}" == "auto" ]] && command -v "${TYPST}" >/dev/null 2>&1; then
      echo "==> ${LATEX} failed (likely sandboxed font-cache restrictions); falling back to Typst..."
      build_with_typst "${tex_path}"
      return $?
    fi
    if [[ -f "${stem}.log" ]] && grep -qiE "no writeable cache path|Operation not permitted|Permission denied" "${stem}.log"; then
      print_sandbox_guidance "${stem}"
    else
      echo "ERROR: ${LATEX} failed. See ${stem}.log for details." >&2
    fi
    return 1
  fi

  export_and_check "${tex_path}"
}

if [[ "${1:-}" == "--typst" ]]; then
  ENGINE="typst"
  shift
fi

if [[ "${#}" -eq 0 ]]; then
  targets=("${DEFAULT_TARGETS[@]}")
else
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    -n|--new)
      shift
      if [[ "${#}" -eq 0 ]]; then
        echo "ERROR: --new requires a variant name (e.g., ./build.sh --new acme-backend-engineer)" >&2
        exit 1
      fi
      "${PYTHON}" "${ROOT_DIR}/scripts/new_variant.py" "$@"
      exit 0
      ;;
    -c|--cover-letter)
      shift
      if [[ "${#}" -eq 0 ]]; then
        echo "ERROR: --cover-letter requires a variant name (e.g., ./build.sh --cover-letter acme-backend-engineer)" >&2
        exit 1
      fi
      "${PYTHON}" "${ROOT_DIR}/scripts/new_cover_letter.py" "$@"
      exit 0
      ;;
    --verify)
      shift
      if [[ "${#}" -eq 0 ]]; then
        echo "ERROR: --verify requires a variant slug (e.g., ./build.sh --verify acme-backend-engineer)." >&2
        echo "It checks a finished variant, so run it last; start with: python3 scripts/ingest_background.py --list" >&2
        exit 1
      fi
      "${PYTHON}" "${ROOT_DIR}/scripts/verify_variant.py" "$@"
      exit $?
      ;;
    --txt)
      shift
      txt_opts=()
      txt_targets=()
      has_output=0
      while [[ "${#}" -gt 0 ]]; do
        case "$1" in
          -o|--output)
            if [[ "${#}" -lt 2 || -z "${2}" ]]; then
              echo "ERROR: $1 requires an output file path" >&2
              exit 1
            fi
            txt_opts+=("$1" "$2")
            has_output=1
            shift
            ;;
          -*) txt_opts+=("$1") ;;
          *) txt_targets+=("$1") ;;
        esac
        shift
      done
      if [[ "${#txt_targets[@]}" -eq 0 ]]; then
        echo "ERROR: --txt requires a target (e.g., ./build.sh --txt acme-backend-engineer --body-only)" >&2
        exit 1
      fi
      txt_resolved=()
      for arg in "${txt_targets[@]}"; do
        resolved_block="$(resolve_target "${arg}")"
        while IFS= read -r resolved; do
          txt_resolved+=("${resolved}")
        done <<< "${resolved_block}"
      done
      if [[ "${has_output}" -eq 1 && "${#txt_resolved[@]}" -gt 1 ]]; then
        echo "ERROR: -o/--output can only be used with a single .tex target (resolved ${#txt_resolved[@]} files)." >&2
        exit 1
      fi
      for resolved in "${txt_resolved[@]}"; do
        "${PYTHON}" "${ROOT_DIR}/scripts/export_txt.py" "${resolved}" "${txt_opts[@]+"${txt_opts[@]}"}"
      done
      exit 0
      ;;
    --provenance)
      shift
      if [[ "${#}" -eq 0 ]]; then
        echo "ERROR: --provenance requires a variant slug (e.g., ./build.sh --provenance acme-backend-engineer)." >&2
        echo "It checks a finished variant, so run it last; start with: python3 scripts/ingest_background.py --list" >&2
        exit 1
      fi
      "${PYTHON}" "${ROOT_DIR}/scripts/check_provenance.py" "$@"
      exit $?
      ;;
    --overlap)
      shift
      if [[ "${#}" -eq 0 ]]; then
        echo "ERROR: --overlap requires a variant slug (e.g., ./build.sh --overlap acme-backend-engineer)" >&2
        exit 1
      fi
      "${PYTHON}" "${ROOT_DIR}/scripts/check_overlap.py" "$@"
      exit $?
      ;;
    --variants)
      targets=()
      while IFS= read -r line; do
        targets+=("$line")
      done < <(collect_variants)
      if [[ "${#targets[@]}" -eq 0 ]]; then
        echo "No variants found in variants/. Create one with: ./build.sh --new <name>"
        exit 0
      fi
      ;;
    --all)
      targets=("${DEFAULT_TARGETS[@]}")
      while IFS= read -r line; do
        targets+=("$line")
      done < <(collect_variants)
      ;;
    *)
      targets=()
      for arg in "$@"; do
        resolved_block="$(resolve_target "${arg}")"
        while IFS= read -r resolved; do
          targets+=("$resolved")
        done <<< "${resolved_block}"
      done
      ;;
  esac
fi

for tex in "${targets[@]}"; do
  build_tex "${tex}"
done
