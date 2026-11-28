#!/usr/bin/env python3
"""Same paper, two arms: slides without this skill, and slides with it.

The baseline is what an agent without the pipeline does: chunk the text, use the
first line as a title, drop the rest in as bullets. No evidence map, no plan
validation, no notes, no preview. The skill arm runs the real pipeline on the same
paper with the same case constraints.

The report states what the comparison does not show, because "8 vs 5 slides" is not
by itself an argument that the 8 are better.

Usage:
  python scripts/ablation.py [--paper PATH] [--out results/ablation.json]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
DEFAULT_PAPER = PACKAGE / "examples" / "example-input" / "paper.md"
DEFAULT_PLAN = PACKAGE / "examples" / "example-plan.json"


def _text(value) -> str:
    """Flatten whatever the plan stores (str, list, dict) into searchable text."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(_text(v) for v in value)
    if isinstance(value, dict):
        return " ".join(_text(v) for v in value.values())
    return "" if value is None else str(value)


def baseline(paper: Path, max_slides: int = 8) -> dict:
    """No-skill slides: paragraph chunks with the first line as a title."""
    started = time.time()
    text = paper.read_text(encoding="utf-8", errors="replace")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    slides = []
    for block in blocks[:max_slides]:
        lines = [ln.strip("# ").strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        slides.append({"title": " ".join(lines[0].split()[:10]),
                       "bullets": lines[1:4], "evidence": [], "notes": ""})
    return {
        "arm": "baseline (no skill)",
        "seconds": round(time.time() - started, 2),
        "slides": len(slides),
        "slides_with_evidence": 0,
        "evidence_links": 0,
        "slides_with_notes": 0,
        "previews": 0,
        "plan_validated": False,
        "sample_titles": [s["title"][:40] for s in slides[:3]],
    }


def skill(paper: Path, plan: Path) -> dict:
    """The same paper through the real pipeline."""
    started = time.time()
    work = PACKAGE / "results" / ".ablation-work"
    shutil.rmtree(work, ignore_errors=True)
    case = PACKAGE / "examples" / "example-input" / "case.json"
    try:
        proc = subprocess.run([sys.executable, str(HERE / "run_pipeline.py"),
                               "--case", str(case), "--input-dir", str(paper.parent),
                               "--workdir", str(work), "--out", str(work / "out"),
                               "--plan", str(plan)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        result_path = work / "out" / "result.json"
        seconds = round(time.time() - started, 2)
        if not result_path.exists():
            return {"arm": "skill", "seconds": seconds,
                    "error": (proc.stderr or proc.stdout or "")[-300:]}
        data = json.loads(result_path.read_text(encoding="utf-8"))
        pngs = list((work / "out").rglob("*.png"))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    slides = data.get("slides") or []
    evidence = data.get("evidence_map") or []
    validation = (data.get("checks") or {}).get("validation") or {}
    return {
        "arm": "skill (paper2deck)",
        "seconds": seconds,
        "slides": len(slides),
        "slides_with_evidence": sum(1 for s in slides
                                    if _text(s.get("evidence") or s.get("evidence_ids")).strip()),
        "evidence_links": len(evidence),
        "slides_with_notes": sum(1 for s in slides if _text(s.get("notes")).strip()),
        "previews": len(pngs),
        "plan_validated": validation.get("status") == "passed",
        "status": data.get("status"),
        "sample_titles": [(s.get("title") or "")[:40] for s in slides[:3]],
    }


def compare(paper: Path, plan: Path) -> dict:
    base = baseline(paper)
    sketched = skill(paper, plan)
    deltas = {}
    for metric in ("slides", "slides_with_evidence", "evidence_links",
                   "slides_with_notes", "previews"):
        b, s = base.get(metric) or 0, sketched.get(metric) or 0
        deltas[metric] = {"baseline": b, "skill": s, "delta": s - b}
    return {
        "paper": paper.name,
        "paper_sha256": _sha256(paper),
        "plan": plan.name,
        "same_input": True,
        "how_to_reproduce": "python scripts/ablation.py",
        "baseline_definition": ("paragraph chunks, first line as title, next lines as bullets; "
                                "no plan, no evidence map, no validation, no preview"),
        "skill_definition": ("run_pipeline.py on the same paper with the same case constraints "
                             "and the bundled example plan"),
        "baseline": base,
        "skill": sketched,
        "deltas": deltas,
        "what_this_does_not_show": [
            "it does not judge whether the slides are well argued; that needs a reader",
            "the baseline plan is naive by construction, so slide count alone favours the skill",
            "evidence links and previews are structural capabilities the baseline lacks entirely, "
            "so those deltas are not an accuracy measure",
        ],
    }


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def render_markdown(report: dict) -> str:
    base, sketched = report["baseline"], report["skill"]
    rows = [("页数", "slides"), ("带证据的页", "slides_with_evidence"),
            ("证据链接数", "evidence_links"), ("带讲稿备注的页", "slides_with_notes"),
            ("渲染预览数", "previews")]
    lines = [f"# 对照实验：{report['paper']}", "",
             "同一篇论文、同一台机器、同一次运行；两臂只差在有没有这套流水线。", "",
             "| 指标 | 无 Skill | 加载本 Skill | 差值 |", "|-|-|-|-|"]
    for label, key in rows:
        d = report["deltas"][key]
        lines.append(f"| {label} | {d['baseline']} | {d['skill']} | {d['delta']:+d} |")
    lines += ["",
              f"- 计划校验：baseline 无此项；skill = {'通过' if sketched.get('plan_validated') else '未通过'}",
              f"- 耗时：baseline {base['seconds']} s / skill {sketched['seconds']} s",
              f"- 页面标题示例：baseline {base.get('sample_titles')}",
              f"　　　　　　　　skill {sketched.get('sample_titles')}", "",
              "## 这个对照不证明什么", ""]
    lines += [f"- {item}" for item in report["what_this_does_not_show"]]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paper", type=Path, default=DEFAULT_PAPER)
    ap.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    report = compare(args.paper, args.plan)
    target = args.out or (PACKAGE / "results" / "ablation.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    md = target.with_suffix(".md")
    md.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"out": str(target), "deltas": {k: v["delta"] for k, v in report["deltas"].items()}},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
