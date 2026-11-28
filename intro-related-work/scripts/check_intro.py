#!/usr/bin/env python3
"""check_intro.py — validate an introduction draft: structure, citation coverage,
contribution mapping, and uncited claims.

Usage:
    check_intro.py --text intro.md [--bib bibliography.json] [--out check.json]

Checks:
  - the four sections (background, related work, gap, contributions) are present (by headers)
  - every [n] citation has a bibliography entry (if --bib given)
  - contribution sentences ("we propose/contribute/introduce/present") are listed for mapping
  - sentences that assert findings without a citation or first-person marker are flagged
"""
import argparse
import json
import re
import sys

CITE_RE = re.compile(r"\[\s*\d+(?:\s*[,–\-]\s*\d+)*\s*\]")
HEADERS = {
    "background": r"background|introduction|研究背景|背景",
    "related": r"related\s+work|相关工作|related\s+literature",
    "gap": r"gap|limitations|研究空白|空白|open\s+problem",
    "contributions": r"contributions?|贡献|main\s+results",
}
CONTRIB_RE = re.compile(r"\b(?:we|our|this\s+work|本文|我们)\s*(?:propose|present|introduce|contribute|develop|design|提出|贡献)", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--bib", default=None)
    ap.add_argument("--out", default="check.json")
    args = ap.parse_args()

    with open(args.text, encoding="utf-8", errors="replace") as f:
        text = f.read()

    report = {"sections": {}, "citations": {}, "contributions": [], "uncited_claims": [], "flags": {}}

    for name, pat in HEADERS.items():
        report["sections"][name] = bool(re.search(pat, text, re.I))
    report["sections"]["all_present"] = all(report["sections"].values())

    cites = CITE_RE.findall(text)
    report["citations"]["in_text_markers"] = len(cites)

    if args.bib:
        with open(args.bib, encoding="utf-8") as f:
            bib = json.load(f)
        cited = set()
        for m in CITE_RE.finditer(text):
            inner = m.group(0)[1:-1]
            for num in re.findall(r"\d+", inner):
                cited.add(int(num))
        n = len(bib)
        report["citations"]["bibliography_entries"] = n
        report["citations"]["missing_from_bib"] = [c for c in sorted(cited) if c < 1 or c > n]
        report["citations"]["uncited_entries"] = [i + 1 for i in range(n) if (i + 1) not in cited]

    for i, m in enumerate(CONTRIB_RE.finditer(text), 1):
        s = text.rfind("\n", 0, m.start()) + 1
        e = text.find("\n", m.end())
        report["contributions"].append({"n": i, "sentence": text[s:e].strip()[:200]})

    # sentences with claim verbs but no citation and no first-person marker
    for m in re.finditer(r"[^.\n]*(?:has been shown|have been shown|is known|was found|has been proposed|已有研究|研究表明)[^.\n]*[.]", text):
        seg = m.group(0)
        if not CITE_RE.search(seg) and not CONTRIB_RE.search(seg):
            report["uncited_claims"].append(seg.strip()[:200])

    report["flags"] = {
        "missing_sections": [k for k, v in report["sections"].items() if k != "all_present" and not v],
        "missing_from_bib": len(report["citations"].get("missing_from_bib", [])),
        "uncited_entries": len(report["citations"].get("uncited_entries", [])),
        "contribution_sentences": len(report["contributions"]),
        "uncited_claims": len(report["uncited_claims"]),
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
