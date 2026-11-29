#!/usr/bin/env python3
"""Render the introduction with numbered citations, plus the audit tables.

Outputs:
  introduction.md   the text, citations rendered as [n] in pool order
  related-work.md   the grouped comparison table
  claims.csv        sentence -> role -> citations -> claim type
  coverage.csv      pool entry -> cited? -> where
  result.json       structured result + check report

Usage:
  python build_intro.py --intro work/intro.json --pool work/pool.json \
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

import check_intro as checker
from intro_common import load_pool, norm, render_citation


def render_intro(doc: dict, pool: dict) -> str:
    lines: list[str] = []
    title = norm((doc.get("paper") or {}).get("title") or "Introduction")
    lines += [f"# {title}", "", "## 1. Introduction", ""]
    for paragraph in doc.get("paragraphs") or []:
        pieces = []
        for sentence in paragraph.get("sentences") or []:
            text = norm(sentence.get("text") or "")
            citation = render_citation(sentence.get("citations") or [], pool)
            if citation:
                text = _attach(text, citation)
            pieces.append(text)
        if pieces:
            lines.append(" ".join(pieces).strip())
            lines.append("")
    if doc.get("groups"):
        lines += ["### 相关工作分组", ""]
        for group in doc["groups"]:
            keys = ", ".join(render_citation([k], pool) or k for k in group.get("papers") or [])
            lines.append(f"- **{norm(group.get('theme'))}**（{keys}）：{norm(group.get('comparison'))}")
        lines.append("")
    if doc.get("contributions"):
        lines += ["### 本文贡献", ""]
        for index, contribution in enumerate(doc["contributions"], start=1):
            mapping = contribution.get("maps_to") or {}
            where = "，".join(f"{k}: {v}" for k, v in mapping.items() if v)
            lines.append(f"{index}. {norm(contribution.get('text'))}"
                         + (f"（对应 {where}）" if where else ""))
        lines.append("")
    return "\n".join(lines)


def _attach(text: str, citation: str) -> str:
    """Put the citation before the final period, where a reader expects it."""
    text = text.rstrip()
    if text.endswith("."):
        return text[:-1].rstrip() + " " + citation + "."
    return text + " " + citation


def render_related(doc: dict, pool: dict) -> str:
    lines = ["# 相关工作（按主题分组）", "",
             "| 主题 | 代表工作 | 比较维度与取舍 |", "|-|-|-|"]
    for group in doc.get("groups") or []:
        papers = "；".join(
            f"{pool[k]['title'][:48] if k in pool else k}"
            + (f" ({pool[k]['year']})" if k in pool and pool[k].get("year") else "")
            for k in group.get("papers") or [])
        lines.append(f"| {norm(group.get('theme'))} | {papers} | "
                     f"{norm(group.get('comparison'))} |")
    lines.append("")
    return "\n".join(lines)


def write_claims(path: Path, doc: dict, pool: dict) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["role", "sentence", "claim_type", "citations", "rendered", "evidence"])
        for paragraph in doc.get("paragraphs") or []:
            for sentence in paragraph.get("sentences") or []:
                keys = sentence.get("citations") or []
                w.writerow([paragraph.get("role"), norm(sentence.get("text")),
                            sentence.get("claim_type"), "|".join(keys),
                            render_citation(keys, pool),
                            norm(str(sentence.get("result") or ""))])


def write_coverage(path: Path, doc: dict, pool: dict) -> None:
    used: dict[str, list[str]] = {}
    for paragraph in doc.get("paragraphs") or []:
        for sentence in paragraph.get("sentences") or []:
            for key in sentence.get("citations") or []:
                used.setdefault(key, []).append(paragraph.get("role") or "")
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["key", "title", "year", "must_cite", "cited", "roles"])
        for key, entry in pool.items():
            w.writerow([key, entry.get("title"), entry.get("year"),
                        entry.get("must_cite"), key in used,
                        "|".join(sorted(set(used.get(key, []))))])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--intro", type=Path, required=True)
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    doc = json.loads(args.intro.read_text(encoding="utf-8-sig"))
    pool = load_pool(json.loads(args.pool.read_text(encoding="utf-8-sig")))
    report = checker.check(doc, pool)
    if args.strict and report["status"] == "partial":
        report["status"] = "failed"

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "introduction.md").write_text(render_intro(doc, pool), encoding="utf-8")
    (args.out / "related-work.md").write_text(render_related(doc, pool), encoding="utf-8")
    write_claims(args.out / "claims.csv", doc, pool)
    write_coverage(args.out / "coverage.csv", doc, pool)
    (args.out / "checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                          encoding="utf-8")

    result = {
        "case_id": _case_id(args.case),
        "status": "ok" if report["status"] == "passed" else report["status"],
        "paper": doc.get("paper"),
        "paragraphs": doc.get("paragraphs"),
        "groups": doc.get("groups"),
        "contributions": doc.get("contributions"),
        "coverage": {"cited": report["cited"], "pool": report["pool"],
                     "ratio": report["coverage"], "uncited": report["uncited"]},
        "checks": report,
        "artifacts": {"introduction": "introduction.md", "related": "related-work.md",
                      "claims": "claims.csv", "coverage": "coverage.csv"},
    }
    result = contract.apply(result, getattr(args, "case", None))
    (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    print(json.dumps({"status": result["status"], "paragraphs": report["paragraphs"],
                      "groups": report["groups"],
                      "contributions": report["contributions"],
                      "coverage": report["coverage"],
                      "issues": report["issues_by_kind"], "out": str(args.out)},
                     ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


def _case_id(case_arg) -> str | None:
    if not case_arg:
        return None
    path = Path(case_arg)
    if not path.exists():
        return None
    try:
        case = json.loads(path.read_text(encoding="utf-8-sig"))
        return case.get("case_id") or case.get("id")
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
