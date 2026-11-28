#!/usr/bin/env python3
"""verify.py — translation verification checks (flags to review, not a hard judge).

Usage:
    verify.py --src src.txt --trans trans.md [--glossary glossary.json] [--out verify.json]

Checks (each reported as flags, not automatic verdicts):
  1. numbers  : numeric tokens in the source that do not appear (normalized) in the translation
  2. citations: [n] / [n,m] markers present in source and translation
  3. glossary : for each locked source->target term, whether the target appears in the translation
  4. paragraphs: rough paragraph counts on both sides
"""
import argparse
import json
import re
import sys

NUM_RE = re.compile(r"\b\d{1,3}(?:[,\s]\d{3})*(?:\.\d+)?\b|\b\d+\.\d+\b")
CITE_RE = re.compile(r"\[\s*\d+(?:\s*[,–\-]\s*\d+)*\s*\]")


def norm(s):
    return re.sub(r"[,\s]", "", s)


def numbers(text):
    return [m.group(0) for m in NUM_RE.finditer(text)]


def citations(text):
    return [m.group(0) for m in CITE_RE.finditer(text)]


def paragraphs(text):
    # split on blank lines and page markers; drop empties
    parts = re.split(r"\n\s*\n|=====\s*\[p\d+\]\s*=====", text)
    return [p.strip() for p in parts if p.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--trans", required=True)
    ap.add_argument("--glossary", default=None)
    ap.add_argument("--out", default="verify.json")
    args = ap.parse_args()

    with open(args.src, encoding="utf-8", errors="replace") as f:
        src = f.read()
    with open(args.trans, encoding="utf-8", errors="replace") as f:
        trans = f.read()

    result = {"checks": {}, "flags": []}

    # 1) numbers
    src_nums = numbers(src)
    trans_nums_norm = {norm(n) for n in numbers(trans)}
    missing = []
    for n in src_nums:
        if norm(n) not in trans_nums_norm:
            missing.append(n)
    result["checks"]["numbers"] = {"src_count": len(src_nums), "missing_in_trans": sorted(set(missing))[:100]}

    # 2) citations
    sc, tc = citations(src), citations(trans)
    result["checks"]["citations"] = {"src_count": len(sc), "trans_count": len(tc),
                                     "src_markers": sorted(set(sc))[:50]}

    # 3) glossary
    if args.glossary:
        with open(args.glossary, encoding="utf-8") as f:
            gl = json.load(f)
        gl_out = []
        low = trans.lower()
        for src_term, meta in gl.items():
            tgt = (meta or {}).get("target", "")
            occ = len(re.findall(re.escape(src_term), src, re.IGNORECASE))
            present = bool(tgt) and tgt.lower() in low
            if occ > 0 and (not tgt or not present):
                gl_out.append({"source_term": src_term, "target": tgt,
                               "src_occurrences": occ, "target_found": present})
        result["checks"]["glossary"] = {"unverified_terms": gl_out[:100],
                                        "total_locked_terms": len(gl)}

    # 4) paragraphs
    result["checks"]["paragraphs"] = {"src_paras": len(paragraphs(src)),
                                      "trans_paras": len(paragraphs(trans))}

    # flags summary
    result["flags"] = {
        "numbers_missing": len(result["checks"]["numbers"]["missing_in_trans"]),
        "citation_delta": abs(result["checks"]["citations"]["src_count"] - result["checks"]["citations"]["trans_count"]),
        "glossary_unverified": len(result["checks"].get("glossary", {}).get("unverified_terms", [])),
        "paragraph_delta": abs(result["checks"]["paragraphs"]["src_paras"] - result["checks"]["paragraphs"]["trans_paras"]),
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
