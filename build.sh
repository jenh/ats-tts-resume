#!/usr/bin/env bash
set -euo pipefail

LATEX="${LATEX:-lualatex}"
LATEX_FLAGS="-interaction=nonstopmode -halt-on-error"

targets=("${@:-resume}")
if [[ "${#}" -eq 0 ]]; then
  targets=(resume)
fi

for target in "${targets[@]}"; do
  name="${target%.tex}"
  echo "==> Building ${name}.pdf with ${LATEX}..."
  "${LATEX}" ${LATEX_FLAGS} "${name}.tex" >/dev/null
  "${LATEX}" ${LATEX_FLAGS} "${name}.tex" >/dev/null
  python3 scripts/export_md.py "${name}.tex"
  python3 scripts/check_ats.py "${name}.pdf"
done
