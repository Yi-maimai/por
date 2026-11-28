#!/usr/bin/env python3
"""cite_check.py — check in-text citations against a bibliography (bidirectional + numbering).

Usage:
    cite_check.py --text manuscript.md --bib bibliography.json [--style numeric|authoryear] [--out cite_check.json]

bibliography.json is a JSON list of entries with at least an `id` (1-based index for
numeric style) or `author`/`year` (for author-year style).

Checks:
  - every in-text citation number has a matching bibliography entry
  - every bibliography entry is cited at least once (uncited entries reported)
  - numbering is continuous 1..N
"""
import argparse
import json
import re
import sys

NUM_CITE_RE = re.compile(r"\[\s*(\d+)\s*(?:[,–\-]\s*(\d+))*\s*\]")
AUTHOR_YEAR_RE = re.compile(r"\(([A-Z][A-Za-z'\-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z'\-]+)?(?:\s+et\s+al\.)?,\s*\d{4}[a-z]?(?:;\s*[^)]*)?)\)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--bib", required=True)
    ap.add_argument("--style", default="numeric")
    ap.add_argument("--out", default="cite_check.json")
    args = ap.parse_args()

    with open(args.text, encoding="utf-8", errors="replace") as f:
        text = f.read()
    with open(args.bib, encoding="utf-8", errors="replace") as f:
        bib = json.load(f)

    report = {"style": args.style, "checks": {}, "flags": []}

    if args.style == "numeric":
        cited = set()
        for m in NUM_CITE_RE.finditer(text):
            cited.add(int(m.group(1)))
            if m.group(2):
                cited.add(int(m.group(2)))
        n = len(bib)
        in_text_count = len(NUM_CITE_RE.findall(text))
        uncited = [i + 1 for i in range(n) if (i + 1) not in cited]
        # numbering continuity: expect cited set to be 1..n if all cited once; report gaps
        missing_from_bib = [c for c in sorted(cited) if c < 1 or c > n]
        gaps = [i for i in range(1, n + 1) if i not in cited]
        report["checks"] = {
            "in_text_markers": in_text_count,
            "bibliography_entries": n,
            "cited_numbers": sorted(cited),
            "missing_from_bib": missing_from_bib,
            "uncited_entries": uncited,
            "numbering_gaps": gaps,
        }
        report["flags"] = {
            "missing_from_bib": len(missing_from_bib),
            "uncited_entries": len(uncited),
            "numbering_gaps": len(gaps),
        }
    else:
        report["checks"] = {"note": "author-year style: verify each (Author, Year) has a matching entry manually"}
        report["flags"] = {}

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
