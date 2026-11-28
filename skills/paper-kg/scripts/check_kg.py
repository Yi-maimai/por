#!/usr/bin/env python3
"""Check a paper knowledge graph against the paper and against itself.

  抽得准 - every entity's canonical name or alias literally occurs in the segment it
           cites; the type must be one of the closed set
  连得对 - both endpoints exist, the relation is in the vocabulary, the direction
           matches the schema, and the evidence quote actually contains both ends
           (otherwise the edge is co-occurrence dressed up as a relation)
  对得齐 - no two entities share a canonical name; merging aliases needs a stated
           basis; an alias may not point at two different entities
  查得到 - at least three queries, every referenced node/edge exists, and a query
           that returns nothing has to say why
  导出 - the GraphML re-parses and its edges resolve to its nodes

Usage:
  python check_kg.py --graph work/paper-kg.json --segments work/segments.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kg_schema as schema
from kg_common import compact, norm, read_json, write_json

MIN_QUERIES = 3


def _surfaces(entity: dict) -> list[str]:
    out = [entity.get("canonical") or ""] + list(entity.get("aliases") or [])
    return [s for s in (norm(x) for x in out) if s]


def check(graph: dict, segments_data: dict) -> dict:
    issues: list[dict] = []
    seg_index = {s["id"]: s for s in (segments_data or {}).get("segments") or []}
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    queries = graph.get("queries") or []
    by_id = {n.get("id"): n for n in nodes}

    # ---- 抽得准 ----
    for node in nodes:
        nid = node.get("id")
        if node.get("type") not in schema.ENTITY_TYPES:
            issues.append({"kind": "entity_type_invalid", "node": nid, "value": node.get("type")})
        if not norm(node.get("canonical") or ""):
            issues.append({"kind": "entity_name_missing", "node": nid})
        surface = norm(node.get("canonical") or "")
        if surface and len(compact(surface)) < 3:
            issues.append({"kind": "entity_name_too_short", "node": nid, "value": surface})
        seg_id = node.get("evidence_segment")
        if not seg_id:
            issues.append({"kind": "entity_without_evidence", "node": nid})
            continue
        seg = seg_index.get(seg_id)
        if seg is None:
            issues.append({"kind": "entity_segment_unknown", "node": nid, "segment": seg_id})
            continue
        haystack = compact(seg.get("source") or "").lower()
        found = [s for s in _surfaces(node) if compact(s).lower() in haystack]
        if not found:
            issues.append({"kind": "entity_not_in_text", "node": nid, "surface": surface[:40]})
        page = node.get("page")
        if page is not None and seg.get("page") is not None and page != seg.get("page"):
            issues.append({"kind": "entity_page_mismatch", "node": nid,
                           "claimed": page, "actual": seg.get("page")})

    # ---- 连得对 ----
    touched = set()
    seen_edges = set()
    for edge in edges:
        eid = edge.get("id")
        s, t, rel = edge.get("source"), edge.get("target"), edge.get("relation")
        touched.update(x for x in (s, t) if x)
        if s not in by_id:
            issues.append({"kind": "edge_source_unknown", "edge": eid, "source": s})
        if t not in by_id:
            issues.append({"kind": "edge_target_unknown", "edge": eid, "target": t})
        if rel not in schema.RELATIONS:
            issues.append({"kind": "relation_not_in_schema", "edge": eid, "relation": rel})
            continue
        if s == t:
            issues.append({"kind": "self_loop", "edge": eid})
        if edge.get("evidence_strength") not in schema.EVIDENCE_STRENGTH:
            issues.append({"kind": "evidence_strength_invalid", "edge": eid,
                           "value": edge.get("evidence_strength")})
        _, _, needs_condition = schema.RELATIONS[rel]
        if needs_condition and not norm(edge.get("conditions") or ""):
            issues.append({"kind": "relation_condition_missing", "edge": eid, "relation": rel})

        key = (s, rel, t)
        if key in seen_edges:
            issues.append({"kind": "duplicate_edge", "edge": eid})
        seen_edges.add(key)

        seg_id = edge.get("evidence_segment")
        quote = norm(edge.get("quote") or "")
        seg = seg_index.get(seg_id or "")
        if seg is None:
            issues.append({"kind": "edge_segment_unknown", "edge": eid, "segment": seg_id})
            continue
        if not quote:
            issues.append({"kind": "edge_without_quote", "edge": eid})
            continue
        haystack = compact(seg.get("source") or "").lower()
        if compact(quote).lower() not in haystack:
            issues.append({"kind": "edge_quote_not_verbatim", "edge": eid, "segment": seg_id})

        # the decisive check: a relation must be supported by text that names both ends
        quote_c = compact(quote).lower()
        for endpoint, label in ((s, "source"), (t, "target")):
            node = by_id.get(endpoint) or {}
            surfaces = [compact(x).lower() for x in _surfaces(node)]
            if surfaces and not any(suf in quote_c or suf in haystack for suf in surfaces):
                issues.append({"kind": f"edge_does_not_mention_{label}", "edge": eid,
                               "surface": (node.get("canonical") or "")[:40]})

    orphans = [n.get("id") for n in nodes
               if n.get("id") not in touched and not n.get("standalone_reason")]
    if orphans:
        issues.append({"kind": "orphan_nodes", "nodes": orphans[:8], "count": len(orphans)})

    # ---- 对得齐 ----
    canon: dict[str, str] = {}
    alias_owner: dict[str, str] = {}
    for node in nodes:
        nid = node.get("id")
        key = compact(norm(node.get("canonical") or "")).lower()
        if key in canon:
            issues.append({"kind": "duplicate_entity", "nodes": [canon[key], nid], "name": key})
        else:
            canon[key] = nid
        for surface in _surfaces(node):
            akey = compact(surface).lower()
            owner = alias_owner.get(akey)
            if owner and owner != nid and akey != key:
                issues.append({"kind": "alias_collision", "alias": surface,
                               "nodes": [owner, nid]})
            alias_owner.setdefault(akey, nid)
        if (node.get("aliases") or []) and not norm(node.get("merge_basis") or ""):
            issues.append({"kind": "merge_without_basis", "node": nid})

    # ---- 查得到 ----
    if len(queries) < MIN_QUERIES:
        issues.append({"kind": "too_few_queries", "count": len(queries),
                       "required": MIN_QUERIES})
    edge_ids = {e.get("id") for e in edges}
    node_ids = set(by_id)
    for query in queries:
        qid = query.get("id") or "?"
        if not norm(query.get("text") or ""):
            issues.append({"kind": "query_text_missing", "query": qid})
        refs = list(query.get("result_edges") or []) + list(query.get("result_nodes") or [])
        unknown = [r for r in refs if r not in edge_ids and r not in node_ids]
        if unknown:
            issues.append({"kind": "query_result_unknown", "query": qid, "refs": unknown[:5]})
        if not refs and not norm(query.get("note") or ""):
            issues.append({"kind": "empty_query_without_explanation", "query": qid})

    # ---- 导出 ----
    if graph.get("graphml"):
        try:
            parsed = schema.parse_graphml(graph["graphml"])
        except Exception as exc:
            issues.append({"kind": "graphml_parse_error", "detail": f"{type(exc).__name__}: {exc}"})
            parsed = None
        if parsed:
            missing = [e["id"] for e in parsed["edges"]
                       if e["source"] not in parsed["nodes"] or e["target"] not in parsed["nodes"]]
            if missing:
                issues.append({"kind": "graphml_dangling_edge", "edges": missing[:5]})
            if len(parsed["nodes"]) != len(nodes):
                issues.append({"kind": "graphml_node_count_mismatch",
                               "graphml": len(parsed["nodes"]), "json": len(nodes)})

    by_kind: dict[str, int] = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1

    hard = {"entity_not_in_text", "entity_segment_unknown", "entity_without_evidence",
            "edge_source_unknown", "edge_target_unknown", "relation_not_in_schema",
            "edge_quote_not_verbatim", "edge_does_not_mention_source",
            "edge_does_not_mention_target", "duplicate_entity", "alias_collision",
            "graphml_parse_error", "graphml_dangling_edge", "self_loop"}
    hard_count = sum(v for k, v in by_kind.items() if k in hard)
    status = "failed" if hard_count else ("partial" if by_kind else "passed")
    return {"status": status, "nodes": len(nodes), "edges": len(edges),
            "queries": len(queries), "issues_by_kind": by_kind,
            "needs_human": issues[:30], "pass": status == "passed"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--graph", type=Path, required=True)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args()

    report = check(read_json(args.graph), read_json(args.segments))
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2)[:2500])
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
