#!/usr/bin/env python3
"""glossary.py — extract candidate domain terms from a source text to seed a glossary.

Usage:
    glossary.py <src.txt> --out glossary.json [--min-occur 2] [--max-words 3]

Extracts:
  - acronyms: all-caps tokens of length 2-6 that appear at least twice
  - repeated capitalized phrases: 2-3 word Title-Case sequences appearing >= min-occur times

Output is a glossary template. Each entry maps source_term -> {target, domain, locked, occurrences}.
The agent fills `target` (translation) and locks it; the glossary is then the execution contract.
"""
import argparse
import json
import re
import sys
from collections import Counter


def acronyms(text, min_occ):
    words = re.findall(r"\b[A-Z]{2,6}\b", text)
    cnt = Counter(words)
    out = {}
    for w, c in cnt.most_common():
        if c >= min_occ:
            out[w] = {"target": "", "domain": "", "locked": True, "occurrences": c}
    return out


def phrases(text, min_occ, max_words):
    # sentence-ish tokens of capitalized words; strip page markers and punctuation
    text = re.sub(r"=====\s*\[p\d+\]\s*=====", " ", text)
    tokens = re.findall(r"[A-Z][a-zA-Z\-]{2,}", text)
    seq = []
    for n in range(2, max_words + 1):
        for i in range(len(tokens) - n + 1):
            seq.append(" ".join(tokens[i:i + n]))
    cnt = Counter(seq)
    out = {}
    for w, c in cnt.most_common():
        if c >= min_occ:
            out[w] = {"target": "", "domain": "", "locked": True, "occurrences": c}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", default="glossary.json")
    ap.add_argument("--min-occur", type=int, default=2)
    ap.add_argument("--max-words", type=int, default=3)
    args = ap.parse_args()

    with open(args.src, encoding="utf-8", errors="replace") as f:
        text = f.read()

    gl = {}
    gl.update(acronyms(text, args.min_occur))
    gl.update(phrases(text, args.min_occur, args.max_words))

    # merge acronym overrides (keep acronym entry, but record phrase occurrences too is skipped for brevity)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(gl, f, ensure_ascii=False, indent=2)

    print(json.dumps({"candidate_terms": len(gl), "out": args.out}, ensure_ascii=False, indent=2))
    # show top few
    top = list(gl.items())[:15]
    for k, v in top:
        print(f"  {k}  x{v['occurrences']}")
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
