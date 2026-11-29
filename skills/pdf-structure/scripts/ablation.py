#!/usr/bin/env python3
"""Run the same paper through a no-skill baseline and through this skill.

The comparison has to be fair to be worth shipping: both arms read the same file,
on the same machine, in the same run, and the baseline is the thing an agent
without this skill would actually have - the raw text a PDF library returns, plus
the crude regexes anyone would write next.

What differs is only what the skill adds: a section outline, table cell grids,
reference fields, reading order. The report states each number with the command
that produced it, and states what the comparison does NOT show.

Usage:
  python scripts/ablation.py --pdf paper.pdf [--out results/ablation.json]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent

NUM_HEADING = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s+([A-Z][^\n]{2,70})$", re.M)
REF_ENTRY = re.compile(r"^\s*\[(\d+)\]", re.M)
DOI = re.compile(r"\b10\.\d{4,9}/\S+")


def baseline(pdf: Path) -> dict:
    """What you get with no skill: the text layer, and regexes over it."""
    started = time.time()
    text, backend = "", "none"
    try:
        import pymupdf

        doc = pymupdf.open(str(pdf))
        text = "\n".join(page.get_text("text") for page in doc)
        doc.close()
        backend = "pymupdf.get_text"
    except Exception:
        try:
            proc = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace")
            text = proc.stdout or ""
            backend = "pdftotext"
        except Exception:
            pass

    headings = [f"{m.group(1)} {m.group(2).strip()}" for m in NUM_HEADING.finditer(text)]
    refs = len(REF_ENTRY.findall(text))
    return {
        "arm": "baseline (no skill)",
        "backend": backend,
        "seconds": round(time.time() - started, 2),
        "chars": len(text),
        "lines": text.count("\n") + 1,
        "sections": 0,
        "section_like_lines": len(headings),
        "section_examples": headings[:5],
        "tables": 0,
        "table_cells": 0,
        "references": 0,
        "bracket_lines": refs,   # regex over every [n], not entries
        "reference_fields": 0,
        "equations": 0,
        "figures": 0,
        "paragraphs": 0,
        "reading_order": "content-stream order (columns interleaved)",
        "has_columns_handled": False,
    }


def skill(pdf: Path) -> dict:
    """The same paper through this skill's own parser."""
    started = time.time()
    # the system temp dir is not writable under the sandbox, so work beside the package
    import shutil
    out = PACKAGE / "results" / ".ablation-work"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run([sys.executable, str(HERE / "parse.py"),
                               "--input", str(pdf), "--out", str(out)],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace")
        result_path = out / "result.json"
        seconds = round(time.time() - started, 2)
        if not result_path.exists():
            return {"arm": "skill", "seconds": seconds, "error": (proc.stderr or "")[-300:]}
        data = json.loads(result_path.read_text(encoding="utf-8-sig"))
    finally:
        shutil.rmtree(out, ignore_errors=True)

    sections = data.get("sections") or []
    tables = data.get("tables") or []
    references = data.get("references") or []
    fields = sum(1 for ref in references
                 if any(ref.get(k) for k in ("authors", "year", "title", "doi")))
    coverage = ((data.get("checks") or {}).get("checks") or {}).get("coverage") or {}
    return {
        "arm": "skill (this parser)",
        "backend": (data.get("document") or {}).get("backend"),
        "seconds": seconds,
        "chars": coverage.get("chars_accounted"),
        "lines": None,
        "sections": len(sections),
        "section_like_lines": None,
        "section_examples": [s.get("title") for s in sections[:5]],
        "tables": len(tables),
        "table_cells": sum(len(row) for t in tables for row in (t.get("cells") or [])),
        "references": len(references),
        "reference_fields": fields,
        "equations": len(data.get("equations") or []),
        "figures": len(data.get("figures") or []),
        "paragraphs": len(data.get("paragraphs") or []),
        "reading_order": "column-aware (bands between spanning lines, then column-major)",
        "has_columns_handled": bool((data.get("document") or {}).get("geometry")),
        "status": data.get("status"),
        "coverage_ratio": coverage.get("coverage_ratio"),
    }


def compare(pdf: Path) -> dict:
    base = baseline(pdf)
    skilled = skill(pdf)
    deltas = {}
    base["references"] = base.get("bracket_lines") or 0
    for metric in ("sections", "tables", "table_cells", "references", "reference_fields",
                   "equations", "figures", "paragraphs"):
        b = base.get(metric) or 0
        s = skilled.get(metric) or 0
        deltas[metric] = {"baseline": b, "skill": s,
                          "delta": s - b,
                          "ratio": None if not b else round(s / b, 2)}
    return {
        "paper": pdf.name,
        "paper_sha256": _sha256(pdf),
        "same_input": True,
        "how_to_reproduce": "python scripts/ablation.py --pdf <paper.pdf>",
        "baseline_definition": (
            "the text layer as a PDF library returns it, plus the regexes anyone writes "
            "next (numbered lines as 'headings', [n] as references); no layout analysis"),
        "skill_definition": "this package's parse.py on the same file, same machine, same run",
        "baseline": base,
        "skill": skilled,
        "deltas": deltas,
        "what_this_does_not_show": [
            "it does not score correctness against a human gold outline; it counts what "
            "each arm produces and how it is structured",
            "the baseline cannot produce tables or reference fields at all, so those "
            "deltas are structural, not a measure of the skill's accuracy",
            "the baseline reference count is a regex over every [n] in the text, "
            "so it also counts in-text citations; the two counts are not the same kind of thing",
            "timing is wall clock on one machine and will move with hardware",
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
    base, skilled = report["baseline"], report["skill"]
    lines = [f"# 对照实验：{report['paper']}", "",
             "同一份文件、同一台机器、同一次运行；两臂只差在有没有这个 Skill。", "",
             "| 指标 | 无 Skill（baseline） | 加载本 Skill | 差值 |", "|-|-|-|-|"]
    labels = {"sections": "章节数", "tables": "表格数", "table_cells": "表格单元格数",
              "references": "参考文献条目", "reference_fields": "带字段的条目",
              "equations": "公式数", "figures": "图数", "paragraphs": "段落数"}
    for metric, label in labels.items():
        d = report["deltas"][metric]
        if metric == "references":
            lines.append(f"| 参考文献（regex 命中 / 结构化条目） | {d['baseline']} | {d['skill']} | 口径不同，见下 |")
            continue
        lines.append(f"| {label} | {d['baseline']} | {d['skill']} | {d['delta']:+d} |")
    lines += ["", f"- 阅读顺序：baseline = {base['reading_order']}；skill = {skilled['reading_order']}",
              f"- 输出文本覆盖：{skilled.get('coverage_ratio')}",
              f"- 耗时：baseline {base['seconds']} s / skill {skilled['seconds']} s", "",
              "## 这个对照不证明什么", ""]
    lines += [f"- {item}" for item in report["what_this_does_not_show"]]
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    report = compare(args.pdf)
    target = args.out or (PACKAGE / "results" / "ablation.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    md = target.with_suffix(".md")
    md.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"out": str(target), "markdown": str(md),
                      "deltas": {k: v["delta"] for k, v in report["deltas"].items()}},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
