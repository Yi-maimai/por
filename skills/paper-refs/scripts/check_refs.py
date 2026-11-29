#!/usr/bin/env python3
"""Check a manuscript's citations and reference list on the four axes that matter.

  挂得对 - a citation sits in a sentence that makes a claim, not in a heading or a
           figure caption, and not only at the end of a long paragraph
  编得顺 - in-text numbers and the entry list agree: contiguous, in first-use order,
           one citation form throughout, declarations matching positions
  收得净 - duplicates are grouped with a stated reason, and near-duplicates that
           are probably different works are flagged instead of merged
  对得上 - every entry has the fields its type requires, its DOI looks like a DOI,
           and the sentence citing it is actually about the same thing

Usage:
  python check_refs.py --refs work/refs.json [--style vancouver] [--report work/checks.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from refs_common import (REQUIRED_FIELDS, STYLES, compact, conformance, dedupe,
                         format_entry, similarity)

STOPWORDS = set("""a an the of and or for to in on at by with from is are was were be been
this that these those we our it its as such than then thus however therefore can may
using used use results result study paper method methods shows show""".split())


def content_words(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z\u4e00-\u9fff]{3,}", (text or "").lower())
    return {w for w in words if w not in STOPWORDS}


def topical_similarity(sentence: str, entry: dict) -> float:
    sent = content_words(sentence)
    ref = content_words((entry.get("title") or "") + " " + (entry.get("venue") or ""))
    if not sent or not ref:
        return 1.0  # nothing to compare; do not invent a problem
    overlap = len(sent & ref)
    return overlap / max(1, min(len(sent), len(ref)))


def check(refs: dict, style: str = "vancouver") -> dict:
    issues: list[dict] = []
    entries = refs.get("entries") or []
    in_text = refs.get("in_text") or []
    sentences = {s["id"]: s for s in refs.get("sentences") or []}

    numbers = sorted({n for c in in_text if c["form"] in {"numeric", "superscript"}
                      for n in c.get("numbers") or []})
    forms = {c["form"] for c in in_text}

    # ---- 挂得对 ----
    paragraphs: dict[str, list[str]] = {}
    for sentence in refs.get("sentences") or []:
        paragraphs.setdefault(sentence["id"][:4], []).append(sentence["id"])
    for sentence in refs.get("sentences") or []:
        text = sentence["text"]
        if not sentence["citations"]:
            continue
        if len(text) < 60 and not text.rstrip().endswith("."):
            issues.append({"kind": "citation_in_heading", "sentence": sentence["id"],
                           "severity": "hard"})
        if re.match(r"^\s*(fig(ure)?|table|scheme|eq)\.?\s*\d", text, re.I):
            issues.append({"kind": "citation_in_caption", "sentence": sentence["id"],
                           "severity": "soft"})
    for paragraph_id, sentence_ids in paragraphs.items():
        cited = [sid for sid in sentence_ids if sentences[sid]["citations"]]
        if len(sentence_ids) >= 4 and len(cited) == 1 and cited[0] == sentence_ids[-1]:
            issues.append({"kind": "citation_only_at_paragraph_end", "paragraph": paragraph_id,
                           "sentences": len(sentence_ids), "severity": "soft"})

    # ---- 编得顺 ----
    if len(forms) > 1 and "author-year" in forms and ({"numeric", "superscript"} & forms):
        issues.append({"kind": "mixed_citation_style", "forms": sorted(forms),
                       "severity": "hard"})
    if {"numeric", "superscript"} <= forms:
        issues.append({"kind": "mixed_superscript_style", "severity": "soft"})

    entry_count = len(entries)
    if numbers:
        expected = set(range(1, max(numbers) + 1))
        missing = sorted(expected - set(numbers))
        if missing:
            issues.append({"kind": "number_gap", "missing": missing[:10], "severity": "hard"})
        beyond = [n for n in numbers if n > max(1, entry_count)]
        if beyond:
            issues.append({"kind": "number_without_entry", "numbers": beyond[:10],
                           "entries": entry_count, "severity": "hard"})
    uncited = [e for e in entries if e.get("declared_index") not in numbers] if numbers else []
    for entry in uncited:
        issues.append({"kind": "entry_never_cited", "entry": entry["position"],
                       "declared": entry.get("declared_index"), "severity": "soft"})

    for entry in entries:
        declared = entry.get("declared_index")
        if declared is not None and declared != entry["position"]:
            issues.append({"kind": "entry_number_mismatch", "entry": entry["position"],
                           "declared": declared, "severity": "soft"})
    if style == "vancouver":
        first_order = []
        for citation in sorted(in_text, key=lambda c: (c["sentence"], c["start"])):
            for number in citation.get("numbers") or []:
                if number not in first_order:
                    first_order.append(number)
        if first_order != sorted(first_order):
            issues.append({"kind": "out_of_order", "first_use": first_order[:12],
                           "severity": "soft"})

    # ---- 收得净 ----
    duplicate_groups = dedupe(entries)
    for group in duplicate_groups.get("duplicates") or []:
        reasons = [r for r in duplicate_groups["reasons"]
                   if r["a"] == group["members"][0] and r["b"] in group["members"]]
        issues.append({"kind": "duplicate_entry",
                       "entries": [entries[m]["position"] for m in group["members"]],
                       "reason": reasons[0]["reason"] if reasons else "grouped",
                       "severity": "hard"})
    for i, a in enumerate(entries):
        for b in entries[i + 1:]:
            ta, tb = a.get("title") or "", b.get("title") or ""
            if not ta or not tb:
                continue
            ratio = similarity(ta, tb)
            same_author = bool(a.get("authors") and b.get("authors")
                               and compact(a["authors"][0]) == compact(b["authors"][0]))
            if 0.70 <= ratio < 0.95 and same_author and a.get("year") == b.get("year"):
                issues.append({"kind": "possible_false_merge", "entries":
                               [a["position"], b["position"]],
                               "similarity": round(ratio, 2),
                               "why_not_merged": "same author and year but titles differ; "
                                                 "these are separate works",
                               "severity": "soft"})

    # ---- 对得上 ----
    for entry in entries:
        kind = entry.get("type") or "misc"
        for field in REQUIRED_FIELDS.get(kind, ["title"]):
            if not entry.get(field):
                issues.append({"kind": "missing_field", "entry": entry["position"],
                               "field": field, "type": kind, "severity": "hard"})
        doi = entry.get("doi")
        if doi and not re.match(r"^10\.\d{4,9}/\S+$", doi):
            issues.append({"kind": "invalid_doi", "entry": entry["position"], "doi": doi,
                           "severity": "hard"})
        year = entry.get("year")
        if year and not (1800 <= int(year) <= 2100):
            issues.append({"kind": "year_implausible", "entry": entry["position"],
                           "year": year, "severity": "hard"})
        formatted = format_entry(entry, style, entry["position"])
        for violation in conformance(formatted, style, entry):
            issues.append({"kind": "style_violation", "entry": entry["position"],
                           "rule": violation["kind"], "severity": "soft"})

    by_number = {e.get("declared_index"): e for e in entries if e.get("declared_index")}
    for citation in in_text:
        if citation["form"] not in {"numeric", "superscript"}:
            continue
        for number in citation.get("numbers") or []:
            entry = by_number.get(number)
            if not entry:
                continue
            score = topical_similarity(sentences[citation["sentence"]]["text"], entry)
            if score < 0.12:
                issues.append({"kind": "weak_topical_match", "sentence": citation["sentence"],
                               "entry": number, "overlap": round(score, 3),
                               "severity": "soft"})

    by_kind: dict[str, int] = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
    hard = sum(1 for i in issues if i.get("severity") == "hard")
    status = "failed" if hard else ("partial" if issues else "passed")
    return {
        "status": status,
        "style": style,
        "entries": entry_count,
        "citations": len(in_text),
        "numbers_in_text": len(numbers),
        "issues_by_kind": by_kind,
        "needs_human": [i for i in issues if i.get("severity") == "hard"][:25],
        "soft": [i for i in issues if i.get("severity") == "soft"][:25],
        "duplicate_groups": duplicate_groups.get("duplicates") or [],
        "pass": status == "passed",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refs", type=Path, required=True)
    ap.add_argument("--style", choices=STYLES, default="vancouver")
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args()

    report = check(json.loads(args.refs.read_text(encoding="utf-8-sig")), args.style)
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "entries", "citations",
                                             "issues_by_kind")}, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
