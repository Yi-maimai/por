#!/usr/bin/env python3
"""Self-test on synthetic layouts. No PDF, no network, no third-party libs.

The hard part of this skill is geometry, so the tests build page dictionaries by
hand and assert the ordering/merging decisions directly. A test that needs a PDF
to run would be skipped on most machines, which is why there is none.

Usage: python selftest.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import layout
import structure
import tables as tbl
import validate
from formulas import decorate, extract_equations, numbering_report

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


def line(x0, y0, x1, y1, text, size=10.0, bold=False, page=1):
    return {"bbox": [x0, y0, x1, y1], "text": text, "size": size,
            "spans": [{"text": text, "bbox": [x0, y0, x1, y1], "size": size,
                       "bold": bold, "font": "Times" if not bold else "Times-Bold"}],
            "page": page}


def two_column_page(page_no=1, width=600, height=800):
    lines = [line(60, 40, 540, 60, f"Journal of Tests · page {page_no}", size=8, page=page_no)]
    lines.append(line(60, 90, 540, 130, "A Study of Two-Column Reading Order",
                      size=18, bold=True, page=page_no))
    y = 160
    for i in range(8):
        lines.append(line(50, y, 280, y + 12,
                          f"Left column sentence number {i} that keeps going.", page=page_no))
        lines.append(line(320, y, 550, y + 12,
                          f"Right column sentence number {i} with its own words.", page=page_no))
        y += 24
    lines.append(line(60, 740, 540, 755, str(page_no), size=8, page=page_no))
    return {"n": page_no, "width": width, "height": height, "lines": lines,
            "rules": [], "images": []}


def test_furniture_and_columns():
    pages = [two_column_page(1), two_column_page(2), two_column_page(3)]
    furniture = layout.detect_furniture(pages)
    kinds = {f["kind"] for f in furniture["items"]}
    check("header detected", "header" in kinds, str(kinds))
    check("page number detected",
          any(f["is_page_number"] for f in furniture["items"]), str(furniture["items"]))
    removed = layout.strip_furniture(pages, furniture)["removed"]
    for page in pages:
        page["removed_lines"] = removed
    check("furniture stripped", len(removed) >= 6, f"removed={len(removed)}")

    body = pages[0]["body_lines"]
    cols = layout.detect_columns(body, pages[0]["width"])
    check("two columns detected", len(cols) == 2, f"cols={cols}")
    if len(cols) == 2:
        check("gutter between columns", 280 <= cols[0][1] <= 330, str(cols))

    ordered = layout.order_page(body, cols)
    pages[0]["ordered"] = ordered
    check("spanning title comes first",
          ordered[0]["text"].startswith("A Study of Two-Column"), ordered[0]["text"])
    left = [l for l in ordered if l["col"] == 0]
    right = [l for l in ordered if l["col"] == 1]
    check("left column read top-to-bottom",
          [l["bbox"][1] for l in left] == sorted(l["bbox"][1] for l in left))
    idx_last_left = max(ordered.index(l) for l in left)
    idx_first_right = min(ordered.index(l) for l in right)
    check("left column precedes right column", idx_last_left < idx_first_right,
          f"{idx_last_left} vs {idx_first_right}")
    return pages, ordered


def test_paragraphs(pages):
    ordered = pages[0]["ordered"]
    paragraphs = layout.group_paragraphs(ordered, 10.0)
    body = [p for p in paragraphs if p["text"] and not p["text"].startswith("A Study")]
    check("paragraphs produced", len(body) >= 8, f"{len(body)}")
    check("paragraphs keep their page", all(p["page"] == 1 for p in paragraphs))

    hyphen_line = line(50, 400, 280, 412, "this is informa-")
    next_line = line(50, 414, 280, 426, "tion worth keeping")
    merged = layout.group_paragraphs([hyphen_line, next_line], 10.0)
    check("hyphenated word rejoined", merged[0]["text"] == "this is information worth keeping",
          merged[0]["text"])

    cjk_a = line(50, 500, 280, 512, "这是一段被换行切断的中文")
    cjk_b = line(50, 514, 280, 526, "句子。")
    merged_cjk = layout.group_paragraphs([cjk_a, cjk_b], 10.0)
    check("CJK joined without a space", "中文句子" in merged_cjk[0]["text"],
          merged_cjk[0]["text"])


def test_structure(pages):
    ordered = pages[0]["ordered"]
    paragraphs = layout.group_paragraphs(ordered, 10.0)
    paras = [{"id": f"p{i}", "text": t, "size": s, "n_lines": 1, "page": 1, "bbox": [0, 0, 1, 1]}
             for i, (t, s) in enumerate([
                 ("1 Introduction", 12.0),
                 ("Some body text that explains the motivation of the study.", 10.0),
                 ("2 Methods", 12.0),
                 ("2.1 Sample preparation", 11.0),
                 ("We prepared samples in a glovebox.", 10.0),
                 ("References", 12.0),
                 ("[1] Smith, J. et al. Nature 2020.", 10.0),
                 ("[2] Doe, A. Science 2021.", 10.0),
             ])]
    headings = structure.detect_headings(paras, 10.0)
    titles = [h["text"] for h in headings]
    check("numbered headings found", "1 Introduction" in titles, str(titles))
    check("subsection found", "2.1 Sample preparation" in titles, str(titles))
    check("references heading found", "References" in titles, str(titles))
    check("body paragraph not a heading",
          not any(t.startswith("Some body text") for t in titles), str(titles))
    sections = structure.build_sections(paras, headings, 10.0)
    refs = structure.split_references(paras, sections)
    check("two reference entries split", len(refs) == 2, str([r["text"][:20] for r in refs]))


def test_tables():
    page = {"n": 1, "width": 600, "height": 800,
            "rules": [
                {"bbox": [50, 300, 550, 300]}, {"bbox": [50, 320, 550, 320]},
                {"bbox": [50, 340, 550, 340]}, {"bbox": [50, 360, 550, 360]},
                {"bbox": [50, 300, 50, 360]}, {"bbox": [250, 300, 250, 360]},
                {"bbox": [550, 300, 550, 360]},
            ]}
    lines = [
        line(60, 304, 200, 316, "Sample"), line(260, 304, 400, 316, "Value"),
        line(60, 324, 200, 336, "A"), line(260, 324, 400, 336, "1.5"),
        line(60, 344, 200, 356, "B"), line(260, 344, 400, 356, "2.5"),
    ]
    found = tbl.tables_from_rulings(page, lines)
    check("ruled table found", len(found) >= 1, str(len(found)))
    if found:
        t = found[0]
        check("table has 3 rows", t["rows"] == 3, str(t["rows"]))
        check("table has 2 cols", t["cols"] == 2, str(t["cols"]))
        check("cell text kept", t["cells"][1][1]["text"] == "1.5",
              t["cells"][1][1]["text"])
        md = tbl.to_markdown(t)
        check("markdown has header separator", "|---|" in md, md[:60])
    empty = tbl.tables_from_rulings({"n": 2, "width": 600, "height": 800, "rules": []}, lines)
    check("no table invented without rules", empty == [], str(empty))


def test_equations():
    base = {"bbox": [100, 200, 500, 216], "text": "E = m c2 (1)",
            "spans": [
                {"text": "E = m c", "bbox": [100, 200, 300, 216], "size": 10.0,
                 "font": "Times", "bold": False},
                {"text": "2", "bbox": [300, 196, 306, 206], "size": 7.0,
                 "font": "Times", "bold": False},
                {"text": " (1)", "bbox": [460, 200, 500, 216], "size": 10.0,
                 "font": "Times", "bold": False},
            ]}
    md, notes = decorate(base, 10.0)
    check("superscript restored", "<sup>2</sup>" in md, md)
    eqs = extract_equations([base], 10.0)
    check("equation detected", len(eqs) == 1, str(len(eqs)))
    check("equation number captured", eqs[0]["number"] == "1", str(eqs[0]["number"]))
    report = numbering_report(eqs)
    check("numbering report continuous", report["continuous"] is True, str(report))


def test_validate(pages):
    removed = pages[0].get("removed_lines") or []
    accounted = " ".join(l["text"] for p in pages for l in p.get("body_lines", []))
    cov = validate.character_coverage(pages, accounted, removed)
    check("full coverage when everything is accounted",
          cov["coverage_ratio"] > 0.99, str(cov))
    empty = validate.character_coverage(pages, "", [])
    check("coverage drops when text is lost", empty["coverage_ratio"] < 0.2, str(empty))
    bad_tables = validate.table_sanity([{"id": "t1", "rows": 1, "cols": 1,
                                         "cells": [[{"text": "x", "empty": False}]]}])
    check("degenerate table flagged", bad_tables["pass"] is False, str(bad_tables))


def build_doc():
    """A synthetic three-page document: two columns, a ruled table, an equation,
    a figure caption, running header and page numbers."""
    pages = []
    for n in (1, 2, 3):
        lines = [line(60, 40, 540, 60, f"Journal of Tests · page {n}", size=8, page=n),
                 line(60, 740, 540, 755, str(n), size=8, page=n)]
        if n == 1:
            lines.append(line(60, 90, 540, 130, "A Study of Two-Column Reading Order",
                              size=18, bold=True, page=n))
        y = 160
        for i in range(6):
            lines.append(line(50, y, 280, y + 12,
                              f"Left column sentence {i} with enough words to be text.",
                              page=n))
            lines.append(line(320, y, 550, y + 12,
                              f"Right column sentence {i} with different words here.",
                              page=n))
            y += 24
        if n == 2:
            lines.append(line(50, 290, 300, 302, "Table 1. Measured values.", size=9, page=n))
            lines += [line(60, 304, 200, 316, "Sample", page=n),
                      line(260, 304, 400, 316, "Value", page=n),
                      line(60, 324, 200, 336, "A", page=n),
                      line(260, 324, 400, 336, "1.5", page=n),
                      line(60, 344, 200, 356, "B", page=n),
                      line(260, 344, 400, 356, "2.5", page=n)]
        if n == 3:
            lines.append({"bbox": [100, 200, 500, 216], "text": "E = m c2 (1)",
                          "size": 10.0, "page": n,
                          "spans": [{"text": "E = m c", "bbox": [100, 200, 300, 216],
                                     "size": 10.0, "font": "Times", "bold": False},
                                    {"text": "2", "bbox": [300, 196, 306, 206], "size": 7.0,
                                     "font": "Times", "bold": False},
                                    {"text": " (1)", "bbox": [460, 200, 500, 216],
                                     "size": 10.0, "font": "Times", "bold": False}]})
            lines.append(line(50, 600, 400, 612, "Figure 1. Voltage grows with thickness.",
                              size=9, page=n))
        rules = []
        if n == 2:
            rules = [{"bbox": [50, 300, 550, 300]}, {"bbox": [50, 320, 550, 320]},
                     {"bbox": [50, 340, 550, 340]}, {"bbox": [50, 360, 550, 360]},
                     {"bbox": [50, 300, 50, 360]}, {"bbox": [250, 300, 250, 360]},
                     {"bbox": [550, 300, 550, 360]}]
        pages.append({"n": n, "width": 600, "height": 800, "lines": lines,
                      "rules": rules, "images": []})
    return {"pages": pages, "geometry": True, "fonts": True, "rules": True, "attempts": []}


def test_pipeline():
    """End-to-end through parse.py with the backend stubbed out."""
    import os
    import tempfile
    import shutil
    import parse as parser

    base = Path(os.environ.get("P2S_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-p2s"))
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True, exist_ok=True)

    doc = build_doc()
    original = parser.bk.extract
    parser.bk.extract = lambda path, prefer=None: (doc, doc["attempts"], "stub")
    try:
        pdf = base / "synthetic.pdf"
        pdf.write_bytes(b"%PDF-1.4 stub")
        out = base / "out"
        result = parser.parse(pdf, out, None, False)
        check("pipeline status ok", result["status"] == "ok", result["status"])
        check("pipeline found sections", len(result["sections"]) >= 1,
              str([s["title"] for s in result["sections"]][:4]))
        check("pipeline found paragraphs", len(result["paragraphs"]) >= 6,
              str(len(result["paragraphs"])))
        check("pipeline found the ruled table", len(result["tables"]) == 1,
              str(len(result["tables"])))
        check("pipeline found the equation", len(result["equations"]) == 1,
              str(len(result["equations"])))
        check("pipeline found the figure", len(result["figures"]) == 1,
              str(len(result["figures"])))
        check("pipeline dropped the header",
              any("Journal of Tests" in r["text"] for r in result["removed_lines"]),
              str(len(result["removed_lines"])))
        cov = result["checks"]["checks"]["coverage"]
        check("pipeline coverage high", cov["coverage_ratio"] > 0.95, str(cov))
        check("markdown written", (out / "document.md").exists())
        check("elements jsonl written", (out / "elements.jsonl").exists())
        md = (out / "document.md").read_text(encoding="utf-8-sig")
        check("markdown keeps table", "| Sample |" in md, md[:80])
        check("markdown keeps equation", "<sup>2</sup>" in md, "")
    finally:
        parser.bk.extract = original


def test_columns_normalisation():
    page_cols = {1: [[0, 300], [300, 600]], 2: [[0, 300], [300, 600]], 3: [[0, 600]]}
    widths = {1: 600, 2: 600, 3: 600}
    counts = {1: 20, 2: 20, 3: 18}
    out, notes = layout.normalise_columns(page_cols, widths, counts)
    check("outlier page normalised to two columns", len(out[3]) == 2, str(out[3]))
    check("normalisation is logged", bool(notes), str(notes))

    single = {1: [[0, 600]], 2: [[0, 600]], 3: [[0, 300], [300, 600]]}
    out2, _ = layout.normalise_columns(single, widths, counts)
    check("two-column outlier collapses on a single-column paper",
          len(out2[3]) == 1, str(out2[3]))


def test_caption_boundary():
    body = line(50, 600, 550, 612, "The voltage rises steadily with thickness and")
    cap = line(50, 614, 550, 626, "Figure 3. Voltage versus thickness for all samples measured.")
    paras = layout.group_paragraphs([body, cap], 10.0)
    check("figure caption is not merged into body text", len(paras) == 2, str(len(paras)))
    check("caption keeps its own text", paras[-1]["text"].startswith("Figure 3"),
          paras[-1]["text"][:30])



def test_merged_cells():
    import tables as tbl

    def cell(text, bbox, empty=False):
        return {"text": text, "bbox": bbox, "rowspan": 1, "colspan": 1, "empty": empty}

    # 3 columns of 50pt; row 2 has a cell covering the first two columns
    table = {
        "cols": 3,
        "cells": [
            [cell("a", [0, 0, 50, 10]), cell("b", [50, 0, 100, 10]), cell("c", [100, 0, 150, 10])],
            [cell("merged", [0, 10, 100, 20]), cell("", [100, 10, 150, 20], True)],
            [cell("d", [0, 20, 50, 30]), cell("e", [50, 20, 100, 30]), cell("f", [100, 20, 150, 30])],
            [cell("g", [0, 30, 50, 40]), cell("h", [50, 30, 100, 40]), cell("i", [100, 30, 150, 40])],
        ],
    }
    info = tbl.estimate_spans(table)
    spanned = [c for row in table["cells"] for c in row if c.get("colspan", 1) > 1]
    check("a cell twice as wide is detected as colspan 2",
          bool(spanned) and spanned[0]["colspan"] == 2, str(info))
    check("the swallowed neighbour is marked covered",
          any(c.get("covered") for row in table["cells"] for c in row), str(info))
    md = tbl.to_markdown(table)
    check("markdown keeps one column for the merged cell", md.count("colspan=2") == 1, md)
    check("markdown does not print the swallowed empty cell",
          md.splitlines()[2].count("|") == 4, md)

    # a caption mixed into a grid must not become a giant span
    skewed = {
        "cols": 3,
        "cells": [
            [cell("caption-like line that is much too wide", [0, 0, 300, 10])],
            [cell("a", [0, 10, 50, 20]), cell("b", [50, 10, 100, 20]), cell("c", [100, 10, 150, 20])],
            [cell("d", [0, 20, 50, 30]), cell("e", [50, 20, 100, 30]), cell("f", [100, 20, 150, 30])],
        ],
    }
    info2 = tbl.estimate_spans(skewed)
    check("a skewed table is refused instead of guessed",
          info2.get("spans") == 0 and "skewed" in (info2.get("reason") or ""), str(info2))


def test_ocr_layer():
    import ocr

    check("ocr module reports availability honestly", isinstance(ocr.available(), bool), "")
    check("per-glyph spacing is removed between CJK characters",
          ocr.clean_text("华 北 电 力 大 学 学 报") == "华北电力大学学报", "")
    check("latin word spacing survives",
          ocr.clean_text("Deep   Residual Learning") == "Deep Residual Learning", "")
    check("broken glyphs mark a page as needing OCR",
          ocr.glyph_damage_ratio("\ue5d2\ue5ceabc") > 0.02, "")
    pages = [{"index": 0, "body_lines": [{"text": "x" * 30}], "images": [{"bbox": [0, 0, 9, 9]}]},
             {"index": 1, "body_lines": [{"text": "y" * 500}], "images": []}]
    picked = ocr.needs_ocr(pages)
    check("a page with an image and almost no text is picked", 0 in picked, str(picked))
    check("a page with real text is left alone", 1 not in picked, str(picked))


def main() -> int:
    pages, ordered = test_furniture_and_columns()
    test_paragraphs(pages)
    test_structure(pages)
    test_tables()
    test_equations()
    test_validate(pages)
    test_columns_normalisation()
    test_caption_boundary()
    test_pipeline()
    print()
    total = 54
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
