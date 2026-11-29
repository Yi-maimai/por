#!/usr/bin/env python3
"""Judge an introduction and related-work section on four axes.

  立得住 - the background names a concrete problem instead of "has attracted much
           attention", and the gap is marked and cited
  分得清 - related work is grouped by theme, each group compares on a stated
           dimension and says what the prior work cannot do
  说得实 - every sentence that claims something carries a citation or own-result
           evidence, or is explicitly marked as the author's judgement
  对得上 - no citation invented, every contribution maps to a section/figure/result
           that exists in the fact base, and must-cite work is actually cited

Usage:
  python check_intro.py --intro work/intro.json --pool work/pool.json \
      [--report work/checks.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from intro_common import (CLAIM_TYPES, CLICHES, COMPARISON_MARKERS, GAP_MARKERS,
                          LIMITATION_MARKERS, ROLES, STRONG_CLAIMS, content_words,
                          load_pool, matches, norm, topical_overlap)

NUMBER_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w])")


def check(doc: dict, pool: dict) -> dict:
    issues: list[dict] = []
    paragraphs = doc.get("paragraphs") or []
    groups = doc.get("groups") or []
    contributions = doc.get("contributions") or []
    facts = doc.get("fact_base") or {}
    fact_text = " ".join(str(facts.get(k) or "") for k in
                         ("sections", "figures", "results", "tables")).lower()

    cited: set[str] = set()
    for paragraph in paragraphs:
        role = paragraph.get("role") or ""
        if role not in ROLES:
            issues.append({"kind": "role_unknown", "value": role, "severity": "hard"})
        for sentence in paragraph.get("sentences") or []:
            text = norm(sentence.get("text") or "")
            keys = [k for k in sentence.get("citations") or []]
            cited.update(keys)
            claim_type = sentence.get("claim_type") or ""
            if claim_type and claim_type not in CLAIM_TYPES:
                issues.append({"kind": "claim_type_unknown", "value": claim_type,
                               "text": text[:40], "severity": "hard"})

            for key in keys:
                if key not in pool:
                    issues.append({"kind": "citation_not_in_pool", "key": key,
                                   "text": text[:50], "severity": "hard"})
                    continue
                entry = pool[key]
                haystack = entry.get("match_text") or entry.get("title") or ""
                # a gap statement says what prior work does *not* do, so it shares few
                # words with any single title; lexical overlap cannot judge it
                arguable = role == "gap" or claim_type == "author-judgment"
                if haystack and not arguable and topical_overlap(text, haystack) < 0.12:
                    issues.append({"kind": "weak_topical_match", "key": key,
                                   "title": entry["title"][:60], "text": text[:60],
                                   "severity": "soft"})

            # ---- 立得住 ----
            if matches(CLICHES, text):
                issues.append({"kind": "cliche_opening", "text": text[:70],
                               "severity": "hard"})
            if role == "background" and claim_type != "author-judgment" and not keys:
                if claim_type == "background-fact" or not claim_type:
                    issues.append({"kind": "background_without_citation",
                                   "text": text[:60], "severity": "soft"})

            # ---- 说得实 ----
            own_result = bool(sentence.get("result")) or "our" in text.lower()
            if claim_type not in {"author-judgment"} and not keys and not own_result:
                issues.append({"kind": "claim_without_evidence", "role": role,
                               "text": text[:70], "severity": "hard"})
            if matches(STRONG_CLAIMS, text) and claim_type != "author-judgment":
                issues.append({"kind": "unmarked_strong_claim", "text": text[:70],
                               "words": matches(STRONG_CLAIMS, text), "severity": "soft"})

    # ---- 立得住：gap ----
    gap_paragraphs = [p for p in paragraphs if p.get("role") == "gap"]
    if not gap_paragraphs:
        issues.append({"kind": "gap_missing",
                       "detail": "no paragraph declares the research gap",
                       "severity": "hard"})
    for paragraph in gap_paragraphs:
        sentences = paragraph.get("sentences") or []
        joined = " ".join(norm(s.get("text")) for s in sentences)
        if not matches(GAP_MARKERS, joined):
            issues.append({"kind": "gap_without_marker", "text": joined[:80],
                           "severity": "hard"})
        if not any(s.get("citations") for s in sentences):
            issues.append({"kind": "gap_without_citation",
                           "detail": "the gap must be derived from the cited work",
                           "severity": "hard"})

    # ---- 分得清 ----
    related = [p for p in paragraphs if p.get("role") == "related"]
    if related:
        if len(groups) < 2:
            issues.append({"kind": "related_not_grouped", "groups": len(groups),
                           "detail": "related work must be organised by theme, not listed",
                           "severity": "hard"})
        for group in groups:
            theme = group.get("theme") or "(unnamed)"
            papers = group.get("papers") or []
            for key in papers:
                if key not in pool:
                    issues.append({"kind": "group_paper_not_in_pool", "theme": theme,
                                   "key": key, "severity": "hard"})
            if len(papers) < 2:
                issues.append({"kind": "group_too_small", "theme": theme,
                               "papers": len(papers), "severity": "soft"})
            comparison = norm(group.get("comparison") or "")
            if not comparison:
                issues.append({"kind": "group_without_comparison", "theme": theme,
                               "severity": "hard"})
            elif not matches(COMPARISON_MARKERS, comparison) and \
                    not matches(LIMITATION_MARKERS, comparison):
                issues.append({"kind": "group_uncompared", "theme": theme,
                               "detail": "state the dimension and the trade-off",
                               "severity": "soft"})
            if comparison and not matches(LIMITATION_MARKERS, comparison):
                issues.append({"kind": "group_without_limitation", "theme": theme,
                               "severity": "soft"})
        for paragraph in related:
            for sentence in paragraph.get("sentences") or []:
                text = norm(sentence.get("text") or "")
                stripped = re.sub(r"\[\d[\d,\-–]*\]", "", text)
                if len(content_words(stripped)) <= 6 and not matches(
                        COMPARISON_MARKERS + LIMITATION_MARKERS, stripped):
                    issues.append({"kind": "laundry_list", "text": text[:70],
                                   "detail": "this sentence lists papers without "
                                             "comparing them",
                                   "severity": "soft"})

    # ---- 对得上：贡献 ----
    if not contributions:
        issues.append({"kind": "contributions_missing", "severity": "hard"})
    for index, contribution in enumerate(contributions, start=1):
        text = norm(contribution.get("text") or "")
        mapping = contribution.get("maps_to") or {}
        if not mapping:
            issues.append({"kind": "contribution_not_mapped", "index": index,
                           "text": text[:60], "severity": "hard"})
            continue
        for field, value in mapping.items():
            if not value:
                issues.append({"kind": "contribution_not_mapped", "index": index,
                               "field": field, "severity": "hard"})
            elif norm(str(value)).lower() not in fact_text:
                issues.append({"kind": "contribution_target_unknown", "index": index,
                               "field": field, "value": str(value),
                               "severity": "hard"})
        for number in NUMBER_RE.findall(text):
            if number not in fact_text:
                issues.append({"kind": "contribution_number_not_in_facts",
                               "index": index, "number": number, "severity": "hard"})

    # ---- 对得上：覆盖 ----
    missing_must = [entry["id"] for entry in pool.values()
                    if entry.get("must_cite") and entry["id"] not in cited]
    if missing_must:
        issues.append({"kind": "must_cite_missing", "keys": missing_must,
                       "severity": "hard"})
    uncited = [entry["id"] for entry in pool.values() if entry["id"] not in cited]
    coverage = round((len(pool) - len(uncited)) / max(1, len(pool)), 3)

    by_kind: dict[str, int] = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
    hard = sum(1 for i in issues if i.get("severity") == "hard")
    status = "failed" if hard else ("partial" if issues else "passed")
    return {
        "status": status,
        "paragraphs": len(paragraphs),
        "groups": len(groups),
        "contributions": len(contributions),
        "pool": len(pool),
        "cited": len(cited),
        "coverage": coverage,
        "uncited": uncited,
        "issues_by_kind": by_kind,
        "needs_human": [i for i in issues if i.get("severity") == "hard"][:25],
        "soft": [i for i in issues if i.get("severity") == "soft"][:25],
        "pass": status == "passed",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--intro", type=Path, required=True)
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args()

    doc = json.loads(args.intro.read_text(encoding="utf-8-sig"))
    pool = load_pool(json.loads(args.pool.read_text(encoding="utf-8-sig")))
    report = check(doc, pool)
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "paragraphs", "groups",
                                             "contributions", "coverage",
                                             "issues_by_kind")},
                     ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
