#!/usr/bin/env python3
"""Check structured notes against the paper they claim to summarise.

Four questions, each turned into something a machine can decide:

  对得上 - does every note block map to a real section, in the paper's order and
           under the paper's own heading (not a generic template)?
  留得住 - are the fields that make a note re-usable filled (question, data,
           method, conditions, findings, limitations)?
  找得回 - does every claim carry a verbatim quote that exists in the segment it
           cites, on the page it cites?
  用得上 - are ids unique, concepts defined and anchored, claims not duplicated?

Usage:
  python check_notes.py --segments work/segments.json --notes work/notes.json \
      --report work/checks.json [--strict]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p2n_common import compact, norm, read_json, write_json

NUMBER_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![\w])")
GENERIC_HEADINGS = {"introduction", "methods", "method", "results", "discussion",
                    "conclusion", "related work", "background", "abstract"}
NOT_REPORTED = re.compile(r"(not reported|not stated|未报告|未给出|未说明|no data)",
                          re.I)


def numbers_of(text: str) -> list[str]:
    return [m.group(1).replace(",", "") for m in NUMBER_RE.finditer(text or "")]


def build_index(segments: list[dict]) -> dict:
    return {s["id"]: s for s in segments}


def check_structure(notes: dict, segments_data: dict) -> dict:
    sections = segments_data.get("sections") or []
    segs = segments_data.get("segments") or []
    sec_by_id = {s["id"]: s for s in sections}
    body_sections = []
    for sec in sections:
        if any(s.get("section_id") == sec["id"] and s["type"] == "body" for s in segs):
            body_sections.append(sec)

    blocks = notes.get("blocks") or []
    issues = []
    seen = []
    for block in blocks:
        sid = block.get("section_id")
        heading = norm(block.get("heading") or "")
        if sid not in sec_by_id:
            issues.append({"kind": "block_without_section", "block": block.get("block_id"),
                           "detail": sid})
            continue
        paper_title = norm(sec_by_id[sid].get("title") or "")
        if paper_title and heading and compact(heading) != compact(paper_title):
            issues.append({"kind": "heading_not_from_paper", "block": block.get("block_id"),
                           "expected": paper_title, "got": heading})
        seen.append(sid)

    order_ok = seen == sorted(seen, key=lambda x: [s["id"] for s in sections].index(x)) \
        if all(x in sec_by_id for x in seen) else False
    if not order_ok:
        issues.append({"kind": "block_order", "detail": "blocks are not in paper order"})

    missing = [s for s in body_sections if s["id"] not in seen]
    if missing:
        issues.append({"kind": "sections_not_noted",
                       "detail": [{"section_id": s["id"], "title": s.get("title"),
                                   "page": s.get("page")} for s in missing][:8],
                       "count": len(missing)})

    # a generic template pasted onto a paper with different section names
    if blocks and len(blocks) >= 3:
        got = {compact(b.get("heading") or "").lower() for b in blocks}
        paper = {compact(s.get("title") or "").lower() for s in sections}
        if got and got <= GENERIC_HEADINGS and paper - GENERIC_HEADINGS:
            issues.append({"kind": "generic_template", "detail":
                           "note headings are a generic template, not this paper's sections"})

    return {"issues": issues, "blocks": len(blocks),
            "paper_body_sections": len(body_sections),
            "coverage": round(len(set(seen) & {s["id"] for s in body_sections})
                              / max(1, len(body_sections)), 3),
            "pass": not issues}


def check_fields(notes: dict) -> dict:
    issues = []
    card = notes.get("paper_card") or {}
    for field in ("title", "research_question", "data", "method", "findings",
                  "limitations"):
        value = norm(str(card.get(field) or ""))
        if not value:
            issues.append({"kind": "card_field_empty", "field": field})
        elif len(value) < 4:
            issues.append({"kind": "card_field_thin", "field": field, "value": value})

    for block in notes.get("blocks") or []:
        fields = block.get("fields") or {}
        for field in block.get("required_fields") or []:
            value = norm(str(fields.get(field) or ""))
            if not value:
                issues.append({"kind": "block_field_empty", "block": block.get("block_id"),
                               "field": field})

    limits = notes.get("limitations") or []
    if not limits:
        issues.append({"kind": "limitations_missing",
                       "detail": "no limitation note at all"})
    else:
        for lim in limits:
            text = norm(str(lim.get("text") or ""))
            if not text:
                issues.append({"kind": "limitation_empty"})
            elif not (lim.get("evidence") or []):
                issues.append({"kind": "limitation_without_evidence", "text": text[:40]})

    return {"issues": issues, "pass": not issues}


def check_evidence(notes: dict, segments_data: dict) -> dict:
    seg_index = build_index(segments_data.get("segments") or [])
    issues = []

    def verify_evidence(owner: str, ev_list: list) -> list[dict]:
        found = []
        if not ev_list:
            issues.append({"kind": "evidence_missing", "owner": owner})
            return found
        for ev in ev_list:
            sid = ev.get("segment_id") or ""
            quote = norm(ev.get("quote") or "")
            seg = seg_index.get(sid)
            if seg is None:
                issues.append({"kind": "evidence_segment_unknown", "owner": owner,
                               "segment_id": sid})
                continue
            if not quote:
                issues.append({"kind": "evidence_quote_empty", "owner": owner,
                               "segment_id": sid})
                continue
            if compact(quote) not in compact(seg.get("source") or ""):
                issues.append({"kind": "evidence_quote_not_verbatim", "owner": owner,
                               "segment_id": sid, "quote": quote[:60]})
                continue
            page = ev.get("page")
            if page is not None and seg.get("page") is not None and page != seg.get("page"):
                issues.append({"kind": "evidence_page_mismatch", "owner": owner,
                               "segment_id": sid, "claimed": page, "actual": seg.get("page")})
            found.append(seg)
        return found

    for claim in notes.get("claims") or []:
        cid = claim.get("id") or "?"
        text = norm(str(claim.get("text") or ""))
        if not text:
            issues.append({"kind": "claim_empty", "owner": cid})
            continue
        segs = verify_evidence(cid, claim.get("evidence") or [])
        if segs:
            haystack = " ".join([norm(s.get("source") or "") for s in segs]
                                + [e.get("quote") or "" for e in claim.get("evidence") or []])
            lost = [n for n in numbers_of(text) if n not in numbers_of(haystack)]
            if lost:
                issues.append({"kind": "claim_number_not_in_evidence", "owner": cid,
                               "numbers": lost[:6]})

    for lim in notes.get("limitations") or []:
        verify_evidence(f"limitation:{str(lim.get('text'))[:20]}", lim.get("evidence") or [])

    for concept in notes.get("concepts") or []:
        if not norm(str(concept.get("term") or "")):
            continue
        sid = concept.get("segment_id") or ""
        if sid not in seg_index:
            issues.append({"kind": "concept_not_anchored", "term": concept.get("term")})
        if not norm(str(concept.get("definition") or "")):
            issues.append({"kind": "concept_without_definition", "term": concept.get("term")})

    return {"issues": issues, "pass": not issues}


def check_reuse(notes: dict) -> dict:
    issues = []
    ids = [c.get("id") for c in notes.get("claims") or [] if c.get("id")]
    if len(ids) != len(set(ids)):
        issues.append({"kind": "duplicate_claim_ids"})
    texts = [compact(c.get("text") or "") for c in notes.get("claims") or []
             if norm(str(c.get("text") or ""))]
    if len(texts) != len(set(texts)):
        issues.append({"kind": "duplicate_claims"})
    if not (notes.get("concepts") or []):
        issues.append({"kind": "no_concepts",
                       "detail": "a reusable note lists the terms it introduces"})
    for claim in notes.get("claims") or []:
        if not claim.get("section_id"):
            issues.append({"kind": "claim_without_section", "owner": claim.get("id")})
    return {"issues": issues, "pass": not issues}


def run(notes: dict, segments_data: dict) -> dict:
    structure = check_structure(notes, segments_data)
    fields = check_fields(notes)
    evidence = check_evidence(notes, segments_data)
    reuse = check_reuse(notes)

    all_issues = [i for part in (structure, fields, evidence, reuse) for i in part["issues"]]
    by_kind: dict[str, int] = {}
    for issue in all_issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1

    hard = {"evidence_quote_not_verbatim", "evidence_segment_unknown", "evidence_missing",
            "claim_number_not_in_evidence", "block_without_section",
            "heading_not_from_paper", "limitation_without_evidence"}
    hard_count = sum(v for k, v in by_kind.items() if k in hard)

    status = "passed"
    if hard_count:
        status = "failed"
    elif all_issues:
        status = "partial"

    return {
        "status": status,
        "structure": structure,
        "fields": fields,
        "evidence": evidence,
        "reuse": reuse,
        "issues_by_kind": by_kind,
        "needs_human": all_issues[:25],
        "pass": status == "passed",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--notes", type=Path, required=True)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    report = run(read_json(args.notes), read_json(args.segments))
    if args.strict and report["status"] == "partial":
        report["status"] = "failed"
    if args.report:
        write_json(args.report, report)
    print(json.dumps({k: report[k] for k in ("status", "issues_by_kind")},
                     ensure_ascii=False, indent=2)[:2500])
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
