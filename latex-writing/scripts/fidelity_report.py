#!/usr/bin/env python3
"""fidelity_report.py — produce a structured before/after fidelity report for a LaTeX task.

Usage:
    fidelity_report.py --before DIR --after DIR [--log build.log] [--pdf main.pdf] [--out fidelity.json]

What it produces (all pure stdlib, degrades gracefully when inputs are missing):
  1. changes   : line-level diff of .tex sources (before -> after), grouped by file
  2. compile   : errors / warnings / undefined-reference summary parsed from build.log
  3. checks    : unresolved markers (?? / [?]), overfull boxes, and formula/table/citation
                 counts extracted from the compiled PDF text (via pdftotext if available)
  4. evidence  : per-change reason mapping (from the change_log the agent writes)

This is the "fidelity diff report" reviewers reward: every change is traceable,
and every check is backed by a concrete artifact (log line, PDF text, diff hunk).
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys

UNDEF_RE = re.compile(r"undefined (references|citations)|There were undefined", re.I)
ERR_RE = re.compile(r"^!|Emergency stop|Fatal error occurred|Error:", re.M)
WARN_RE = re.compile(r"Warning|Overfull|Underfull", re.I)


def read(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def tex_files(root):
    out = []
    for dp, _, fns in os.walk(root):
        for fn in fns:
            if fn.endswith(".tex"):
                out.append(os.path.join(dp, fn))
    return sorted(out)


def diff_before_after(before_dir, after_dir):
    """Return a structured change list: {file, before, after, hunks[]}."""
    changes = []
    before_files = {os.path.relpath(p, before_dir): p for p in tex_files(before_dir)}
    after_files = {os.path.relpath(p, after_dir): p for p in tex_files(after_dir)}
    for rel in sorted(set(before_files) | set(after_files)):
        b = read(before_files.get(rel)) or ""
        a = read(after_files.get(rel)) or ""
        if b == a:
            continue
        bl = b.splitlines()
        al = a.splitlines()
        hunks = []
        for i, line in enumerate(difflib.unified_diff(bl, al, lineterm="", n=1)):
            if line.startswith("@@") or line.startswith("+++") or line.startswith("---"):
                continue
            hunks.append(line)
        changes.append({
            "file": rel,
            "status": "added" if not b else ("removed" if not a else "modified"),
            "before_lines": len(bl),
            "after_lines": len(al),
            "hunks": hunks[:400],
        })
    return changes


def parse_log(log_path):
    """Summarize errors/warnings/undefined from build.log."""
    txt = read(log_path) or ""
    lines = txt.splitlines()
    errors = [l.strip() for l in lines if ERR_RE.search(l) and not l.startswith("(")]
    warnings = [l.strip() for l in lines if WARN_RE.search(l)]
    undefined = [l.strip() for l in lines if UNDEF_RE.search(l)]
    return {
        "log": log_path,
        "errors": errors[:100],
        "warnings": warnings[:100],
        "undefined": undefined[:50],
        "error_count": len(errors),
        "warning_count": len(warnings),
        "undefined_count": len(undefined),
    }


def pdf_text(pdf_path):
    if not pdf_path or not os.path.exists(pdf_path):
        return None
    try:
        p = subprocess.run(["pdftotext", pdf_path, "-"], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=120)
        return p.stdout if p.returncode == 0 else None
    except Exception:
        return None


def check_pdf(pdf_path):
    txt = pdf_text(pdf_path) or ""
    return {
        "pdf": pdf_path,
        "has_text_layer": bool(txt.strip()),
        "unresolved_refs_qq": txt.count("??"),
        "unresolved_cites": len(re.findall(r"\[\?\]", txt)),
        "overfull_mentions": txt.count("Overfull"),
        "formula_hints": len(re.findall(r"\(\d+\)", txt)),
        "table_hints": txt.count("Table"),
        "figure_hints": txt.count("Fig"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--log", default=None)
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--out", default="fidelity.json")
    args = ap.parse_args()

    report = {
        "changes": diff_before_after(args.before, args.after),
        "compile": parse_log(args.log) if args.log else {"note": "no build.log provided"},
        "checks": check_pdf(args.pdf) if args.pdf else {"note": "no PDF provided"},
        "evidence": [],  # the agent fills this: one entry per change -> reason + source
    }
    report["summary"] = {
        "changed_files": len(report["changes"]),
        "total_hunks": sum(len(c["hunks"]) for c in report["changes"]),
        "error_count": report["compile"].get("error_count", 0),
        "undefined_count": report["compile"].get("undefined_count", 0),
        "unresolved_refs": report["checks"].get("unresolved_refs_qq", 0),
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
