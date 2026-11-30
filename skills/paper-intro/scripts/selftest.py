#!/usr/bin/env python3
"""Self-test: the intro checker must reject the four failure modes it claims to catch.

No network, no PDF. The tests are mostly rejections: a cliché opening, a gap with
no citation behind it, a related-work list that never compares, a contribution
that cannot be found in the paper.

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

import build_intro
import check_intro as checker
from intro_common import load_pool, render_citation, topical_overlap

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


POOL_DATA = {"entries": [
    {"id": "p1", "title": "Deep residual learning for image recognition", "year": "2016",
     "authors": ["He K"], "venue": "CVPR", "must_cite": True,
     "finding": "residual networks reach 3.57% top-5 error", "limitation": "no 1000-layer answer"},
    {"id": "p2", "title": "Very deep convolutional networks", "year": "2014",
     "authors": ["Simonyan K"], "venue": "arXiv", "must_cite": True,
     "finding": "16-19 layer VGG improves accuracy", "limitation": "saturates beyond 19 layers"},
    {"id": "p3", "title": "Highway networks", "year": "2015", "authors": ["Srivastava R"],
     "venue": "ICML", "finding": "gated shortcuts allow deep training",
     "limitation": "gates are parameterised"},
]}

GOOD = {
    "paper": {"title": "Demo"},
    "fact_base": {"sections": ["3.2", "4.1"], "figures": ["Fig. 2"],
                  "results": ["3.57% top-5 error", "152 layers"], "tables": ["Table 5"]},
    "paragraphs": [
        {"role": "background", "sentences": [
            {"text": "VGG showed that stacking 16 to 19 layers improves ImageNet accuracy over "
                     "the 8-layer baseline of that period.",
             "claim_type": "background-fact", "citations": ["p2"]}]},
        {"role": "problem", "sentences": [
            {"text": "VGG accuracy saturates beyond 19 layers even though the deeper models "
                     "remain under-parameterised.",
             "claim_type": "prior-work", "citations": ["p2"]}]},
        {"role": "related", "sentences": [
            {"text": "Highway networks add gated paths so information can bypass a block, "
                     "whereas residual learning uses parameter-free identity paths.",
             "claim_type": "prior-work", "citations": ["p3", "p1"]}]},
        {"role": "gap", "sentences": [
            {"text": "Neither line of work explains why training error grows with depth once "
                     "normalisation is in place.",
             "claim_type": "author-judgment", "citations": ["p2", "p3"]}]},
        {"role": "contributions", "sentences": [
            {"text": "We train residual networks of 152 layers on ImageNet.",
             "claim_type": "own-result", "citations": [], "result": "152 layers"}]},
    ],
    "groups": [
        {"theme": "shortcut connections", "papers": ["p3", "p1"],
         "comparison": "Highway gates are parameterised whereas identity shortcuts are not, "
                       "so the trade-off is flexibility against an open path."},
        {"theme": "depth scaling", "papers": ["p2", "p1"],
         "comparison": "Both scale depth, but VGG saturates beyond 19 layers, so depth alone "
                       "stops paying off."},
    ],
    "contributions": [
        {"text": "152-layer residual networks that reach 3.57% top-5 error.",
         "maps_to": {"section": "4.1", "figure": "Table 5",
                     "result": "3.57% top-5 error"}},
    ],
}


def run(doc=None) -> dict:
    return checker.check(doc or GOOD, load_pool(POOL_DATA))


def mutated(fn) -> dict:
    data = copy.deepcopy(GOOD)
    fn(data)
    return data


def test_good():
    report = run()
    check("a well-supported introduction passes", report["status"] == "passed",
          json.dumps(report["issues_by_kind"], ensure_ascii=False))
    check("coverage is reported", report["coverage"] == 1.0, str(report["coverage"]))


def test_rejections():
    cases = {
        "a cliché opening": lambda d: d["paragraphs"][0]["sentences"].insert(
            0, {"text": "In recent years, deep learning has attracted much attention.",
                "claim_type": "author-judgment"}),
        "a gap with no marker": lambda d: d["paragraphs"][3]["sentences"].clear() or
            d["paragraphs"][3]["sentences"].append(
                {"text": "We study residual networks.", "claim_type": "own-result",
                 "citations": ["p1"]}),
        "a gap with no citation": lambda d: [
            s.update({"citations": []}) for s in d["paragraphs"][3]["sentences"]],
        "no gap paragraph at all": lambda d: d.update(
            {"paragraphs": [p for p in d["paragraphs"] if p["role"] != "gap"]}),
        "related work without groups": lambda d: d.update({"groups": []}),
        "a group with one paper": lambda d: d["groups"][0].update({"papers": ["p3"]}),
        "a group with no comparison": lambda d: d["groups"][1].update({"comparison": ""}),
        "a group citing outside the pool": lambda d: d["groups"][0]["papers"].append("zz"),
        "a claim with no evidence": lambda d: d["paragraphs"][1]["sentences"].append(
            {"text": "Residual connections are the best design choice available.",
             "claim_type": "prior-work"}),
        "an unmarked strong claim": lambda d: d["paragraphs"][1]["sentences"].append(
            {"text": "We are the first to train very deep networks.",
             "claim_type": "own-result", "citations": [], "result": "152 layers"}),
        "a citation invented": lambda d: d["paragraphs"][0]["sentences"][0].update(
            {"citations": ["p2", "ghost2020"]}),
        "a contribution without a mapping": lambda d: d["contributions"][0].update(
            {"maps_to": {}}),
        "a contribution pointing at nothing": lambda d: d["contributions"][0].update(
            {"maps_to": {"section": "9.9"}}),
        "a contribution with a number the paper lacks": lambda d: d["contributions"][0].update(
            {"text": "Residual networks reach 1.2% top-5 error.",
             "maps_to": {"section": "4.1"}}),
        "a must-cite paper left out": lambda d: d["paragraphs"][0]["sentences"][0].update(
            {"citations": []}) or d.update({"groups": []}),
        "no contributions section": lambda d: d.update({"contributions": []}),
    }
    for name, fn in cases.items():
        report = run(mutated(fn))
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report["issues_by_kind"], ensure_ascii=False))


def test_not_false_positive():
    # an acronym in the text must still match a full title, via the record
    pool = load_pool(POOL_DATA)
    score = topical_overlap("VGG saturates beyond 19 layers.",
                            pool["p2"]["match_text"])
    check("an acronym reference matches its full record", score >= 0.12, str(score))
    check("a gap claim is exempt from lexical matching",
          "weak_topical_match" not in run()["issues_by_kind"], "")

    # citations render in pool order regardless of the order the author wrote them
    check("citations render in pool order",
          render_citation(["p3", "p1"], pool) == "[1,3]", render_citation(["p3", "p1"], pool))


def test_rendering():
    pool = load_pool(POOL_DATA)
    report = run()
    md = build_intro.render_intro(GOOD, pool)
    check("rendered text carries numbered citations", "[2]" in md or "[1,2]" in md, md[:200])
    check("rendered text keeps the contributions list", "本文贡献" in md, "")
    related = build_intro.render_related(GOOD, pool)
    check("related work renders a table with themes", "shortcut connections" in related, "")

    tmp = Path(os.environ.get("INTRO_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-paperintro"))
    tmp.mkdir(parents=True, exist_ok=True)
    build_intro.write_claims(tmp / "claims.csv", GOOD, pool)
    rows = (tmp / "claims.csv").read_text(encoding="utf-8-sig").splitlines()
    check("claims table has one row per sentence", len(rows) == 6, str(len(rows)))
    build_intro.write_coverage(tmp / "coverage.csv", GOOD, pool)
    cover = (tmp / "coverage.csv").read_text(encoding="utf-8-sig").splitlines()
    check("coverage table lists every pool entry", len(cover) == 4, str(len(cover)))
    check("coverage marks must-cite entries", "True" in cover[1], cover[1])


def main() -> int:
    test_good()
    test_rejections()
    test_not_false_positive()
    test_rendering()
    print()
    total = 29
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
