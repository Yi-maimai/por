#!/usr/bin/env python3
"""dedupe.py — merge duplicate bibliography entries with an explainable basis.

Usage:
    dedupe.py --bib bibliography.json|refs.bib [--out deduped.json]

Accepts either:
  - a JSON list of entries with keys id/title/doi/authors/year/journal/volume/pages/type
  - a BibTeX (.bib) file, parsed into the same shape

Merge keys, in priority order:
  1. normalized DOI (lowercase)
  2. normalized title (lowercase, non-alphanumerics removed, whitespace collapsed)

Entries with the same key are merged; the merged record keeps the fullest metadata and
records the merge basis. Same-author different papers (distinct titles/DOIs) are NOT merged.
"""
import argparse
import json
import re
import sys


def norm_title(t):
    t = (t or "").lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def norm_doi(d):
    return (d or "").strip().lower().rstrip('.')


def parse_bibtex(text):
    entries = []
    # split top-level @entry{...}
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,}]+)\s*,\s*(.*?)\}", text, re.S):
        etype, key, body = m.group(1).lower(), m.group(2).strip(), m.group(3)
        fields = {}
        # field = {value} or field = "value" or field = value
        for fm in re.finditer(r"(\w+)\s*=\s*[{\"](.*?)[}\"]\s*,?\s*(?=\w+\s*=|$)", body, re.S):
            fields[fm.group(1).lower()] = fm.group(2).strip()
        entries.append({
            "id": key,
            "type": etype,
            "title": fields.get("title", ""),
            "authors": (fields.get("author", "") or "").split(" and "),
            "year": fields.get("year", ""),
            "doi": fields.get("doi", ""),
            "journal": fields.get("journal", "") or fields.get("booktitle", ""),
            "volume": fields.get("volume", ""),
            "pages": fields.get("pages", ""),
        })
    return entries


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bib", required=True)
    ap.add_argument("--out", default="deduped.json")
    args = ap.parse_args()

    raw = open(args.bib, encoding="utf-8", errors="replace").read()
    entries = parse_bibtex(raw) if raw.lstrip().startswith("@") else json.loads(raw)

    merged = []
    by_key = {}
    report = {"merges": [], "kept": []}
    for e in entries:
        key = None
        if norm_doi(e.get("doi")):
            key = ("doi", norm_doi(e["doi"]))
        if not key and norm_title(e.get("title")):
            key = ("title", norm_title(e["title"]))
        if not key:
            merged.append(e)  # cannot judge, keep as-is
            continue
        if key in by_key:
            base = by_key[key]
            old_title = base.get("title")
            new_title = e.get("title")
            # keep the fuller record: prefer non-empty fields
            for f in ("title", "doi", "journal", "volume", "pages", "year"):
                if not base.get(f) and e.get(f):
                    base[f] = e[f]
            if not base.get("authors") and e.get("authors"):
                base["authors"] = e["authors"]
            report["merges"].append({
                "key": key[1][:60], "basis": key[0],
                "kept_id": base.get("id"), "merged_id": e.get("id"),
                "kept_title": old_title, "merged_title": new_title,
            })
        else:
            by_key[key] = e
            merged.append(e)

    report["summary"] = {
        "input_entries": len(entries),
        "output_entries": len(merged),
        "merges": len(report["merges"]),
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    with open(args.out.replace(".json", ".report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out} and its report", file=sys.stderr)


if __name__ == "__main__":
    main()
