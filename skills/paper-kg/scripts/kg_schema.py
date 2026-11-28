"""Entity/relation schema, id generation and GraphML export.

The graph is only as trustworthy as its schema: a closed set of entity types and
relation types, each relation declaring its direction and whether it needs a
stated condition. Everything else is refused at build time, because a graph with
invented relation names cannot be queried or compared.
"""
from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# entity type -> one-line definition. Keep closed; extend with documentation.
ENTITY_TYPES = {
    "paper": "the publication itself",
    "author": "a person who authored the paper",
    "method": "a technique, algorithm or model",
    "task": "a problem or benchmark task",
    "dataset": "a dataset or corpus",
    "material": "a physical material, compound or specimen",
    "metric": "a measured quantity or metric name",
    "result": "a reported finding or number",
    "concept": "a theoretical construct or phenomenon",
    "tool": "software, library or instrument",
}

# relation -> (direction, definition, requires_condition)
RELATIONS = {
    "uses": ("subject -> object", "subject is built or run with object", False),
    "evaluated_on": ("subject -> object", "subject's results are measured on object", False),
    "achieves": ("subject -> object", "subject reaches object as a reported result", False),
    "outperforms": ("subject -> object", "subject scores better than object on a stated metric", True),
    "improves_over": ("subject -> object", "subject improves on object's result", True),
    "part_of": ("subject -> object", "subject is a component of object", False),
    "compared_with": ("subject -> object", "subject is compared against object", True),
    "causes": ("subject -> object", "subject is proposed as the cause of object", True),
    "requires": ("subject -> object", "subject only holds when object is present", True),
    "contradicts": ("subject -> object", "subject contradicts object", True),
    "measures": ("subject -> object", "subject is the metric that quantifies object", False),
    "authored": ("subject -> object", "subject (author) wrote object (paper)", False),
}

EVIDENCE_STRENGTH = {"direct", "inferred", "co-mentioned"}


def stable_id(prefix: str, key: str) -> str:
    return f"{prefix}_{hashlib.sha256(key.encode('utf-8')).hexdigest()[:10]}"


def entity_id(entity: dict) -> str:
    return entity.get("id") or stable_id("e", entity.get("canonical") or entity.get("name") or "")


def edge_id(edge: dict) -> str:
    return edge.get("id") or stable_id(
        "r", "|".join([str(edge.get("source")), str(edge.get("relation")), str(edge.get("target"))]))


def to_graphml(nodes: list[dict], edges: list[dict], paper: dict) -> str:
    """Minimal but valid GraphML: nodes carry type/canonical, edges carry evidence."""
    graphml = ET.Element("graphml", {
        "xmlns": "http://graphml.graphdrawing.org/xmlns",
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:schemaLocation":
            "http://graphml.graphdrawing.org/xmlns "
            "http://graphml.graphdrawing.org/xmlns/1.0/graphml.xsd",
    })
    keys = [("entity_type", "node"), ("canonical", "node"), ("aliases", "node"),
            ("evidence_segment", "node"), ("page", "node"),
            ("relation", "edge"), ("evidence_strength", "edge"),
            ("conditions", "edge"), ("quote", "edge")]
    for key_id, target in keys:
        ET.SubElement(graphml, "key", {
            "id": key_id, "for": target, "attr.name": key_id, "attr.type": "string"})
    graph = ET.SubElement(graphml, "graph", {
        "id": "paper-kg", "edgedefault": "directed"})
    for node in nodes:
        n = ET.SubElement(graph, "node", {"id": node["id"]})
        for key_id, field in (("entity_type", "type"), ("canonical", "canonical"),
                              ("aliases", "aliases"), ("evidence_segment", "evidence_segment"),
                              ("page", "page")):
            value = node.get(field)
            if value is None:
                continue
            data = ET.SubElement(n, "data", {"key": key_id})
            data.text = "|".join(value) if isinstance(value, list) else str(value)
    for edge in edges:
        e = ET.SubElement(graph, "edge", {
            "id": edge["id"], "source": edge["source"], "target": edge["target"]})
        for key_id, field in (("relation", "relation"),
                              ("evidence_strength", "evidence_strength"),
                              ("conditions", "conditions"), ("quote", "quote")):
            value = edge.get(field)
            if value in (None, ""):
                continue
            data = ET.SubElement(e, "data", {"key": key_id})
            data.text = str(value)
    ET.indent(graphml, space="  ")
    return ET.tostring(graphml, encoding="unicode")


