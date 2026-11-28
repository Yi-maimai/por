#!/usr/bin/env bash
# check_environment.sh — report the TeX toolchain, packages and fonts present.
# Usage: check_environment.sh [OUT_FILE]
# Writes a machine-readable summary to OUT_FILE (default: build.env.log) and echoes it.
set -u

out="${1:-build.env.log}"

have() { command -v "$1" >/dev/null 2>&1 && echo "yes" || echo "no"; }
ver() { command -v "$1" >/dev/null 2>&1 && "$1" --version 2>&1 | head -n 2 | tr '\n' ' ' || echo "n/a"; }

{
  echo "=== LaTeX toolchain ==="
  for t in latex pdflatex xelatex lualatex latexmk bibtex biber makeindex kpsewhich fc-list pdftotext pdftoppm python3; do
    printf "%-12s present=%s version=%s\n" "$t" "$(have "$t")" "$(ver "$t")"
  done

  echo ""
  echo "=== Package availability (kpsewhich) ==="
  if command -v kpsewhich >/dev/null 2>&1; then
    for pkg in article.cls amsmath.sty amssymb.sty amsthm.sty graphicx.sty booktabs.sty \
               tabularx.sty longtable.sty multirow.sty siunitx.sty hyperref.sty \
               natbib.sty biblatex.sty geometry.sty xcolor.sty caption.sty float.sty \
               algorithm.sty algorithmicx.sty listings.sty microtype.sty fontspec.sty \
               ctex.sty xeCJK.sty inputenc.sty; do
      p="$(kpsewhich "$pkg" 2>/dev/null || true)"
      printf "%-18s %s\n" "$pkg" "${p:-MISSING}"
    done
  else
    echo "kpsewhich not available"
  fi

  echo ""
  echo "=== Fonts (fc-list, first 40 matches by name) ==="
  if command -v fc-list >/dev/null 2>&1; then
    fc-list : family 2>/dev/null | sort -u | head -n 40
  else
    echo "fc-list not available"
  fi
} | tee "$out"
