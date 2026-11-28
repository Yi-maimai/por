#!/usr/bin/env python3
"""Parse a scientific PDF into structure that can be audited page by page.

Pipeline: backend -> page furniture -> tables -> reading order -> paragraphs ->
sections -> equations -> figures -> references -> checks -> outputs.

Every element carries page + bbox + the method that produced it, so a reviewer
can jump back to the page. Nothing is invented: what could not be recovered is
listed under `uncertainty`, and what was dropped (headers, footers) is listed
under `headers_footers`.

Usage:
  python parse.py --input paper.pdf --out /app/output
  python parse.py --case /input/case.json --input-dir /input --out /app/output
  python parse.py --input paper.pdf --out out --backend pdfminer --strict
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import backends as bk
import layout
import ocr as ocrlib
import structure
import tables as tbl
import validate
from formulas import extract_equations, numbering_report
from p2s_common import (bbox_of, compact, norm, read_json, sha256_file,
                        write_json)

PDF_SUFFIXES = {".pdf"}
TEXT_SUFFIXES = {".md", ".txt"}
CAPTION_RE = re.compile(r"^\s*(figure|fig\.?|图)\s*([0-9]{1,3}|[IVX]{1,5})\b[.:：、]?\s*(.*)$", re.I)


def find_pdf(args) -> tuple[Path | None, list[str]]:
    notes = []
    if args.input:
        p = Path(args.input)
        if p.is_file():
            return p, notes
        if p.is_dir():
            args.input_dir = p
    if args.case:
        case_path = Path(args.case)
        if case_path.exists():
            case = read_json(case_path)
            for m in re.finditer(r'"([^"]+\.pdf)"', json.dumps(case, ensure_ascii=False), re.I):
                cand = Path(m.group(1))
                if not cand.is_absolute():
                    cand = (case_path.parent / cand)
                if cand.exists():
                    return cand, notes
            notes.append("case.json had no resolvable .pdf path; scanned the input directory")
    if args.input_dir:
        pdfs = sorted(Path(args.input_dir).rglob("*.pdf"))
        if len(pdfs) == 1:
            return pdfs[0], notes
        if pdfs:
            biggest = max(pdfs, key=lambda p: p.stat().st_size)
            notes.append(f"{len(pdfs)} PDFs found; parsed the largest: {biggest.name}")
            return biggest, notes
    return None, notes


def _inside(b, outer, tol=2.0) -> bool:
    return (outer[0] - tol <= b[0] and b[2] <= outer[2] + tol
            and outer[1] - tol <= b[1] and b[3] <= outer[3] + tol)


def figure_regions(page) -> list[list[float]]:
    """Image boxes that plausibly contain graphics (not page-wide backgrounds)."""
    pw, ph = page.get("width") or 1, page.get("height") or 1
    out = []
    for img in page.get("images", []):
        b = img["bbox"]
        w, h = b[2] - b[0], b[3] - b[1]
        area = (w * h) / (pw * ph)
        if area < 0.005 or area > 0.75:
            continue
        if w > 0.98 * pw and h > 0.98 * ph:
            continue
        out.append(b)
    return out


TABLE_CAPTION_RE = re.compile(r"^\s*(table|表)\s*([0-9]{1,2}|[IVX]{1,4})\b", re.I)
FIG_CAPTION_RE = re.compile(r"^\s*(figure|fig\.?|图)\s*([0-9]{1,2}|[IVX]{1,4})\b", re.I)


def nearest_caption(body_lines, bbox, radius: float = 90.0):
    """Closest captions above or below a table region, and their kind."""
    best = None
    for line in body_lines:
        text = norm(line.get("text") or "")
        kind = "table" if TABLE_CAPTION_RE.match(text) else (
            "figure" if FIG_CAPTION_RE.match(text) else None)
        if not kind:
            continue
        gap = min(abs(line["bbox"][1] - bbox[3]), abs(bbox[1] - line["bbox"][3]))
        if gap > radius:
            continue
        if best is None or gap < best[0]:
            best = (gap, kind, text)
    return best


def build_tables(page, body_lines, strict: bool, cols, heading_size: float = 0.0
                 ) -> tuple[list[dict], set[int]]:
    # 1) a real caption is the strongest evidence that a table exists here
    captioned = tbl.tables_from_captions(page, body_lines, heading_size)
    if captioned:
        captioned = [t for t in captioned
                     if t["rows"] >= 2 and t["cols"] >= 2
                     and sum(1 for r in t["cells"] for c in r if not c["empty"])
                     >= 0.5 * t["rows"] * t["cols"]]
    if captioned:
        used = {i for i, line in enumerate(body_lines)
                if any(_inside(line["bbox"], t["bbox"], 3) for t in captioned)}
        return captioned, used

    # 2) a full grid drawn with both horizontal and vertical rules
    ruled = tbl.tables_from_rulings(page, body_lines)
    if ruled:
        used = {i for i, line in enumerate(body_lines)
                if any(_inside(line["bbox"], t["bbox"], 3) for t in ruled)}
        return ruled, used

    if strict:
        return [], set()

    # 3) last resort: rules on one axis only, no caption
    cands = tbl.tables_from_horizontal_rules(page, body_lines) + \
        tbl.tables_from_text(page, body_lines)
    kept = []
    for cand in cands:
        cells = [c for r in cand["cells"] for c in r]
        if not cells:
            continue
        short = sum(1 for c in cells if len(c["text"]) <= 30)
        non_empty = sum(1 for c in cells if not c["empty"])
        col_w = (cols[0][1] - cols[0][0]) if cols else page.get("width", 600)
        max_w = 0.66 * page["width"] if len(cols) <= 1 else 1.05 * col_w
        if not (2 <= cand["cols"] <= 8 and 2 <= cand["rows"] <= 40):
            continue
        if short < 0.6 * len(cells) or non_empty < 0.5 * len(cells):
            continue
        if (cand["bbox"][2] - cand["bbox"][0]) > max_w:
            continue
        cap = nearest_caption(body_lines, cand["bbox"])
        if cap and cap[1] == "figure":
            continue
        kept.append(cand)
    if not kept:
        return [], set()
    used = {i for i, line in enumerate(body_lines)
            if any(_inside(line["bbox"], c["bbox"], 3) for c in kept)}
    return kept, used


def collect_figures(pages, all_lines) -> list[dict]:
    figures = []
    for line in all_lines:
        text = norm(line.get("text") or "")
        m = CAPTION_RE.match(text)
        if not m:
            continue
        if len(m.group(3) or "") < 6:
            continue
        figures.append({
            "id": f"fig{len(figures) + 1:03d}",
            "label": f"{m.group(1).lower()} {m.group(2)}",
            "number": m.group(2),
            "page": line.get("page"),
            "caption": text,
            "bbox": [round(v, 1) for v in line["bbox"]],
            "caption_bbox": [round(v, 1) for v in line["bbox"]],
            "image_bbox": None,
        })
    for page in pages:
        for img in page.get("images", []):
            b = img["bbox"]
            if b[3] - b[1] < 40 or b[2] - b[0] < 40:
                continue
            near = [f for f in figures if f["page"] == page["n"] and f["image_bbox"] is None
                    and -80 <= (b[1] - f["caption_bbox"][3]) <= 320]
            if near:
                near[0]["image_bbox"] = [round(v, 1) for v in b]

    # the same figure is often captured twice ("Figure 3" caption + "Fig. 3" in-text
    # reference): keep the longest caption per number and page
    best: dict = {}
    for f in figures:
        key = (f["number"], f["page"])
        if key not in best or len(f["caption"]) > len(best[key]["caption"]):
            if key in best:
                f["image_bbox"] = f.get("image_bbox") or best[key].get("image_bbox")
            best[key] = f
    deduped = sorted(best.values(), key=lambda f: (f["page"], f["caption_bbox"][1]))
    for i, f in enumerate(deduped, start=1):
        f["id"] = f"fig{i:03d}"
    return deduped


def _ocr_only_pages(pdf: Path) -> list[dict]:
    """Page shells for a PDF whose text layer yielded nothing at all."""
    import pymupdf

    pages = []
    try:
        doc = pymupdf.open(str(pdf))
        for i, page in enumerate(doc):
            pages.append({"index": i, "number": i + 1,
                          "width": page.rect.width, "height": page.rect.height,
                          "body_lines": [], "images": [], "ocr": True})
        doc.close()
    except Exception:
        return []
    return pages


def ocr_stage(pdf: Path, doc: dict, out_dir: Path, mode: str, lang: str,
              dpi: int, max_pages: int = 0) -> dict:
    """Fill missing text layers by recognising rendered pages.

    Runs only when asked (force), or when a page has an image but no usable text
    (auto). Everything it did is reported, because OCR text is a transcription:
    quotes taken from it are not verbatim quotes from the PDF.
    """
    info = {"used": False, "mode": mode, "language": lang, "dpi": dpi,
            "pages": [], "error": None, "engine": "Windows.Media.Ocr"}
    if mode == "off":
        return info
    if not ocrlib.available():
        info["error"] = ("OCR engine unavailable: needs Windows PowerShell and "
                         "scripts/ocr_win.ps1")
        return info

    targets: list[int] = []
    if mode == "force":
        targets = list(range(len(doc["pages"])))
    else:
        targets = ocrlib.needs_ocr(doc["pages"])
    if not targets and not doc["pages"]:
        doc["pages"] = _ocr_only_pages(pdf)
        targets = list(range(len(doc["pages"])))
    total = len(doc["pages"])
    if mode == "auto" and total > 20 and len(targets) > 0.6 * total:
        # OCR-ing a minority of a damaged document produces a mixed text layer:
        # half transcribed, half broken, and the checks cannot tell them apart.
        info["deferred"] = len(targets)
        info["error"] = (f"{len(targets)} of {total} pages have no usable text layer; "
                          f"OCR-ing only some of them would leave a mixed document. Run with "
                          f"--ocr force (about {max(1, round(len(targets) * 2 / 60))} min) or "
                          f"--ocr-max-pages N for a deliberate subset")
        return info
    if max_pages and len(targets) > max_pages:
        info["skipped"] = len(targets) - max_pages
        targets = targets[:max_pages]
    if not targets:
        return info

    results = ocrlib.ocr_pages(pdf, targets, out_dir / ".ocr", dpi=dpi, lang=lang)
    filled, failed = [], []
    for index, res in results.items():
        if res.get("error"):
            failed.append({"page": index + 1, "error": res["error"]})
            continue
        if index >= len(doc["pages"]):
            continue
        doc["pages"][index]["body_lines"] = res["lines"]
        # validate.text_layer inspects page["lines"]; leaving the scan's running
        # head there would report the page as unreadable even after OCR read it
        doc["pages"][index]["lines"] = res["lines"]
        doc["pages"][index]["ocr"] = True
        doc["pages"][index]["ocr_language"] = res.get("language")
        filled.append(index + 1)
    first = results.get(targets[0]) if targets else None
    info.update({"used": bool(filled), "pages": filled, "failed": failed,
                 "language": (first or {}).get("language") or lang})
    if doc["pages"] and all(p.get("ocr") for p in doc["pages"]):
        # no font metrics anywhere: layout still works on OCR boxes, but column
        # detection and heading sizes are approximations
        info["geometry"] = False
    return info


def parse(pdf: Path, out_dir: Path, prefer: str | None, strict: bool,
          ocr_mode: str = "auto", ocr_lang: str = "zh-Hans-CN",
          ocr_dpi: int = 200, ocr_max_pages: int = 0) -> dict:
    doc, attempts, backend = bk.extract(pdf, prefer)
    uncertainty: list[str] = []
    changes: list[str] = []

    ocr_info = ocr_stage(pdf, doc, out_dir, ocr_mode, ocr_lang, ocr_dpi, ocr_max_pages)
    if ocr_info.get("used"):
        backend = f"{backend}+ocr" if doc["pages"] else "ocr"
        pages_hit = ", ".join(str(p) for p in ocr_info["pages"][:12])
        more = "" if len(ocr_info["pages"]) <= 12 else f" (+{len(ocr_info['pages']) - 12} more)"
        changes.append(
            f"{len(ocr_info['pages'])} page(s) had no usable text layer and were read with "
            f"{ocr_info['engine']} at {ocr_info['dpi']} dpi (language {ocr_info['language']})")
        uncertainty.append(
            f"pages {pages_hit}{more}: text came from OCR, not from the PDF's own text layer - "
            "quotes from these pages are transcriptions and may contain recognition errors; "
            "verify them against the page image before publishing")
    if ocr_info.get("failed"):
        uncertainty.append(
            f"OCR failed on {len(ocr_info['failed'])} page(s): "
            f"{ocr_info['failed'][0]['error'][:120]}")

    if not doc["pages"]:
        return {"status": "failed",
                "error": "no text extracted by any backend and OCR did not recover any page",
                "backend_attempts": attempts,
                "ocr": ocr_info,
                "uncertainty": ["the PDF yielded no text: it may be scanned, encrypted, "
                                "or use fonts without a Unicode mapping"],
                "suggestion": "install an OCR engine (Windows.Media.Ocr is used automatically "
                              "on Windows) or run OCR first, then parse the OCR text layer"}

    if not doc.get("geometry"):
        uncertainty.append("no line coordinates available from backend "
                           f"'{backend}': column order cannot be recovered, text follows "
                           "the PDF content stream")
    if backend not in {"pymupdf", "pdfminer", "pdfplumber"}:
        uncertainty.append(f"backend '{backend}' carries no font metrics: heading detection "
                           "relies on numbering and known section names only")

    furniture = layout.detect_furniture(doc["pages"])
    removed = layout.strip_furniture(doc["pages"], furniture)["removed"]

    body_size = layout.body_font_size(doc["pages"]) or 10.0
    all_tables, page_body_lines, page_cols = [], {}, {}
    image_excluded = 0
    margin_lines: list[dict] = []
    for page in doc["pages"]:
        body = page.get("body_lines", [])
        cols_pre = (layout.detect_columns(body, page["width"])
                    if doc.get("geometry") else [[0.0, page["width"]]])
        found, used_idx = build_tables(page, body, strict, cols_pre, body_size)
        for t in found:
            t["id"] = f"tab{len(all_tables) + 1:03d}"
            t["span_estimate"] = tbl.estimate_spans(t)
            tbl.attach_captions([t], body)
            all_tables.append(t)

        # lines that sit inside a figure box are axis labels / in-figure text, not prose
        # on an OCR'd page the whole page image IS the scan; treating it as a
        # figure box would throw away the text we just recognised
        regions = [] if page.get("ocr") else figure_regions(page)
        remaining = []
        pw = page.get("width") or 600
        wide = [l["bbox"] for l in body if (l["bbox"][2] - l["bbox"][0]) > 0.3 * pw]
        text_left = min((b[0] for b in wide), default=0.0)
        text_right = max((b[2] for b in wide), default=pw)
        for i, line in enumerate(body):
            if i in used_idx:
                continue
            if any(_inside(line["bbox"], r, 3) for r in regions):
                image_excluded += 1
                continue
            # stamps in the page margin, measured against the text block rather than
            # a fixed fraction: a narrow column of numbers inside the block (reference
            # list entry numbers) must survive
            b = line["bbox"]
            narrow = (b[2] - b[0]) < 0.28 * pw
            if narrow and (b[2] < text_left - 2 or b[0] > text_right + 2):
                margin_lines.append({"page": page["n"], "text": norm(line.get("text") or ""),
                                     "bbox": [round(v, 1) for v in b], "kind": "margin"})
                continue
            remaining.append(line)
        page_body_lines[page["n"]] = remaining
        page_cols[page["n"]] = cols_pre

    if image_excluded:
        changes.append(f"{image_excluded} text line(s) inside figure boxes were kept out of the "
                       "body flow (axis labels, in-figure text); see figures[] for the boxes")
    if margin_lines:
        changes.append(f"{len(margin_lines)} far-margin line(s) treated as stamps/side notes, "
                       "not body text (see removed_lines)")
        removed.extend(margin_lines)

    all_tables = tbl.merge_continued(all_tables)
    degenerate = [t for t in all_tables if t["rows"] < 2 or t["cols"] < 2]
    if degenerate:
        all_tables = [t for t in all_tables if t not in degenerate]
        changes.append(f"dropped {len(degenerate)} degenerate table candidate(s) "
                       "(fewer than 2 rows or 2 columns); a one-column block is a list, "
                       "not a table")
    for t in all_tables:
        t["markdown"] = tbl.to_markdown(t)

    body_size = body_size or 10.0
    if doc.get("geometry"):
        strong = {}
        for page in doc["pages"]:
            g = layout.strong_two_column(page_body_lines.get(page["n"], []), page["width"])
            if g:
                strong[page["n"]] = g
        normalised, col_notes = layout.normalise_columns(
            page_cols,
            {p["n"]: p["width"] for p in doc["pages"]},
            {n: len(v) for n, v in page_body_lines.items()},
            protect=set(strong))
        page_cols = normalised
        promoted = 0
        for n, g in strong.items():
            if len(page_cols.get(n) or []) != 2:
                width = next(p["width"] for p in doc["pages"] if p["n"] == n)
                page_cols[n] = [[0.0, g], [g, width]]
                promoted += 1
        if promoted:
            col_notes.append(f"{promoted} page(s) re-read as two columns on their own gutter "
                             "evidence (typically a two-column reference list inside a "
                             "single-column document)")
        changes.extend(col_notes)
    paragraphs, equations = [], []
    for page in doc["pages"]:
        lines = page_body_lines[page["n"]]
        if not lines:
            page["ordered"] = []
            continue
        cols = page_cols.get(page["n"]) or (
            layout.detect_columns(lines, page["width"]) if doc.get("geometry")
            else [[0.0, page["width"]]])
        if not doc.get("geometry"):
            for line in lines:
                line["col"] = 0
            ordered = sorted(lines, key=lambda l: l["bbox"][1])
        else:
            ordered = layout.order_page(lines, cols)
        page["columns"] = [{"x0": c[0], "x1": c[1]} for c in cols]
        page["ordered"] = ordered
        for line in ordered:
            line["page"] = page["n"]
        equations.extend(extract_equations(ordered, body_size))
        paragraphs.extend(layout.group_paragraphs(ordered, body_size))

    for i, p in enumerate(paragraphs, start=1):
        p["id"] = f"p{i:04d}"
    paragraphs = layout.merge_cross_page(paragraphs)
    for i, p in enumerate(paragraphs, start=1):
        p["id"] = f"p{i:04d}"

    headings = structure.detect_headings(paragraphs, body_size)
    sections = structure.build_sections(paragraphs, headings, body_size)
    references = structure.split_references(paragraphs, sections)
    front = structure.guess_front_matter(paragraphs, sections)

    all_lines = [l for page in doc["pages"] for l in page.get("body_lines", [])]
    for line in all_lines:
        line.setdefault("page", next((p["n"] for p in doc["pages"]
                                      if line in p.get("body_lines", [])), None))
    figures = collect_figures(doc["pages"], all_lines)

    eq_report = numbering_report(equations)
    checks = validate.run_all(doc, removed, paragraphs, all_tables, equations,
                             sections, furniture, eq_report)

    if not references:
        uncertainty.append("no reference list detected (no 'References' heading found)")
    if not figures:
        uncertainty.append("no figure caption detected; figure list may be empty")
    if front["title"] and front["title"]["confidence"] != "high":
        uncertainty.append("document title inferred from largest font on the first page, "
                           "not from metadata")

    scanned = [s for s in checks["checks"]["text_layer"]["image_only_pages"]
               if not (0 <= int(s.get("page", 0)) - 1 < len(doc["pages"])
                       and doc["pages"][int(s["page"]) - 1].get("ocr"))]
    if scanned:
        pages_hit = ", ".join(str(s["page"]) for s in scanned[:12])
        uncertainty.append(
            f"pages {pages_hit} look like scanned images (picture + running head, no text "
            "layer) and were not OCR'd: re-run with --ocr force (or --ocr-pages for a subset) "
            "to read them")
        # the missing outline is a consequence of the missing text layer, not a
        # separate failure; keep it visible but do not double-count it
        if checks["checks"]["sections"].get("pass") is False:
            checks["checks"]["sections"]["pass"] = None
            checks["checks"]["sections"]["note"] = ("outline is empty because the text "
                                                   "layer is a scan; see checks.text_layer")
            checks["failed"] = [f for f in checks["failed"] if f != "sections"]
            checks["status"] = "partial" if checks["failed"] else "passed"
    pua = 0
    total_chars = 0
    for page in doc["pages"]:
        for line in page.get("body_lines") or []:
            text = line.get("text") or ""
            total_chars += len(text)
            pua += sum(1 for ch in text if 0xE000 <= ord(ch) <= 0xF8FF)
    if total_chars and pua / total_chars > 0.005:
        uncertainty.append(
            f"{pua} character(s) ({pua / total_chars:.1%} of the body text) came from a broken "
            "font mapping (private-use code points): the PDF's own text layer cannot be read "
            "faithfully - run with --ocr force to transcribe the pages instead")
    if not doc.get("geometry"):
        checks["checks"]["reading_order"]["pass"] = None
        uncertainty.append("reading-order check skipped: no coordinates to verify against")

    status = "ok"
    if checks["status"] != "passed" or not doc.get("geometry"):
        status = "partial"

    result = {
        "case_id": pdf.stem,
        "status": status,
        "document": {
            "path": str(pdf),
            "sha256": sha256_file(pdf),
            "pages": len(doc["pages"]),
            "backend": backend,
            "geometry": bool(doc.get("geometry")),
            "page_size": [doc["pages"][0]["width"], doc["pages"][0]["height"]],
            "title": front["title"],
            "authors": front["authors"],
            "abstract": front["abstract"],
            "body_font_size": round(body_size, 1),
            "columns_detected": [len(p.get("columns") or []) for p in doc["pages"]],
        },
        "ocr": ocr_info,
        "sections": sections,
        "paragraphs": [{"id": p["id"], "section_id": p.get("section_id"),
                        "kind": p.get("kind"), "page": p.get("page"),
                        "pages": p.get("pages"), "bbox": p.get("bbox"),
                        "col": p.get("col"),
                        "continues_from_prev": p.get("continues_from_prev"),
                        "text": p.get("text")} for p in paragraphs],
        "tables": all_tables,
        "equations": equations,
        "figures": figures,
        "references": references,
        "headers_footers": furniture.get("items", []),
        "removed_lines": removed[:200],
        "checks": checks,
        "backend_attempts": attempts,
        "uncertainty": uncertainty,
        "changes": changes,
        "artifacts": {},
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    md = render_markdown(result)
    (out_dir / "document.md").write_text(md, encoding="utf-8")
    write_jsonl(out_dir / "elements.jsonl", result)
    result["artifacts"] = {"markdown": "document.md", "elements": "elements.jsonl",
                           "pages": "document.json"}
    write_json(out_dir / "document.json", {
        "source": result["document"],
        "sections": sections,
        "pages": [{"n": p["n"], "columns": p.get("columns"),
                   "furniture_band": [furniture["header_y"], furniture["footer_y"]]}
                  for p in doc["pages"]],
        "checks": checks,
    })
    return result


def render_markdown(result: dict) -> str:
    d = result["document"]
    lines = [f"# {d['title']['text'] if d['title'] else 'Parsed document'}", ""]
    lines.append(f"> source: `{d['path']}` · {d['pages']} pages · backend `{d['backend']}`"
                 f" · status `{result['status']}`")
    if d["authors"]:
        lines.append("> " + " · ".join(a["text"] for a in d["authors"][:3]))
    lines.append("")
    if d["abstract"]:
        lines += ["## Abstract", "", d["abstract"]["text"], ""]
    current = None
    for s in result["sections"]:
        if not s.get("title"):
            continue
        lines += [f"{'#' * min(6, (s.get('level') or 1) + 1)} {s['title']}",
                  "", f"<!-- page {s.get('page')} bbox {s.get('bbox')} -->", ""]
        current = s
        for p in result["paragraphs"]:
            if p.get("section_id") == s["id"] and p.get("kind") == "body":
                lines.append(p["text"])
                lines.append("")
    for t in result["tables"]:
        lines += [f"### Table ({t['id']}, page {t['page']}, method `{t['method']}`)", ""]
        if t.get("caption"):
            lines += [t["caption"]["text"], ""]
        lines += [tbl.to_markdown(t), ""]
    if result["equations"]:
        lines += ["## Equations", ""]
        for e in result["equations"]:
            num = f"({e['number']})" if e["number"] else ""
            lines.append(f"- `{e['markdown']}` {num}  <!-- page {e['page']} -->")
        lines.append("")
    if result["references"]:
        lines += ["## References", ""]
        for r in result["references"]:
            lines.append(f"{r['marker'] or ''} {r['text']}".strip())
        lines.append("")
    lines += ["## Uncertainty", ""] + [f"- {u}" for u in result["uncertainty"]]
    return "\n".join(lines) + "\n"


def write_jsonl(path: Path, result: dict) -> None:
    rows = []
    for p in result["paragraphs"]:
        rows.append({"type": "paragraph", **p})
    for t in result["tables"]:
        rows.append({"type": "table", "id": t["id"], "page": t["page"],
                     "bbox": t["bbox"], "rows": t["rows"], "cols": t["cols"],
                     "method": t["method"], "markdown": tbl.to_markdown(t)})
    for e in result["equations"]:
        rows.append({"type": "equation", **e})
    for f in result["figures"]:
        rows.append({"type": "figure", **f})
    for s in result["sections"]:
        rows.append({"type": "section", **s})
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                    encoding="utf-8")


def probe_backends() -> dict:
    """Report which backends this machine actually has, before parsing."""
    import importlib.util
    import shutil as sh
    rows = []
    for name, module, binary in (("pymupdf", "fitz", None),
                                 ("pdfplumber", "pdfplumber", None),
                                 ("pdfminer", "pdfminer", None),
                                 ("pdftotext-bbox", None, "pdftotext"),
                                 ("text-only(pypdf)", "pypdf", None),
                                 ("text-only(pdftotext)", None, "pdftotext")):
        if module:
            ok = importlib.util.find_spec(module) is not None
            detail = f"python module {module}"
        else:
            ok = bool(sh.which(binary))
            detail = f"binary {binary}"
        rows.append({"backend": name, "available": ok, "detail": detail,
                     "geometry": name in {"pymupdf", "pdfplumber", "pdfminer",
                                          "pdftotext-bbox"}})
    best = next((r["backend"] for r in rows if r["available"] and r["geometry"]), None)
    return {"backends": rows,
            "best_available": best or "text-only",
            "verdict": ("full geometry parse available" if best else
                        "no geometry backend: columns, tables and headings degrade; "
                        "install pymupdf (pip install pymupdf) for a faithful parse")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=None, help="PDF path or input directory")
    ap.add_argument("--case", type=Path, default=Path("/input/case.json"))
    ap.add_argument("--input-dir", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--backend", default=None, help="force a backend by name")
    ap.add_argument("--strict", action="store_true",
                    help="skip the text-alignment table fallback")
    ap.add_argument("--probe", action="store_true",
                    help="report which PDF backends are installed, then exit")
    ap.add_argument("--ocr", choices=("auto", "force", "off"), default="auto",
                    help="auto: OCR only pages with an image but no usable text; "
                         "force: OCR every page; off: never OCR")
    ap.add_argument("--ocr-lang", default="zh-Hans-CN",
                    help="OCR language tag (Windows.Media.Ocr), default zh-Hans-CN")
    ap.add_argument("--ocr-dpi", type=int, default=200,
                    help="render resolution for OCR, default 200")
    ap.add_argument("--ocr-max-pages", type=int, default=0,
                    help="cap how many pages to OCR (0 = no cap)")
    args = ap.parse_args()

    if args.probe:
        print(json.dumps(probe_backends(), ensure_ascii=False, indent=2))
        return 0

    pdf, notes = find_pdf(args)
    if pdf is None:
        payload = {"status": "failed", "error": "no PDF input found",
                   "looked": [str(args.input), str(args.case), str(args.input_dir)],
                   "notes": notes}
        args.out.mkdir(parents=True, exist_ok=True)
        write_json(args.out / "result.json", payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 2

    result = parse(pdf, args.out, args.backend, args.strict,
                   ocr_mode=args.ocr, ocr_lang=args.ocr_lang,
                   ocr_dpi=args.ocr_dpi, ocr_max_pages=args.ocr_max_pages)
    result["case_id"] = result.get("case_id") or pdf.stem

    # honour the platform case contract when a case file is present
    case = None
    if args.case and Path(args.case).exists():
        try:
            case = read_json(Path(args.case))
        except Exception:
            case = None
    if case:
        for key in ("case_id", "id"):
            if case.get(key):
                result["case_id"] = str(case[key])
                break
        oc = case.get("output_contract")
        fields = []
        if isinstance(oc, dict):
            fields = oc.get("fields") if isinstance(oc.get("fields"), list) else list(oc.keys())
        elif isinstance(oc, list):
            fields = [x if isinstance(x, str) else (x.get("name") or x.get("field"))
                      for x in oc]
        if fields:
            mapping = {
                "case_id": result["case_id"], "status": result["status"],
                "document": result["document"], "sections": result["sections"],
                "paragraphs": result["paragraphs"], "tables": result["tables"],
                "equations": result["equations"], "figures": result["figures"],
                "references": result["references"],
                "uncertainty": result["uncertainty"], "changes": result["changes"],
                "checks": result["checks"], "artifacts": result["artifacts"],
                "evidence": {"headers_footers": result["headers_footers"],
                             "removed_lines": result["removed_lines"]},
            }
            result["output_contract"] = {
                str(f): mapping.get(str(f).lower().replace("-", "_")) for f in fields if f}
            result["output_contract_fields"] = [str(f) for f in fields if f]

    write_json(args.out / "result.json", result)
    summary = {
        "status": result["status"],
        "pdf": str(pdf),
        "backend": result.get("document", {}).get("backend"),
        "pages": result.get("document", {}).get("pages"),
        "sections": len(result.get("sections") or []),
        "paragraphs": len(result.get("paragraphs") or []),
        "tables": len(result.get("tables") or []),
        "equations": len(result.get("equations") or []),
        "figures": len(result.get("figures") or []),
        "references": len(result.get("references") or []),
        "coverage": result.get("checks", {}).get("checks", {}).get("coverage", {}),
        "failed_checks": result.get("checks", {}).get("failed"),
        "uncertainty": result.get("uncertainty"),
        "out": str(args.out),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