def parse_graphml(text: str) -> dict:
    """Read the exported GraphML back so 'valid' is checked, not claimed."""
    root = ET.fromstring(text)
    ns = "{http://graphml.graphdrawing.org/xmlns}"
    keys = {k.get("id"): k.get("for") for k in root.findall(f"{ns}key")}
    graph = root.find(f"{ns}graph")
    nodes, edges = {}, []
    for node in graph.findall(f"{ns}node"):
        attrs = {}
        for data in node.findall(f"{ns}data"):
            if keys.get(data.get("key")) == "node":
                attrs[data.get("key")] = (data.text or "")
        nodes[node.get("id")] = attrs
    for edge in graph.findall(f"{ns}edge"):
        attrs = {}
        for data in edge.findall(f"{ns}data"):
            if keys.get(data.get("key")) == "edge":
                attrs[data.get("key")] = (data.text or "")
        edges.append({"id": edge.get("id"), "source": edge.get("source"),
                      "target": edge.get("target"), **attrs})
    return {"nodes": nodes, "edges": edges, "directed": graph.get("edgedefault") == "directed"}


def render_md(nodes: list[dict], edges: list[dict], queries: list[dict],
              paper: dict, report: dict) -> str:
    by_id = {n["id"]: n for n in nodes}
    lines = [f"# 文献知识图谱：{paper.get('title') or '论文'}", "",
             f"> 节点 {len(nodes)} · 关系 {len(edges)} · 查询 {len(queries)} · "
             f"检查 **{report.get('status')}**", ""]

    lines += ["## 实体", "", "| id | 类型 | 规范名 | 别名 | 证据 |", "|-|-|-|-|-|"]
    for n in nodes:
        ev = f"`{n.get('evidence_segment')}`（第 {n.get('page')} 页）" if n.get("evidence_segment") else "—"
        aliases = "、".join(n.get("aliases") or []) or "—"
        lines.append(f"| `{n['id']}` | {n.get('type')} | {n.get('canonical')} | {aliases} | {ev} |")
    lines.append("")

    lines += ["## 关系", "", "| id | 源 | 关系 | 目标 | 证据强度 | 条件 | 原文 |",
              "|-|-|-|-|-|-|-|"]
    for e in edges:
        s = by_id.get(e["source"], {}).get("canonical", e["source"])
        t = by_id.get(e["target"], {}).get("canonical", e["target"])
        quote = (e.get("quote") or "")[:60].replace("|", "\\|")
        lines.append(f"| `{e['id']}` | {s} | `{e.get('relation')}` | {t} | "
                     f"{e.get('evidence_strength')} | {e.get('conditions') or '—'} | {quote} |")
    lines.append("")

    if queries:
        lines += ["## 查询示例", ""]
        for q in queries:
            lines.append(f"### {q.get('id')}：{q.get('text')}")
            lines.append("")
            lines.append(f"- 命中：{', '.join(q.get('result_edges') or q.get('result_nodes') or []) or '（无确定结果）'}")
            if q.get("note"):
                lines.append(f"- 说明：{q['note']}")
            lines.append("")

    if report.get("issues_by_kind"):
        lines += ["## 自检发现", ""]
        for kind, n in report["issues_by_kind"].items():
            lines.append(f"- `{kind}` × {n}")
        lines.append("")
    return "\n".join(lines)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
