#!/usr/bin/env python3
"""Same draft, two arms: write it out, or write it out and check it.

The baseline is what an agent without this skill produces - it assembles the .tex
and stops. The skill arm assembles the same draft and runs the checker, so the
difference is exactly the checking layer.

To keep the comparison meaningful the draft carries three defects that really do
break a LaTeX build (an unescaped percent that comments out a sentence, a \\ref
with no matching \\label, and \\toprule without booktabs). Afterwards the checker is
run on the *baseline* output too, which proves the defects are real rather than
imagined - the baseline arm just never looks.

Usage:
  python scripts/ablation.py [--out results/ablation.json]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
sys.path.insert(0, str(HERE))

import check_tex  # noqa: E402
import build_tex  # noqa: E402

# a minimal manuscript with three classic defects, each one a real build problem
TRAPPED = {
    "documentclass": "article",
    "packages": ["amsmath", "graphicx", "hyperref"],      # booktabs deliberately absent
    "title": "A draft with three defects",
    "authors": [{"name": "A. Author"}],
    "abstract": "The ensemble reaches 3.57% top-5 error on the test set, and we "
                "then continue the sentence for several more words so the swallow "
                "is visible.",
    "sections": [
        {"title": "Method", "label": "sec:method",
         "content": "As shown in Section~\\ref{sec:results} we train the model.",  # undefined ref
         "tables": [{"caption": "Results.", "label": "tab:r", "spec": "lc",
                     "header": ["Model", "Error"],
                     "rows": [["ResNet", "21.7"], ["VGG", "28.1"]]}]},
    ],
    "bibliography": [{"key": "he2016", "type": "inproceedings",
                      "author": "He, Kaiming", "title": "Deep residual learning",
                      "booktitle": "CVPR", "year": "2016"}],
    "build": {"engine": "pdflatex", "version": "TeX Live 2023", "rounds": 3},
}

DEFECTS = [
    ("comment_swallows_text", "abstract: unescaped % comments out the rest of the sentence"),
    ("undefined_reference", "Section~\\ref{sec:results} has no matching \\label"),
    ("missing_package", "\\toprule used while booktabs is not loaded"),
]


def write_project(paper: dict, out: Path) -> None:
    build_tex.write_project(paper, out)


def run() -> dict:
    work = PACKAGE / "results" / ".ablation-work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    result: dict = {"case": "trapped draft", "defects_seeded": len(DEFECTS),
                    "defects": [{"kind": k, "why": w} for k, w in DEFECTS],
                    "how_to_reproduce": "python scripts/ablation.py"}

    try:
        # arm A: assemble and stop, the way an unchecked pipeline does
        started = time.time()
        baseline_dir = work / "baseline"
        write_project(TRAPPED, baseline_dir)
        result["baseline"] = {
            "arm": "baseline (write only)",
            "seconds": round(time.time() - started, 2),
            "reported_problems": 0,
            "files": sorted(p.name for p in baseline_dir.rglob("*") if p.is_file()),
            "note": "no checker is run, so nothing is reported",
        }
        # prove the defects are real: run the checker on the baseline output
        after = check_tex.check(baseline_dir, "off", "main.tex")
        result["baseline"]["defects_present_when_checked"] = after["issues_by_kind"]

        # arm B: the same draft through the skill
        started = time.time()
        skill_dir = work / "skill"
        write_project(TRAPPED, skill_dir)
        report = check_tex.check(skill_dir, "off", "main.tex")
        preview = build_tex.render_source_preview(skill_dir, skill_dir / "preview.png", TRAPPED)
        result["skill"] = {
            "arm": "skill (build + check)",
            "seconds": round(time.time() - started, 2),
            "reported_problems": sum(report["issues_by_kind"].values()),
            "issues_by_kind": report["issues_by_kind"],
            "status": report["status"],
            "file_line_reported": any(i.get("line") for i in report["issues"]),
            "preview": preview.get("preview_kind"),
            "files": sorted(p.name for p in skill_dir.rglob("*") if p.is_file()),
        }

        seeded = {k for k, _ in DEFECTS}
        detected = set(report["issues_by_kind"]) & seeded
        result["detected_by_skill"] = sorted(detected)
        result["detected_by_baseline"] = 0
        result["coverage_of_seeded_defects"] = round(len(detected) / max(1, len(seeded)), 2)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    result["what_this_does_not_show"] = [
        "three defects are a small, hand-picked set; it measures whether the checker "
        "notices this class of problem, not how many problems exist in real drafts",
        "the baseline arm is not judged on taste: it produces the same .tex, it simply "
        "does not look for problems",
        "the preview is drawn from the source because this machine has no TeX engine; "
        "it is not the compiled PDF",
    ]
    return result


def render_markdown(report: dict) -> str:
    lines = ["# 对照实验：同一份含缺陷的草稿", "",
             "两臂产出的 `.tex` 完全相同；差别只在于**有没有跑检查**。", "",
             "| 指标 | 无 Skill（只写出） | 加载本 Skill（写出并检查） |",
             "|-|-|-|",
             f"| 注入缺陷数 | {report['defects_seeded']} | {report['defects_seeded']} |",
             f"| 主动报告的问题 | {report['baseline']['reported_problems']} | "
             f"{report['skill']['reported_problems']} |",
             f"| 命中注入缺陷 | {report['detected_by_baseline']} | "
             f"{len(report['detected_by_skill'])} |",
             f"| 是否给出文件:行号 | 否 | {'是' if report['skill']['file_line_reported'] else '否'} |",
             f"| 检查状态 | — | {report['skill']['status']} |", "",
             "## 注入的三个缺陷", ""]
    for item in report["defects"]:
        lines.append(f"- `{item['kind']}` — {item['why']}")
    lines += ["",
              "验证这些缺陷是真的：把检查器事后跑在 **baseline 的输出** 上，同样报出：", "",
              "```json",
              json.dumps(report["baseline"].get("defects_present_when_checked", {}),
                         ensure_ascii=False),
              "```", "",
              "也就是说 baseline 不是「没缺陷」，是「不看」。", "",
              "## 这个对照不证明什么", ""]
    lines += [f"- {item}" for item in report["what_this_does_not_show"]]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    report = run()
    target = args.out or (PACKAGE / "results" / "ablation.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    md = target.with_suffix(".md")
    md.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"out": str(target),
                      "seeded": report["defects_seeded"],
                      "baseline_reported": report["baseline"]["reported_problems"],
                      "skill_reported": report["skill"]["reported_problems"],
                      "detected": report["detected_by_skill"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
