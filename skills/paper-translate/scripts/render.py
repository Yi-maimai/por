#!/usr/bin/env python3
"""Turn a translation into the deliverable: bilingual text, CSV, result.json.

The renderer runs the checker first, so a deck of translations cannot be shipped
without its verification report. It writes four things:

  bilingual.md   source/target pairs, ordered, with page and segment anchors
  translation.md target only, structure preserved
  bilingual.csv  one row per segment, for review or post-editing
  result.json    the structured result the platform reads

Usage:
  python render.py --segments work/segments.json --translation work/translation.jsonl \
      --glossary work/glossary.csv --out /app/output [--strict]
  python render.py --segments work/segments.json --scaffold work/translation.jsonl
"""
from __future__ import annotations

import contract

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_translation as checker
from glossary import load_glossary
from p2t_common import read_json, write_json

TYPE_LABEL = {
    "title": "标题", "heading": "章节标题", "abstract_heading": "摘要",
    "body": "正文", "caption": "图表题注", "table_header": "表头",
    "reference": "参考文献", "references_heading": "参考文献", "formula": "公式", "link": "链接", "front_matter": "封面信息", "figure_text": "图内文字",
    "toc_entry": "目录条目",
}


def load_translation(path: Path) -> dict:
    return checker.load_translation(path)


def scaffold(segments, path: Path) -> None:
    """Write one line per segment with an empty target, ready to be filled."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig") as fh:
        for seg in segments:
            fh.write(json.dumps({
                "id": seg["id"],
                "type": seg["type"],
                "page": seg.get("page"),
                "source": seg.get("source"),
                "target": "",
                "notes": "",
                "confidence": "",
            }, ensure_ascii=False) + "\n")


def _escape(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ")


def render_bilingual(segments, items, meta) -> str:
    lines = [f"# {meta.get('title') or '双语对照 / Bilingual'}",
             "",
             f"> 原文: `{meta.get('source_path')}` · {meta.get('pages')} 页 · "
             f"{len(segments)} 段 · 段号与原文一一对应（`s0001` 起）", ""]
    last_section = None
    for seg in segments:
        tr = (items.get(seg["id"]) or {}).get("target") or ""
        section = seg.get("section")
        if section and section != last_section:
            lines += [f"## {section}", ""]
            last_section = section
        label = TYPE_LABEL.get(seg["type"], seg["type"])
        anchor = f"s{seg['seq']:04d}"
        lines.append(f"**{anchor}**（{label} · 第 {seg.get('page')} 页）")
        lines.append("")
        lines.append(f"- 原文：{seg['source']}")
        lines.append(f"- 译文：{tr or '（未译）'}")
        note = (items.get(seg["id"]) or {}).get("notes")
        if note:
            lines.append(f"- 译注：{note}")
        lines.append("")
    return "\n".join(lines)


def render_target_only(segments, items, meta) -> str:
    lines = [f"# {meta.get('title') or '译文'}", ""]
    for seg in segments:
        tr = (items.get(seg["id"]) or {}).get("target") or ""
        if not tr:
            continue
        if seg["type"] == "heading" or seg["type"] == "abstract_heading":
            lines += [f"## {tr}", ""]
        elif seg["type"] == "references_heading":
            lines += [f"## {tr}", ""]
        elif seg["type"] == "caption":
            lines += [f"*{tr}*", ""]
        elif seg["type"] == "formula":
            lines += [f"```\n{seg['source']}\n```", ""]
        else:
            lines += [tr, ""]
    return "\n".join(lines)


def write_csv(path: Path, segments, items) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "page", "type", "section", "source", "target", "notes", "confidence"])
        for seg in segments:
            tr = items.get(seg["id"]) or {}
            w.writerow([seg["id"], seg.get("page"), seg["type"], seg.get("section") or "",
                        seg["source"], tr.get("target") or "", tr.get("notes") or "",
                        tr.get("confidence") or ""])


def render_html(segments, items, meta, report) -> str:
    """Self-contained side-by-side view: a reviewer opens one file, nothing to install."""
    issues = (report or {}).get("segments_with_issues") or {}
    rows = []
    for seg in segments:
        tr = items.get(seg["id"]) or {}
        probs = issues.get(seg["id"], {}).get("issues") or []
        cls = "row problem" if probs else "row"
        badges = "".join(
            f'<span class="badge {p["kind"]}">{p["kind"]}: {p.get("token", "")}</span>'
            for p in probs)
        note = (f'<div class="note">译注：{tr.get("notes")}</div>'
                if tr.get("notes") else "")
        rows.append(f"""
      <tr class="{cls}" id="{seg['id']}">
        <td class="meta"><a href="#{seg['id']}">s{seg['seq']:04d}</a><br>
          <span class="type">{seg['type']}</span><br>
          <span class="page">p.{seg.get('page')}</span></td>
        <td class="src">{_html(seg['source'])}</td>
        <td class="tgt">{_html(tr.get('target') or '（未译）')}{note}{badges}</td>
      </tr>""")
    stats = (report or {}).get("coverage") or {}
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{_html(meta.get('title') or '双语对照')}</title>
<style>
 body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;margin:0;padding:24px;
       background:#f7f8fa;color:#1b1f24;line-height:1.6}}
 header{{max-width:1180px;margin:0 auto 16px}}
 h1{{font-size:22px;margin:0 0 6px}}
 .sub{{color:#66707a;font-size:13px}}
 table{{border-collapse:collapse;width:100%;max-width:1180px;margin:0 auto;background:#fff;
        box-shadow:0 1px 3px rgba(0,0,0,.08)}}
 th,td{{border-bottom:1px solid #e6e9ee;padding:10px 12px;vertical-align:top;font-size:14px}}
 th{{background:#f0f3f7;position:sticky;top:0;text-align:left;font-size:13px;color:#3c4650}}
 .meta{{width:96px;color:#66707a;font-size:12px;white-space:nowrap}}
 .src{{width:46%;color:#3c4650}}
 .tgt{{width:46%}}
 .row.problem{{background:#fff7ed}}
 .badge{{display:inline-block;margin:6px 6px 0 0;padding:1px 6px;border-radius:4px;
         font-size:11px;background:#fde2c8;color:#8a4b00}}
 .note{{margin-top:6px;color:#66707a;font-size:12px}}
 .type{{background:#e8eef7;border-radius:3px;padding:0 4px}}
</style></head><body>
<header>
  <h1>{_html(meta.get('title') or '双语对照 / Bilingual')}</h1>
  <div class="sub">原文 <code>{_html(str(meta.get('source_path')))}</code> ·
    {meta.get('pages')} 页 · {len(segments)} 段 · 已译 {stats.get('translated', '?')} ·
    检查 <b>{_html((report or {}).get('status', '?'))}</b> · 段号与原文一一对应</div>
</header>
<table>
  <thead><tr><th>段号</th><th>原文</th><th>译文</th></tr></thead>
  <tbody>{''.join(rows)}
  </tbody>
</table>
</body></html>"""


