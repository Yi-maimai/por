#!/usr/bin/env bash
# pdf_ocr.sh — render PDF pages to PNG and OCR them (for scanned / no-text-layer PDFs).
#
# Usage:
#   pdf_ocr.sh <input.pdf> [--outdir DIR] [--dpi 300] [--lang eng] [--pages 1-5]
#
# Outputs under DIR:
#   page-*.png   rendered page images
#   page-*.txt   per-page OCR text
#   ocr.txt      combined OCR text with per-page markers
set -u

pdf="${1:-}"
if [ -z "$pdf" ] || [ ! -f "$pdf" ]; then
  echo "usage: pdf_ocr.sh <input.pdf> [--outdir DIR] [--dpi 300] [--lang eng] [--pages RANGE]" >&2
  exit 2
fi
shift

outdir="ocr"
dpi=300
lang="eng"
pages=""
while [ $# -gt 0 ]; do
  case "$1" in
    --outdir) outdir="${2:-ocr}"; shift 2 ;;
    --dpi)    dpi="${2:-300}";   shift 2 ;;
    --lang)   lang="${2:-eng}";  shift 2 ;;
    --pages)  pages="${2:-}";    shift 2 ;;
    *) echo "pdf_ocr.sh: unknown option $1" >&2; exit 2 ;;
  esac
done

mkdir -p "$outdir"

have() { command -v "$1" >/dev/null 2>&1; }
if ! have pdftoppm; then echo "pdf_ocr.sh: pdftoppm not found" >&2; exit 3; fi
if ! have tesseract; then echo "pdf_ocr.sh: tesseract not found (OCR unavailable)" >&2; exit 3; fi

ppm_args=(-png -r "$dpi")
if [ -n "$pages" ]; then
  start="${pages%%-*}"
  end="${pages##*-}"
  ppm_args+=(-f "$start" -l "$end")
fi

echo "pdf_ocr.sh: rendering $pdf at ${dpi} DPI -> $outdir/"
pdftoppm "${ppm_args[@]}" "$pdf" "$outdir/page" || { echo "pdf_ocr.sh: pdftoppm failed" >&2; exit 1; }

n=0
for img in "$outdir"/page-*.png; do
  [ -f "$img" ] || continue
  base="${img%.png}"
  tesseract "$img" "$base" -l "$lang" 2>/dev/null || {
    echo "pdf_ocr.sh: tesseract failed on $img" >&2
    continue
  }
  n=$((n + 1))
done

: > "$outdir/ocr.txt"
for txt in "$outdir"/page-*.txt; do
  [ -f "$txt" ] || continue
  name="$(basename "$txt" .txt)"
  echo "===== $name =====" >> "$outdir/ocr.txt"
  cat "$txt" >> "$outdir/ocr.txt"
  echo "" >> "$outdir/ocr.txt"
done

echo "pdf_ocr.sh: OCR'd $n pages -> $outdir/ocr.txt"
[ "$n" -gt 0 ]
