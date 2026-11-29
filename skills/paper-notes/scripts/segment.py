#!/usr/bin/env python3
"""Cut a paper into translatable, addressable segments.

A segment is the smallest unit a translator may work on and a reviewer may point
at: a title, an abstract paragraph, a heading, a body paragraph, a figure
caption, a table header cell, a reference entry, a formula line. Every segment
carries `id`, `page`, `bbox`, `type` and the section context the translator needs
to keep pronouns and terminology straight.

The pipeline reuses the layout engine proven on seven real papers: running
headers and page numbers are removed (and recorded), columns are detected from
geometry, reading order is restored, and paragraphs are merged across page and
column breaks.

Usage:
  python segment.py --input paper.pdf --out /app/work
  python segment.py --case /input/case.json --input-dir /input --out /app/work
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
from formulas import extract_equations
from p2n_common import norm, read_json, sha256_file, write_json

CAPTION_RE = re.compile(r"^\s*(figure|fig\.?|table|图|表|scheme)\s*([0-9]{1,3}|[IVX]+)\b", re.I)
# a real caption puts a delimiter right after the number ("Figure 3."), while an
# in-text mention keeps going ("Table 1 shows ...")
CAPTION_STRICT_RE = re.compile(r"^\s*(figure|fig\.?|table|图|表)\s*[0-9]{1,3}\s*[.:：、]", re.I)
REF_SPLIT_RE = re.compile(r"(?=(?:\[\d{1,3}\]|(?<![\d.])\d{1,3}\.\s+[A-Z]))")
PDF_SUFFIXES = {".pdf"}


def find_pdf(args) -> tuple[Path | None, list[str]]:
    notes: list[str] = []
    if args.input:
        p = Path(args.input)
        if p.is_file():
            return p, notes
        if p.is_dir():
            args.input_dir = p
    if args.case:
        case_path = Path(args.case)
        if case_path.exists():
            try:
                case = read_json(case_path)
            except Exception:
                case = {}
            for m in re.finditer(r'"([^"]+\.pdf)"', json.dumps(case, ensure_ascii=False), re.I):
                cand = Path(m.group(1))
                if not cand.is_absolute():
                    cand = case_path.parent / cand
                if cand.exists():
                    return cand, notes
            notes.append("case.json had no resolvable .pdf path; scanned the input directory")
    if args.input_dir:
        pdfs = sorted(Path(args.input_dir).rglob("*.pdf"))
        if len(pdfs) == 1:
            return pdfs[0], notes
        if pdfs:
            biggest = max(pdfs, key=lambda p: p.stat().st_size)
            notes.append(f"{len(pdfs)} PDFs found; used the largest: {biggest.name}")
            return biggest, notes
    return None, notes


def classify(text: str, kind: str, section_role: str, is_first: bool,
             page: int | None = None, before_abstract: bool = False) -> str:
    if is_first:
        return "title"
    # everything on the cover pages before the abstract is imprint: author block,
    # affiliations, e-mail, stamps. It is not prose and must not be translated -
    # checked before "heading", because a broken cover font produces heading-shaped
    # garbage that would otherwise enter the outline.
    if before_abstract and page is not None and page <= 4:
        return "front_matter"
    if kind == "heading":
        role = section_role or ""
        return {
            "abstract": "abstract_heading", "references": "references_heading",
            "introduction": "heading", "method": "heading", "results": "heading",
            "discussion": "heading", "conclusion": "heading", "toc": "toc",
        }.get(role, "heading")
    if CAPTION_STRICT_RE.match(text):
        return "caption"
    if kind == "toc_entry":
        return "toc_entry"
    if section_role == "references":
        return "reference"
    # bare URLs (footnote links, dataset pages) are not prose
    if len(text) < 300 and re.search(r"https?://", text):
        return "link"
    # axis labels and tick text live outside the image box on vector figures
    if kind == "body" and len(text) < 120 and not re.search(r"[\u4e00-\u9fff]", text):
        digits = sum(1 for ch in text if ch.isdigit())
        words = re.findall(r"[A-Za-z]{3,}", text)
        if digits > 0.2 * len(text) or (len(words) < 4 and not re.search(r"[.。!?]", text)):
            return "figure_text"
    return "body"


def figure_regions(page) -> list[list[float]]:
    """Image boxes that plausibly hold graphics (not page-wide backgrounds)."""
    pw, ph = page.get("width") or 1, page.get("height") or 1
    out = []
    for img in page.get("images", []):
        b = img.get("bbox") if isinstance(img, dict) else img
        if not b:
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        area = (w * h) / (pw * ph)
        if area < 0.005 or area > 0.75:
            continue
        if w > 0.98 * pw and h > 0.98 * ph:
            continue
        out.append(b)
    return out


def _inside(b, outer, tol=2.0) -> bool:
    return (outer[0] - tol <= b[0] and b[2] <= outer[2] + tol
            and outer[1] - tol <= b[1] and b[3] <= outer[3] + tol)


TOC_ENTRY_HINT = re.compile(r"^\s*(第\s*\d|第\s*[一二三四五六七八九十]|\d+(\.\d+)*\s*\S|附录|参考文献|致\s*谢)")


def flag_toc_pages(segments: list[dict], min_entries: int = 8) -> int:
    """Mark contents pages by their shape, not by the word "目录".

    In some PDFs the heading "目 录" is emitted as two separate glyph runs in the
    wrong order, so keying on the word fails. A contents page instead looks like a
    run of short lines that begin with a chapter number or 第…章; that shape is
    stable and cheap to detect.
    """
    by_page: dict[int, list[dict]] = {}
    for seg in segments:
        by_page.setdefault(seg.get("page") or 0, []).append(seg)
    marked = 0
    for page, items in by_page.items():
        short = [s for s in items if len(s["source"]) <= 60]
        hints = [s for s in short if TOC_ENTRY_HINT.match(s["source"])]
        chapterish = sum(1 for s in hints if "章" in s["source"] or "……" in s["source"])
        if len(hints) >= min_entries and chapterish >= 2 and len(hints) >= 0.5 * len(items):
            for seg in items:
                if len(seg["source"]) <= 60:
                    seg["type"] = "toc_entry"
                    marked += 1
    return marked


def strip_toc(paragraphs: list[dict]) -> int:
    """Mark a table of contents as such, so its entries do not become headings.

    A contents page is a run of short lines after the contents heading; the first
    long paragraph ends it. Without this, every chapter title appears twice in the
    outline: once from the contents, once from the chapter itself.
    """
    start = next((i for i, p in enumerate(paragraphs)
                  if structure.classify_title(norm(p.get("text", ""))) == "toc"), None)
    if start is None:
        return 0
    marked = 0
    for p in paragraphs[start + 1:]:
        text = norm(p.get("text", ""))
        if not text:
            continue
        if len(text) > 120:
            break
        p["kind"] = "toc_entry"
        marked += 1
    return marked


def glyph_damage_ratio(text: str) -> float:
    """Share of characters that came from a broken font mapping (U+E000–U+F8FF)."""
    if not text:
        return 0.0
    pua = sum(1 for ch in text if 0xE000 <= ord(ch) <= 0xF8FF)
    return pua / len(text)


def _insert_by_position(segments: list[dict], seg: dict) -> None:
    """Insert an auxiliary segment (table header, formula) at its page position.

    The segment list is already in reading order; re-sorting it by page and y
    would destroy that order, because a two-column page has two y ranges.
    """
    page = seg.get("page") or 0
    y = (seg.get("bbox") or [0, 0, 0, 0])[1]
    for i, existing in enumerate(segments):
        e_page = existing.get("page") or 0
        e_y = (existing.get("bbox") or [0, 0, 0, 0])[1]
        if e_page > page or (e_page == page and e_y > y):
            segments.insert(i, seg)
            return
    segments.append(seg)


def merge_fragments(paragraphs: list[dict]) -> list[dict]:
    """Join a paragraph that continues across a column break on the same page.

    Column changes legitimately start a new paragraph object, but when the earlier
    one stops mid-sentence the two are one paragraph in the reading flow. Leaving
    them apart gives the translator half-sentences to work with.
    """
    out: list[dict] = []
    for p in paragraphs:
        prev = out[-1] if out else None
        if (prev is not None
                and prev.get("kind") == "body" and p.get("kind") == "body"
                and prev.get("page") == p.get("page")
                and not re.search(r"[.。!?]\s*$", prev.get("text", ""))
                and p.get("text") and p["text"][:1].islower()):
            prev["text"] = prev["text"].rstrip() + " " + p["text"]
            prev["bbox"] = [min(prev["bbox"][0], p["bbox"][0]),
                            min(prev["bbox"][1], p["bbox"][1]),
                            max(prev["bbox"][2], p["bbox"][2]),
                            max(prev["bbox"][3], p["bbox"][3])]
            prev["n_lines"] = (prev.get("n_lines") or 1) + (p.get("n_lines") or 1)
            continue
        out.append(p)
    return out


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
    """Fill a missing text layer by recognising rendered pages.

    OCR text is a transcription, not the PDF's own text: every caller must say so
    in its uncertainty list, because quotes taken from it are not verbatim.
    """
    info = {"used": False, "mode": mode, "language": lang, "dpi": dpi,
            "pages": [], "error": None, "engine": "Windows.Media.Ocr"}
    if mode == "off":
        return info
    if not ocrlib.available():
        info["error"] = ("OCR engine unavailable: needs Windows PowerShell and "
                         "scripts/ocr_win.ps1")
        return info

    targets = list(range(len(doc["pages"]))) if mode == "force" else ocrlib.needs_ocr(doc["pages"])
    if not targets and not doc["pages"]:
        doc["pages"] = _ocr_only_pages(pdf)
        targets = list(range(len(doc["pages"])))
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
        doc["pages"][index]["lines"] = res["lines"]
        doc["pages"][index]["ocr"] = True
        filled.append(index + 1)
    first = results.get(targets[0]) if targets else None
    info.update({"used": bool(filled), "pages": filled, "failed": failed,
                 "language": (first or {}).get("language") or lang})
    return info


def build_segments(pdf: Path, out_dir: Path, prefer: str | None, strict: bool,
                   ocr_mode: str = "auto", ocr_lang: str = "zh-Hans-CN",
                   ocr_dpi: int = 200, ocr_max_pages: int = 0) -> dict:
    doc, attempts, backend = bk.extract(pdf, prefer)
    changes: list[str] = []
    uncertainty: list[str] = []

    ocr_info = ocr_stage(pdf, doc, out_dir, ocr_mode, ocr_lang, ocr_dpi, ocr_max_pages)
    if ocr_info.get("used"):
        backend = f"{backend}+ocr" if doc["pages"] else "ocr"
        pages_hit = ", ".join(str(p) for p in ocr_info["pages"][:12])
        more = "" if len(ocr_info["pages"]) <= 12 else f" (+{len(ocr_info['pages']) - 12} more)"
        changes.append(
            f"{len(ocr_info['pages'])} page(s) had no usable text layer and were read with "
            f"{ocr_info['engine']} at {ocr_info['dpi']} dpi (language {ocr_info['language']})")
        uncertainty.append(
            f"pages {pages_hit}{more}: text came from OCR, not the PDF's own text layer - "
            "quotes from these pages are transcriptions and may contain recognition errors")

    if not doc["pages"]:
        return {"status": "failed", "error": "no text extracted and OCR recovered nothing",
                "ocr": ocr_info,
                "backend_attempts": attempts,
                "uncertainty": ["the PDF yielded no text: scanned, encrypted, or fonts "
                                "without a Unicode mapping"], "segments": []}

    if not doc.get("geometry"):
        uncertainty.append("no line coordinates: column order cannot be recovered, text "
                           "follows the PDF content stream")

    furniture = layout.detect_furniture(doc["pages"])
    removed = layout.strip_furniture(doc["pages"], furniture)["removed"]

    body_size = layout.body_font_size(doc["pages"]) or 10.0
    before = sum(len(p.get("body_lines", [])) for p in doc["pages"])
    reflowed = 0
    for page in doc["pages"]:
        page["body_lines"] = layout.reflow_fragments(page.get("body_lines", []), page["width"])
    after = sum(len(p.get("body_lines", [])) for p in doc["pages"])
    if after < before:
        reflowed = before - after
        changes.append(f"{reflowed} text fragment(s) were pieces of one visual line and were "
                       f"merged ({before} → {after}); otherwise every word would become a segment")
    in_figures = 0
    for page in doc["pages"]:
        regions = figure_regions(page)
        if not regions:
            continue
        keep = []
        for line in page.get("body_lines", []):
            if any(_inside(line["bbox"], r, 3) for r in regions):
                in_figures += 1
                continue
            keep.append(line)
        page["body_lines"] = keep
    if in_figures:
        changes.append(f"{in_figures} line(s) inside figure boxes were kept out of the flow "
                       "(axis labels and in-figure text are not prose and not headings)")

    page_body: dict[int, list] = {}
    page_cols: dict[int, list] = {}
    for page in doc["pages"]:
        body = page.get("body_lines", [])
        cols = (layout.detect_columns(body, page["width"]) if doc.get("geometry")
                else [[0.0, page["width"]]])
        page_body[page["n"]] = body
        page_cols[page["n"]] = cols

    if doc.get("geometry"):
        strong = {p["n"]: g for p in doc["pages"]
                  if (g := layout.strong_two_column(page_body[p["n"]], p["width"]))}
        normalised, notes = layout.normalise_columns(
            page_cols, {p["n"]: p["width"] for p in doc["pages"]},
            {n: len(v) for n, v in page_body.items()}, protect=set(strong))
        page_cols = normalised
        changes.extend(notes)

    paragraphs: list[dict] = []
    equations: list[dict] = []
    for page in doc["pages"]:
        lines = page_body[page["n"]]
        if not lines:
            continue
        cols = page_cols[page["n"]]
        if doc.get("geometry"):
            ordered = layout.order_page(lines, cols)
        else:
            for line in lines:
                line["col"] = 0
            ordered = sorted(lines, key=lambda l: l["bbox"][1])
        for line in ordered:
            line["page"] = page["n"]
        equations.extend(extract_equations(ordered, body_size))
        paragraphs.extend(layout.group_paragraphs(ordered, body_size))

    paragraphs = layout.merge_cross_page(paragraphs)
    before = len(paragraphs)
    paragraphs = merge_fragments(paragraphs)
    toc_marked = strip_toc(paragraphs)
    if toc_marked:
        changes.append(f"{toc_marked} table-of-contents line(s) were excluded from the outline "
                       "(otherwise every chapter appears twice)")
    if len(paragraphs) != before:
        changes.append(f"{before - len(paragraphs)} column-break fragment(s) were joined back "
                       "into their paragraph so a translator does not receive half-sentences")
    for i, p in enumerate(paragraphs, start=1):
        p["id"] = f"p{i:04d}"

    headings = structure.detect_headings(paragraphs, body_size)
    sections = structure.build_sections(paragraphs, headings, body_size)
    references = structure.split_references(paragraphs, sections)
    front = structure.guess_front_matter(paragraphs, sections)

    section_of = {p["id"]: p.get("section_id") for p in paragraphs}
    section_title = {s["id"]: s.get("title") for s in sections}
    section_role = {s["id"]: s.get("role") for s in sections}

    segments: list[dict] = []
    seen_title = False
    abstract_idx = next((i for i, p in enumerate(paragraphs)
                         if structure.classify_title(norm(p.get("text", ""))) == "abstract"), None)
    for idx, p in enumerate(paragraphs):
        text = norm(p.get("text", ""))
        if not text or p.get("kind") == "toc_entry":
            continue
        role = section_role.get(p.get("section_id"))
        before_abstract = abstract_idx is not None and idx < abstract_idx
        stype = classify(text, p.get("kind"), role, is_first=(not seen_title),
                         page=p.get("page"), before_abstract=before_abstract)
        if stype == "front_matter":
            continue
        if stype == "title":
            seen_title = True
        if stype == "reference" and p.get("kind") == "heading":
            stype = "references_heading"
        segments.append({
            "id": f"s{len(segments) + 1:04d}",
            "type": stype,
            "page": p.get("page"),
            "pages": p.get("pages"),
            "bbox": p.get("bbox"),
            "section": section_title.get(p.get("section_id")),
            "section_id": p.get("section_id"),
            "section_role": role,
            "source": text,
            "glyph_damage": glyph_damage_ratio(text) > 0.02,
            "n_lines": p.get("n_lines"),
            "continues_from_prev": bool(p.get("continues_from_prev")),
        })

    # figure and table captions: only when the number is followed by a delimiter,
    # otherwise "Table 1 shows ..." would be filed as a caption
    for seg in segments:
        if seg["type"] in {"body", "caption"} and CAPTION_STRICT_RE.match(seg["source"]):
            seg["type"] = "caption"

    # a reference paragraph often holds several entries; translate them separately
    split_segments: list[dict] = []
    for seg in segments:
        if seg["type"] == "reference" and len(seg["source"]) > 220:
            parts = [p.strip() for p in REF_SPLIT_RE.split(seg["source"]) if p.strip()]
            if len(parts) > 1:
                for part in parts:
                    piece = dict(seg)
                    piece["source"] = part
                    piece["split_from"] = seg["id"]
                    split_segments.append(piece)
                continue
        split_segments.append(seg)
    segments = split_segments

    # the same label is sometimes extracted twice (inside a figure box and beside
    # it); translating it twice would double the output, so identical text on the
    # same page is folded into one segment
    toc_pages = flag_toc_pages(segments)
    if toc_pages:
        changes.append(f"{toc_pages} short line(s) on contents-style pages were marked as "
                       "toc_entry, so chapter titles are not duplicated in the outline")

    deduped, dropped = [], 0
    seen: set[tuple] = set()
    for seg in segments:
        key = (seg.get("page"), norm(seg["source"]))
        if key in seen:
            dropped += 1
            continue
        seen.add(key)
        deduped.append(seg)
    if dropped:
        changes.append(f"{dropped} duplicate segment(s) on the same page were folded into one "
                       "(the same text was extracted twice)")
    n_damaged = sum(1 for s in segments if s.get("glyph_damage"))
    lengths = sorted(len(s["source"]) for s in segments) or [0]
    median_chars = lengths[len(lengths) // 2]
    status = "ok" if segments else "failed"
    if n_damaged:
        changes.append(f"{n_damaged} segment(s) contain Private-Use-Area glyphs: the PDF font "
                       "has no Unicode mapping for those characters, so they cannot be translated "
                       "reliably")
        uncertainty.append(
            f"{n_damaged} of {len(segments)} segments carry corrupted glyphs (e.g. superscripts, "
            "symbols rendered as U+E000-F8FF); OCR of those pages is recommended before trusting "
            "their translation")
    n_fig = sum(1 for s in segments if s.get("type") == "figure_text")
    if n_fig:
        changes.append(f"{n_fig} short text fragment(s) were classified as figure labels "
                       "(axis/legend text) and are not translated as prose")
    segments = deduped

    # table header rows become their own segments: a translated table must keep
    # the header, and reviewers check that specifically
    all_tables, image_excluded = [], 0
    for page in doc["pages"]:
        body = page.get("body_lines", [])
        found = tbl.tables_from_captions(page, body, body_size)
        if not found:
            found = tbl.tables_from_rulings(page, body)
        for t in found:
            t["id"] = f"t{len(all_tables) + 1:03d}"
            all_tables.append(t)
    for t in all_tables:
        header = [c["text"] for c in t["cells"][0]] if t["cells"] else []
        header = [h for h in header if h]
        # only a real header row: several short cells, not a captured sentence
        if len(header) < 2 or any(len(h) > 40 for h in header):
            continue
        _insert_by_position(segments, {
            "id": "tmp",
            "type": "table_header",
            "page": t["page"],
            "bbox": t["bbox"],
            "section": None,
            "section_role": None,
            "source": " | ".join(header),
            "table_id": t["id"],
            "n_rows": t["rows"], "n_cols": t["cols"],
            "method": t.get("method"),
        })

    # equations are kept verbatim: a translator must not re-typeset a formula
    for e in equations:
        _insert_by_position(segments, {
            "id": "tmp",
            "type": "formula",
            "page": e["page"],
            "bbox": e["bbox"],
            "section": None,
            "section_role": None,
            "source": e["raw"],
            "formula_markdown": e["markdown"],
            "equation_number": e["number"],
            "do_not_translate": True,
        })

    for i, s in enumerate(segments, start=1):
        s["id"] = f"s{i:04d}"
        s["seq"] = i

    scanned = [p for p in doc["pages"]
               if sum(1 for _ in p.get("images", [])) and len(p.get("lines", [])) < 20]
    if scanned:
        uncertainty.append(
            f"pages {', '.join(str(p['n']) for p in scanned[:10])} carry a picture instead of "
            "a text layer; their content cannot be segmented without OCR")

    quality = {
        "segments": len(segments),
        "damaged_segments": n_damaged,
        "damaged_ratio": round(n_damaged / max(1, len(segments)), 3),
        "median_chars_per_segment": median_chars,
    }
    if quality["damaged_ratio"] > 0.2 or median_chars < 12:
        quality["verdict"] = "unusable"
        status = "partial"
        uncertainty.append(
            "this PDF's text layer is not usable for translation: "
            f"{quality['damaged_ratio']:.0%} of segments contain characters from a broken font "
            f"mapping and the median segment is only {median_chars} characters long. "
            "Run OCR on the document first, then re-run this skill on the OCR text layer.")
    elif quality["damaged_ratio"] > 0.02:
        quality["verdict"] = "degraded"
        uncertainty.append(
            f"{quality['damaged_ratio']:.1%} of segments carry broken glyphs; check those "
            "segments by hand against the PDF page before shipping the translation")
    else:
        quality["verdict"] = "ok"

    return {
        "status": status,
        "source": {"path": str(pdf), "sha256": sha256_file(pdf),
                   "pages": len(doc["pages"]), "backend": backend,
                   "geometry": bool(doc.get("geometry")),
                   "body_font_size": round(body_size, 1)},
        "title": front.get("title"),
        "abstract": front.get("abstract"),
        "sections": sections,
        "references": references,
        "tables": all_tables,
        "equations": equations,
        "segments": segments,
        "removed_lines": removed[:200],
        "headers_footers": furniture.get("items", []),
        "changes": changes,
        "uncertainty": uncertainty,
        "backend_attempts": attempts,
        "quality": quality,
        "counts": {
            "segments": len(segments),
            "by_type": {t: sum(1 for s in segments if s["type"] == t)
                        for t in sorted({s["type"] for s in segments})},
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=None)
    ap.add_argument("--case", type=Path, default=Path("/input/case.json"))
    ap.add_argument("--input-dir", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/work"))
    ap.add_argument("--ocr", choices=("auto", "force", "off"), default="auto",
                    help="auto: OCR pages with an image but no usable text; force: every page")
    ap.add_argument("--ocr-lang", default="zh-Hans-CN")
    ap.add_argument("--ocr-dpi", type=int, default=200)
    ap.add_argument("--ocr-max-pages", type=int, default=0)
    ap.add_argument("--backend", default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    pdf, notes = find_pdf(args)
    args.out.mkdir(parents=True, exist_ok=True)
    if pdf is None:
        payload = {"status": "failed", "error": "no PDF input found",
                   "looked": [str(args.input), str(args.case), str(args.input_dir)],
                   "notes": notes}
        write_json(args.out / "segments.json", payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 2

    result = build_segments(pdf, args.out, args.backend, args.strict,
                            ocr_mode=args.ocr, ocr_lang=args.ocr_lang,
                            ocr_dpi=args.ocr_dpi,
                            ocr_max_pages=args.ocr_max_pages)
    write_json(args.out / "segments.json", result)
    with (args.out / "segments.jsonl").open("w", encoding="utf-8-sig") as fh:
        for s in result.get("segments") or []:
            fh.write(json.dumps(s, ensure_ascii=False) + "\n")
    summary = {
        "status": result["status"],
        "pdf": str(pdf),
        "pages": result.get("source", {}).get("pages"),
        "backend": result.get("source", {}).get("backend"),
        "segments": result.get("counts", {}).get("segments"),
        "by_type": result.get("counts", {}).get("by_type"),
        "uncertainty": result.get("uncertainty"),
        "out": str(args.out),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:2500])
    return 0 if result["status"] == "ok" else 3


if __name__ == "__main__":
    raise SystemExit(main())
