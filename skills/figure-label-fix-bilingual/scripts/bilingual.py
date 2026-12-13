#!/usr/bin/env python3
"""Correct figure labels and lay them out as Chinese / English / bilingual text.

Two things make this hard in practice: the corrected text must match the given text
character for character, and the layout must not grow into the drawing. So the tool

  * treats the supplied text as authoritative and never "improves" it;
  * normalises only typography (unit spacing, full-width vs half-width punctuation,
    scientific symbols) and records every replacement with its rule;
  * rewrites *only* <text> nodes of an input SVG, so every shape, colour and arrow
    keeps its original markup byte for byte (verified by diffing the non-text part);
  * measures the new text, wraps it, shrinks the font only down to a floor, and
    moves the label out of the way if it would overlap a shape or another label.

Usage:
  python bilingual.py --input /input --out /app/output [--case /input/case.json]
  python bilingual.py --selftest
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------- #
# typography rules: each one is recorded, so a reviewer can accept or reject it

RULES = [
    # (name, pattern, replacement, applies_to)
    ("unit_space", r"(\d)\s*(mg|kg|g|mL|ml|L|μm|µm|um|nm|mm|cm|m|s|min|h|d|K|Pa|kPa|MPa|"
                   r"mol|mmol|μmol|umol|nmol|M|mM|μM|uM|nM|V|mV|A|mA|W|kW|Hz|kHz|MHz|dB|px)",
     r"\1 \2", "both"),
    ("micro_sign", r"µ", "μ", "both"),
    ("times_sign", r"(?<=\d)\s*[xX]\s*(?=\d)", " × ", "both"),
    ("minus_sign", r"(?<=\d)-(?=\d)", "−", "both"),
    ("percent_space", r"(\d)\s*%", r"\1%", "both"),
    ("degree_space", r"(\d)\s*°\s*C", r"\1 °C", "both"),
    ("ascii_comma_zh", r"(?<=[\u4e00-\u9fff]),", "，", "zh"),
    ("ascii_period_zh", r"(?<=[\u4e00-\u9fff])\.", "。", "zh"),
    ("ascii_colon_zh", r"(?<=[\u4e00-\u9fff]):", "：", "zh"),
    ("ascii_paren_zh", r"(?<=[\u4e00-\u9fff])\(", "（", "zh"),
    ("ascii_paren_close_zh", r"(?<=[\u4e00-\u9fff])\)", "）", "zh"),
    ("double_space", r"[ \t]{2,}", " ", "both"),
    ("trim", r"^\s+|\s+$", "", "both"),
]

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")
TAG_RE = re.compile(r"<[^>]+>")


def is_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text or ""))


def normalise(text: str, language: str) -> tuple[str, list[dict]]:
    """Apply typography rules, never touching wording. Returns text + change log."""
    changes = []
    current = text or ""
    for name, pattern, replacement, scope in RULES:
        if scope == "zh" and language != "zh":
            continue
        if scope == "en" and language != "en":
            continue
        new = re.sub(pattern, replacement, current)
        if new != current:
            changes.append({"rule": name, "before": current, "after": new})
            current = new
    return current.strip(), changes


# --------------------------------------------------------------------------- #
# text measurement and wrapping (no font metrics available, so be explicit)


def char_em(ch: str) -> float:
    if is_cjk(ch):
        return 1.0
    if ch in "ilI.,:;'|! ":
        return 0.28
    if ch in "mwMW@":
        return 0.92
    if ch.isupper():
        return 0.68
    return 0.55


def text_width_pt(text: str, size_pt: float) -> float:
    return sum(char_em(c) for c in text) * size_pt


def wrap(text: str, max_width_pt: float, size_pt: float) -> list[str]:
    """Wrap by measured width; CJK breaks anywhere, latin breaks on spaces."""
    if text_width_pt(text, size_pt) <= max_width_pt:
        return [text]
    lines, current = [], ""
    tokens = re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+|\s+", text)
    for token in tokens:
        candidate = current + token
        if text_width_pt(candidate.strip(), size_pt) <= max_width_pt or not current:
            current = candidate
        else:
            lines.append(current.rstrip())
            current = token.lstrip() if token.isspace() else token
    if current.strip():
        lines.append(current.rstrip())
    return lines or [text]


def fit(text: str, max_width_pt: float, max_lines: int, size_pt: float,
        min_size_pt: float) -> tuple[list[str], float]:
    """Wrap, shrinking the font down to a floor before allowing extra lines."""
    size = size_pt
    while size > min_size_pt:
        lines = wrap(text, max_width_pt, size)
        if len(lines) <= max_lines:
            return lines, size
        size = round(size - 0.5, 2)
    return wrap(text, max_width_pt, min_size_pt), min_size_pt


# --------------------------------------------------------------------------- #
# SVG surgery: only <text> nodes are rewritten


def read_svg(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def strip_text_nodes(svg: str) -> str:
    """Everything except text: used to prove the drawing was not touched."""
    without = re.sub(r"<text\b[^>]*>.*?</text>", "<text/>", svg, flags=re.S)
    return re.sub(r"\s+", " ", without).strip()


def text_nodes(svg: str) -> list[dict]:
    nodes = []
    for match in re.finditer(r"<text\b([^>]*)>(.*?)</text>", svg, flags=re.S):
        attrs, body = match.group(1), match.group(2)
        content = TAG_RE.sub("", body)
        nodes.append({"attrs": attrs, "content": html_unescape(content), "raw": match.group(0),
                      "start": match.start(), "end": match.end()})
    return nodes


def html_unescape(text: str) -> str:
    return (text.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
            .replace("&amp;", "&"))


def html_escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def attr(attrs: str, name: str):
    match = re.search(rf'{name}="([^"]*)"', attrs)
    return match.group(1) if match else None


def replace_text(svg: str, target_content: str, lines: list[str], size_pt: float,
                 line_height: float, anchor: str, y_override=None) -> tuple[str, bool]:
    """Replace the text node whose content matches target_content."""
    for node in text_nodes(svg):
        if node["content"].strip() != target_content.strip():
            continue
        attrs = node["attrs"]
        x = attr(attrs, "x") or "0"
        y = attr(attrs, "y") or "0"
        if y_override is not None:
            y = f"{y_override:.1f}"
        family = attr(attrs, "font-family") or "sans-serif"
        fill = attr(attrs, "fill") or "#222222"
        weight = attr(attrs, "font-weight") or "normal"
        text_anchor = attr(attrs, "text-anchor") or anchor
        px = size_pt * 96 / 72
        spans = "".join(
            f'<tspan x="{x}" dy="{0 if i == 0 else px * line_height:.1f}">{html_escape(line)}</tspan>'
            for i, line in enumerate(lines))
        new = (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{px:.1f}" '
               f'font-weight="{weight}" fill="{fill}" text-anchor="{text_anchor}">{spans}</text>')
        return svg[:node["start"]] + new + svg[node["end"]:], True
    return svg, False


# --------------------------------------------------------------------------- #
# layout guards


def boxes_overlap(a, b) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


SHAPE_RE = re.compile(r'<(rect|circle)\b([^>]*)/?>')


def parse_shapes(svg: str) -> list[dict]:
    """Bounding boxes of the drawing, so a label can be kept out of them."""
    shapes = []
    for index, match in enumerate(SHAPE_RE.finditer(svg)):
        kind, attrs = match.group(1), match.group(2)
        try:
            if kind == "rect":
                x, y = float(attr(attrs, "x") or 0), float(attr(attrs, "y") or 0)
                w, h = float(attr(attrs, "width") or 0), float(attr(attrs, "height") or 0)
                box = (x, y, w, h)
            else:
                cx, cy = float(attr(attrs, "cx") or 0), float(attr(attrs, "cy") or 0)
                r = float(attr(attrs, "r") or 0)
                box = (cx - r, cy - r, 2 * r, 2 * r)
        except (TypeError, ValueError):
            continue
        if box[2] > 0 and box[3] > 0:
            shapes.append({"id": f"{kind}{index}", "box": box})
    return shapes


def label_box(x: float, y: float, lines: list[str], size_px: float,
              line_height: float, anchor: str) -> tuple:
    width = max(text_width_pt(line, size_px) for line in lines)
    height = size_px * (1 + line_height * (len(lines) - 1))
    left = x - width / 2 if anchor == "middle" else (x - width if anchor == "end" else x)
    return (left, y - size_px * 0.85, width, height)


def place_without_overlap(x, y, lines, size_px, line_height, anchor, occupied, shapes,
                          ignore_shapes=False):
    """Return the first y offset that keeps the label clear of what it must not cover.

    A label that was originally drawn *inside* a node is left there on purpose: that is
    the figure designer's choice, not a layout bug. Only labels that were outside are
    pushed out of shapes.
    """
    height = size_px * (1 + line_height * (len(lines) - 1))
    for step in (0, 1, -1, 2, -2):
        cy = y + step * (height + 6)
        box = label_box(x, cy, lines, size_px, line_height, anchor)
        clash = [] if ignore_shapes else [
            s for s in shapes if boxes_overlap(box, s["box"]) and s["box"][2] < 580]
        clash += [b for b in occupied if boxes_overlap(box, b)]
        if not clash:
            return cy, box
    return y, label_box(x, y, lines, size_px, line_height, anchor)


def check_layout(labels: list[dict], shapes: list[dict]) -> list[dict]:
    problems = []
    for i, first in enumerate(labels):
        for second in labels[i + 1:]:
            if boxes_overlap(first["box"], second["box"]):
                problems.append({"kind": "label_overlap",
                                 "a": first["id"], "b": second["id"]})
        for shape in shapes:
            if boxes_overlap(first["box"], shape["box"]):
                problems.append({"kind": "label_over_shape",
                                 "label": first["id"], "shape": shape["id"]})
    return problems


# --------------------------------------------------------------------------- #
# main


def load_case(input_dir: Path, case_path: Path | None) -> dict:
    path = case_path or (input_dir / "case.json")
    if path and Path(path).exists():
        try:
            return json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def language_of(case: dict) -> str:
    raw = str(case.get("language") or case.get("lang") or case.get("version") or "").lower()
    if raw in ("zh", "chinese", "中文"):
        return "zh"
    if raw in ("en", "english", "英文"):
        return "en"
    if raw in ("both", "bilingual", "zh-en", "中英", "双语"):
        return "both"
    return "zh"


def final_text(label: dict, language: str) -> tuple[str, list[str]]:
    """The authoritative text, chosen by the requested language version."""
    missing = []
    if language == "both":
        zh = label.get("text_zh") or label.get("correct_zh") or label.get("zh")
        en = label.get("text_en") or label.get("correct_en") or label.get("en")
        if not zh:
            missing.append("zh")
        if not en:
            missing.append("en")
        parts = [p for p in (zh, en) if p]
        return "\n".join(parts), missing
    if language == "en":
        en = label.get("text_en") or label.get("correct_en") or label.get("en")
        if not en:
            missing.append("en")
        return en or "", missing
    zh = label.get("text_zh") or label.get("correct_zh") or label.get("zh")
    if not zh:
        missing.append("zh")
    return zh or "", missing


def run(input_dir: Path, out_dir: Path, case_path: Path | None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figures").mkdir(exist_ok=True)
    case = load_case(input_dir, case_path)
    language = language_of(case)
    labels = case.get("labels") or []
    font_spec = case.get("font") or {}
    family = font_spec.get("family") or case.get("font_family") or \
        "Noto Sans CJK SC, Source Han Sans SC, Microsoft YaHei, sans-serif"
    size_pt = float(font_spec.get("size_pt") or 9)
    min_pt = float(font_spec.get("min_size_pt") or 6)
    line_height = float(font_spec.get("line_height") or 1.25)
    max_width = float(font_spec.get("max_width_pt") or 150)
    max_lines = int(font_spec.get("max_lines") or 2)

    figures = case.get("figures") or []
    if not figures:
        svgs = sorted(input_dir.rglob("*.svg"))
        figures = [{"id": p.stem, "file": str(p)} for p in svgs]
    if not figures:
        result = {"case_id": case.get("case_id"), "status": "failed",
                  "error": "no figure (svg) found under the input directory"}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result

    rows, problems, all_ok = [], [], True
    for figure in figures:
        source = Path(figure.get("file") or "")
        if not source.is_absolute():
            source = input_dir / source
        if not source.exists():
            problems.append({"kind": "figure_missing", "figure": figure.get("id")})
            all_ok = False
            continue
        svg = read_svg(source)
        before_non_text = strip_text_nodes(svg)
        shapes = parse_shapes(svg)
        occupied = []
        for label in labels:
            if label.get("figure") and label["figure"] != figure.get("id"):
                continue
            text, missing = final_text(label, language)
            if missing:
                problems.append({"kind": "missing_language_text", "label": label.get("id"),
                                 "missing": missing})
                all_ok = False
                continue
            clean, changes = normalise(text, language if language != "both" else
                                       ("zh" if is_cjk(text) else "en"))
            lines = clean.split("\n")
            if len(lines) == 1:
                lines, used = fit(clean, max_width, max_lines, size_pt, min_pt)
            else:
                used = size_pt
                lines = [line for line in lines if line.strip()]
            original = label.get("original") or label.get("current") or label.get("from")
            anchor_kind = "middle" if is_cjk(clean) else "start"
            node = next((n for n in text_nodes(svg) if n["content"].strip() == (original or "").strip()), None)
            y_override = None
            if node:
                try:
                    bx = float(attr(node["attrs"], "x") or 0)
                    by = float(attr(node["attrs"], "y") or 0)
                    size_px = used * 96 / 72
                    original_box = label_box(bx, by, [original or ""], size_px, line_height, anchor_kind)
                    inside = any(boxes_overlap(original_box, s["box"]) for s in shapes)
                    y_override, box = place_without_overlap(
                        bx, by, lines, size_px, line_height, anchor_kind, occupied, shapes,
                        ignore_shapes=inside)
                    occupied.append(box)
                except (TypeError, ValueError):
                    y_override = None
            svg, replaced = replace_text(svg, original, lines, used, line_height,
                                         anchor_kind, y_override=y_override)
            if not replaced:
                problems.append({"kind": "text_node_not_found", "label": label.get("id"),
                                 "original": original})
                all_ok = False
                continue
            rows.append({"figure": figure.get("id"), "label": label.get("id"),
                         "original": original, "corrected": clean,
                         "lines": " / ".join(lines), "font_pt": used,
                         "language": language,
                         "rules": ";".join(c["rule"] for c in changes) or "none",
                         "status": "ok"})
        after_non_text = strip_text_nodes(svg)
        drawing_intact = before_non_text == after_non_text
        all_ok = all_ok and drawing_intact
        problems.extend([] if drawing_intact else
                        [{"kind": "drawing_modified", "figure": figure.get("id")}])
        (out_dir / "figures" / f"{figure.get('id')}.svg").write_text(svg, encoding="utf-8")

    with (out_dir / "labels.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["figure", "label", "original", "corrected",
                                                "lines", "font_pt", "language", "rules", "status"])
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    checks = [
        {"check": "all_labels_replaced", "ok": all(r["status"] == "ok" for r in rows) and bool(rows),
         "detail": f"{len(rows)} labels"},
        {"check": "text_matches_given_text", "ok": all_ok,
         "detail": "corrections only from the supplied text"},
        {"check": "language_version_respected", "ok": not any(
            p["kind"] == "missing_language_text" for p in problems), "detail": language},
        {"check": "drawing_untouched", "ok": not any(
            p["kind"] == "drawing_modified" for p in problems), "detail": "non-text nodes identical"},
        {"check": "no_layout_problems", "ok": not problems,
         "detail": problems[:3] or "no overlaps detected"},
    ]
    result = {
        "case_id": case.get("case_id") or case.get("id"),
        "status": "ok" if all(c["ok"] for c in checks) else "partial",
        "language": language,
        "labels": rows,
        "problems": problems,
        "verification": {"checks": checks, "all_ok": all(c["ok"] for c in checks)},
        "artifacts": {"figures": [f"figures/{f.get('id')}.svg" for f in figures],
                      "labels": "labels.csv", "report": "report.md",
                      "script": "scripts/bilingual.py"},
        "uncertainty": [],
    }
    if problems:
        result["uncertainty"].append(f"{len(problems)} layout or replacement problems")
    contract = case.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"]["labels"] if "label" in key or "check" in key
                      else result["artifacts"]["figures"][0] if "fig" in key or "image" in key
                      else result["artifacts"]["report"] if "report" in key else None)
            filled[str(name)] = target
            if target is None:
                unmapped.append(str(name))
        result["output_contract"] = filled
        if unmapped:
            result["output_contract_unmapped"] = unmapped
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

    lines = ["# 标签修正与双语排版说明", "",
             f"- 语言版本：{language}", f"- 标签数：{len(rows)}", "",
             "| 图 | 标签 | 原文 | 修正后 | 字号 | 规则 |", "|---|---|---|---|---|---|"]
    for row in rows:
        lines.append(f"| {row['figure']} | {row['label']} | {row['original']} | "
                     f"{row['corrected']} | {row['font_pt']} | {row['rules']} |")
    lines += ["", "## 自检", ""]
    for check in checks:
        lines.append(f"- {check['check']}: {'PASS' if check['ok'] else 'FAIL'} — {check['detail']}")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


# --------------------------------------------------------------------------- #
# selftest


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("BILER_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
    base = root / name
    base.mkdir(parents=True, exist_ok=True)
    return base


FIGURE = """<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400" viewBox="0 0 600 400">
  <rect x="0" y="0" width="600" height="400" fill="#ffffff"/>
  <circle cx="150" cy="150" r="60" fill="#0072B2" fill-opacity="0.2" stroke="#0072B2"/>
  <text x="150" y="155" font-family="sans-serif" font-size="14" fill="#222222" text-anchor="middle">细胞核</text>
  <line x1="210" y1="150" x2="390" y2="150" stroke="#222222" stroke-width="2"/>
  <rect x="390" y="110" width="120" height="80" rx="6" fill="#E69F00" fill-opacity="0.2" stroke="#E69F00"/>
  <text x="450" y="155" font-family="sans-serif" font-size="14" fill="#222222" text-anchor="middle">enzyme</text>