def _html(text: str) -> str:
    return (str(text or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def build_result(segments_data, translation, glossary, report, meta) -> dict:
    segments = segments_data.get("segments") or []
    items = translation["items"]
    out_segments = []
    for seg in segments:
        tr = items.get(seg["id"]) or {}
        out_segments.append({
            "id": seg["id"], "seq": seg["seq"], "type": seg["type"],
            "page": seg.get("page"), "bbox": seg.get("bbox"),
            "section": seg.get("section"),
            "source": seg["source"],
            "target": tr.get("target") or "",
            "notes": tr.get("notes") or "",
            "confidence": tr.get("confidence") or "",
        })
    status = report["status"]
    return {
        "case_id": meta.get("case_id"),
        "status": "ok" if status == "passed" else ("partial" if status == "partial" else "failed"),
        "document": {
            "path": segments_data.get("source", {}).get("path"),
            "sha256": segments_data.get("source", {}).get("sha256"),
            "pages": segments_data.get("source", {}).get("pages"),
            "backend": segments_data.get("source", {}).get("backend"),
            "geometry": segments_data.get("source", {}).get("geometry"),
            "title": (segments_data.get("title") or {}).get("text")
                     if isinstance(segments_data.get("title"), dict) else segments_data.get("title"),
        },
        "segments": out_segments,
        "glossary": [{"term_en": g["term_en"], "term_zh": g.get("term_zh"),
                      "do_not_translate": g.get("do_not_translate") == "yes"}
                     for g in glossary],
        "checks": report,
        "counts": {
            "segments": len(segments),
            "translated": sum(1 for s in out_segments if s["target"]),
            "by_type": segments_data.get("counts", {}).get("by_type"),
        },
        "uncertainty": segments_data.get("uncertainty", []) + [
            f"{len(report.get('segments_with_issues') or {})} 段存在需要人工确认的问题"
        ] if report.get("segments_with_issues") else segments_data.get("uncertainty", []),
        "changes": segments_data.get("changes", []),
        "artifacts": {"bilingual": "bilingual.md", "translation": "translation.md",
                      "csv": "bilingual.csv", "html": "bilingual.html",
                      "segments": "segments.json"},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--translation", type=Path, default=None)
    ap.add_argument("--glossary", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--scaffold", type=Path, default=None,
                    help="write an empty translation file for the agent to fill")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    data = read_json(args.segments)
    segments = data.get("segments") or []

    if args.scaffold:
        scaffold(segments, args.scaffold)
        print(json.dumps({"scaffold": str(args.scaffold), "segments": len(segments)},
                         ensure_ascii=False))
        return 0

    if not args.translation:
        print(json.dumps({"error": "--translation is required unless --scaffold is used"}))
        return 2
    translation = load_translation(args.translation)
    glossary = load_glossary(args.glossary) if args.glossary else []
    report = checker.run(segments, translation, glossary, args.strict)

    args.out.mkdir(parents=True, exist_ok=True)
    meta = {"case_id": None, "source_path": data.get("source", {}).get("path"),
            "pages": data.get("source", {}).get("pages"),
            "title": (data.get("title") or {}).get("text")
                     if isinstance(data.get("title"), dict) else data.get("title")}
    # the first segment is the paper title when segmentation found one
    if segments and segments[0].get("type") == "title":
        meta["title"] = segments[0]["source"]
    if args.case and Path(args.case).exists():
        try:
            case = read_json(Path(args.case))
            meta["case_id"] = case.get("case_id") or case.get("id")
        except Exception:
            pass

    (args.out / "bilingual.md").write_text(
        render_bilingual(segments, translation["items"], meta), encoding="utf-8")
    (args.out / "translation.md").write_text(
        render_target_only(segments, translation["items"], meta), encoding="utf-8")
    (args.out / "bilingual.html").write_text(
        render_html(segments, translation["items"], meta, report), encoding="utf-8")
    write_csv(args.out / "bilingual.csv", segments, translation["items"])

    result = build_result(data, translation, glossary, report, meta)
    result["artifacts"]["segments"] = "segments.json"
    write_json(args.out / "segments.json", data)
    write_json(args.out / "checks.json", report)
    result = contract.apply(result, getattr(args, "case", None))
    write_json(args.out / "result.json", result)

    print(json.dumps({
        "status": result["status"],
        "segments": result["counts"]["segments"],
        "translated": result["counts"]["translated"],
        "checks": report["status"],
        "issues": report["issues_by_kind"],
        "glossary_pass": report["glossary"]["pass"],
        "out": str(args.out),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
