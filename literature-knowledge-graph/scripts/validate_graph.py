#!/usr/bin/env python3
"""validate_graph.py — validate a literature knowledge-graph JSON.

Usage:
    validate_graph.py --graph graph.json [--out validate.json]

Expects graph.json = {"nodes": [...], "edges": [...], "queries": [...]}.
Checks:
  - nodes: id, type (in entity vocabulary), name, sources with source_id + paragraph_id
  - edges: id, source/target (existing node ids, no self-loop), type (relation vocabulary),
           evidence with source_id + paragraph_id + quote, strength (direct|inferred)
  - queries: >=3, each with query, result, evidence
"""
import argparse
import json
import sys

ENTITY_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion"}
RELATIONS = {
    "uses", "compares", "outperforms", "supports", "contradicts", "applied_to",
    "measured_by", "evaluated_on", "produces", "consists_of", "derived_from",
    "equivalent_to", "associated_with", "improves", "reduces",
}


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--out", default="validate.json")
    args = ap.parse_args()

    g = load(args.graph)
    nodes = g.get("nodes", [])
    edges = g.get("edges", [])
    queries = g.get("queries", [])
    node_ids = set()
    report = {"nodes": [], "edges": [], "queries": [], "summary": {}}

    for n in nodes:
        e = {"id": n.get("id", ""), "ok": True, "issues": []}
        if not n.get("id"):
            e["issues"].append("node missing id")
        if not n.get("name"):
            e["issues"].append("node missing name")
        if n.get("type") not in ENTITY_TYPES:
            e["issues"].append(f"node type not in vocabulary: {n.get('type')}")
        if n.get("id"):
            if n["id"] in node_ids:
                e["issues"].append("duplicate node id")
            node_ids.add(n["id"])
        srcs = n.get("sources") or []
        if not srcs:
            e["issues"].append("node missing sources (source_id + paragraph_id)")
        for s in srcs:
            if isinstance(s, dict) and not (s.get("source_id") and s.get("paragraph_id")):
                e["issues"].append("node source missing source_id/paragraph_id")
        e["ok"] = not e["issues"]
        report["nodes"].append(e)

    for ed in edges:
        e = {"id": ed.get("id", ""), "ok": True, "issues": []}
        if ed.get("source") == ed.get("target") and ed.get("source"):
            e["issues"].append("self-loop edge")
        for end in ("source", "target"):
            if ed.get(end) not in node_ids:
                e["issues"].append(f"edge {end} not an existing node: {ed.get(end)}")
        if ed.get("type") not in RELATIONS:
            e["issues"].append(f"edge type not in vocabulary: {ed.get('type')}")
        ev = ed.get("evidence") or []
        if not ev:
            e["issues"].append("edge missing evidence")
        for s in ev:
            if isinstance(s, dict):
                if not (s.get("source_id") and s.get("paragraph_id")):
                    e["issues"].append("edge evidence missing source_id/paragraph_id")
                if not (s.get("quote") or "").strip():
                    e["issues"].append("edge evidence missing quote")
        if ed.get("strength") not in ("direct", "inferred"):
            e["issues"].append(f"edge strength must be direct|inferred: {ed.get('strength')}")
        e["ok"] = not e["issues"]
        report["edges"].append(e)

    if len(queries) < 3:
        report["queries"].append({"issue": f"need >=3 queries, found {len(queries)}"})
    for q in queries:
        qe = {"ok": True, "issues": []}
        if not q.get("query"):
            qe["issues"].append("query missing query text")
        if not q.get("result"):
            qe["issues"].append("query missing result")
        if not q.get("evidence"):
            qe["issues"].append("query missing evidence")
        qe["ok"] = not qe["issues"]
        report["queries"].append(qe)

    report["summary"] = {
        "nodes": len(nodes), "edges": len(edges), "queries": len(queries),
        "nodes_ok": sum(1 for n in report["nodes"] if n["ok"]),
        "edges_ok": sum(1 for e in report["edges"] if e["ok"]),
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
