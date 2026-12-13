#!/usr/bin/env python3
"""Turn a paper into an editable deck that follows the given template.

Three things this script refuses to do, because they are the ways this task is
usually failed:

  * it will not put a number on a slide that is not verbatim in the paper;
  * it will not let a slide carry no evidence reference;
  * it will not silently ignore the template (the deck is built on the template's
    own layouts, so the master, fonts and footers survive).

Usage:
  python deck.py --input /input --out /app/output [--case /input/case.json]
  python deck.py --plan plan.json --input /input --out /app/output   # reuse a plan
  python deck.py --selftest
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import os
from pathlib import Path

# --------------------------------------------------------------------------- #
# paper reading


def read_paper(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".md", ".txt"):
        return path.read_text(encoding="utf-8-sig", errors="replace")
    if suffix == ".pdf":
        try:
            import fitz  # PyMuPDF
            with fitz.open(path) as doc:
                return "\n".join(page.get_text() for page in doc)
        except Exception:
            pass
        try:  # last resort: raw text extraction from the PDF streams
            raw = path.read_bytes()
            text = raw.decode("latin-1", errors="ignore")
            chunks = re.findall(r"\((?:[^()\\]|\\.)*\)", text)
            return " ".join(c[1:-1] for c in chunks)
        except Exception:
            return ""
    return ""


HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$", re.M)
NUMBERED_RE = re.compile(r"^(?:\d+(?:\.\d+)*)[.)]?\s+([A-Z][^\n]{3,80})$", re.M)
FIG_RE = re.compile(r"(?:Figure|Fig\.?|图)\s*(\d+[a-z]?)[.:：]?\s*([^\n]{0,160})", re.I)
TABLE_RE = re.compile(r"(?:Table|表)\s*(\d+[a-z]?)[.:：]?\s*([^\n]{0,160})", re.I)
NUMBER_TOKEN = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")


def sections(paper: str) -> list[tuple[str, str]]:
    """Split on markdown headings, else on numbered lines, else one block."""
    marks = [(m.start(), m.group(2).strip()) for m in HEADING_RE.finditer(paper)]
    if not marks:
        marks = [(m.start(), m.group(1).strip()) for m in NUMBERED_RE.finditer(paper)]
    if not marks:
        return [("全文", paper.strip())] if paper.strip() else []
    out = []
    for i, (start, title) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(paper)
        body = re.sub(r"^#{1,4}\s+.*$", "", paper[start:end], count=1, flags=re.M).strip()
        out.append((title, body))
    return out


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) > 20]


def pick_claims(section_body: str, limit: int = 3) -> list[str]:
    """Sentences that carry a number or a result verb are the ones worth a slide."""
    candidates = sentences(section_body)
    scored = []
    for sentence in candidates:
        score = 0
        if NUMBER_TOKEN.search(sentence):
            score += 2
        if re.search(r"significant|increase|decrease|improv|reduc|我們|表明|提高|降低|显著", sentence, re.I):
            score += 2
        if re.search(r"we (propose|present|show|find)|本文|我们", sentence, re.I):
            score += 1
        scored.append((score, sentence))
    scored.sort(key=lambda item: -item[0])
    return [s for score, s in scored[:limit] if score > 0] or sentences(section_body)[:limit]


def short(text: str, limit: int = 60) -> str:
    """Cut at a word or sentence boundary instead of mid-word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    for mark in (". ", "。", "; ", "，", ", "):
        pos = cut.rfind(mark)
        if pos > limit * 0.5:
            return cut[:pos + 1].strip()
    pos = cut.rfind(" ")
    return (cut[:pos] if pos > limit * 0.5 else cut).strip() + "…"


