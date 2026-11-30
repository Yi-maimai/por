#!/usr/bin/env python3
"""Self-test for the translation skill: glossary, checker, renderer.

No PDF and no network: the segmentation geometry was already proven in the
sibling parsing skill, so what is tested here is the part that is new, namely
that the checks actually fail when a translation is wrong.

Usage: python selftest.py
"""
from __future__ import annotations

import json
import os
import tempfile
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_translation as checker
import glossary as gl
import render as renderer
import segment as seg_mod

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


SEGMENTS = [
    {"id": "s0001", "seq": 1, "type": "title", "page": 1, "bbox": [0, 0, 1, 1],
     "section": None, "source": "Deep Residual Learning for Image Recognition"},
    {"id": "s0002", "seq": 2, "type": "body", "page": 1, "bbox": [0, 2, 1, 3],
     "section": "Introduction",
     "source": "Deeper neural networks are more difficult to train. We present a residual "
               "learning framework with 152 layers, which is 8x deeper than VGG [12]."},
    {"id": "s0003", "seq": 3, "type": "caption", "page": 2, "bbox": [0, 4, 1, 5],
     "section": "Introduction",
     "source": "Figure 2. Residual learning: a building block."},
    {"id": "s0004", "seq": 4, "type": "reference", "page": 9, "bbox": [0, 6, 1, 7],
     "section": "References", "source": "[1] K. He, X. Zhang, S. Ren, J. Sun. Deep residual learning."},
]

GOOD = [
    {"id": "s0001", "target": "用于图像识别的深度残差学习"},
    {"id": "s0002", "target": "更深的神经网络更难训练。我们提出一个残差学习框架，具有 152 层，比 VGG [12] 深 8 倍。"},
    {"id": "s0003", "target": "图 2. 残差学习：一个基本模块。"},
    {"id": "s0004", "target": "[1] K. He, X. Zhang, S. Ren, J. Sun. Deep residual learning."},
]


def glossary_rows():
    return [{"term_en": "residual learning", "term_zh": "残差学习", "category": "phrase",
             "do_not_translate": "", "note": ""},
            {"term_en": "neural network", "term_zh": "神经网络", "category": "phrase",
             "do_not_translate": "", "note": ""},
            {"term_en": "VGG", "term_zh": "", "category": "acronym",
             "do_not_translate": "yes", "note": ""}]


def write_case(tmp: Path, rows) -> Path:
    p = tmp / "translation.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                 encoding="utf-8")
    return p


def test_glossary():
    cands = gl.extract_candidates(SEGMENTS, min_count=1)
    terms = {c["term_en"].lower() for c in cands}
    check("glossary proposes an acronym", "vgg" in terms, str(sorted(terms))[:120])
    check("glossary captures a capitalised phrase",
          any("residual" in t for t in terms), str(sorted(terms))[:120])
    p = gl.term_pattern("residual learning")
    check("term pattern is case-insensitive", bool(p.search("Residual Learning")), "")
    check("term pattern respects word boundaries",
          not p.search("residual learningsx"), "")


def test_checker_pass():
    glossary = glossary_rows()
    tr = {"items": {r["id"]: r for r in GOOD}, "dupes": []}
    report = checker.run(SEGMENTS, tr, glossary, strict=False)
    check("a correct translation passes", report["status"] == "passed",
          json.dumps(report["issues_by_kind"], ensure_ascii=False))
    check("coverage is complete", report["coverage"]["coverage_ratio"] == 1.0, "")
    check("glossary consistency passes", report["glossary"]["pass"] is True, "")


def test_checker_failures():
    glossary = glossary_rows()
    cases = {
        "missing segment": [r for r in GOOD if r["id"] != "s0002"],
        "number lost": [{**GOOD[1], "target": "更深的神经网络更难训练。我们提出残差学习框架，比 VGG [12] 深得多。"}],
        "citation lost": [{**GOOD[1], "target": "更深的神经网络更难训练。我们提出残差学习框架，具有 152 层，比 VGG 深 8 倍。"}],
        "negation lost": [{**GOOD[1], "target": "更深的神经网络比较容易训练。我们提出残差学习框架，具有 152 层，比 VGG [12] 深 8 倍。"}],
        "glossary not applied": [{**GOOD[1], "target": "更深的神经网络更难训练。我们提出一个残差网络框架，具有 152 层，比 VGG [12] 深 8 倍。"}],
        "empty target": [{**GOOD[1], "target": ""}],
        "numbers swapped": [{**GOOD[1], "target": "更深的神经网络更难训练。我们提出残差学习框架，具有 8 层，比 VGG [12] 深 152 倍。"}],
        "mostly english left": [{**GOOD[1], "target": "更深的神经网络 Deeper neural networks are more difficult to train and we present a residual learning framework."}],
    }
    for name, rows in cases.items():
        tr = {"items": {r["id"]: r for r in rows}, "dupes": []}
        report = checker.run(SEGMENTS, tr, glossary, strict=False)
        kinds = set(report["issues_by_kind"])
        ok = report["status"] != "passed"
        check(f"checker rejects: {name}", ok, str(kinds))

    # a duplicate id must be caught at file level
    tmp = Path(os.environ.get("P2T_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-papertranslate"))
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    p = tmp / "dup.jsonl"
    p.write_text(json.dumps(GOOD[0], ensure_ascii=False) + "\n" +
                 json.dumps(GOOD[0], ensure_ascii=False) + "\n", encoding="utf-8")
    loaded = checker.load_translation(p)
    check("duplicate translation id detected", len(loaded["dupes"]) == 1, str(loaded["dupes"]))


