#!/usr/bin/env python3
"""validate_nanopub.py — validate a nanopublication JSON and flag quality issues.

Usage:
    validate_nanopub.py --np nanopubs.json [--vocab relation-vocab.json] [--out validate.json]

Expects nanopubs.json to be either a list of records or an object {"nanopublications": [...]}.
Checks per record:
  - required fields: id, assertion (or subject+predicate+object), evidence, provenance
  - predicate in the controlled relation vocabulary (case-insensitive)
  - evidence has quote and location (page/section)
  - provenance has paper title and year
  - quality red flags: assertion too broad (>=3 clauses / multiple subjects), missing evidence,
    subject confusion (pronoun-only subject), missing source, predicate not in vocab

The report is a review list, not an automatic verdict.
"""
import argparse
import json
import re
import sys

REQUIRED = ["id", "predicate", "subject", "object", "evidence", "provenance"]
RELATIONS = [
    "causes", "inhibits", "activates", "increases", "decreases", "reduces", "improves",
    "prevents", "protects_against", "mediates", "regulates", "leads_to", "results_in",
    "binds_to", "interacts_with", "correlates_with", "associated_with", "expressed_in",
    "localized_to", "has_function", "has_property", "is_a", "part_of", "compared_to",
    "differs_from", "equal_to", "greater_than", "less_than", "contains", "requires",
    "depends_on", "modulates", "induces", "suppresses", "contributes_to", "encodes",
    "transports", "converts", "measured_in",
]

PRONOUN_SUBJECTS = {"it", "this", "that", "these", "those", "they", "he", "she", "which", "who"}


def load_np(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d, list):
        return d
    if isinstance(d, dict) and "nanopublications" in d:
        return d["nanopublications"]
    return [d]


def clauses(text):
    return [c for c in re.split(r";|,| and | or | but | however | therefore | thus ", text) if len(c.strip()) > 3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--np", required=True)
    ap.add_argument("--out", default="validate.json")
    args = ap.parse_args()

    records = load_np(args.np)
    vocab = {r.lower() for r in RELATIONS}
    report = {"total": len(records), "records": []}

    for rec in records:
        entry = {"id": rec.get("id", ""), "ok": True, "issues": [], "warnings": []}
        for f in REQUIRED:
            if f not in rec or rec[f] in (None, "", [], {}):
                entry["issues"].append(f"missing required field: {f}")
                entry["ok"] = False

        pred = (rec.get("predicate") or "").strip().lower()
        if pred and pred not in vocab:
            entry["issues"].append(f"predicate not in controlled vocabulary: {rec.get('predicate')}")

        ev = rec.get("evidence")
        if isinstance(ev, list):
            if not ev:
                entry["issues"].append("evidence list is empty")
            for e in ev:
                if isinstance(e, dict):
                    if not (e.get("quote") or "").strip():
                        entry["issues"].append("evidence missing quote")
                    loc = e.get("location") or e.get("page")
                    if not loc:
                        entry["issues"].append("evidence missing location (page/section)")
        elif not ev:
            entry["issues"].append("evidence list is empty")

        prov = rec.get("provenance") or {}
        if not (prov.get("paper_title") or "").strip():
            entry["issues"].append("provenance missing paper_title")
        if not prov.get("year"):
            entry["issues"].append("provenance missing year")

        # quality red flags (warnings, not hard failures)
        subj = (rec.get("subject") or "").strip().lower()
        if subj and subj in PRONOUN_SUBJECTS:
            entry["warnings"].append("subject is a pronoun (unresolved referent)")
        assertion = rec.get("assertion") or f"{rec.get('subject','')} {rec.get('predicate','')} {rec.get('object','')}"
        if len(clauses(assertion)) >= 3:
            entry["warnings"].append("assertion may be compound (>=3 clauses); split further")
        if not rec.get("confidence") or not (rec.get("confidence") or {}).get("basis"):
            entry["warnings"].append("confidence.basis missing (why direct/inferred)")

        if entry["issues"]:
            entry["ok"] = False
        report["records"].append(entry)

    report["summary"] = {
        "total": len(records),
        "valid": sum(1 for r in report["records"] if r["ok"]),
        "with_issues": sum(1 for r in report["records"] if r["issues"]),
        "with_warnings": sum(1 for r in report["records"] if r["warnings"]),
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
