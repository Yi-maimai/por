#!/usr/bin/env python3
"""Build an editable .pptx from a validated deck plan, then check it reopens.

Design rules this script enforces (they are the point of the skill):

* with a template, the template's masters, layouts, theme fonts and colours are
  reused and never overwritten: only placeholder *content* is written;
* without a template, a neutral academic grid is composed explicitly (title,
  claim line, evidence bullets, footer, figure column) so nothing depends on a
  placeholder inheriting an unknown position;
* every content slide shows its single claim as its own line - a page is one
  assertion, not a list;
* each slide carries its evidence pointer in the footer and its locator in the
  speaker notes, so the deck can be audited page by page;
* text is fitted by measurement, not by PowerPoint's silent autofit: if it
  cannot fit at the readable floor, bullets move to the notes and the change is
  recorded instead of shrinking to something unreadable;
* a figure that could not be extracted is drawn as an explicit placeholder with
  its figure number and page, never as invented content.

Usage:
  python build_deck.py --plan deck-plan.json --out deck.pptx \
      [--template master.pptx --template-mode layouts|deck] \
      [--paper paper.json] [--report build.json] [--strict-fit]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2p_common import normalize, read_json, write_json  # noqa: E402

try:  # python-pptx is optional: the plan, the outline and the previews do not need it
    from pptx import Presentation  # noqa: E402
    from pptx.dml.color import RGBColor  # noqa: E402
    from pptx.enum.dml import MSO_LINE_DASH_STYLE  # noqa: E402
    from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER as PH  # noqa: E402
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
    from pptx.oxml.ns import qn  # noqa: E402
    from pptx.util import Emu, Inches, Pt  # noqa: E402

    PPTX_AVAILABLE = True
    INK = RGBColor(0x1B, 0x1F, 0x24)
    ACCENT = RGBColor(0x1F, 0x4E, 0x79)
    MUTED = RGBColor(0x74, 0x7B, 0x85)
    RULE = RGBColor(0xC9, 0xD2, 0xDC)
    WARN = RGBColor(0xA0, 0x54, 0x00)
except Exception as _pptx_error:  # pragma: no cover - depends on the environment
    class _Missing:
        """Stand-in so signatures and module constants still resolve at import."""

        def __getattr__(self, name):  # noqa: D401 - trivial
            return None

        def __call__(self, *args, **kwargs):
            return None

    Presentation = None  # type: ignore
    RGBColor = _Missing()  # type: ignore
    MSO_LINE_DASH_STYLE = MSO_SHAPE = PH = MSO_ANCHOR = PP_ALIGN = qn = _Missing()
    Emu = Inches = Pt = _Missing()
    PPTX_AVAILABLE = False
    PPTX_IMPORT_ERROR = f"{type(_pptx_error).__name__}: {_pptx_error}"
    INK = ACCENT = MUTED = RULE = WARN = None  # type: ignore

BODY_FLOOR_PT = 14
BODY_BASE_PT = 20
TITLE_BASE_PT = 30
TITLE_FLOOR_PT = 22
LINE_SPACING = 1.20
SPACE_AFTER_PT = 8.0
INDENT_PT = 22.0

SLIDE_W, SLIDE_H = 13.333, 7.5
MARGIN = 0.85


# --------------------------------------------------------------------------- #
# text measurement
# --------------------------------------------------------------------------- #
def width_pt(text: str, size_pt: float) -> float:
    total = 0.0
    for ch in normalize(text):
        total += size_pt if ord(ch) > 0x2E7F else size_pt * 0.55
    return total


def est_lines(text: str, size_pt: float, box_width_pt: float) -> int:
    if box_width_pt <= 0:
        return 99
    return max(1, math.ceil(width_pt(text, size_pt) / max(box_width_pt, 1)))


def est_height(blocks, box_w_pt, size_pt) -> float:
    height = 0.0
    for text, level in blocks:
        w = box_w_pt - INDENT_PT * level
        height += est_lines(text, size_pt, w) * size_pt * LINE_SPACING + SPACE_AFTER_PT
    return height


def fit_blocks(blocks, box_w_pt, box_h_pt, base_pt, floor_pt):
    size = base_pt
    while size >= floor_pt:
        if est_height(blocks, box_w_pt, size) <= box_h_pt:
            return size, round(est_height(blocks, box_w_pt, size), 1), False
        size -= 1
    return floor_pt, round(est_height(blocks, box_w_pt, floor_pt), 1), \
        est_height(blocks, box_w_pt, floor_pt) > box_h_pt


# --------------------------------------------------------------------------- #
# shape helpers
# --------------------------------------------------------------------------- #
def set_run(run, size=None, bold=None, color=None, font=None, italic=None):
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    if font:
        run.font.name = font
        rpr = run._r.get_or_add_rPr()
        ea = rpr.find(qn("a:ea"))
        if ea is None:
            ea = rpr.makeelement(qn("a:ea"), {})
            rpr.append(ea)
        ea.set("typeface", font)


def parse_emphasis(text: str):
    """Split on **markers** so a plan can emphasise a phrase without markup
    appearing on the slide."""
    parts, bold = [], False
    for chunk in text.split("**"):
        if chunk:
            parts.append((chunk, bold))
        bold = not bold
    return parts or [(text, False)]


def fill_tf(tf, paragraphs, size, color, bold_all=False, align=PP_ALIGN.LEFT,
            font=None, anchor=MSO_ANCHOR.TOP, space_after=SPACE_AFTER_PT):
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.clear()
    for i, para in enumerate(paragraphs):
        text, level = (para if isinstance(para, tuple) else (para, 0))
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.level = min(int(level), 4)
        p.alignment = align
        p.space_after = Pt(space_after)
        p.line_spacing = LINE_SPACING
        for chunk, is_bold in parse_emphasis(text):
            r = p.add_run()
            r.text = chunk
            set_run(r, size=size, bold=bold_all or is_bold, color=color, font=font)


def textbox(slide, x, y, w, h):
    return slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))


def rule(slide, x, y, w, color=RULE):
    ln = slide.shapes.add_connector(1, Inches(x), Inches(y), Inches(x + w), Inches(y))
    ln.line.color.rgb = color
    ln.line.width = Pt(1)
    return ln


def placeholder_by(slide, wanted):
    for ph in slide.placeholders:
        if ph.placeholder_format.type in wanted:
            return ph
    return None


def layout_by_name(prs, *names):
    wanted = [n.lower() for n in names]
    for layout in prs.slide_layouts:
        if layout.name and layout.name.strip().lower() in wanted:
            return layout
    return None


def pick_template_layout(prs, kind):
    """Template path: prefer a named standard layout, else the best placeholder match."""
    if kind == "title":
        for name in ("title slide", "标题幻灯片", "封面"):
            found = layout_by_name(prs, name)
            if found is not None:
                return found
    else:
        for name in ("title and content", "标题和内容", "content", "正文"):
            found = layout_by_name(prs, name)
            if found is not None:
                return found
    for layout in prs.slide_layouts:
        have = {ph.placeholder_format.type for ph in layout.placeholders}
        wants = {PH.TITLE} if kind == "title" else {PH.TITLE, PH.BODY}
        if wants <= have:
            return layout
    return prs.slide_layouts[-1]


def drop_slides(prs):
    sld_ids = prs.slides._sldIdLst
    for sld_id in list(sld_ids):
        prs.part.drop_rel(sld_id.rId)
        sld_ids.remove(sld_id)


def set_notes(slide, notes: dict, paper_ref: str, moved: list[str] | None = None):
    parts = []
    if notes.get("transition"):
        parts.append("【承接】" + notes["transition"])
    if notes.get("emphasis"):
        parts.append("【强调】" + notes["emphasis"])
    if notes.get("delivery"):
        parts.append("【讲法】" + notes["delivery"])
    for qa in notes.get("qa") or []:
        q, a = qa.get("q", ""), qa.get("a", "")
        loc = qa.get("evidence") or ""
        parts.append(f"【可能被问】{q}\n【答】{a}" + (f"（证据：{loc}）" if loc else ""))
    if moved:
        parts.append("【版面溢出，移至讲稿】" + "；".join(moved))
    if paper_ref:
        parts.append(f"【证据定位】{paper_ref}")
    slide.notes_slide.notes_text_frame.text = "\n\n".join(parts)


def evidence_line(slide_plan) -> str:
    bits = []
    for ev in slide_plan.get("evidence") or []:
        unit = ev.get("unit", "")
        page = ev.get("page")
        if unit.startswith("fig:"):
            label = "Fig. " + unit.split(":", 1)[1]
        elif unit.startswith("tab:"):
            label = "Table " + unit.split(":", 1)[1]
        elif unit.startswith("page:"):
            label = "全文"
        else:
            label = ev.get("label") or unit
        bits.append(f"{label} (p.{page})" if page else label)
    return "证据 / Evidence: " + " · ".join(dict.fromkeys(bits))


def footer(slide, text, number, font, show_number=True):
    tb = textbox(slide, MARGIN, SLIDE_H - 0.62, SLIDE_W - MARGIN * 2 - 0.5, 0.34)
    tf = tb.text_frame
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    r = p.add_run()
    r.text = text
    set_run(r, size=9, color=MUTED, font=font)
    if show_number:
        nb = textbox(slide, SLIDE_W - MARGIN - 0.5, SLIDE_H - 0.62, 0.5, 0.34)
        nt = nb.text_frame
        nt.margin_top = nt.margin_bottom = 0
        pn = nt.paragraphs[0]
        pn.alignment = PP_ALIGN.RIGHT
        rn = pn.add_run()
        rn.text = str(number)
        set_run(rn, size=9, color=MUTED, font=font)


def placeholder_box(slide, box, label, font, hint="请替换为原文图，勿改数据"):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(box[0]), Inches(box[1]),
                                   Inches(box[2]), Inches(box[3]))
    shape.fill.background()
    shape.line.color.rgb = WARN
    shape.line.width = Pt(1.25)
    shape.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    shape.adjustments[0] = 0.02
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.clear()
    for i, (text, size, bold) in enumerate(((label, 11.5, True), (hint, 9.5, False))):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        p.space_after = Pt(4)
        r = p.add_run()
        r.text = text
        set_run(r, size=size, bold=bold, color=WARN, font=font)
    return shape


def add_caption(slide, box, text, font):
    cap = textbox(slide, box[0], box[1] + box[3] + 0.06, box[2], 0.3)
    fill_tf(cap.text_frame, [(text, 0)], 10, MUTED, font=font, space_after=0)


# --------------------------------------------------------------------------- #
# slide composition
# --------------------------------------------------------------------------- #
def compose_title(prs, sp, plan, font, template):
    slide = prs.slides.add_slide(pick_template_layout(prs, "title") if template
                                 else prs.slide_layouts[6])
    title = sp.get("title") or ""
    claim = sp.get("claim") or ""
    paper = plan.get("paper") or {}
    authors = "、".join(paper.get("authors") or [])
    venue = paper.get("venue") or ""

    if template:
        tph = placeholder_by(slide, {PH.TITLE, PH.CENTER_TITLE})
        sph = placeholder_by(slide, {PH.SUBTITLE, PH.BODY})
        if tph is not None:
            size, _, _ = fit_blocks([(title, 0)], Emu(tph.width).pt, Emu(tph.height).pt, 36, 22)
            fill_tf(tph.text_frame, [(title, 0)], size, None, bold_all=True, font=font)
        if sph is not None:
            blocks = [(claim, 0)] + [(x, 0) for x in [authors, venue] if x]
            size, _, _ = fit_blocks(blocks, Emu(sph.width).pt, Emu(sph.height).pt, 18, 12)
            fill_tf(sph.text_frame, blocks, size, None, font=font)
        return slide, {"layout": "title", "template_placeholders": True}

    # designed cover: kicker / title / meta, left aligned on the same grid as body pages
    if venue or authors:
        kick = textbox(slide, MARGIN, 1.55, SLIDE_W - MARGIN * 2, 0.34)
        fill_tf(kick.text_frame, [("  ·  ".join([x for x in [venue, authors] if x]), 0)],
                12, MUTED, font=font, space_after=0)
    size, _, over = fit_blocks([(title, 0)], (SLIDE_W - MARGIN * 2) * 72, 2.6 * 72, 40, 26)
    tb = textbox(slide, MARGIN, 2.1, SLIDE_W - MARGIN * 2, 2.6)
    fill_tf(tb.text_frame, [(title, 0)], size, INK, bold_all=True, font=font)
    rule(slide, MARGIN, 4.95, 3.2, ACCENT)
    if claim and claim != title:
        cb = textbox(slide, MARGIN, 5.15, SLIDE_W - MARGIN * 2, 0.9)
        fill_tf(cb.text_frame, [(claim, 0)], 16, ACCENT, font=font)
    return slide, {"layout": "title", "title_pt": size, "overflow": over}


def compose_content(slide, sp, idx, plan, paper_units, font, template, cite,
                    degr, report_entry):
    kind = sp.get("layout") or "content"
    title = sp.get("title") or ""
    claim = sp.get("claim") or ""
    bullets = list(sp.get("bullets") or [])
    visual = sp.get("visual") or {}
    has_visual = bool(visual) and kind in {"figure", "table"}
    moved: list[str] = []

    body_w = (SLIDE_W - MARGIN * 2) * (0.44 if has_visual else 1.0)
    body_h = 3.55 if has_visual else 3.9

    tgt_title = None
    tgt_body = None
    if template:
        tgt_title = placeholder_by(slide, {PH.TITLE, PH.CENTER_TITLE})
        tgt_body = placeholder_by(slide, {PH.BODY, PH.OBJECT})

    # ---- title ----
    title_pt_base = 28 if kind != "section" else 32
    if tgt_title is not None:
        size, _, over = fit_blocks([(title, 0)], Emu(tgt_title.width).pt,
                                   Emu(tgt_title.height).pt, title_pt_base, TITLE_FLOOR_PT)
        fill_tf(tgt_title.text_frame, [(title, 0)], size, None, bold_all=True, font=font)
        report_entry["title_pt"] = size
        if over:
            degr.append({"slide": sp.get("id"), "what": "title_overflow",
                         "detail": f"title needs more room than the placeholder at {size}pt"})
    else:
        size, _, over = fit_blocks([(title, 0)], (SLIDE_W - MARGIN * 2) * 72, 0.95 * 72,
                                   title_pt_base, TITLE_FLOOR_PT)
        tb = textbox(slide, MARGIN, 0.52, SLIDE_W - MARGIN * 2, 0.95)
        fill_tf(tb.text_frame, [(title, 0)], size, INK, bold_all=True, font=font)
        rule(slide, MARGIN, 1.55, SLIDE_W - MARGIN * 2)
        report_entry["title_pt"] = size
        if over:
            degr.append({"slide": sp.get("id"), "what": "title_overflow", "detail": title[:40]})

    # ---- claim line: the one assertion this page makes ----
    claim_ok = bool(claim) and normalize(claim) != normalize(title)
    claim_box = None
    if claim_ok:
        if template and tgt_body is not None:
            # template has no dedicated claim slot: the claim becomes the first,
            # bolded paragraph of the body placeholder (recorded as a degradation).
            claim_box = None
            degr.append({"slide": sp.get("id"), "what": "template_claim_in_body",
                         "detail": "template has no separate claim placeholder"})
        else:
            claim_box = textbox(slide, MARGIN, 1.68, body_w, 0.75)
            size, _, over = fit_blocks([(claim, 0)], body_w * 72, 0.75 * 72, 17, 13)
            fill_tf(claim_box.text_frame, [(claim, 0)], size, ACCENT, font=font)
            report_entry["claim_pt"] = size
            if over:
                degr.append({"slide": sp.get("id"), "what": "claim_overflow",
                             "detail": claim[:40]})

    # ---- body ----
    if template and tgt_body is not None:
        target = tgt_body
        if has_visual:
            target.left, target.width = Inches(MARGIN), Inches(body_w)
        paragraphs = ([(claim, 0)] if claim_ok else []) + [(b, 0) for b in bullets]
        keep_paras, moved = list(paragraphs), []
        size, _, over = fit_blocks(keep_paras, Emu(target.width).pt, Emu(target.height).pt,
                                   BODY_BASE_PT, BODY_FLOOR_PT)
        while over and len(keep_paras) > 1:
            moved.insert(0, keep_paras.pop()[0])
            size, _, over = fit_blocks(keep_paras, Emu(target.width).pt, Emu(target.height).pt,
                                       BODY_BASE_PT, BODY_FLOOR_PT)
        fill_tf(target.text_frame, keep_paras, size, None, font=font)
        report_entry["body_pt"] = size
        report_entry["bullets"] = len(keep_paras) - (1 if claim_ok else 0)
    else:
        top = 2.55 if claim_ok else 1.72
        height = (SLIDE_H - 0.72 - top) if not has_visual else body_h
        target = textbox(slide, MARGIN, top, body_w, height)
        keep = list(bullets)
        size, _, over = fit_blocks([(b, 0) for b in keep], body_w * 72, height * 72,
                                   BODY_BASE_PT, BODY_FLOOR_PT)
        while over and len(keep) > 1:
            moved.insert(0, keep.pop())
            size, _, over = fit_blocks([(b, 0) for b in keep], body_w * 72, height * 72,
                                       BODY_BASE_PT, BODY_FLOOR_PT)
        fill_tf(target.text_frame, [(b, 0) for b in keep], size, INK, font=font)
        report_entry["body_pt"] = size
        report_entry["bullets"] = len(keep)

    if over:
        degr.append({"slide": sp.get("id"), "what": "body_overflow_at_floor",
                     "detail": f"still overflowing at {BODY_FLOOR_PT}pt"})
    if moved:
        degr.append({"slide": sp.get("id"), "what": "bullets_moved_to_notes",
                     "moved": len(moved),
                     "detail": f"text did not fit at {BODY_FLOOR_PT}pt; detail moved to notes"})

    # ---- visual ----
    if has_visual:
        unit_id = visual.get("unit")
        unit = paper_units.get(unit_id or "", {})
        img = visual.get("image") or unit.get("image")
        label = visual.get("label") or unit.get("label") or unit_id or "Figure"
        if template:
            vbox = (SLIDE_W - MARGIN - 5.6, 2.5, 5.6, 3.5)
        else:
            vbox = (SLIDE_W - MARGIN - 5.75, 2.5, 5.75, 3.5)
        if img and Path(str(img)).exists():
            _picture_fit(slide, Path(str(img)), vbox)
            add_caption(slide, vbox, f"{label}（原文 p.{unit.get('page', '?')}）", font)
            report_entry["picture"] = str(img)
        else:
            placeholder_box(slide, vbox,
                            f"【图待补】{label} · 原文 p.{unit.get('page', '?')}", font)
            report_entry["picture"] = None
            degr.append({"slide": sp.get("id"), "what": "figure_placeholder",
                         "unit": unit_id, "detail": "no rendered crop available"})

    return slide, moved


def _picture_fit(slide, path: Path, box):
    from PIL import Image  # only used to preserve aspect ratio

    try:
        with Image.open(path) as im:
            iw, ih = im.size
        ratio = iw / ih
    except Exception:
        ratio = 16 / 9
    bw, bh = box[2], box[3]
    if bw / bh > ratio:
        w = bh * ratio
        x = box[0] + (bw - w) / 2
        slide.shapes.add_picture(str(path), Inches(x), Inches(box[1]),
                                 Inches(w), Inches(bh))
    else:
        h = bw / ratio
        y = box[1] + (bh - h) / 2
        slide.shapes.add_picture(str(path), Inches(box[0]), Inches(y),
                                 Inches(bw), Inches(h))


def build(plan: dict, paper: dict | None, template: Path | None, template_mode: str,
          strict_fit: bool) -> tuple[object, dict]:
    font = (plan.get("theme") or {}).get("font") or "Microsoft YaHei"
    report = {"degradations": [], "slides": [], "template": str(template) if template else None,
              "template_mode": template_mode if template else "none", "font": font}

    if template:
        prs = Presentation(str(template))
        report["template_layouts"] = [l.name for l in prs.slide_layouts]
        report["template_slides"] = len(prs.slides)
        if template_mode == "layouts":
            drop_slides(prs)
            report["dropped_sample_slides"] = True
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(SLIDE_W), Inches(SLIDE_H)

    existing = list(prs.slides) if (template and template_mode == "deck") else []
    slides = plan.get("slides") or []
    paper_units = {u["id"]: u for u in (paper or {}).get("units", [])}
    cite = (plan.get("paper") or {}).get("short_cite") or ""
    degr = report["degradations"]

    for idx, sp in enumerate(slides, start=1):
        kind = sp.get("layout") or "content"
        entry: dict = {"id": sp.get("id"), "index": idx, "layout": kind}
        if idx - 1 < len(existing):
            slide = existing[idx - 1]
            entry["reused"] = True
            moved = []
        elif kind == "title":
            slide, extra = compose_title(prs, sp, plan, font, template)
            entry.update(extra)
            moved = []
        else:
            if not template:
                slide = prs.slides.add_slide(prs.slide_layouts[6])
            else:
                slide = prs.slides.add_slide(pick_template_layout(prs, "content"))
            slide, moved = compose_content(slide, sp, idx, plan, paper_units, font, template,
                                           cite, degr, entry)

        if kind == "title":
            footer(slide, cite, idx, font, show_number=False)
        else:
            ev = evidence_line(sp)
            footer(slide, " ".join([x for x in [cite, ev] if x]), idx, font)
        paper_ref = "；".join(
            f"{e.get('unit')} p.{e.get('page')}" for e in (sp.get("evidence") or [])
            if e.get("page")) or cite
        set_notes(slide, sp.get("notes") or {}, paper_ref, moved)
        report["slides"].append(entry)

    props = prs.core_properties
    props.title = title_for(plan)
    props.subject = "论文转学术 PPT：页级主张 + 证据映射"
    authors = (plan.get("paper") or {}).get("authors") or []
    props.author = authors[0] if authors else "paper2deck skill"
    props.comments = ("Generated by the paper2deck skill. Page-level evidence and "
                      "speaker notes are recorded per slide.")
    return prs, report


def title_for(plan: dict) -> str:
    return (plan.get("paper") or {}).get("title") or "学术汇报"


def verify(path: Path, expected_slides: int) -> dict:
    prs = Presentation(str(path))
    issues, notes_ok = [], 0
    for i, slide in enumerate(prs.slides, start=1):
        text = " ".join(sh.text_frame.text for sh in slide.shapes
                        if sh.has_text_frame and sh.text_frame.text)
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            notes_ok += 1
        else:
            issues.append(f"slide {i}: no speaker notes")
        if not text.strip():
            issues.append(f"slide {i}: no text content")
    if len(prs.slides) != expected_slides:
        issues.append(f"slide count {len(prs.slides)} != plan {expected_slides}")
    return {"slides": len(prs.slides), "slides_with_notes": notes_ok, "issues": issues,
            "reopen_ok": True, "size_bytes": path.stat().st_size}



def _pptx_missing(out: Path, plan: dict, plan_path: Path) -> dict:
    """Write an honest partial deliverable when python-pptx is unavailable."""
    cover = plan.get("cover") or {}
    slides = plan.get("slides") or []
    lines = [f"# {cover.get('title') or 'Deck outline'}", ""]
    for index, slide in enumerate(slides, start=1):
        lines.append(f"## {index}. {slide.get('title') or ''}")
        for bullet in slide.get("bullets") or []:
            lines.append(f"- {bullet}")
        evidence = slide.get("evidence") or slide.get("evidence_ids") or []
        if evidence:
            lines.append(f"  - evidence: {evidence}")
        lines.append("")
    outline = out.with_suffix(".outline.md")
    outline.write_text("\n".join(lines), encoding="utf-8")
    write_json(out.with_suffix(".partial.json"), {
        "status": "partial",
        "reason": "python-pptx is not installed; the .pptx could not be produced",
        "import_error": PPTX_IMPORT_ERROR,
        "delivered_instead": [str(outline.name), "deck-plan.json", "preview/*.png"],
        "next_action": "pip install python-pptx, then re-run build_deck.py",
    })
    return {"status": "partial",
            "reason": "python-pptx missing: delivered plan + outline + previews instead",
            "outline": str(outline),
            "import_error": PPTX_IMPORT_ERROR}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--paper", type=Path, default=None)
    ap.add_argument("--template", type=Path, default=None)
    ap.add_argument("--template-mode", choices=["layouts", "deck"], default="layouts")
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--strict-fit", action="store_true")
    args = ap.parse_args()

    plan = read_json(args.plan)
    paper = read_json(args.paper) if args.paper and args.paper.exists() else None
    if not PPTX_AVAILABLE:
        # no python-pptx: still deliver what does not need it, and say why
        report = _pptx_missing(args.out, plan, args.plan)
        write_json(args.report, report) if args.report else None
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if args.strict_fit:
        for sp in plan.get("slides") or []:
            sp.setdefault("limits", {})
    prs, report = build(plan, paper, args.template, args.template_mode, args.strict_fit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(args.out))
    report["verify"] = verify(args.out, len(plan.get("slides") or []))
    report["status"] = "ok" if not report["verify"]["issues"] else "partial"
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2)[:6000])
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
