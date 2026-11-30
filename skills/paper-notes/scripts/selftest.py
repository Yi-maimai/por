#!/usr/bin/env python3
"""Self-test: the note checker must reject bad notes, not just accept good ones.

No PDF and no network. Segmentation is covered by the sibling skills; what is
tested here is the part that is new - structure alignment, field completeness,
evidence binding and reuse - including six deliberately broken note sets.

Usage: python selftest.py
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_notes as checker
import render_notes as renderer
import skeleton as skel_mod

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


SEGMENTS_DATA = {
    "source": {"path": "demo.pdf", "sha256": "x", "pages": 3, "backend": "pymupdf",
               "geometry": True},
    "sections": [
        {"id": "sec1", "title": "1. Introduction", "level": 1, "page": 1, "role": "introduction"},
        {"id": "sec2", "title": "2. Deep Residual Learning", "level": 1, "page": 2,
         "role": "method"},
        {"id": "sec3", "title": "3. Experiments", "level": 1, "page": 3, "role": "results"},
    ],
    "segments": [
        {"id": "s0001", "type": "body", "page": 1, "section_id": "sec1",
         "source": "Deeper neural networks are more difficult to train, which motivates "
                   "a residual formulation."},
        {"id": "s0002", "type": "body", "page": 2, "section_id": "sec2",
         "source": "We reformulate the layers as learning residual functions with reference "
                   "to the layer inputs, using 152 layers."},
        {"id": "s0003", "type": "body", "page": 3, "section_id": "sec3",
         "source": "The 152-layer residual net reaches 3.57% error on the ImageNet test set."},
    ],
    "quality": {"verdict": "ok"},
    "uncertainty": [],
    "changes": [],
}

GOOD = {
    "paper_card": {"title": "Deep Residual Learning", "authors": "K. He et al.",
                   "year": "2016", "venue": "CVPR", "field": "computer vision",
                   "research_question": "Can deeper networks be trained as easily as shallow ones?",
                   "data": "ImageNet", "method": "residual learning with shortcut connections",
                   "conditions": "normalized initialization, BN",
                   "findings": "152-layer residual net reaches 3.57% error",
                   "limitations": "evaluated mainly on image classification"},
    "blocks": [
        {"block_id": "n01", "section_id": "sec1", "heading": "1. Introduction", "level": 1,
         "page": 1, "role": "introduction", "n_segments": 1,
         "required_fields": ["research_question", "gap", "contributions"],
         "fields": {"research_question": "why deeper nets are harder to train",
                    "gap": "degradation is not caused by overfitting",
                    "contributions": "residual framework"},
         "evidence": [{"segment_id": "s0001", "quote": "Deeper neural networks are more "
                                                        "difficult to train", "page": 1}]},
        {"block_id": "n02", "section_id": "sec2", "heading": "2. Deep Residual Learning",
         "level": 1, "page": 2, "role": "method", "n_segments": 1,
         "required_fields": ["data", "method", "conditions", "assumptions"],
         "fields": {"data": "ImageNet", "method": "learn residual functions",
                    "conditions": "normalized initialization", "assumptions": "identity mapping is optimal"},
         "evidence": [{"segment_id": "s0002", "quote": "learning residual functions", "page": 2}]},
        {"block_id": "n03", "section_id": "sec3", "heading": "3. Experiments", "level": 1,
         "page": 3, "role": "results", "n_segments": 1,
         "required_fields": ["findings", "numbers", "comparisons"],
         "fields": {"findings": "152-layer net wins", "numbers": "3.57% top-5 error",
                    "comparisons": "VGG"},
         "evidence": [{"segment_id": "s0003", "quote": "152-layer residual net", "page": 3}]},
    ],
    "claims": [
        {"id": "c001", "text": "The 152-layer residual net reaches 3.57% error.",
         "kind": "finding", "section_id": "sec3", "confidence": "high",
         "evidence": [{"segment_id": "s0003",
                       "quote": "The 152-layer residual net reaches 3.57% error on the ImageNet test set.",
                       "page": 3}]},
    ],
    "concepts": [
        {"term": "residual function", "definition": "a function learned as the difference "
         "from the input", "segment_id": "s0002", "kind": "concept"},
    ],
    "limitations": [
        {"text": "evaluated mainly on image classification", "reported_in_paper": True,
         "evidence": [{"segment_id": "s0001", "quote": "more difficult to train", "page": 1}]},
    ],
    "open_questions": [],
}


def test_skeleton():
    skel = skel_mod.build(SEGMENTS_DATA)
    check("skeleton has one block per body section", len(skel["blocks"]) >= 2,
          str(len(skel["blocks"])))
    method = [b for b in skel["blocks"] if b["role"] == "method"]
    check("method block requires conditions",
          bool(method) and "conditions" in method[0]["required_fields"],
          str(method[0]["required_fields"] if method else None))
    check("skeleton keeps the paper's own heading",
          all(b["heading"] for b in skel["blocks"]), "")
    check("skeleton card has the five core fields",
          {"research_question", "data", "method", "findings", "limitations"}
          <= set(skel["paper_card"]), "")


def test_good_notes_pass():
    report = checker.run(GOOD, SEGMENTS_DATA)
    check("a complete note set passes", report["status"] == "passed",
          json.dumps(report["issues_by_kind"], ensure_ascii=False))
    check("structure coverage is full", report["structure"]["coverage"] == 1.0,
          str(report["structure"]["coverage"]))


def _mutate(fn):
    notes = copy.deepcopy(GOOD)
    fn(notes)
    return checker.run(notes, SEGMENTS_DATA)


def test_rejections():
    cases = {
        "quote not verbatim": lambda n: n["claims"][0]["evidence"][0].update(
            {"quote": "The 152-layer net is the best model ever made."}),
        "evidence points at an unknown segment": lambda n: n["claims"][0]["evidence"][0].update(
            {"segment_id": "s9999"}),
        "claim has no evidence": lambda n: n["claims"][0].update({"evidence": []}),
        "claim number not in evidence": lambda n: n["claims"][0].update(
            {"text": "The 200-layer net reaches 1.2% error."}),
        "block invented a section": lambda n: n["blocks"].append(
            {"block_id": "n09", "section_id": "sec99", "heading": "4. Magic", "level": 1,
             "page": 9, "role": "section", "required_fields": ["purpose"], "fields": {}}),
        "heading renamed away from the paper": lambda n: n["blocks"][0].update(
            {"heading": "Introduction"}),
        "limitation without evidence": lambda n: n["limitations"][0].update({"evidence": []}),
        "card field left empty": lambda n: n["paper_card"].update({"data": ""}),
        "generic template headings": lambda n: [
            b.update({"heading": h}) for b, h in zip(
                n["blocks"], ["Introduction", "Methods", "Results"])],
        "duplicate claim ids": lambda n: n["claims"].append(copy.deepcopy(n["claims"][0])),
    }
    for name, fn in cases.items():
        report = _mutate(fn)
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report["issues_by_kind"], ensure_ascii=False))


def test_render():
    report = checker.run(GOOD, SEGMENTS_DATA)
    md = renderer.render_md(GOOD, report)
    check("notes markdown carries the paper heading", "## 2. Deep Residual Learning" in md, "")
    check("notes markdown carries anchors", "`s0003`" in md, "")
    check("notes markdown lists limitations", "局限与前提" in md, "")

    tmp = Path(os.environ.get("P2N_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-papernotes"))
    tmp.mkdir(parents=True, exist_ok=True)
    renderer.write_csv(tmp / "notes.csv", GOOD, report)
    check("csv is written", (tmp / "notes.csv").exists(), "")
    seg_index = {s["id"]: s for s in SEGMENTS_DATA["segments"]}
    renderer.write_claims(tmp / "claims.jsonl", GOOD, seg_index)
    rows = [json.loads(l) for l in (tmp / "claims.jsonl").read_text(encoding="utf-8-sig").splitlines()]
    check("claims export one per line with page", rows and rows[0]["evidence"][0]["page"] == 3,
          str(rows[:1]))
    result = renderer.build_result(GOOD, SEGMENTS_DATA, report, "demo")
    check("result carries case_id and status", result["case_id"] == "demo"
          and result["status"] == "ok", "")


def main() -> int:
    test_skeleton()
    test_good_notes_pass()
    test_rejections()
    test_render()
    print()
    total = 21
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