def test_segment_helpers():
    check("caption with delimiter is a caption",
          seg_mod.CAPTION_STRICT_RE.match("Figure 3. Example networks"), "")
    check("in-text table mention is not a caption",
          not seg_mod.CAPTION_STRICT_RE.match("Table 1 shows the results"), "")
    parts = [p for p in seg_mod.REF_SPLIT_RE.split(
        "[1] A. Author. Title. 2019. [2] B. Author. Other. 2020.") if p.strip()]
    check("reference paragraph splits per entry", len(parts) == 2, str(len(parts)))


def test_render():
    tmp = Path(os.environ.get("P2T_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-papertranslate"))
    tmp.mkdir(parents=True, exist_ok=True)
    glossary = glossary_rows()
    tr = {"items": {r["id"]: r for r in GOOD}, "dupes": []}
    report = checker.run(SEGMENTS, tr, glossary, strict=False)
    data = {"status": "ok", "source": {"path": "demo.pdf", "sha256": "x", "pages": 2,
                                       "backend": "pymupdf", "geometry": True},
            "title": {"text": "Deep Residual Learning"},
            "segments": SEGMENTS, "counts": {"by_type": {"body": 2}}}
    result = renderer.build_result(data, tr, glossary, report, {"case_id": "demo"})
    check("result carries case_id", result["case_id"] == "demo", str(result["case_id"]))
    check("result carries every segment", len(result["segments"]) == len(SEGMENTS), "")
    check("result status maps from checks", result["status"] == "ok", str(result["status"]))
    md = renderer.render_bilingual(SEGMENTS, tr["items"],
                                  {"title": "T", "source_path": "demo.pdf", "pages": 2})
    check("bilingual markdown has both sides", "原文：" in md and "译文：" in md, md[:60])
    check("bilingual markdown keeps anchors", "s0002" in md, "")
    target_md = renderer.render_target_only(SEGMENTS, tr["items"], {"title": "T"})
    check("target-only markdown drops references markers",
          "Deep Residual Learning for Image Recognition" not in target_md, "")
    html = renderer.render_html(SEGMENTS, tr["items"], {"title": "T"}, report)
    check("html is self-contained", "<style>" in html and "<table>" in html, "")
    check("html carries segment anchors", 'id="s0002"' in html, "")
    check("html shows both sides", "更深的神经网络" in html and "Deeper neural" in html, "")
    html_bad = renderer.render_html(SEGMENTS, {}, {"title": "T"},
                                    checker.run(SEGMENTS, {"items": {}, "dupes": []},
                                                glossary, False))
    check("html highlights problem rows", "row problem" in html_bad, "")


def test_quantity_order():
    src = ("152 layers-8× deeper than VGG nets [41], 3.57% error, 1st place in 2015, "
           "CIFAR-10 with 100 and 1000 layers")
    got = checker.quantities_of(src)
    check("quantities drop years, citations and name digits",
          got == ["152", "8", "3.57", "1", "100", "1000"], str(got))
    swapped = checker.number_order_broken(got, ["152", "8", "3.57", "100", "1000", "1"])
    check("order check sees a moved quantity", bool(swapped), str(swapped))
    fine = checker.number_order_broken(got, ["152", "8", "3.57", "1", "100", "1000"])
    check("order check accepts the faithful order", fine == [], str(fine))
    check("a hyphenated word number stays a quantity",
          "8" in checker.quantities_of("layers-8 deeper"), "")
    check("a dataset name number is not a quantity",
          checker.quantities_of("CIFAR-10") == [], str(checker.quantities_of("CIFAR-10")))


def test_reflow_and_glyphs():
    import layout
    a = {"bbox": [50, 100, 64, 112], "text": "目", "spans": []}
    b = {"bbox": [66, 100, 80, 112], "text": "录", "spans": []}
    c = {"bbox": [300, 100, 360, 112], "text": "Other column", "spans": []}
    merged = layout.reflow_fragments([a, b, c], 600)
    check("same-line CJK fragments merge", any(l["text"] == "目录" for l in merged),
          str([l["text"] for l in merged]))
    check("a separate column is not merged", any("Other column" in l["text"] for l in merged), "")

    check("glyph damage detects private-use characters",
          seg_mod.glyph_damage_ratio("abc\ue5d2def") > 0.1, "")
    check("clean text has no glyph damage",
          seg_mod.glyph_damage_ratio("正常的论文正文") == 0.0, "")
    check("contents-shape detection finds chapter lines",
          bool(seg_mod.TOC_ENTRY_HINT.match("第2章 耦合生物质气化")) and
          bool(seg_mod.TOC_ENTRY_HINT.match("1.1 研究背景")), "")


def main() -> int:
    test_glossary()
    test_checker_pass()
    test_checker_failures()
    test_segment_helpers()
    test_quantity_order()
    test_reflow_and_glyphs()
    test_render()
    print()
    total = 38
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
