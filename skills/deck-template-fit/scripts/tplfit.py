#!/usr/bin/env python3
"""Fit content into a given pptx template: measure first, fill second, prove both.

The failure this guards against is the "looks like it used the template" deck:
a new text box floated on top of the master, a title shrunk to 6 pt to make it fit,
a picture stretched out of proportion. So every slide here is built from the
template's own layouts and placeholders, the text is measured against the real
placeholder box before it is written, and the result is re-opened and measured again.

Usage:
  python tplfit.py --input /input --out /app/output [--case /input/case.json]
  python tplfit.py --selftest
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
from pathlib import Path

CJK = re.compile(r"[\u4e00-\u9fff]")
PT_PER_INCH = 72.0
EMU_PER_INCH = 914400


def find_template(input_dir: Path) -> Path | None:
    decks = [p for p in sorted(input_dir.rglob("*.pptx")) if not p.name.startswith("~$")]
    for path in decks:
        if re.search(r"template|模板|master|版式", path.name, re.I):
            return path
    return decks[0] if decks else None


# --------------------------------------------------------------------------- #
# text metrics: width in points from a character table (no font files needed)


def char_em(ch: str) -> float:
    if CJK.match(ch):
        return 1.0
    if ch in "ilI.,:;'|! ":
        return 0.28
    if ch in "mwMW@%":
        return 0.95
    if ch.isupper():
        return 0.68
    return 0.55


def text_width_pt(text: str, size_pt: float) -> float:
    return sum(char_em(c) for c in text) * size_pt


def wrap_count(text: str, box_w_pt: float, size_pt: float) -> int:
    """How many lines the text needs inside a box of that width."""
    if box_w_pt <= 1:
        return 99
    lines, current = 1, 0.0
    for token in re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+|\s+", text):
        width = text_width_pt(token, size_pt)
        if current + width > box_w_pt and current > 0:
            lines += 1
            current = width if not token.isspace() else 0.0
        else:
            current += width
    return lines


def fits(text: str, box_w_pt: float, box_h_pt: float, size_pt: float,
         line_spacing: float = 1.2) -> tuple[bool, dict]:
    lines = wrap_count(text, box_w_pt, size_pt)
    needed = lines * size_pt * line_spacing
    return needed <= box_h_pt, {"lines": lines, "needed_pt": round(needed, 1),
                                "box_h_pt": round(box_h_pt, 1),
                                "fill_ratio": round(needed / box_h_pt, 3) if box_h_pt else None}


# --------------------------------------------------------------------------- #
# template inspection


def inspect_template(path: Path) -> dict:
    from pptx import Presentation
    from pptx.util import Emu

    prs = Presentation(str(path))
    layouts = []
    for index, layout in enumerate(prs.slide_layouts):
        placeholders = []
        for shape in layout.placeholders:
            entry = {"idx": shape.placeholder_format.idx,
                     "type": str(shape.placeholder_format.type),
                     "name": shape.name,
                     "w_pt": round(shape.width / 12700, 1),
                     "h_pt": round(shape.height / 12700, 1)}
            try:
                entry["default_pt"] = shape.text_frame.paragraphs[0].font.size.pt
            except Exception:
                entry["default_pt"] = None
            placeholders.append(entry)
        layouts.append({"index": index, "name": layout.name, "placeholders": placeholders})
    return {"file": path.name, "layouts": layouts,
            "slide_w_pt": round(prs.slide_width / 12700, 1),
            "slide_h_pt": round(prs.slide_height / 12700, 1)}


def choose_layout(template: dict, kind: str) -> dict:
    """title slide / content slide / two-content, by name first then composition."""
    wanted = {"title": r"title slide|标题", "content": r"title and content|标题和内容",
              "twocontent": r"two content|两栏"}[kind]
    for layout in template["layouts"]:
        if re.search(wanted, layout["name"], re.I):
            return layout
    for layout in template["layouts"]:
        idxs = {p["idx"] for p in layout["placeholders"]}
        if kind == "title" and 0 in idxs and len(idxs) <= 2:
            return layout
        if kind == "content" and 0 in idxs and 1 in idxs and len(idxs) <= 3:
            return layout
        if kind == "twocontent" and {0, 1, 2} <= idxs:
            return layout
    return template["layouts"][min(1, len(template["layouts"]) - 1)]


# --------------------------------------------------------------------------- #
# fit plan


SIZE_LADDER = [28, 24, 22, 20, 18, 16, 14, 12]  # template hierarchy, biggest first


HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$", re.M)
NUMBERED_RE = re.compile(r"^(?:\d+(?:\.\d+)*)[.)]?\s+([A-Z][^\n]{3,80})$", re.M)
SENT_SPLIT = re.compile(r"(?<=[。.!?])\s+|\n+")


def slides_from_paper(paper: str, max_slides: int = 8) -> list[dict]:
    """Derive a slide plan from the paper when the case gives no slides[]."""
    text = paper.strip()
    if not text:
        return []
    marks = [(m.start(), m.group(2).strip()) for m in HEADING_RE.finditer(text)]
    if not marks:
        marks = [(m.start(), m.group(1).strip()) for m in NUMBERED_RE.finditer(text)]
    sections = []
    if marks:
        for i, (start, title) in enumerate(marks):
            end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
            body = re.sub(r"^#{1,4}\s+.*$", "", text[start:end], count=1, flags=re.M).strip()
            sections.append((title, body))
    else:
        sections = [("Overview", text)]

    slides = []
    for title, body in sections[:max(1, max_slides - 1)]:
        sentences = [s.strip() for s in SENT_SPLIT.split(body) if len(s.strip()) > 20]
        if not sentences:
            continue
        claim = max(sentences, key=lambda s: (len(re.findall(r"\d", s)) > 0, len(s)))
        others = [s for s in sentences if s != claim][:3]
        slides.append({"kind": "content", "title": claim[:40],
                       "bullets": [o[:110] for o in others] or [claim[:110]],
                       "notes": f"讲解：{title}这一节。"})
    if slides:
        slides.insert(0, {"kind": "title", "title": sections[0][0] or "学术汇报",
                          "bullets": ["汇报"], "notes": "开场。"})
    return slides[:max_slides]


def plan_slide(content: dict, template: dict) -> dict:
    kind = content.get("kind") or ("title" if content.get("title_only") else "content")
    layout = choose_layout(template, kind)
    body = next((p for p in layout["placeholders"] if p["idx"] == 1), None)
    title_ph = next((p for p in layout["placeholders"] if p["idx"] == 0), None)
    entry = {"kind": kind, "layout": layout["name"], "layout_index": layout["index"],
             "title": content.get("title", ""), "bullets": content.get("bullets", []),
             "notes": content.get("notes", ""), "fits": True, "size_pt": None,
             "overflow": None}
    if not body or not entry["bullets"]:
        return entry

    text = "\n".join(entry["bullets"])
    base = content.get("size_pt") or body.get("default_pt") or 18
    chosen = None
    for size in [s for s in SIZE_LADDER if s <= max(base, SIZE_LADDER[-1])]:
        ok, metrics = fits(text, body["w_pt"], body["h_pt"], size)
        if ok:
            chosen = size
            entry.update({"size_pt": size, "metrics": metrics})
            break
    if chosen is None:
        ok, metrics = fits(text, body["w_pt"], body["h_pt"], SIZE_LADDER[-1])
        entry.update({"size_pt": SIZE_LADDER[-1], "metrics": metrics, "fits": False,
                      "overflow": "text does not fit even at the smallest template size"})
        return entry
    if chosen < (base or chosen):
        entry["shrunk_from_pt"] = base
    return entry


# --------------------------------------------------------------------------- #
# build


def build(plan: list[dict], template_path: Path, out_path: Path) -> dict:
    from pptx import Presentation
    from pptx.util import Pt

    prs = Presentation(str(template_path))
    report = {"template": template_path.name, "slides": [], "warnings": [],
              "pre_existing": len(prs.slides)}
    for entry in plan:
        layout = prs.slide_layouts[entry["layout_index"]]
        slide = prs.slides.add_slide(layout)
        used = []
        for shape in slide.placeholders:
            idx = shape.placeholder_format.idx
            if idx == 0 and entry["title"]:
                shape.text_frame.text = entry["title"]
                used.append("title")
            elif idx == 1 and entry["bullets"]:
                frame = shape.text_frame
                frame.text = entry["bullets"][0]
                for line in entry["bullets"][1:]:
                    frame.add_paragraph().text = line
                if entry.get("size_pt"):
                    for paragraph in frame.paragraphs:
                        for run in paragraph.runs:
                            run.font.size = Pt(entry["size_pt"])
                used.append("body")
        if entry.get("notes"):
            try:
                slide.notes_slide.notes_text_frame.text = entry["notes"]
            except Exception:
                report["warnings"].append(f"slide {len(report['slides']) + 1}: notes not set")
        report["slides"].append({"layout": entry["layout"], "placeholders_used": used,
                                 "size_pt": entry.get("size_pt"),
                                 "fits": entry["fits"], "overflow": entry.get("overflow")})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    report["saved"] = str(out_path)
    report["slide_count"] = len(prs.slides)
    return report


# --------------------------------------------------------------------------- #
# verification (re-open the produced file)


def render_previews(plan: list[dict], out_dir: Path) -> list[str]:
    """Draw each planned slide so a reviewer sees the layout without Office."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return []
    font_path = next((p for p in (r"C:\\Windows\\Fonts\\msyh.ttc", r"C:\\Windows\\Fonts\\simhei.ttf",
                                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if Path(p).exists()), None)

    def font(size):
        if font_path:
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                pass
        return ImageFont.load_default()

    previews = out_dir / "previews"
    previews.mkdir(exist_ok=True)
    files = []
    for index, entry in enumerate(plan, start=1):
        image = Image.new("RGB", (1280, 720), "white")
        draw = ImageDraw.Draw(image)
        draw.text((60, 50), (entry.get("title") or "")[:60], fill="#111111", font=font(38))
        draw.line([(60, 110), (1220, 110)], fill="#CCCCCC", width=2)
        y = 150
        for bullet in (entry.get("bullets") or [])[:5]:
            draw.text((80, y), "• " + str(bullet)[:90], fill="#222222", font=font(22))
            y += 60
        draw.text((1180, 670), f"{index}/{len(plan)}", fill="#888888", font=font(18))
        name = f"slide-{index:02d}.png"
        image.save(previews / name)
        files.append(name)
    return files


def verify(produced: Path, template: dict, plan: list[dict], source_text: str) -> dict:
    from pptx import Presentation

    prs = Presentation(str(produced))
    template_layouts = {layout["name"] for layout in template["layouts"]}
    checks = []
    per_slide = []

    checks.append({"check": "slide_count_matches_plan", "ok": len(prs.slides) == len(plan),
                   "detail": f"{len(prs.slides)} vs {len(plan)}"})
    layouts_ok, placeholders_ok, non_placeholder = True, True, []
    fonts_ok = True
    numeric_bad = []
    allowed_numbers = set(re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", source_text))

    for index, (slide, entry) in enumerate(zip(prs.slides, plan), start=1):
        name = slide.slide_layout.name
        layouts_ok = layouts_ok and name in template_layouts
        text_shapes = [s for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip()]
        if any(not s.is_placeholder for s in text_shapes):
            non_placeholder.append(index)
        used = [s.placeholder_format.idx for s in slide.placeholders if s.has_text_frame and s.text_frame.text]
        placeholders_ok = placeholders_ok and (0 in used or not entry.get("title"))
        sizes = [run.font.size.pt for s in text_shapes for p in s.text_frame.paragraphs
                 for run in p.runs if run.font.size]
        if sizes and min(sizes) < 10:
            fonts_ok = False
        for shape in text_shapes:
            for token in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", shape.text_frame.text):
                if token not in allowed_numbers:
                    numeric_bad.append({"slide": index, "number": token})
        per_slide.append({"slide": index, "layout": name,
                          "placeholders_used": used,
                          "min_font_pt": min(sizes) if sizes else None,
                          "chars": sum(len(s.text_frame.text) for s in text_shapes)})

    checks += [
        {"check": "layouts_inherited_from_template", "ok": layouts_ok,
         "detail": "every slide uses a template layout"},
        {"check": "text_lives_in_placeholders", "ok": not non_placeholder,
         "detail": non_placeholder or "no floating text boxes"},
        {"check": "title_placeholder_used", "ok": placeholders_ok, "detail": "title filled"},
        {"check": "no_microscopic_fonts", "ok": fonts_ok, "detail": "min font >= 10 pt"},
        {"check": "numbers_from_source", "ok": not numeric_bad, "detail": numeric_bad[:5]},
    ]
    overflow = [i + 1 for i, e in enumerate(plan) if not e["fits"]]
    checks.append({"check": "no_overflowing_slide", "ok": not overflow,
                   "detail": overflow or "all slides fit"})
    return {"checks": checks, "all_ok": all(c["ok"] for c in checks), "slides": per_slide}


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


def source_text_of(input_dir: Path) -> str:
    chunks = []
    for path in sorted(input_dir.rglob("*")):
        if path.suffix.lower() in (".md", ".txt"):
            chunks.append(path.read_text(encoding="utf-8-sig", errors="replace"))
    return "\n".join(chunks)


def run(input_dir: Path, out_dir: Path, case_path: Path | None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    case = load_case(input_dir, case_path)
    template_path = find_template(input_dir)
    if not template_path:
        result = {"case_id": case.get("case_id"), "status": "failed",
                  "error": "no .pptx template found under the input directory"}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result

    template = inspect_template(template_path)
    contents = case.get("slides") or []
    if not contents:
        paper_text = "\n".join(
            path.read_text(encoding="utf-8-sig", errors="replace")
            for path in sorted(input_dir.rglob("*.md")))
        contents = slides_from_paper(paper_text, int(case.get("slide_count") or 8))
    plan = [plan_slide(item, template) for item in contents]
    out_deck = out_dir / (case.get("file_name") or "deck.pptx")
    build_report = build(plan, template_path, out_deck)
    source = source_text_of(input_dir) or json.dumps(contents, ensure_ascii=False)
    preview_files = render_previews(plan, out_dir)
    verification = verify(out_deck, template, plan, source)

    with (out_dir / "fit_report.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["slide", "layout", "size_pt", "lines",
                                                "fill_ratio", "fits", "overflow"])
        writer.writeheader()
        for index, entry in enumerate(plan, start=1):
            metrics = entry.get("metrics") or {}
            writer.writerow({"slide": index, "layout": entry["layout"],
                             "size_pt": entry.get("size_pt"), "lines": metrics.get("lines"),
                             "fill_ratio": metrics.get("fill_ratio"),
                             "fits": entry["fits"], "overflow": entry.get("overflow") or ""})

    result = {
        "case_id": case.get("case_id") or case.get("id"),
        "status": "ok" if verification["all_ok"] else "partial",
        "template": {"file": template["file"], "layouts": [l["name"] for l in template["layouts"]],
                     "slide_w_pt": template["slide_w_pt"], "slide_h_pt": template["slide_h_pt"]},
        "deck": {"file": out_deck.name, "slides": build_report["slide_count"],
                 "per_slide": build_report["slides"], "warnings": build_report["warnings"]},
        "fit": plan,
        "verification": verification,
        "artifacts": {"deck": out_deck.name, "fit_report": "fit_report.csv",
                      "previews": [f"previews/{n}" for n in preview_files],
                      "script": "scripts/tplfit.py"},
        "uncertainty": [],
    }
    overflow = [i + 1 for i, e in enumerate(plan) if not e["fits"]]
    if overflow:
        result["uncertainty"].append(f"slides still overflowing at the smallest size: {overflow}")
    contract = case.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"]["deck"] if "deck" in key or "ppt" in key
                      else result["artifacts"]["fit_report"] if "fit" in key or "layout" in key
                      else None)
            filled[str(name)] = target
            if target is None:
                unmapped.append(str(name))
        result["output_contract"] = filled
        if unmapped:
            result["output_contract_unmapped"] = unmapped
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    return result


# --------------------------------------------------------------------------- #
# selftest


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("TPLFIT_SELFTEST_DIR", str(tempfile.gettempdir())))
    base = root / name
    base.mkdir(parents=True, exist_ok=True)
    return base


