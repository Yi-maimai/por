#!/usr/bin/env python3
"""Build a paper knowledge graph, verify it, and export it in three shapes.

Input is what the agent read out of the paper: entities with the segment they came
from, relations with the sentence that supports them, and at least three real
queries. The builder assigns stable ids, resolves the references (the input talks
about entities by name, the graph talks about them by id), exports GraphML, and
then hands the result to the checker - so "the graph is valid" is a checked fact.

Usage:
  python build_kg.py --input work/kg-input.json --segments work/segments.json \
      --out /app/output [--case /input/case.json]
"""
from __future__ import annotations

import contract

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_kg as checker
import kg_schema as schema
from kg_common import compact, norm, read_json, write_json


def resolve(input_doc: dict) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Turn names into ids; report what could not be resolved."""
    problems: list[dict] = []
    nodes: list[dict] = []
    lookup: dict[str, str] = {}

    for entity in input_doc.get("entities") or []:
        canonical = norm(entity.get("canonical") or entity.get("name") or "")
        if not canonical:
            problems.append({"kind": "entity_without_name", "entity": entity})
            continue
        nid = schema.entity_id({"canonical": canonical})
        node = {
            "id": nid,
            "type": entity.get("type"),
            "canonical": canonical,
            "aliases": [norm(a) for a in (entity.get("aliases") or []) if norm(a)],
            "evidence_segment": entity.get("evidence_segment"),
            "quote": norm(entity.get("quote") or ""),
            "page": entity.get("page"),
            "merge_basis": norm(entity.get("merge_basis") or ""),
            "standalone_reason": norm(entity.get("standalone_reason") or ""),
        }
        nodes.append(node)
        for surface in [canonical] + node["aliases"]:
            lookup.setdefault(compact(surface).lower(), nid)

    edges: list[dict] = []
    for relation in input_doc.get("relations") or []:
        s_key = compact(norm(str(relation.get("source") or ""))).lower()
        t_key = compact(norm(str(relation.get("target") or ""))).lower()
        source = lookup.get(s_key) or (relation.get("source")
                                       if str(relation.get("source", "")).startswith("e_") else None)
        target = lookup.get(t_key) or (relation.get("target")
                                       if str(relation.get("target", "")).startswith("e_") else None)
        if source is None:
            problems.append({"kind": "unresolved_source", "relation": relation.get("key"),
                             "source": relation.get("source")})
            continue
        if target is None:
            problems.append({"kind": "unresolved_target", "relation": relation.get("key"),
                             "target": relation.get("target")})
            continue
        edge = {
            "id": schema.edge_id({"source": source, "relation": relation.get("relation"),
                                  "target": target}),
            "source": source, "target": target,
            "relation": relation.get("relation"),
            "conditions": norm(relation.get("conditions") or ""),
            "evidence_strength": relation.get("evidence_strength") or "direct",
            "evidence_segment": relation.get("evidence_segment"),
            "quote": norm(relation.get("quote") or ""),
            "page": relation.get("page"),
        }
        edges.append(edge)

    edge_ids = {e["id"] for e in edges}
    node_ids = {n["id"] for n in nodes}
    queries: list[dict] = []
    for query in input_doc.get("queries") or []:
        resolved_edges, resolved_nodes = [], []
        for ref in query.get("result_edges") or []:
            ref = str(ref)
            if ref in edge_ids:
                resolved_edges.append(ref)
                continue
            if "|" in ref:
                s_name, rel, t_name = [norm(x) for x in ref.split("|", 2)]
                s_id = lookup.get(compact(s_name).lower())
                t_id = lookup.get(compact(t_name).lower())
                match = [e["id"] for e in edges
                         if e["source"] == s_id and e["target"] == t_id and e["relation"] == rel]
                if match:
                    resolved_edges.extend(match)
                    continue
            problems.append({"kind": "query_edge_unresolved", "query": query.get("id"),
                             "ref": ref})
        for ref in query.get("result_nodes") or []:
            ref = str(ref)
            nid = ref if ref in node_ids else lookup.get(compact(ref).lower())
            if nid:
                resolved_nodes.append(nid)
            else:
                problems.append({"kind": "query_node_unresolved", "query": query.get("id"),
                                 "ref": ref})
        queries.append({"id": query.get("id"), "text": norm(query.get("text") or ""),
                        "result_edges": resolved_edges, "result_nodes": resolved_nodes,
                        "note": norm(query.get("note") or "")})
    return nodes, edges, queries, problems


def write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    args = ap.parse_args()

    input_doc = read_json(args.input)
    segments_data = read_json(args.segments)
    paper = dict(input_doc.get("paper") or {})
    paper.setdefault("sha256", (segments_data.get("source") or {}).get("sha256"))

    nodes, edges, queries, problems = resolve(input_doc)
    graphml = schema.to_graphml(nodes, edges, paper)
    graph = {"paper": paper, "nodes": nodes, "edges": edges, "queries": queries,
             "graphml": graphml,
             "resolution_problems": problems}
    report = checker.check(graph, segments_data)

    args.out.mkdir(parents=True, exist_ok=True)
    write_json(args.out / "paper-kg.json", graph)
    (args.out / "paper-kg.graphml").write_text(graphml, encoding="utf-8")
    write_csv(args.out / "nodes.csv",
              ["id", "type", "canonical", "aliases", "evidence_segment", "quote", "page"],
              [dict(n, aliases="|".join(n["aliases"])) for n in nodes])
    write_csv(args.out / "edges.csv",
              ["id", "source", "relation", "target", "conditions", "evidence_strength",
               "evidence_segment", "quote", "page"], edges)
    write_json(args.out / "checks.json", report)
    (args.out / "paper-kg.md").write_text(
        schema.render_md(nodes, edges, queries, paper, report), encoding="utf-8")
    write_json(args.out / "segments.json", segments_data)

    status = report["status"]
    if problems and status == "passed":
        status = "partial"
    result = {
        "case_id": _case_id(args.case),
        "status": "ok" if status == "passed" else status,
        "paper": paper,
        "nodes": nodes,
        "edges": edges,
        "queries": queries,
        "resolution_problems": problems,
        "checks": report,
        "quality": segments_data.get("quality", {}),
        "uncertainty": segments_data.get("uncertainty", []) + [
            f"{len(problems)} reference(s) could not be resolved from names to ids"
        ] if problems else segments_data.get("uncertainty", []),
        "changes": segments_data.get("changes", []),
        "artifacts": {"json": "paper-kg.json", "graphml": "paper-kg.graphml",
                      "nodes_csv": "nodes.csv", "edges_csv": "edges.csv",
                      "markdown": "paper-kg.md", "segments": "segments.json"},
    }
    result = contract.apply(result, getattr(args, "case", None))
    write_json(args.out / "result.json", result)
    print(json.dumps({
        "status": result["status"], "nodes": len(nodes), "edges": len(edges),
        "queries": len(queries), "issues": report.get("issues_by_kind"),
        "unresolved": len(problems), "out": str(args.out),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


def _case_id(case_arg) -> str | None:
    if not case_arg:
        return None
    path = Path(case_arg)
    if not path.exists():
        return None
    try:
        case = read_json(path)
        return case.get("case_id") or case.get("id")
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
