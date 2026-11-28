#!/usr/bin/env python3
"""extract_text.py — extract full text from a PDF with page markers and scanned-page detection.

Usage:
    extract_text.py <input.pdf> --out src.txt [--layout] [--max-pages N]

Writes:
  - the requested text file with per-page markers like `===== [p3] =====`
  - a sibling `<out>.report.json` with per-page char counts and scanned-page verdicts

Scanned pages (negligible text layer) are flagged; run OCR on those pages separately.
"""
import argparse
import json
import os
import subprocess
import sys

SCAN_THRESHOLD = 40


def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", ""
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:  # pragma: no cover
        return 1, "", str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--out", default="src.txt")
    ap.add_argument("--max-pages", type=int, default=300)
    ap.add_argument("--layout", action="store_true", help="use -layout mode")
    args = ap.parse_args()

    mode = ["-layout"] if args.layout else []
    pages = []
    for n in range(1, args.max_pages + 1):
        rc, out, _ = run(["pdftotext", "-f", str(n), "-l", str(n)] + mode + [args.pdf, "-"])
        if rc != 0:
            break
        chars = sum(1 for ch in out if not ch.isspace())
        if chars == 0:
            # a trailing empty page means we've gone past the end
            pages.append({"page": n, "text": "", "chars": 0, "verdict": "scanned"})
            break
        pages.append({"page": n, "text": out, "chars": chars,
                      "verdict": "born-digital" if chars >= SCAN_THRESHOLD else "scanned"})

    parts = []
    for p in pages:
        parts.append(f"\n===== [p{p['page']}] =====\n")
        parts.append(p["text"].rstrip())
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("".join(parts))

    report = {
        "path": args.pdf,
        "pages": len([p for p in pages if p["verdict"] == "born-digital"] or pages),
        "scanned_pages": [p["page"] for p in pages if p["verdict"] == "scanned"],
        "per_page": [{"page": p["page"], "chars": p["chars"], "verdict": p["verdict"]} for p in pages],
    }
    rep_path = args.out.rsplit(".", 1)[0] + ".report.json"
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out} and {rep_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
