#!/usr/bin/env python3
"""build_index.py — build a unified paragraph index from the material JSON files.

Usage:
    build_index.py <dir-or-file> [--out paragraphs.json]

Reads corpus-manifest.json (optional), material.json, primary-material.json,
secondary-material.json (or any *.json in the directory). Extracts paragraph-like
records ({paragraph_id / id + text / content}) into a flat list:

    [{"source_id": "...", "paragraph_id": "...", "text": "..."}]

source_id is derived from the file stem or an explicit field in the record.
"""
import argparse
import json
import os
import sys


def is_paragraph(d):
    if not isinstance(d, dict):
        return False
    pid = d.get("paragraph_id") or d.get("id") or d.get("para_id")
    text = d.get("text") or d.get("content") or d.get("body")
    return bool(pid is not None and text)


def find_paragraph_lists(obj, out):
    if isinstance(obj, list):
        if obj and all(is_paragraph(x) for x in obj):
            out.extend(obj)
        else:
            for x in obj:
                find_paragraph_lists(x, out)
    elif isinstance(obj, dict):
        # skip manifest-like top-level metadata keys
        for k, v in obj.items():
            if k in ("items", "paragraphs", "sections", "records", "data", "content"):
                find_paragraph_lists(v, out)
            elif isinstance(v, (list, dict)):
                find_paragraph_lists(v, out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--out", default="paragraphs.json")
    args = ap.parse_args()

    files = []
    if os.path.isdir(args.path):
        for fn in sorted(os.listdir(args.path)):
            if fn.endswith(".json"):
                files.append(os.path.join(args.path, fn))
    else:
        files = [args.path]

    rows = []
    for fp in files:
        stem = os.path.splitext(os.path.basename(fp))[0]
        with open(fp, encoding="utf-8") as f:
            try:
                obj = json.load(f)
            except json.JSONDecodeError as e:
                print(f"skip {fp}: {e}", file=sys.stderr)
                continue
        found = []
        find_paragraph_lists(obj, found)
        for d in found:
            pid = d.get("paragraph_id") or d.get("id") or d.get("para_id")
            text = d.get("text") or d.get("content") or d.get("body") or ""
            source_id = d.get("source_id") or d.get("paper_id") or d.get("doi") or stem
            rows.append({"source_id": str(source_id), "paragraph_id": str(pid), "text": text})

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print(json.dumps({"paragraphs": len(rows), "out": args.out}, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
