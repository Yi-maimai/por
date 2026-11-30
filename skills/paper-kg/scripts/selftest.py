#!/usr/bin/env python3
"""Self-test: the KG checker must reject bad graphs, not just accept good ones.

No PDF, no network. Segmentation is covered by the sibling skills; this tests the
graph layer: entity grounding, relation grounding (both ends in the text),
alias/duplicate handling, query resolvability and GraphML round-trip.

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

import check_kg as checker
import kg_schema as schema

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


SEGMENTS = {
    "segments": [
        {"id": "s1", "page": 1, "type": "body",
         "source": "We present a residual learning framework to ease the training of networks."},
        {"id": "s2", "page": 3, "type": "body",
         "source": "These residual nets are evaluated on the ImageNet dataset and reach 3.57% error."},
        {"id": "s3", "page": 5, "type": "body",
         "source": "Our detection method uses the baseline Faster R-CNN system."},
        {"id": "s4", "page": 2, "type": "body",
         "source": "These residual nets are trained with residual learning on ImageNet."},
    ]
}
PAPER = {"title": "Demo", "authors": ["A"], "year": "2016"}

NODES = [
    {"id": "e1", "type": "method", "canonical": "residual learning", "aliases": [],
     "evidence_segment": "s1", "page": 1,
     "quote": "We present a residual learning framework"},
    {"id": "e2", "type": "method", "canonical": "residual nets", "aliases": ["residual networks"],
     "evidence_segment": "s2", "page": 3, "merge_basis": "同段交替出现",
     "quote": "These residual nets are evaluated"},
    {"id": "e3", "type": "dataset", "canonical": "ImageNet", "aliases": [],
     "evidence_segment": "s2", "page": 3, "quote": "on the ImageNet dataset"},
    {"id": "e4", "type": "result", "canonical": "3.57% error", "aliases": [],
     "evidence_segment": "s2", "page": 3, "quote": "reach 3.57% error"},
]
EDGES = [
    {"id": "r1", "source": "e2", "target": "e1", "relation": "uses",
     "evidence_strength": "direct", "evidence_segment": "s4",
     "quote": "These residual nets are trained with residual learning on ImageNet", "conditions": ""},
    {"id": "r2", "source": "e2", "target": "e4", "relation": "achieves",
     "evidence_strength": "direct", "evidence_segment": "s2",
     "quote": "These residual nets are evaluated on the ImageNet dataset and reach 3.57% error",
     "conditions": ""},
    {"id": "r3", "source": "e2", "target": "e3", "relation": "evaluated_on",
     "evidence_strength": "direct", "evidence_segment": "s2",
     "quote": "These residual nets are evaluated on the ImageNet dataset", "conditions": ""},
]
QUERIES = [
    {"id": "q1", "text": "谁使用 residual learning？", "result_edges": ["r1"]},
    {"id": "q2", "text": "报告了什么结果？", "result_edges": ["r2"]},
    {"id": "q3", "text": "ImageNet 上的错误率是多少？", "result_nodes": ["e4"]},
]


def good_graph() -> dict:
    nodes = copy.deepcopy(NODES)
    edges = copy.deepcopy(EDGES)
    queries = copy.deepcopy(QUERIES)
    return {"paper": PAPER, "nodes": nodes, "edges": edges, "queries": queries,
            "graphml": schema.to_graphml(nodes, edges, PAPER)}


def run(mutate=None) -> dict:
    graph = good_graph()
    if mutate:
        mutate(graph)
    return checker.check(graph, SEGMENTS)


def test_good():
    report = run()
    check("a well-formed graph passes", report["status"] == "passed",
          json.dumps(report["issues_by_kind"], ensure_ascii=False))
    check("counts are reported", report["nodes"] == 4 and report["edges"] == 3, "")
    parsed = schema.parse_graphml(good_graph()["graphml"])
    check("graphml round-trips", len(parsed["nodes"]) == 4 and len(parsed["edges"]) == 3, "")
    check("graphml is directed", parsed["directed"] is True, "")


def test_rejections():
    cases = {
        "entity type outside the schema": lambda g: g["nodes"][0].update({"type": "vibe"}),
        "entity not present in its segment": lambda g: g["nodes"][0].update({"canonical": "quantum"}),
        "entity without evidence": lambda g: g["nodes"][0].update({"evidence_segment": None}),
        "entity pointing at an unknown segment": lambda g: g["nodes"][0].update({"evidence_segment": "s99"}),
        "entity page mismatch": lambda g: g["nodes"][0].update({"page": 9}),
        "relation outside the schema": lambda g: g["edges"][0].update({"relation": "likes"}),
        "edge source unknown": lambda g: g["edges"][0].update({"source": "e99"}),
        "edge target unknown": lambda g: g["edges"][0].update({"target": "e99"}),
        "edge quote not verbatim": lambda g: g["edges"][0].update({"quote": "we invented this sentence"}),
        "edge whose text does not mention the target": lambda g: g["edges"][0].update(
            {"evidence_segment": "s3", "quote": "Our detection method uses the baseline Faster R-CNN system"}),
        "self loop": lambda g: g["edges"].append(
            {"id": "r9", "source": "e1", "target": "e1", "relation": "uses",
             "evidence_strength": "direct", "evidence_segment": "s1",
             "quote": "We present a residual learning framework", "conditions": ""}),
        "relation needing a condition without one": lambda g: g["edges"].append(
            {"id": "r8", "source": "e2", "target": "e4", "relation": "outperforms",
             "evidence_strength": "direct", "evidence_segment": "s2",
             "quote": "These residual nets are evaluated on the ImageNet dataset", "conditions": ""}),
        "duplicate entity": lambda g: g["nodes"].append(dict(copy.deepcopy(g["nodes"][0]), id="e9")),
        "alias collision between two entities": lambda g: g["nodes"][2].update(
            {"aliases": ["residual learning"]}),
        "alias merged without a stated basis": lambda g: g["nodes"][0].update(
            {"aliases": ["residual net"]}),
        "too few queries": lambda g: g.update({"queries": g["queries"][:2]}),
        "query pointing at an unknown edge": lambda g: g["queries"][0].update({"result_edges": ["r99"]}),
        "empty query without an explanation": lambda g: g["queries"].append(
            {"id": "q9", "text": "有没有 1000 层的对比？", "result_edges": []}),
        "orphan node without a reason": lambda g: g["nodes"].append(
            {"id": "e8", "type": "concept", "canonical": "3.57% error", "aliases": [],
             "evidence_segment": "s2", "page": 3, "quote": "reach 3.57% error"}),
        "graphml with a dangling edge": lambda g: g.update(
            {"graphml": g["graphml"].replace("</graph>", "<edge id=\"rx\" source=\"e1\" "
                                                            "target=\"e404\"/></graph>")}),
        "graphml that is not xml": lambda g: g.update({"graphml": "<not-graphml>"}),
    }
    for name, fn in cases.items():
        report = run(fn)
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report.get("issues_by_kind"), ensure_ascii=False))


def test_exports():
    graph = good_graph()
    report = checker.check(graph, SEGMENTS)
    md = schema.render_md(graph["nodes"], graph["edges"], graph["queries"], PAPER, report)
    check("markdown lists entities", "residual learning" in md and "e1" in md, "")
    check("markdown lists relations with strength", "direct" in md, "")
    check("markdown lists queries", "q1" in md, "")
    tmp = Path(os.environ.get("KG_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-paperkg"))
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "kg.graphml").write_text(graph["graphml"], encoding="utf-8")
    reparsed = schema.parse_graphml((tmp / "kg.graphml").read_text(encoding="utf-8-sig"))
    check("written graphml reparses", len(reparsed["edges"]) == 3, "")
    check("node ids are stable across builds",
          schema.entity_id({"canonical": "residual nets"})
          == schema.entity_id({"canonical": "residual nets"}), "")


def main() -> int:
    test_good()
    test_rejections()
    test_exports()
    print()
    total = 30
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
