#!/usr/bin/env python3
"""Apply edits, verify them, and export an auditable polish report.

Outputs:
  polished.md   the revised manuscript, with the changed sentences marked
  edits.md      one row per edit: before, after, type, reason, risk, verdict
  edits.csv     the same rows for spreadsheets
  result.json   the structured result the platform reads, including the check report

Usage:
  python build_polish.py --units work/units.json --edits work/edits.json \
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

import check_edits as checker
from pol_common import lint, norm


def build_text(units_data: dict, edits_data: dict) -> tuple[str, dict]:
    edits = {e.get("id"): e for e in edits_data.get("edits") or []}
    lines: list[str] = []
    applied = {}
    for paragraph in units_data.get("paragraphs") or []:
        pid = paragraph["id"]
        unit_ids = [u["id"] for u in units_data["units"] if u["paragraph"] == pid]
        if paragraph.get("kind") == "heading":
            lines.append(f"## {paragraph['text']}")
            lines.append("")
            continue
        pieces = []
        for uid in unit_ids:
            edit = edits.get(uid)
            if edit:
                pieces.append(edit.get("revised") or "")
                applied[uid] = edit
            else:
                unit = next(u for u in units_data["units"] if u["id"] == uid)
                pieces.append(unit["text"])
        lines.append(" ".join(pieces).strip())
        lines.append("")
    return "\n".join(lines).strip() + "\n", applied


def render_edits_md(units_data: dict, edits_data: dict, report: dict) -> str:
    units = {u["id"]: u for u in units_data.get("units") or []}
    lines = ["# 润色报告", "",
             f"> 文体：{report.get('register')} · 编辑 {report.get('edits')} 处 · "
             f"机械问题 {report.get('lint_before')} → {report.get('lint_after')} · "
             f"状态 **{report.get('status')}**", ""]
    lines += ["| 单元 | 类型 | 风险 | 原文 | 改后 | 理由 | 检查 |",
              "|-|-|-|-|-|-|-|"]
    for edit in edits_data.get("edits") or []:
        uid = edit.get("id")
        before = norm((units.get(uid) or {}).get("text") or "")
        after = norm(edit.get("revised") or "")
        verdict = next((v for v in report.get("verdicts") or [] if v["id"] == uid), {})
        issues = "、".join(verdict.get("issues") or []) or "—"
        lines.append(
            f"| `{uid}` | {', '.join(edit.get('types') or [])} | {edit.get('risk')} | "
            f"{before.replace('|', chr(92) + '|')} | {after.replace('|', chr(92) + '|')} | "
            f"{norm(edit.get('reason') or '').replace('|', chr(92) + '|')} | {issues} |")
    lines.append("")
    if report.get("issues_by_kind"):
        lines += ["## 自检发现", ""]
        for kind, count in report["issues_by_kind"].items():
            lines.append(f"- `{kind}` × {count}")
        lines.append("")
    return "\n".join(lines)


def write_csv(path: Path, units_data: dict, edits_data: dict, report: dict) -> None:
    units = {u["id"]: u for u in units_data.get("units") or []}
    verdicts = {v["id"]: v for v in report.get("verdicts") or []}
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "types", "risk", "original", "revised", "reason",
                    "lint_before", "lint_after", "issues"])
        for edit in edits_data.get("edits") or []:
            uid = edit.get("id") or ""
            verdict = verdicts.get(uid) or {}
            w.writerow([uid, "|".join(edit.get("types") or []), edit.get("risk"),
                        (units.get(uid) or {}).get("text"), edit.get("revised"),
                        edit.get("reason"), "|".join(verdict.get("lint_before") or []),
                        "|".join(verdict.get("lint_after") or []),
                        "|".join(verdict.get("issues") or [])])



def _segment(manuscript: Path) -> dict:
    """Split a raw manuscript into sentence units using the skill's own ingest."""
    from ingest import ingest  # local module

    return ingest(manuscript)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--units", type=Path, default=None)
    ap.add_argument("--edits", type=Path, default=None)
    ap.add_argument("--manuscript", type=Path, default=None,
                    help="raw .md/.txt/.tex manuscript; segments internally when --units is absent")
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    if args.units is None:
        if args.manuscript is None:
            raise SystemExit("pass --units units.json or --manuscript raw-manuscript")
        # one command on the raw case input, so the run cannot die on a missing intermediate
        units_data = _segment(args.manuscript)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "units.json").write_text(json.dumps(units_data, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    else:
        units_data = json.loads(args.units.read_text(encoding="utf-8-sig"))

    if args.edits is None:
        # no agent-written edits yet: report what the linter found and hand back a
        # fillable template instead of failing the whole run
        edits_data = {"edits": []}
        report = checker.run(units_data, edits_data)
        report["status"] = "partial"
        report.setdefault("uncertainty", []).append(
            "no edits.json supplied: the linter findings are listed and edits.template.json is "
            "generated, but no sentence was actually revised")
        template = []
        for unit in (units_data.get("units") or []):
            for hit in (unit.get("lint") or []):
                if len(template) >= 40:
                    break
                template.append({"unit_id": unit.get("id"),
                                 "before": unit.get("text"),
                                 "after": "",
                                 "type": hit.get("kind"),
                                 "reason": hit.get("hint")})
            if len(template) >= 40:
                break
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "edits.template.json").write_text(
            json.dumps({"edits": template}, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        edits_data = json.loads(args.edits.read_text(encoding="utf-8-sig"))
        report = checker.run(units_data, edits_data)
    if args.strict and report["status"] == "partial":
        report["status"] = "failed"

    args.out.mkdir(parents=True, exist_ok=True)
    polished, applied = build_text(units_data, edits_data)
    (args.out / "polished.md").write_text(polished, encoding="utf-8")
    (args.out / "edits.md").write_text(
        render_edits_md(units_data, edits_data, report), encoding="utf-8")
    write_csv(args.out / "edits.csv", units_data, edits_data, report)
    (args.out / "checks.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (args.out / "units.json").write_text(
        json.dumps(units_data, ensure_ascii=False, indent=1), encoding="utf-8")

    result = {
        "case_id": _case_id(args.case),
        "status": "ok" if report["status"] == "passed" else report["status"],
        "register": report["register"],
        "source": units_data.get("source"),
        "stats": {
            "units": report["units"],
            "prose_units": report["prose_units"],
            "edits": report["edits"],
            "coverage": report["coverage"],
            "lint_before": report["lint_before"],
            "lint_after": report["lint_after"],
            "lint_fixed": report["lint_fixed"],
        },
        "edits": edits_data.get("edits") or [],
        "checks": report,
        "artifacts": {"polished": "polished.md", "edits_md": "edits.md",
                      "edits_csv": "edits.csv", "units": "units.json"},
    }
    result = contract.apply(result, getattr(args, "case", None))
    (args.out / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"status": result["status"], "edits": report["edits"],
                      "coverage": report["coverage"],
                      "lint": f"{report['lint_before']} → {report['lint_after']}",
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