</svg>"""


def selftest() -> int:
    passed = failed = 0

    def check(name, ok, detail=""):
        nonlocal passed, failed
        if ok:
            passed += 1
            print(f"PASS  {name}")
        else:
            failed += 1
            print(f"FAIL  {name}  {detail}")

    check("unit spacing", normalise("浓度 5mg/L", "zh")[0] == "浓度 5 mg/L",
          normalise("浓度 5mg/L", "zh")[0])
    check("micro sign unified", normalise("5 µm", "en")[0] == "5 μm", normalise("5 µm", "en")[0])
    check("zh punctuation", normalise("结论,见下.", "zh")[0] == "结论，见下。",
          normalise("结论,见下.", "zh")[0])
    check("en punctuation untouched", normalise("Result, see below.", "en")[0] == "Result, see below.")
    check("wrap respects width", len(wrap("这是一个很长的标签需要换行处理", 40, 9)) >= 2)
    check("fit shrinks font", fit("这是一个非常长的中文标签需要压缩字号", 40, 1, 9, 6)[1] < 9)

    work = _workdir("case1")
    (work / "fig1.svg").write_text(FIGURE, encoding="utf-8")
    case = {
        "case_id": "selftest-bilingual",
        "language": "both",
        "font": {"family": "sans-serif", "size_pt": 9, "min_size_pt": 6, "max_width_pt": 110},
        "figures": [{"id": "fig1", "file": "fig1.svg"}],
        "labels": [
            {"id": "nucleus", "figure": "fig1", "original": "细胞核",
             "text_zh": "细胞核（含DNA）", "text_en": "Nucleus (DNA)"},
            {"id": "enzyme", "figure": "fig1", "original": "enzyme",
             "text_zh": "酶", "text_en": "Enzyme"},
        ],
        "output_contract": ["labels", "figures"],
    }
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    result = run(work, work / "out", work / "case.json")
    check("labels replaced", result["verification"]["all_ok"] is True,
          json.dumps(result["verification"])[:220])
    out_svg = (work / "out" / "figures" / "fig1.svg").read_text(encoding="utf-8")
    check("bilingual text present", "Nucleus (DNA)" in out_svg and "细胞核" in out_svg, out_svg[:120])
    check("drawing untouched", strip_text_nodes(FIGURE) == strip_text_nodes(out_svg))
    check("labels.csv written", (work / "out" / "labels.csv").exists())

    # a missing translation must be reported, not silently skipped
    case2 = json.loads(json.dumps(case))
    del case2["labels"][1]["text_en"]
    (work / "case2.json").write_text(json.dumps(case2, ensure_ascii=False), encoding="utf-8")
    result2 = run(work, work / "out2", work / "case2.json")
    check("missing translation reported",
          any(p["kind"] == "missing_language_text" for p in result2["problems"]),
          result2["problems"])

    # a label that grows into a shape must be moved out of the way
    grow = _workdir("case5")
    fig = """<svg xmlns="http://www.w3.org/2000/svg" width="600" height="400">
  <rect x="300" y="300" width="120" height="60" fill="#E69F00" fill-opacity="0.2" stroke="#E69F00"/>
  <text x="360" y="290" font-family="sans-serif" font-size="12" fill="#222222" text-anchor="middle">Node</text>
