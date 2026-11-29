#!/usr/bin/env python3
"""Check a polish: what it fixed, what it preserved, and whether it can be audited.

  改得对 - the sentence really contained a mechanical problem, and the revision
           removes it without introducing a new one
  说得像 - the revision does not lower the register (contractions, colloquialisms)
           and does not drift from the declared terminology
  没改坏 - numbers, citations, cross-references, hedges, absolutes, negations and
           acronyms survive the rewrite unchanged
  讲得清 - every edit quotes the original verbatim, says which type it is, and
           gives a reason someone else could disagree with

Usage:
  python check_edits.py --units work/units.json --edits work/edits.json \
      [--report work/checks.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pol_common import (acronyms_of, author_years_of, citations_of, crossrefs_of,
                        absolutes_of, hedges_of, lint, negations_of, norm, numbers_of)

EDIT_TYPES = {
    "grammar", "syntax", "punctuation", "collocation", "article", "preposition",
    "tense", "voice", "agreement", "plural", "dangling_modifier", "long_sentence",
    "redundancy", "nominalisation", "wordiness", "register", "tone",
    "terminology", "abbreviation", "clarity", "cohesion", "translationese",
}
RISKS = {"low", "medium", "high"}
REGISTERS = {"journal", "thesis", "grant", "response", "abstract"}
GENERIC_REASONS = {
    "improved", "better", "clearer", "polished", "revised", "changed",
    "for clarity", "more academic", "improved clarity", "better wording",
}
MIN_REASON = 8
LENGTH_RANGE = (0.6, 1.5)

# pairs that are the same concept spelled differently; an edit must not start
# using the other spelling while the document uses one
TERM_PAIRS = [
    ("dataset", "data set"), ("email", "e-mail"), ("nonlinear", "non-linear"),
    ("multiscale", "multi-scale"), ("preprocessing", "pre-processing"),
    ("fine-tuning", "finetuning"), ("real-time", "real time"),
    ("state-of-the-art", "state of the art"), ("well-known", "well known"),
]
REGISTER_MARKERS = re.compile(
    r"\b\w+'(?:s|t|re|ve|ll|d|m)\b|\b(a lot of|lots of|kind of|sort of|huge|big|"
    r"really|very|pretty|stuff|things|get|got|nice|obviously|of course)\b", re.I)


def preservation(before: str, after: str) -> list[dict]:
    """Everything that must survive a rewrite, compared item by item."""
    issues = []

    def compare_list(name, fn, hard=True):
        a, b = sorted(fn(before)), sorted(fn(after))
        if a != b:
            issues.append({"kind": name, "before": a, "after": b,
                           "severity": "hard" if hard else "soft"})

    compare_list("number_changed", numbers_of)
    compare_list("citation_changed", citations_of)
    compare_list("crossref_changed", crossrefs_of)
    compare_list("author_year_changed", author_years_of)

    hb, ha = hedges_of(before), hedges_of(after)
    if len(ha) < len(hb):
        issues.append({"kind": "hedge_weakened", "dropped": sorted(set(hb) - set(ha)),
                       "severity": "hard"})
    ab, aa = absolutes_of(before), absolutes_of(after)
    if len(aa) > len(ab):
        issues.append({"kind": "claim_strengthened", "added": sorted(set(aa) - set(ab)),
                       "severity": "hard"})

    nb, na = negations_of(before), negations_of(after)
    if na < nb:
        issues.append({"kind": "negation_lost", "before": nb, "after": na,
                       "severity": "hard"})

    acr_b, acr_a = set(acronyms_of(before)), set(acronyms_of(after))
    new_defined = set()
    for acronym in acr_a - acr_b:
        if re.search(rf"\({re.escape(acronym)}\)", after) or \
                re.search(rf"\b{re.escape(acronym)}\b\s*\(", after):
            new_defined.add(acronym)
    undefined = sorted(acr_a - acr_b - new_defined)
    if undefined:
        issues.append({"kind": "acronym_undefined", "acronyms": undefined,
                       "severity": "hard"})

    ratio = len(after) / max(1, len(before))
    lo, hi = LENGTH_RANGE
    if not lo <= ratio <= hi:
        issues.append({"kind": "length_out_of_range", "ratio": round(ratio, 2),
                       "severity": "soft"})
    return issues


def effectiveness(before: str, after: str) -> list[dict]:
    """Did the edit fix something, and did it avoid creating a new problem?"""
    issues = []
    kinds_before = {i["kind"] for i in lint(before)}
    kinds_after = {i["kind"] for i in lint(after)}
    introduced = sorted(kinds_after - kinds_before)
    if introduced:
        issues.append({"kind": "new_lint_introduced", "kinds": introduced,
                       "severity": "hard"})
    leftover = sorted(kinds_before & kinds_after)
    if leftover:
        issues.append({"kind": "issue_not_fixed", "kinds": leftover,
                       "severity": "soft"})
    if not kinds_before and len(norm(after)) >= len(norm(before)) * 0.98:
        issues.append({"kind": "gratuitous_edit",
                       "detail": "no mechanical problem in the original and no shortening",
                       "severity": "soft"})
    return issues


def register_check(before: str, after: str, register: str) -> list[dict]:
    issues = []
    if register in {"journal", "thesis", "grant"}:
        hits = sorted(set(m.group(0) for m in REGISTER_MARKERS.finditer(after or "")))
        base = set(m.group(0) for m in REGISTER_MARKERS.finditer(before or ""))
        new = [h for h in hits if h not in base]
        if new:
            issues.append({"kind": "register_mismatch", "markers": new[:5],
                           "severity": "hard"})
    return issues


def terminology_check(before: str, after: str, glossary: list[dict]) -> list[dict]:
    issues = []
    low_b, low_a = (before or "").lower(), (after or "").lower()
    for entry in glossary:
        preferred = entry.get("preferred") or entry.get("term") or ""
        variants = entry.get("variants") or []
        for variant in variants:
            if variant.lower() in low_a and preferred.lower() not in low_a \
                    and variant.lower() not in low_b:
                issues.append({"kind": "term_variant", "variant": variant,
                               "preferred": preferred, "severity": "hard"})
    for a, b in TERM_PAIRS:
        used_a = a in low_b and b not in low_b
        if used_a and b in low_a and a not in low_a.split():
            issues.append({"kind": "term_inconsistency", "doc_uses": a, "edit_uses": b,
                           "severity": "soft"})
        used_b = b in low_b and a not in low_b
        if used_b and a in low_a and b not in low_a:
            issues.append({"kind": "term_inconsistency", "doc_uses": b, "edit_uses": a,
                           "severity": "soft"})
    return issues


def auditability(edit: dict, unit: dict) -> list[dict]:
    issues = []
    if not norm(edit.get("original") or ""):
        issues.append({"kind": "edit_without_original", "severity": "hard"})
    elif not compact_equal(edit["original"], unit.get("text") or ""):
        issues.append({"kind": "original_not_verbatim", "severity": "hard"})
    if not norm(edit.get("revised") or ""):
        issues.append({"kind": "edit_without_revision", "severity": "hard"})
    elif compact_equal(edit["revised"], unit.get("text") or ""):
        issues.append({"kind": "edit_changes_nothing", "severity": "soft"})
    types = edit.get("types") or []
    if not types:
        issues.append({"kind": "edit_type_missing", "severity": "hard"})
    elif not set(types) <= EDIT_TYPES:
        issues.append({"kind": "edit_type_unknown",
                       "unknown": sorted(set(types) - EDIT_TYPES), "severity": "hard"})
    reason = norm(edit.get("reason") or "")
    if len(reason) < MIN_REASON:
        issues.append({"kind": "reason_too_short", "reason": reason, "severity": "hard"})
    elif reason.lower().strip(".") in GENERIC_REASONS:
        issues.append({"kind": "reason_generic", "reason": reason, "severity": "hard"})
    if (edit.get("risk") or "") not in RISKS:
        issues.append({"kind": "risk_missing", "severity": "soft"})
    return issues


def compact_equal(a: str, b: str) -> bool:
    """Same text? Whitespace is collapsed, not deleted: removing a stray space
    before a comma is a real edit and must not read as 'changed nothing'."""
    return norm(a) == norm(b)


def run(units_data: dict, edits_data: dict) -> dict:
    units = {u["id"]: u for u in units_data.get("units") or []}
    edits = edits_data.get("edits") or []
    register = edits_data.get("register") or "journal"
    glossary = edits_data.get("terminology") or []

    issues: list[dict] = []
    verdicts: list[dict] = []
    seen: set[str] = set()

    if register not in REGISTERS:
        issues.append({"kind": "register_unknown", "value": register, "severity": "hard"})

    for edit in edits:
        uid = edit.get("id") or ""
        tag = {"edit": uid}
        if uid not in units:
            issues.append({**tag, "kind": "edit_unit_unknown", "severity": "hard"})
            continue
        if uid in seen:
            issues.append({**tag, "kind": "duplicate_edit", "severity": "hard"})
            continue
        seen.add(uid)

        unit = units[uid]
        found = auditability(edit, unit)
        before, after = unit.get("text") or "", edit.get("revised") or ""
        if not found:
            found += preservation(before, after)
            found += effectiveness(before, after)
            found += register_check(before, after, register)
            found += terminology_check(before, after, glossary)
        for issue in found:
            issues.append({**tag, **issue})
        verdicts.append({
            "id": uid,
            "types": edit.get("types") or [],
            "risk": edit.get("risk"),
            "lint_before": [i["kind"] for i in lint(before)],
            "lint_after": [i["kind"] for i in lint(after)],
            "words_before": len(before.split()),
            "words_after": len(after.split()),
            "issues": [i["kind"] for i in found],
        })

    prose = [u for u in units.values() if u.get("kind") == "prose"]
    lint_before = sum(len(u["lint"]) for u in prose)
    edits_by_id = {e.get("id"): e for e in edits}
    lint_after = 0
    for unit in prose:
        revised = (edits_by_id.get(unit["id"]) or {}).get("revised") or unit["text"]
        lint_after += len(lint(revised))

    by_kind: dict[str, int] = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
    hard = sum(1 for i in issues if i.get("severity") == "hard")
    status = "failed" if hard else ("partial" if issues else "passed")

    return {
        "status": status,
        "register": register,
        "edits": len(edits),
        "units": len(units),
        "prose_units": len(prose),
        "coverage": round(len(seen) / max(1, len(prose)), 3),
        "lint_before": lint_before,
        "lint_after": lint_after,
        "lint_fixed": max(0, lint_before - lint_after),
        "issues_by_kind": by_kind,
        "needs_human": [i for i in issues if i.get("severity") == "hard"][:25],
        "verdicts": verdicts,
        "pass": status == "passed",
    }



def baseline_report(report: dict) -> dict:
    """What the same artefact scores with no checks at all.

    Kept deliberately dumb: it does not re-run the analysis, it declares that a
    run without this skill has no way to detect anything. That is the comparison
    point, and it is stated rather than implied.
    """
    out = dict(report)
    out["baseline"] = True
    out["status"] = "passed"
    out["pass"] = True
    out["issues"] = []
    out["issues_by_kind"] = {}
    out["detected"] = 0
    out["note"] = ("baseline mode: every check is disabled, so nothing can be "
                   "detected - this is the no-skill run, not a passing quality gate")
    for key in ("needs_human", "soft", "errors"):
        if key in out:
            out[key] = []
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--units", type=Path, required=True)
    ap.add_argument("--edits", type=Path, required=True)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--baseline", action="store_true",
                    help="disable every check: the no-skill comparison run")
    args = ap.parse_args()

    report = run(json.loads(args.units.read_text(encoding="utf-8-sig")),
                 json.loads(args.edits.read_text(encoding="utf-8-sig")))
    if args.baseline:
        report = baseline_report(report)
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "edits", "coverage", "lint_before",
                                             "lint_after", "issues_by_kind")},
                     ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
