#!/usr/bin/env python3
"""Render the methods and experiments sections with their audit tables.

Outputs:
  methods.md      steps, setup, parameters, results claims, reproducibility, limits
  params.csv      parameter -> value -> scope -> source
  claims.csv      claim -> references -> metric -> verdict
  result.json     structured result + check report

Usage:
  python build_method.py --methods work/methods.json --facts work/facts.json \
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

import check_method as checker
from method_common import norm

SECTION_TITLES = {
    "steps": "方法步骤", "data": "数据集与划分", "training": "训练设置",
    "evaluation": "评测设置", "baselines": "对照实验", "ablation": "消融实验",
    "reproducibility": "可复现性", "limitations": "限制条件",
}


def render(methods: dict, facts: dict, report: dict) -> str:
    paper = methods.get("paper") or {}
    lines = [f"# {norm(paper.get('title') or '方法与实验')}", ""]
    if paper.get("venue") or paper.get("year"):
        lines += [f"> {norm(str(paper.get('venue') or ''))} {norm(str(paper.get('year') or ''))}".strip(), ""]
    lines += [f"> 段落 {report['sections']} · 参数 {report['params']} · "
              f"论断 {report['claims']} · 检查 **{report['status']}**", ""]

    order = ["steps", "data", "training", "evaluation", "baselines", "ablation",
             "reproducibility", "limitations"]
    sections = {s.get("role"): s for s in methods.get("sections") or []}
    for role in order:
        section = sections.get(role)
        if not section:
            continue
        lines += [f"## {SECTION_TITLES.get(role, role)}", ""]
        if role == "steps":
            for index, step in enumerate(section.get("steps") or [], start=1):
                lines.append(f"{index}. **输入**：{norm(step.get('input'))}　"
                             f"**操作**：{norm(step.get('operation'))}　"
                             f"**输出**：{norm(step.get('output'))}")
            lines.append("")
            continue
        if section.get("text"):
            lines += [norm(section["text"]), ""]
        if role == "reproducibility":
            for field, label in (("command", "命令"), ("code", "代码版本"),
                                 ("env", "环境"), ("data_access", "数据获取")):
                if section.get(field):
                    lines.append(f"- **{label}**：`{norm(section[field])}`"
                                 if field == "command" else f"- **{label}**：{norm(section[field])}")
            lines.append("")

    if methods.get("params"):
        lines += ["### 参数表", "", "| 参数 | 取值 | 作用范围 | 来源 |", "|-|-|-|-|"]
        for param in methods["params"]:
            lines.append(f"| {norm(param.get('name'))} | {norm(str(param.get('value')))} "
                         f"{norm(param.get('unit') or '')} | {norm(param.get('scope') or '')} | "
                         f"`{norm(param.get('source') or '')}` |")
        lines.append("")

    if methods.get("claims"):
        lines += ["### 实验论断与结果对账", "",
                  "| 编号 | 论断 | 引用结果 | 指标 |", "|-|-|-|-|"]
        for claim in methods["claims"]:
            refs = ", ".join(str(r) for r in claim.get("refs") or []) or "—"
            lines.append(f"| {claim.get('id')} | {norm(claim.get('text'))} | {refs} | "
                         f"{claim.get('metric') or '—'} |")
        lines.append("")

    if facts.get("results"):
        lines += ["### 结果表（事实底稿）", "", "| id | 模型 | " +
                  " | ".join(sorted({k for row in facts["results"] for k in row
                                     if k not in ("id", "model")})) + " |",
                  "|-|-|-|"]
        metrics = sorted({k for row in facts["results"] for k in row if k not in ("id", "model")})
        for row in facts["results"]:
            cells = " | ".join(str(row.get(m, "—")) for m in metrics)
            lines.append(f"| {row.get('id')} | {norm(str(row.get('model') or ''))} | {cells} |")
        lines.append("")

    if methods.get("limitations"):
        lines += ["### 限制与失效场景", ""]
        for limitation in methods["limitations"]:
            scenario = norm(limitation.get("failure_scenario") or "")
            lines.append(f"- {norm(limitation.get('text'))}"
                         + (f"（失效场景：{scenario}）" if scenario else ""))
        lines.append("")

    if methods.get("uncertainties"):
        lines += ["### 需作者确认", ""] + [f"- {norm(u)}" for u in methods["uncertainties"]] + [""]

    if report.get("issues_by_kind"):
        lines += ["### 自检发现", ""]
        for kind, count in report["issues_by_kind"].items():
            lines.append(f"- `{kind}` × {count}")
        lines.append("")
    return "\n".join(lines)


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--methods", type=Path, required=True)
    ap.add_argument("--facts", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    methods = json.loads(args.methods.read_text(encoding="utf-8-sig"))
    facts = json.loads(args.facts.read_text(encoding="utf-8-sig"))
    report = checker.check(methods, facts)
    if args.strict and report["status"] == "partial":
        report["status"] = "failed"

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "methods.md").write_text(render(methods, facts, report), encoding="utf-8")
    write_csv(args.out / "params.csv",
              ["name", "value", "unit", "scope", "source"],
              [[norm(p.get("name")), norm(str(p.get("value"))), norm(p.get("unit") or ""),
                norm(p.get("scope") or ""), norm(p.get("source") or "")]
               for p in methods.get("params") or []])
    write_csv(args.out / "claims.csv",
              ["id", "text", "refs", "metric", "higher_is_better"],
              [[c.get("id"), norm(c.get("text")), "|".join(str(r) for r in c.get("refs") or []),
                c.get("metric") or "", c.get("higher_is_better", True)]
               for c in methods.get("claims") or []])
    (args.out / "checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                          encoding="utf-8")

    result = {
        "case_id": _case_id(args.case),
        "status": "ok" if report["status"] == "passed" else report["status"],
        "paper": methods.get("paper"),
        "sections": methods.get("sections"),
        "params": methods.get("params"),
        "claims": methods.get("claims"),
        "limitations": methods.get("limitations"),
        "uncertainties": methods.get("uncertainties") or [],
        "facts_summary": {"config_keys": sorted((facts.get("config") or {}).keys()),
                          "datasets": [d.get("name") for d in facts.get("datasets") or []],
                          "results": len(facts.get("results") or [])},
        "checks": report,
        "artifacts": {"methods": "methods.md", "params": "params.csv",
                      "claims": "claims.csv"},
    }
    result = contract.apply(result, getattr(args, "case", None))
    (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    print(json.dumps({"status": result["status"], "sections": report["sections"],
                      "params": report["params"], "claims": report["claims"],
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