def make_template(path: Path) -> Path:
    from pptx import Presentation

    prs = Presentation()
    prs.save(str(path))
    return path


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

    check("wrap counts lines", wrap_count("这是一个需要换行的长标题" * 3, 200, 18) >= 2)
    ok, metrics = fits("短", 300, 200, 18)
    check("short text fits", ok and metrics["lines"] == 1)
    ok2, _ = fits("很长的文字" * 60, 200, 100, 18)
    check("long text does not fit", not ok2)

    work = _workdir("case1")
    template = make_template(work / "template.pptx")
    (work / "paper.md").write_text("精度 2.5 %，样本 40。成本 8.5 USD。", encoding="utf-8")
    case = {"case_id": "selftest-fit", "file_name": "out.pptx",
            "slides": [
                {"kind": "title", "title": "土壤湿度传感器", "bullets": ["组会汇报"],
                 "notes": "开场。"},
                {"kind": "content", "title": "精度", "bullets": ["精度 2.5 %，样本 40。"],
                 "notes": "给出结论。"},
                {"kind": "content", "title": "成本",
                 "bullets": ["成本 8.5 USD。" * 8], "notes": "这件商品价格。"},
            ],
            "output_contract": ["deck", "fit_report"]}
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    result = run(work, work / "out", work / "case.json")
    check("deck built", (work / "out" / "out.pptx").exists())
    check("fit report written", (work / "out" / "fit_report.csv").exists())
    check("layouts inherited", next(c for c in result["verification"]["checks"]
                                    if c["check"] == "layouts_inherited_from_template")["ok"])
    check("text in placeholders", next(c for c in result["verification"]["checks"]
                                       if c["check"] == "text_lives_in_placeholders")["ok"])
    check("numbers from source", next(c for c in result["verification"]["checks"]
                                      if c["check"] == "numbers_from_source")["ok"],
          str(next(c for c in result["verification"]["checks"]
                   if c["check"] == "numbers_from_source")["detail"]))

    # a slide too long for the smallest size must be flagged, not silently squeezed
    huge = {"case_id": "huge", "slides": [
        {"kind": "content", "title": "超长", "bullets": ["超长内容" * 400]}]}
    (work / "huge.json").write_text(json.dumps(huge, ensure_ascii=False), encoding="utf-8")
    result2 = run(work, work / "out2", work / "huge.json")
    check("overflow is reported", any(not e["fits"] for e in result2["fit"]),
          str([e.get("overflow") for e in result2["fit"]]))

    empty = _workdir("case2")
    result3 = run(empty, empty / "out", None)
    check("no template fails honestly", result3["status"] == "failed")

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
    print(json.dumps({"status": result["status"], "slides": result.get("deck", {}).get("slides"),
                      "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
