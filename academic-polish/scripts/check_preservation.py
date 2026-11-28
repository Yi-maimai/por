#!/usr/bin/env python3
"""check_preservation.py — verify that polishing did not alter numbers, units, citations,
figure/table references, or negation markers.

Usage:
    check_preservation.py --orig draft.txt --polished polished.txt [--out check.json]

Produces a review list (flags, not a hard judge) of items present in the original
that may have been lost or altered in the polished text.
"""
import argparse
import json
import re
import sys

NUM_RE = re.compile(r"\b\d{1,3}(?:[,\s]\d{3})*(?:\.\d+)?\b|\b\d+\.\d+\b")
CITE_RE = re.compile(r"\[\s*\d+(?:\s*[,–\-]\s*\d+)*\s*\]")
FIGTAB_RE = re.compile(r"\b(?:Fig(?:ure)?|Table|Eq(?:uation)?|Section)\s*\.?\s*\d+\b", re.I)
NEG_RE = re.compile(r"\b(?:not|no|non-|never|without|neither|nor|cannot|can not)\b", re.I)
QUAL_RE = re.compile(r"\b(?:may|might|could|perhaps|possibly|likely|probably|suggests?|indicates?|significant(?:ly)?|mainly|primarily|under\s+\w+\s+conditions?)\b", re.I)


def norm(s):
    return re.sub(r"[,\s]", "", s).lower()


def tokens(text, pattern):
    return [m.group(0) for m in pattern.finditer(text)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", required=True)
    ap.add_argument("--polished", required=True)
    ap.add_argument("--out", default="check.json")
    args = ap.parse_args()

    with open(args.orig, encoding="utf-8", errors="replace") as f:
        orig = f.read()
    with open(args.polished, encoding="utf-8", errors="replace") as f:
        pol = f.read()

    def missing(pattern, name):
        src = tokens(orig, pattern)
        dst = set(norm(t) for t in tokens(pol, pattern))
        missing = [t for t in src if norm(t) not in dst]
        return {"name": name, "src_count": len(src), "missing": sorted(set(missing))[:120]}

    checks = {
        "numbers": missing(NUM_RE, "numbers"),
        "citations": missing(CITE_RE, "citations"),
        "fig_table_refs": missing(FIGTAB_RE, "fig_table_refs"),
        "negation": missing(NEG_RE, "negation"),
        "qualifiers": missing(QUAL_RE, "qualifiers"),
    }

    result = {"checks": checks, "flags": {k: len(v["missing"]) for k, v in checks.items()}}

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