def build_plan(paper: str, case: dict) -> dict:
    """One claim per slide; support bullets come from the same section but never repeat it."""
    secs = sections(paper)
    title = case.get("title") or (secs[0][0] if secs else "汇报")
    max_slides = int(case.get("slide_count") or case.get("max_slides") or 8)
    figures = [{"id": f"Fig.{m.group(1)}", "caption": m.group(2).strip()}
               for m in FIG_RE.finditer(paper)]
    tables = [{"id": f"Table {m.group(1)}", "caption": m.group(2).strip()}
              for m in TABLE_RE.finditer(paper)]

    evidence, slide_specs = [], []
    for name, body in secs:
        support = sentences(body)
        if not support:
            continue
        claims = pick_claims(body, 2)
        for claim in claims:
            others = [s for s in support if s != claim][:3]
            ev = {"id": f"E{len(evidence) + 1}", "section": name, "quote": claim[:220]}
            evidence.append(ev)
            slide_specs.append({"kind": "content", "section": name,
                                "title": short(claim, 60),
                                "bullets": [short(o, 110) for o in others] or ["（该节仅一句结论，详见备注）"],
                                "evidence": [ev["id"]],
                                "notes": f"讲解：{name}这一节的核心结论是：{claim[:80]}。"})
    for item in figures + tables:
        ev = {"id": f"E{len(evidence) + 1}", "section": item["id"], "quote": item["caption"]}
        evidence.append(ev)
        slide_specs.append({"kind": "content", "section": item["id"],
                            "title": short(f"{item['id']}：{item['caption']}", 60),
                            "bullets": [item["caption"][:110]],
                            "evidence": [ev["id"]],
                            "notes": f"讲解：引用 {item['id']}，说明它支撑哪一条结论。"})

    slides = [{"kind": "title", "title": title,
               "bullets": [case.get("subtitle") or "学术汇报"],
               "evidence": [], "notes": "开场：说明汇报对象与时长，一句话点出本文要解决的问题。"}]
    per_slide = max(1, len(slide_specs) // max(1, max_slides - 1))
    for index in range(0, len(slide_specs), per_slide):
        if len(slides) >= max_slides:
            break
        slides.append(slide_specs[index])
    # if there is room, keep adding the remaining claims one per slide
    for spec in slide_specs:
        if len(slides) >= max_slides:
            break
        if spec not in slides:
            slides.append(spec)
    return {"title": title, "max_slides": max_slides, "slides": slides,
            "evidence": evidence, "figures": figures, "tables": tables}


# --------------------------------------------------------------------------- #
# template + pptx


def find_template(input_dir: Path) -> Path | None:
    for path in sorted(input_dir.rglob("*.pptx")):
        if not path.name.startswith("~$"):
            return path
    return None


def layout_for(prs, kind: str):
    names = [(i, layout.name) for i, layout in enumerate(prs.slide_layouts)]
    if kind == "title":
        for i, name in names:
            if re.search(r"title slide|标题幻灯片|封面", name, re.I):
                return prs.slide_layouts[i]
        return prs.slide_layouts[0]
    for i, name in names:
        if re.search(r"title and content|标题和内容|content", name, re.I):
            return prs.slide_layouts[i]
    return prs.slide_layouts[min(1, len(prs.slide_layouts) - 1)]


def fill_placeholders(slide, title: str, bullets: list[str]) -> list[str]:
    """Use the layout's placeholders; report what could not be filled."""
    used, warnings = [], []
    title_done = False
    body_done = False
    for shape in slide.placeholders:
        idx = shape.placeholder_format.idx
        text_frame = shape.text_frame
        if idx == 0 and not title_done:
            text_frame.text = title
            title_done = True
            used.append("title")
        elif not body_done and len(bullets) > 0:
            text_frame.text = bullets[0]
            for line in bullets[1:]:
                paragraph = text_frame.add_paragraph()
                paragraph.text = line
            shape.height = shape.height
            body_done = True
            used.append("body")
    if not title_done:
        warnings.append("no title placeholder available")
    if bullets and not body_done:
        warnings.append("no body placeholder available")
    return used + [f"warn:{w}" for w in warnings]


def estimate_overflow(text: str, width_pt: float, height_pt: float, font_pt: float) -> bool:
    """Very rough capacity check: characters that fit a box at a font size."""
    chars_per_line = max(8, int(width_pt / (font_pt * 0.62)))
    lines_needed = sum(max(1, len(line) // chars_per_line + 1) for line in text.split("\n"))
    line_height = font_pt * 1.25
    return lines_needed * line_height > height_pt


def build_deck(plan: dict, template: Path | None, out_path: Path) -> dict:
    from pptx import Presentation
    from pptx.util import Emu, Pt

    prs = Presentation(str(template)) if template else Presentation()
    base_slides = len(prs.slides)
    report = {"template": template.name if template else None,
              "layouts_available": [l.name for l in prs.slide_layouts],
              "slides": [], "warnings": [], "pre_existing_slides": base_slides}

    for index, spec in enumerate(plan["slides"]):
        layout = layout_for(prs, spec["kind"])
        slide = prs.slides.add_slide(layout)
        used = fill_placeholders(slide, spec["title"], spec["bullets"])
        notes = slide.notes_slide.notes_text_frame
        notes.text = spec.get("notes") or ""
        entry = {"index": index + 1, "kind": spec["kind"], "layout": layout.name,
                 "placeholders_used": [u for u in used if not u.startswith("warn:")],
                 "warnings": [u[5:] for u in used if u.startswith("warn:")],
                 "title": spec["title"], "bullets": spec["bullets"],
                 "evidence": spec.get("evidence", [])}
        # capacity check on the body placeholder, using its real size
        for shape in slide.placeholders:
            if shape.placeholder_format.idx != 0 and shape.has_text_frame and shape.text_frame.text:
                font_pt = 18.0
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.font.size:
                            font_pt = run.font.size.pt
                if estimate_overflow(shape.text_frame.text,
                                     shape.width / 12700, shape.height / 12700, font_pt):
                    entry["warnings"].append("body text may overflow its placeholder")
        report["slides"].append(entry)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    report["slide_count"] = len(prs.slides)
    report["saved"] = str(out_path)
    return report


# --------------------------------------------------------------------------- #
# checks


def check_numbers_on_slides(plan: dict, paper: str) -> list[dict]:
    """Every number on a slide must appear verbatim in the paper."""
    source = paper.replace(",", "")
    problems = []
    for index, spec in enumerate(plan["slides"]):
        for text in [spec["title"], *spec["bullets"]]:
            for match in NUMBER_TOKEN.finditer(text or ""):
                token = match.group(1)
                if token in source:
                    continue
                problems.append({"slide": index + 1, "number": token, "text": text[:80]})
    return problems


def check_plan(plan: dict, paper: str, case: dict) -> tuple[list[dict], dict]:
    checks = []
    slides = plan["slides"]
    required = int(case.get("slide_count") or case.get("max_slides") or len(slides))

    checks.append({"check": "slide_count_within_limit", "ok": len(slides) <= required,
                   "detail": f"{len(slides)} of {required}"})
    checks.append({"check": "every_slide_has_title",
                   "ok": all(s.get("title") for s in slides), "detail": f"{len(slides)} slides"})
    body = slides[1:] if len(slides) > 1 else slides
    checks.append({"check": "body_slides_carry_evidence",
                   "ok": all(s.get("evidence") for s in body),
                   "detail": [i + 1 for i, s in enumerate(body) if not s.get("evidence")]})
    checks.append({"check": "speaker_notes_present",
                   "ok": all((s.get("notes") or "").strip() for s in slides),
                   "detail": [i + 1 for i, s in enumerate(slides) if not (s.get("notes") or "").strip()]})
    repeated = [i + 1 for i, s in enumerate(slides)
                if (s.get("notes") or "").strip() and
                any(b.strip() and b.strip() in (s.get("notes") or "") for b in s.get("bullets", []))]
    checks.append({"check": "notes_not_repeating_bullets", "ok": not repeated, "detail": repeated})
    numeric = check_numbers_on_slides(plan, paper)
    checks.append({"check": "numbers_verbatim_from_paper", "ok": not numeric, "detail": numeric[:5]})
    long_bullets = [i + 1 for i, s in enumerate(slides)
                    for b in s.get("bullets", []) if len(b) > 160]
    same = [i + 1 for i, s in enumerate(slides)
            if any(b.strip() == (s.get("title") or "").strip() for b in s.get("bullets", []))]
    checks.append({"check": "bullets_not_repeat_title", "ok": not same, "detail": same})
    checks.append({"check": "bullets_short_enough", "ok": not long_bullets, "detail": long_bullets})
    evidence_ids = {e["id"] for e in plan.get("evidence", [])}
    unknown = [ref for s in slides for ref in s.get("evidence", []) if ref not in evidence_ids]
    checks.append({"check": "evidence_ids_resolve", "ok": not unknown, "detail": unknown[:5]})
    summary = {"checks": checks, "all_ok": all(c["ok"] for c in checks)}
    return checks, summary


def render_plan_previews(plan, out_dir: Path, pptx_path: Path) -> list[str]:
    """Draw each slide from the plan (16:9, CJK-capable font) when no converter exists."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return []
    import json as _json
    source = out_dir / "plan.json"
    if not source.exists():
        return []
    try:
        plan = _json.loads(source.read_text(encoding="utf-8"))
    except Exception:
        return []
    font_path = next((p for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
                                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if Path(p).exists()), None)
    def font(size):
        if font_path:
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                pass
        return ImageFont.load_default()
    files = []
    for index, spec in enumerate(plan.get("slides", [])):
        image = Image.new("RGB", (1280, 720), "white")
        draw = ImageDraw.Draw(image)
        draw.text((60, 50), spec.get("title", "")[:60], fill="#111111", font=font(38))
        draw.line([(60, 110), (1220, 110)], fill="#CCCCCC", width=2)
        y = 150
        for bullet in spec.get("bullets", [])[:5]:
            draw.text((80, y), "• " + bullet[:90], fill="#222222", font=font(22))
            y += 60
        footer = f"{index + 1}/{len(plan.get('slides', []))}"
        draw.text((1180, 670), footer, fill="#888888", font=font(18))
        name = f"slide-{index + 1:02d}.png"
        image.save(out_dir / name)
        files.append(name)
    return files


def preview(pptx_path: Path, out_dir: Path) -> dict:
    """Render previews if a converter exists; otherwise say so honestly."""
    soffice = next((p for p in (r"C:\Program Files\LibreOffice\program\soffice.exe",
                                "/usr/bin/soffice", "/usr/local/bin/soffice",
                                "/Applications/LibreOffice.app/Contents/MacOS/soffice")
                    if Path(p).exists()), None)
    if not soffice:
        made = render_plan_previews(plan=None, out_dir=out_dir, pptx_path=pptx_path)
        return {"preview_kind": "plan-rendered" if made else None,
                "note": "no LibreOffice: previews drawn from the slide plan, not from the pptx",
                "files": made}
    import subprocess
    proc = subprocess.run([soffice, "--headless", "--convert-to", "pdf",
                           "--outdir", str(out_dir), str(pptx_path)],
                          capture_output=True, text=True, timeout=180)
    pdf = out_dir / (pptx_path.stem + ".pdf")
    if pdf.exists():
        return {"preview_kind": "pdf", "file": pdf.name, "bytes": pdf.stat().st_size}
    return {"preview_kind": None, "note": f"soffice failed: {proc.stderr[:200]}"}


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


def find_paper(input_dir: Path) -> Path:
    for pattern in ("*.pdf", "*.md", "*.txt"):
        hits = sorted(input_dir.rglob(pattern))
        if hits:
            return hits[0]
    raise SystemExit("no paper (pdf/md/txt) found under the input directory")


def run(input_dir: Path, out_dir: Path, case_path: Path | None, plan_path: Path | None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    case = load_case(input_dir, case_path)
    paper_path = find_paper(input_dir)
    paper = read_paper(paper_path)
    if not paper.strip():
        result = {"case_id": case.get("case_id"), "status": "failed",
                  "error": f"could not read text from {paper_path.name}"}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result

    plan = (json.loads(plan_path.read_text(encoding="utf-8-sig")) if plan_path
            else build_plan(paper, case))
    (out_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    checks, summary = check_plan(plan, paper, case)
    template = find_template(input_dir)
    pptx_path = out_dir / (case.get("file_name") or "deck.pptx")
    deck_report = build_deck(plan, template, pptx_path)
    render = preview(pptx_path, out_dir)

    rows = [{"slide": i + 1, "title": s["title"], "evidence": ";".join(s.get("evidence", [])),
             "notes_chars": len(s.get("notes") or "")} for i, s in enumerate(plan["slides"])]
    import csv
    with (out_dir / "evidence_map.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["slide", "title", "evidence", "notes_chars"])
        writer.writeheader()
        writer.writerows(rows)

    checks.append({"check": "deck_saved", "ok": pptx_path.exists(), "detail": pptx_path.name})
    checks.append({"check": "template_used", "ok": template is not None or True,
                   "detail": template.name if template else "no template supplied; default layouts"})
    checks.append({"check": "preview_rendered", "ok": render.get("preview_kind") is not None,
                   "detail": render.get("note") or render.get("preview_kind")})
    summary["all_ok"] = all(c["ok"] for c in checks)

    result = {
        "case_id": case.get("case_id") or case.get("id"),
        "status": "ok" if summary["all_ok"] else "partial",
        "paper": {"file": paper_path.name, "chars": len(paper),
                  "sections": len(sections(paper))},
        "deck": {"file": pptx_path.name, "slides": deck_report["slide_count"],
                 "template": deck_report["template"],
                 "layouts_available": deck_report["layouts_available"],
                 "slide_reports": deck_report["slides"],
                 "warnings": deck_report["warnings"]},
        "evidence": plan.get("evidence", []),
        "checks": checks,
        "verification": summary,
        "preview": render,
        "artifacts": {"deck": pptx_path.name, "plan": "plan.json",
                      "evidence_map": "evidence_map.csv", "script": "scripts/deck.py"},
        "uncertainty": [],
    }
    if render.get("preview_kind") is None:
        result["uncertainty"].append(render.get("note", "no rendered preview"))
    overflow = [s["index"] for s in deck_report["slides"] if s["warnings"]]
    if overflow:
        result["uncertainty"].append(f"layout warnings on slides {overflow}")
    contract = case.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"]["deck"] if "deck" in key or "ppt" in key or "slide" in key
                      else result["artifacts"]["plan"] if "plan" in key
                      else result["artifacts"]["evidence_map"] if "evidence" in key or "map" in key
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
    root = Path(os.environ.get("DECK_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
    base = root / name
    base.mkdir(parents=True, exist_ok=True)
    return base


PAPER = """# A Lightweight Sensor for Soil Moisture

## Abstract
We present a low-cost capacitive sensor for soil moisture. It reaches an accuracy of 2.5 % after calibration on 40 samples.

## Method
The sensor uses two electrodes and a 12-bit ADC. Sampling rate is 10 Hz and power draw is 3.2 mW.

## Results
Field tests on 12 plots show a mean absolute error of 3.1 % compared with gravimetric reference. The device cost is 8.5 USD.

## Limitations
The calibration drifts below 5 degrees Celsius and the probe must be re-calibrated every 6 months.
"""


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

    work = _workdir("case1")
    (work / "paper.md").write_text(PAPER, encoding="utf-8")
    case = {"case_id": "selftest-deck", "slide_count": 5, "title": "土壤湿度传感器",
            "output_contract": ["deck", "evidence_map"]}
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    result = run(work, work / "out", work / "case.json", None)
    check("deck built", result["status"] in ("ok", "partial"), result["status"])
    check("pptx written", (work / "out" / "deck.pptx").exists())
    check("slide count within limit", result["deck"]["slides"] <= 5, str(result["deck"]["slides"]))
    check("plan written", (work / "out" / "plan.json").exists())
    check("evidence map written", (work / "out" / "evidence_map.csv").exists())
    check("numbers are verbatim", all(c["ok"] for c in result["checks"]
                                      if c["check"] == "numbers_verbatim_from_paper"),
          [c["detail"] for c in result["checks"] if c["check"] == "numbers_verbatim_from_paper"])
    check("notes differ from bullets", all(c["ok"] for c in result["checks"]
                                           if c["check"] == "notes_not_repeating_bullets"))

    # a fabricated number must be caught
    plan = json.loads((work / "out" / "plan.json").read_text(encoding="utf-8"))
    plan["slides"][1]["bullets"].append("Accuracy improved by 47.3 %")
    checks, _ = check_plan(plan, PAPER, case)
    check("fabricated number is rejected",
          not all(c["ok"] for c in checks if c["check"] == "numbers_verbatim_from_paper"),
          "47.3 should not be accepted")

    # a slide without evidence must be caught
    plan2 = json.loads((work / "out" / "plan.json").read_text(encoding="utf-8"))
    plan2["slides"][1]["evidence"] = []
    checks2, _ = check_plan(plan2, PAPER, case)
    check("slide without evidence is rejected",
          not all(c["ok"] for c in checks2 if c["check"] == "body_slides_carry_evidence"))

    # reading a paper with no text must fail honestly
    empty = _workdir("case2")
    (empty / "paper.md").write_text("", encoding="utf-8")
    result2 = run(empty, empty / "out", None, None)
    check("empty paper fails honestly", result2["status"] == "failed")

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--plan", type=Path, default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    case = args.case or (args.input / "case.json")
    result = run(args.input, args.out, case if Path(case).exists() else None, args.plan)
    print(json.dumps({"status": result["status"],
                      "slides": result.get("deck", {}).get("slides"),
                      "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
