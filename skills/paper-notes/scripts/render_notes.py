#!/usr/bin/env python3
"""Render structured notes into reviewable, searchable files.

Outputs:
  notes.md      the note itself, section by section, every claim carrying its anchor
  notes.csv     one paper-card row plus one row per claim, for comparing papers
  claims.jsonl  one claim per line, for retrieval or a card index
  result.json   the structured result the platform reads, including the check report

Usage:
  python render_notes.py --segments work/segments.json --notes work/notes.json \
      --out /app/output [--case /input/case.json]
"""
from __future__ import annotations

import contract

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_notes as checker
from p2n_common import read_json, write_json

import re


def norm(text: str) -> str:
    """Display-only normalisation: collapse whitespace, keep the author's own
    punctuation. The NFKC folding used for matching must not reach the rendered
    notes, or Chinese full-width punctuation becomes ASCII."""
    return re.sub(r"\s+", " ", str(text or "")).strip()

CARD_LABELS = {
    "title": "标题", "authors": "作者", "year": "年份", "venue": "发表处",
    "field": "领域", "research_question": "研究问题", "data": "数据",
    "method": "方法", "conditions": "成立条件", "findings": "主要发现",
    "limitations": "局限",
}
FIELD_LABELS = {
    "purpose": "目的", "key_points": "要点", "research_question": "研究问题",
    "gap": "缺口", "contributions": "贡献", "prior_work": "前人工作",
    "data": "数据", "method": "方法", "conditions": "条件", "assumptions": "假设",
    "findings": "发现", "numbers": "关键数值", "comparisons": "对照",
    "interpretation": "解释", "mechanism": "机制", "limitations": "局限",
    "takeaway": "结论", "future_work": "后续工作", "details": "细节", "claims": "论断",
}


def anchor(ev: dict) -> str:
    sid = ev.get("segment_id") or "?"
    page = ev.get("page")
    return f"`{sid}`" + (f"（第 {page} 页）" if page is not None else "")


def render_md(notes: dict, report: dict) -> str:
    card = notes.get("paper_card") or {}
    lines = [f"# {card.get('title') or '论文笔记'}", ""]
    sub = [str(card.get(k)) for k in ("authors", "year", "venue", "field") if card.get(k)]
    if sub:
        lines += ["> " + " · ".join(sub), ""]
    meta = report.get("structure") or {}
    lines += [f"> 章节对齐：{meta.get('blocks')}/{meta.get('paper_body_sections')} 个正文节"
              f" · 检查状态：**{report.get('status')}**", ""]

    lines += ["## 论文卡片", "", "| 字段 | 内容 |", "|-|-|"]
    for key, label in CARD_LABELS.items():
        value = norm(str(card.get(key) or "—"))
        lines.append(f"| {label} | {value} |")
    lines.append("")

    for block in notes.get("blocks") or []:
        lines += [f"## {block.get('heading')}", "",
                  f"> 第 {block.get('page')} 页 · 块 `{block.get('block_id')}` · "
                  f"覆盖 {block.get('n_segments')} 段 · 角色 {block.get('role')}", ""]
        fields = block.get("fields") or {}
        for field in block.get("required_fields") or []:
            value = norm(str(fields.get(field) or ""))
            if value:
                lines.append(f"- **{FIELD_LABELS.get(field, field)}**：{value}")
        for ev in block.get("evidence") or []:
            lines.append(f"- 依据：{anchor(ev)}　> {norm(ev.get('quote') or '')[:80]}")
        lines.append("")

    claims = notes.get("claims") or []
    if claims:
        lines += ["## 关键论断与证据", "", "| 编号 | 论断 | 证据 |", "|-|-|-|"]
        for claim in claims:
            ev = "；".join(anchor(e) for e in (claim.get("evidence") or [])) or "—"
            lines.append(f"| {claim.get('id')} | {norm(claim.get('text') or '')} | {ev} |")
        lines.append("")

    concepts = notes.get("concepts") or []
    if concepts:
        lines += ["## 知识点", ""]
        for c in concepts:
            if not norm(str(c.get("term") or "")):
                continue
            lines.append(f"- **{c.get('term')}**：{norm(c.get('definition') or '')}"
                         f"（`{c.get('segment_id')}`）")
        lines.append("")

    limits = notes.get("limitations") or []
    if limits:
        lines += ["## 局限与前提", ""]
        for lim in limits:
            ev = "；".join(anchor(e) for e in (lim.get("evidence") or []))
            lines.append(f"- {norm(lim.get('text') or '')}　（依据：{ev or '—'}）")
        lines.append("")

    questions = notes.get("open_questions") or []
    if questions:
        lines += ["## 待查问题", ""] + [f"- {norm(str(q))}" for q in questions] + [""]

    if report.get("issues_by_kind"):
        lines += ["## 自检发现（需人工确认）", ""]
        for kind, count in report["issues_by_kind"].items():
            lines.append(f"- `{kind}` × {count}")
        lines.append("")
    return "\n".join(lines)


