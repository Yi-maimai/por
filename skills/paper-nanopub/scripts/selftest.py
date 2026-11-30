#!/usr/bin/env python3
"""Self-test: the checker must reject bad nanopublications, not just accept good ones.

No PDF and no network. Segmentation is covered by the sibling skills; this tests
what is new: TriG well-formedness, the four-graph structure, the controlled
predicate vocabulary, evidence grounding and atomicity.

Usage: python selftest.py
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_nanopubs as checker
import np_vocab as vocab

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


SEGMENTS = {
    "segments": [
        {"id": "s0001", "page": 3, "type": "body",
         "source": "We adopt residual learning to every few stacked layers with 152 layers."},
        {"id": "s0002", "page": 7, "type": "body",
         "source": "The ensemble achieves 3.57% top-5 error on the test set."},
    ]
}
PAPER = {"title": "Deep Residual Learning", "authors": ["K. He"], "year": "2016",
         "doi": "10.1109/CVPR.2016.90", "sha256": "abc"}
AGENT = {"name": "test-agent", "uri": vocab.BASE + "agent/test",
         "generated_at": "2026-11-25T00:00:00Z"}

GOOD_CLAIMS = [
    {"id": "c001", "subject": "residual learning", "predicate": "uses",
     "object": "every few stacked layers", "claim_type": "method",
     "conditions": "残差块构造", "confidence": "high",
     "evidence": [{"segment_id": "s0001",
                   "quote": "We adopt residual learning to every few stacked layers",
                   "page": 3}]},
    {"id": "c002", "subject": "the ensemble", "predicate": "achieves",
     "object": "3.57% top-5 error", "claim_type": "empirical",
     "conditions": "在 ImageNet 测试集上", "confidence": "high",
     "evidence": [{"segment_id": "s0002",
                   "quote": "The ensemble achieves 3.57% top-5 error on the test set",
                   "page": 7}]},
]


def trig_of(claims) -> str:
    return vocab.to_trig(claims, PAPER, AGENT)


def run_on(claims) -> dict:
    return checker.check(trig_of(claims), SEGMENTS, PAPER)


def mutated(fn) -> list:
    claims = copy.deepcopy(GOOD_CLAIMS)
    fn(claims)
    return claims


def test_good():
    report = run_on(GOOD_CLAIMS)
    check("a well-formed set passes", report["status"] == "passed",
          json.dumps(report.get("issues_by_kind"), ensure_ascii=False))
    check("two nanopublications found", report["nanopubs"] == 2, str(report["nanopubs"]))
    trig = trig_of(GOOD_CLAIMS)
    check("trig declares the np namespace", "nanopub.org/nschema" in trig, "")
    check("trig has four graphs per nanopub", trig.count("Head> {") == 2
          and trig.count("assertion> {") == 2 and trig.count("provenance> {") == 2
          and trig.count("pubinfo> {") == 2, "")


def test_rejections():
    content_cases = {
        "quote not verbatim": lambda c: c[0]["evidence"][0].update(
            {"quote": "We invented this sentence about residuals"}),
        "evidence on the wrong page": lambda c: c[0]["evidence"][0].update({"page": 99}),
        "subject not covered by evidence": lambda c: c[0].update({"subject": "spaceship"}),
        "object not covered by evidence": lambda c: c[0].update({"object": "quantum gravity"}),
        "compound claim": lambda c: c[0].update({"object": "layers and blocks"}),
        "claim with two sentences": lambda c: c[1].update({"object": "3.57% error。also 2% error"}),
        "empirical claim without conditions": lambda c: c[1].update({"conditions": ""}),
        "predicate outside the vocabulary": lambda c: c[0].update({"predicate": "flies"}),
        "claim type outside the list": lambda c: c[0].update({"claim_type": "rumour"}),
    }
    for name, fn in content_cases.items():
        report = run_on(mutated(fn))
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report.get("issues_by_kind"), ensure_ascii=False))

    import build_nanopubs as builder

    dup_problems = builder.validate_input(
        {"claims": mutated(lambda c: c.append(copy.deepcopy(c[0])))})
    check("builder rejects: duplicate assertion",
          any(p["kind"] == "duplicate_assertion" for p in dup_problems),
          json.dumps(dup_problems, ensure_ascii=False))

    good = trig_of(GOOD_CLAIMS)
    structural = {
        "garbage is not trig": "this is not a trig document",
        "a missing publication-info graph": re.sub(
            r"<https://[^>]+pubinfo> \{[^}]*\}", "", good, count=1),
        "a head without the pubinfo link": re.sub(
            r"\s*np:hasPublicationInfo <https://[^>]+#pubinfo>", "", good, count=1),
        "pubinfo without createdBy": re.sub(
            r"\s*pav:createdBy <[^>]+>", "", good, count=1),
    }
    for name, trig in structural.items():
        report = checker.check(trig, SEGMENTS, PAPER)
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report.get("issues_by_kind"), ensure_ascii=False))


def test_ids_stable():
    a = vocab.nanopub_uri(GOOD_CLAIMS[0])
    b = vocab.nanopub_uri(copy.deepcopy(GOOD_CLAIMS[0]))
    check("nanopub id is deterministic", a == b, f"{a} vs {b}")
    other = copy.deepcopy(GOOD_CLAIMS[0])
    other["object"] = "something else"
    check("a different claim gets a different id", vocab.nanopub_uri(other) != a, "")


def test_exports():
    tmp = Path(os.environ.get("PNP_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-papernanopub"))
    tmp.mkdir(parents=True, exist_ok=True)
    report = run_on(GOOD_CLAIMS)
    md = vocab.render_claim_md(GOOD_CLAIMS, PAPER, report)
    check("markdown lists claims with anchors", "`s0001`" in md and "c001" in md, "")
    trig = trig_of(GOOD_CLAIMS)
    path = tmp / "nanopubs.trig"
    path.write_text(trig, encoding="utf-8")
    check("trig round-trips through rdflib",
          checker.check(path.read_text(encoding="utf-8-sig"), SEGMENTS, PAPER)["nanopubs"] == 2,
          "")


def main() -> int:
    test_good()
    test_rejections()
    test_ids_stable()
    test_exports()
    print()
    total = 22
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