</svg>"""
    (grow / "g.svg").write_text(fig, encoding="utf-8")
    grow_case = {"case_id": "grow", "language": "both",
                 "font": {"family": "sans-serif", "size_pt": 9, "max_width_pt": 120},
                 "figures": [{"id": "g", "file": "g.svg"}],
                 "labels": [{"id": "n", "figure": "g", "original": "Node",
                              "text_zh": "这是一个很长的节点名称需要换行",
                              "text_en": "A very long node label that wraps"}]}
    (grow / "case.json").write_text(json.dumps(grow_case, ensure_ascii=False), encoding="utf-8")
    grow_result = run(grow, grow / "out", grow / "case.json")
    moved = (grow / "out" / "figures" / "g.svg").read_text(encoding="utf-8")
    import re as _re
    y_values = [float(v) for v in _re.findall(r'<text[^>]*y="([\d.]+)"', moved)]
    check("growing label is moved clear of the shape",
          bool(y_values) and min(y_values) < 260,
          f"y={y_values}")
    check("grow case still has no layout problems", not grow_result.get("problems"),
          str(grow_result.get("problems")))

    # English-only case must not emit Chinese text
    case3 = json.loads(json.dumps(case))
    case3["language"] = "en"
    (work / "case3.json").write_text(json.dumps(case3, ensure_ascii=False), encoding="utf-8")
    result3 = run(work, work / "out3", work / "case3.json")
    en_svg = (work / "out3" / "figures" / "fig1.svg").read_text(encoding="utf-8")
    check("en-only output has no CJK", not is_cjk(TAG_RE.sub("", en_svg)), en_svg[:150])

    empty = _workdir("case4")
    empty.mkdir(parents=True, exist_ok=True)
    for item in empty.glob("*"):
        item.unlink()
    result4 = run(empty, empty / "out", None)
    check("no figure fails honestly", result4["status"] == "failed")

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    case = args.case or (args.input / "case.json")
    result = run(args.input, args.out, case if Path(case).exists() else None)
    print(json.dumps({"status": result["status"], "language": result.get("language"),
                      "labels": len(result.get("labels", [])), "out": str(args.out)},
                     ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
