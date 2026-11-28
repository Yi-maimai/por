#!/usr/bin/env bash
# compile.sh — robust multi-pass LaTeX build with engine/bib auto-detection.
#
# Usage:
#   compile.sh <main.tex> [--engine pdflatex|xelatex|lualatex] [--outdir DIR]
#              [--bib biber|bibtex|none] [--runs N] [--halt-on-error]
#
# Behaviour:
#   - detects the engine from the preamble unless --engine is given
#   - detects the bibliography tool from the source unless --bib is given
#   - prefers latexmk (handles the full round-trip), else runs a manual pass loop
#   - always uses -interaction=nonstopmode -file-line-error so errors carry file:line
#   - writes build.log into the outdir
#   - exits 0 only when the PDF exists AND no fatal error / undefined reference remains
set -u

usage() {
  echo "usage: compile.sh <main.tex> [--engine pdflatex|xelatex|lualatex] [--outdir DIR] [--bib biber|bibtex|none] [--runs N] [--halt-on-error]" >&2
  exit 2
}

[ $# -ge 1 ] || usage
main="$1"; shift

[ -f "$main" ] || { echo "compile.sh: main file not found: $main" >&2; exit 2; }
main="$(cd "$(dirname "$main")" && pwd)/$(basename "$main")"
srcdir="$(dirname "$main")"

engine=""
outdir=""
bib=""
runs=4
halt=0
while [ $# -gt 0 ]; do
  case "$1" in
    --engine) engine="${2:-}"; shift 2 ;;
    --outdir) outdir="${2:-}"; shift 2 ;;
    --bib)    bib="${2:-}";    shift 2 ;;
    --runs)   runs="${2:-4}";  shift 2 ;;
    --halt-on-error) halt=1; shift ;;
    *) echo "compile.sh: unknown option $1" >&2; usage ;;
  esac
done

[ -n "$outdir" ] || outdir="$srcdir/build"
mkdir -p "$outdir"
outdir="$(cd "$outdir" && pwd)"
log="$outdir/build.log"

# --- engine detection ---------------------------------------------------------
detect_engine() {
  local pre
  pre="$(awk '/\\begin[[:space:]]*\{document\}/{exit} {print}' "$main" 2>/dev/null)"
  if printf '%s' "$pre" | grep -qE '\\usepackage(\[[^]]*\])?\{fontspec\}|xeCJK|ctex|polyglossia|unicode-math'; then
    echo xelatex
  elif printf '%s' "$pre" | grep -qE 'directlua|luatex85|\\usepackage\{luacode\}'; then
    echo lualatex
  else
    echo pdflatex
  fi
}

# --- bibliography detection ---------------------------------------------------
detect_bib() {
  local pre
  pre="$(awk '/\\begin[[:space:]]*\{document\}/{exit} {print}' "$main" 2>/dev/null)"
  if printf '%s' "$pre" | grep -qE '\\usepackage(\[[^]]*\])?\{biblatex\}'; then
    echo biber
  elif printf '%s' "$pre" | grep -qE '\\bibliography\{|\\bibliographystyle\{'; then
    echo bibtex
  else
    echo none
  fi
}

[ -n "$engine" ] || engine="$(detect_engine)"
[ -n "$bib" ] || bib="$(detect_bib)"

# --- resolve tools ------------------------------------------------------------
have() { command -v "$1" >/dev/null 2>&1; }
run() { ( cd "$srcdir" && "$@" >>"$log" 2>&1 ); }

echo "compile.sh: main=$main" | tee "$log"
echo "compile.sh: engine=$engine bib=$bib outdir=$outdir" | tee -a "$log"

extra_flags="-interaction=nonstopmode -file-line-error"
[ "$halt" -eq 1 ] && extra_flags="$extra_flags -halt-on-error"

if have latexmk; then
  lm_engine_flag=""
  case "$engine" in
    xelatex)  lm_engine_flag="-xelatex" ;;
    lualatex) lm_engine_flag="-lualatex" ;;
    *)        lm_engine_flag="-pdf" ;;
  esac
  echo "compile.sh: using latexmk ($lm_engine_flag)" | tee -a "$log"
  run latexmk "$lm_engine_flag" -interaction=nonstopmode -file-line-error \
        -outdir="$outdir" -auxdir="$outdir" "$main"
else
  echo "compile.sh: using manual pass loop (latexmk unavailable)" | tee -a "$log"
  base="$(basename "$main" .tex)"
  for i in $(seq 1 "$runs"); do
    run "$engine" $extra_flags -output-directory="$outdir" "$main"
    if [ "$bib" = "bibtex" ]; then
      run bibtex "$outdir/$base"
    elif [ "$bib" = "biber" ]; then
      run biber "$outdir/$base"
    fi
  done
  run "$engine" $extra_flags -output-directory="$outdir" "$main"
fi

# --- outcome ------------------------------------------------------------------
pdf="$outdir/$(basename "$main" .tex).pdf"
fatal=0
grep -qE 'Emergency stop|Fatal error occurred' "$log" && fatal=1
undef=0
grep -qE 'undefined references|undefined citations|There were undefined' "$log" && undef=1

errs="$(grep -cE '^!|Emergency stop|Fatal error occurred' "$log" 2>/dev/null || true)"
warns="$(grep -cE 'Warning|Overfull|Underfull' "$log" 2>/dev/null || true)"
echo "compile.sh: log errors=$errs warnings=$warns fatal=$fatal undef=$undef" | tee -a "$log"

if [ -f "$pdf" ] && [ "$fatal" -eq 0 ] && [ "$undef" -eq 0 ]; then
  echo "compile.sh: SUCCESS ($pdf)" | tee -a "$log"
  exit 0
fi

echo "compile.sh: FAILED (pdf_present=$([ -f "$pdf" ] && echo yes || echo no) fatal=$fatal undef=$undef; log=$log)" | tee -a "$log"
exit 1