def write_csv(path: Path, notes: dict, report: dict) -> None:
    card = notes.get("paper_card") or {}
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["kind", "id", "section", "heading", "text", "evidence", "page"])
        for key, value in card.items():
            w.writerow(["card", key, "", "", value, "", ""])
        for block in notes.get("blocks") or []:
            for field, value in (block.get("fields") or {}).items():
                if value:
                    w.writerow(["field", block.get("block_id"), block.get("section_id"),
                                block.get("heading"), f"{field}: {value}", "", block.get("page")])
        for claim in notes.get("claims") or []:
            ev = " ".join(e.get("segment_id") or "" for e in (claim.get("evidence") or []))
            pages = ",".join(str(e.get("page")) for e in (claim.get("evidence") or []))
            w.writerow(["claim", claim.get("id"), claim.get("section_id"), "",
                        claim.get("text"), ev, pages])


def write_claims(path: Path, notes: dict, seg_index: dict) -> None:
    with path.open("w", encoding="utf-8-sig") as fh:
        for claim in notes.get("claims") or []:
            ev = []
            for e in claim.get("evidence") or []:
                seg = seg_index.get(e.get("segment_id") or "", {})
                ev.append({"segment_id": e.get("segment_id"), "quote": e.get("quote"),
                           "page": e.get("page") or seg.get("page")})
            fh.write(json.dumps({
                "id": claim.get("id"), "text": claim.get("text"),
                "kind": claim.get("kind"), "section_id": claim.get("section_id"),
                "confidence": claim.get("confidence"), "evidence": ev,
            }, ensure_ascii=False) + "\n")


def build_result(notes: dict, segments_data: dict, report: dict, case_id) -> dict:
    return {
        "case_id": case_id,
        "status": "ok" if report["status"] == "passed" else report["status"],
        "document": segments_data.get("source", {}),
        "paper_card": notes.get("paper_card") or {},
        "blocks": notes.get("blocks") or [],
        "claims": notes.get("claims") or [],
        "concepts": notes.get("concepts") or [],
        "limitations": notes.get("limitations") or [],
        "open_questions": notes.get("open_questions") or [],
        "checks": report,
        "quality": segments_data.get("quality", {}),
        "uncertainty": segments_data.get("uncertainty", []),
        "changes": segments_data.get("changes", []),
        "artifacts": {"notes": "notes.md", "csv": "notes.csv",
                      "claims": "claims.jsonl", "segments": "segments.json"},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--notes", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    segments_data = read_json(args.segments)
    notes = read_json(args.notes)
    report = checker.run(notes, segments_data)

    args.out.mkdir(parents=True, exist_ok=True)
    case_id = None
    if args.case and Path(args.case).exists():
        try:
            case = read_json(Path(args.case))
            case_id = case.get("case_id") or case.get("id")
        except Exception:
            case_id = None

    (args.out / "notes.md").write_text(render_md(notes, report), encoding="utf-8")
    write_csv(args.out / "notes.csv", notes, report)
    seg_index = {s["id"]: s for s in segments_data.get("segments") or []}
    write_claims(args.out / "claims.jsonl", notes, seg_index)
    write_json(args.out / "segments.json", segments_data)
    write_json(args.out / "checks.json", report)
    result = build_result(notes, segments_data, report, case_id)
    result = contract.apply(result, getattr(args, "case", None))
    write_json(args.out / "result.json", result)

    print(json.dumps({
        "status": result["status"],
        "blocks": len(result["blocks"]),
        "claims": len(result["claims"]),
        "coverage": report["structure"]["coverage"],
        "issues": report["issues_by_kind"],
        "out": str(args.out),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
