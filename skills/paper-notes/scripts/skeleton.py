#!/usr/bin/env python3
"""Build a note skeleton that follows the paper's own section structure.

The skeleton is the contract between the reading step and the writing step: one
block per real section, carrying that section's verbatim title, its page, and the
fields the note must fill for that kind of section. Nothing here invents a
"Introduction / Methods / Results" template - if the paper calls it
"3. Deep Residual Learning" the block is called that too.

Usage:
  python skeleton.py --segments work/segments.json --out work/notes-skeleton.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p2n_common import norm, read_json, write_json

# what a note must record for each kind of section, keyed by the role the
# parser assigned. "conditions" is separate from "method" on purpose: a result
# only holds under stated conditions, and that is the field most often lost.
FIELDS_BY_ROLE = {
    "abstract": ["purpose", "method", "findings", "claims"],
    "introduction": ["research_question", "gap", "contributions"],
    "related": ["prior_work", "gap"],
    "method": ["data", "method", "conditions", "assumptions"],
    "results": ["findings", "numbers", "comparisons"],
    "discussion": ["interpretation", "mechanism", "limitations"],
    "conclusion": ["takeaway", "future_work"],
    "limitation": ["limitations"],
    "appendix": ["purpose", "details"],
    "references": [],
    "toc": [],
    "acknowledgement": [],
    "front": ["purpose"],
    "section": ["purpose", "key_points"],
}
DEFAULT_FIELDS = ["purpose", "key_points"]

CARD_FIELDS = ["title", "authors", "year", "venue", "field",
               "research_question", "data", "method", "conditions",
               "findings", "limitations"]


def build(segments_data: dict) -> dict:
    sections = segments_data.get("sections") or []
    segments = segments_data.get("segments") or []
    by_section: dict[str, list[dict]] = {}
    for seg in segments:
        sid = seg.get("section_id")
        if sid:
            by_section.setdefault(sid, []).append(seg)

    blocks = []
    for sec in sections:
        role = sec.get("role") or "section"
        fields = FIELDS_BY_ROLE.get(role, DEFAULT_FIELDS)
        body = [s for s in by_section.get(sec["id"], [])
                if s["type"] in {"body", "caption", "table_header"}]
        if not body and role not in {"abstract", "conclusion"}:
            continue
        blocks.append({
            "block_id": f"n{len(blocks) + 1:02d}",
            "section_id": sec["id"],
            "heading": sec.get("title") or "(untitled)",
            "level": sec.get("level") or 1,
            "page": sec.get("page"),
            "role": role,
            "segment_ids": [s["id"] for s in body],
            "n_segments": len(body),
            "required_fields": fields,
            "fields": {f: "" for f in fields},
            "evidence": [],
        })

    # sections the parser found but could not anchor to a heading are reported,
    # not silently dropped
    anchored = {b["section_id"] for b in blocks}
    unanchored = [s for s in sections if s["id"] not in anchored and s.get("title")]
    claims = [{
        "id": "c001", "text": "", "kind": "finding", "block_id": blocks[0]["block_id"]
        if blocks else "n01", "section_id": blocks[0]["section_id"] if blocks else "",
        "evidence": [{"segment_id": "", "quote": ""}], "confidence": "high",
    }] if blocks else []

    return {
        "source": segments_data.get("source", {}),
        "quality": segments_data.get("quality", {}),
        "paper_card": {f: "" for f in CARD_FIELDS},
        "blocks": blocks,
        "claims": claims,
        "concepts": [{"term": "", "definition": "", "segment_id": "", "kind": "concept"}],
        "limitations": [{"text": "", "evidence": [{"segment_id": "", "quote": ""}],
                         "reported_in_paper": True}],
        "open_questions": [],
        "unanchored_sections": [{"section_id": s["id"], "title": s.get("title"),
                                 "page": s.get("page")} for s in unanchored],
        "instructions": {
            "fill_fields": "每个 block 的 fields 按 required_fields 填；论文未报告就写 "
                           "'not reported' 并给出证据段号，不要留空、不要编造",
            "evidence_rule": "每条 claim / limitation 至少一条 evidence；quote 必须逐字摘自"
                             " segment_id 对应的原文段",
            "anchors": "segment_id 来自 segments.jsonl；页码与原文一致",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    data = read_json(args.segments)
    skel = build(data)
    out = args.out or (args.segments.parent / "notes-skeleton.json")
    write_json(out, skel)
    print(json.dumps({
        "skeleton": str(out),
        "blocks": len(skel["blocks"]),
        "fields_per_block": {b["block_id"]: b["required_fields"] for b in skel["blocks"][:6]},
        "unanchored": len(skel["unanchored_sections"]),
    }, ensure_ascii=False, indent=2)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
