"""Namespaces, the controlled predicate vocabulary, and TriG serialization.

A nanopublication is four named graphs: the assertion (what is claimed), its
provenance (where it came from), the publication info (who asserted it, when) and
a head that links the three. This module is the single place that knows those
shapes, so the builder and the checker cannot drift apart.

The predicate vocabulary is deliberately small and documented instead of free
text: "what relation is this?" is the field that most often turns a claim into
prose. Each term has a fixed direction (subject -> object) and a one-line
definition in references/predicate-vocabulary.md.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

NP = "http://www.nanopub.org/nschema#"
PROV = "http://www.w3.org/ns/prov#"
PAV = "http://purl.org/pav/"
XSD = "http://www.w3.org/2001/XMLSchema#"
DCT = "http://purl.org/dc/terms/"
PCN = "https://w3id.org/paper-claim-notes/ns/"
BASE = "https://w3id.org/paper-claim-notes/np/"

# predicate term -> (direction note, definition). Keep this list closed: an
# unknown predicate is a build error, not a warning.
PREDICATES = {
    "achieves": ("subject -> object", "subject reaches the object as a measured result"),
    "outperforms": ("subject -> object", "subject scores better than object on the stated metric"),
    "uses": ("subject -> object", "subject is built or run with the object (data, tool, method)"),
    "is_a": ("subject -> object", "subject is an instance or subtype of object"),
    "causes": ("subject -> object", "subject is a proposed cause of object"),
    "enables": ("subject -> object", "subject makes object possible"),
    "requires": ("subject -> object", "subject only holds when object is present"),
    "measured_on": ("subject -> object", "subject's result is measured on the object (dataset/benchmark)"),
    "reports": ("subject -> object", "the paper reports object as a finding"),
    "limits": ("subject -> object", "subject constrains or bounds object"),
}

CLAIM_TYPES = {"empirical", "method", "comparison", "definition", "limitation", "background"}

TERMS = {
    "nanopub": "np:",
    "prov": "prov:",
    "pav": "pav:",
    "xsd": "xsd:",
    "dct": "dct:",
}


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def nanopub_uri(claim: dict) -> str:
    """Deterministic id: same claim + same evidence always yields the same URI.

    This is not a Trusty URI (that needs RDF canonicalisation); it is a stable
    content id, and saying so is more honest than imitating the spec.
    """
    key = "|".join([
        str(claim.get("subject") or ""), str(claim.get("predicate") or ""),
        str(claim.get("object") or ""),
        ";;".join(sorted((e.get("segment_id") or "") + "::" + (e.get("quote") or "")
                         for e in claim.get("evidence") or [])),
    ])
    return BASE + sha16(key)


def evidence_uri(claim: dict, index: int) -> str:
    return nanopub_uri(claim) + "#evidence" + ("" if index == 0 else str(index + 1))


def esc(text: str) -> str:
    """Escape for a Turtle string literal."""
    return (str(text or "").replace("\\", "\\\\").replace('"', '\\"')
            .replace("\n", "\\n").replace("\r", "\\r"))


def lit(text: str) -> str:
    return f'"{esc(text)}"'


def int_lit(value) -> str:
    return f'"{int(value)}"^^xsd:integer'


def to_trig(claims: list[dict], paper: dict, agent: dict) -> str:
    """Serialize claims as one TriG document containing one nanopub per claim."""
    lines = [
        f"@prefix np: <{NP}> .",
        f"@prefix prov: <{PROV}> .",
        f"@prefix pav: <{PAV}> .",
        f"@prefix xsd: <{XSD}> .",
        f"@prefix dct: <{DCT}> .",
        f"@prefix pcn: <{PCN}> .",
        "",
    ]
    paper_uri = paper.get("uri") or (BASE + "paper/" + sha16(
        (paper.get("title") or "") + (paper.get("doi") or "")))
    generated = agent.get("generated_at") or datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")

    for claim in claims:
        uri = nanopub_uri(claim)
        lines += [
            f"<{uri}Head> {{",
            f"  <{uri}> np:hasAssertion <{uri}#assertion> ;",
            f"      np:hasProvenance <{uri}#provenance> ;",
            f"      np:hasPublicationInfo <{uri}#pubinfo> .",
            "}",
            "",
            f"<{uri}assertion> {{",
            f"  <{uri}#claim> a pcn:Claim ;",
            f"      pcn:subject {lit(claim.get('subject'))} ;",
            f"      pcn:predicate pcn:{claim.get('predicate')} ;",
            f"      pcn:object {lit(claim.get('object'))} ;",
            f"      pcn:claimType pcn:{claim.get('claim_type') or 'empirical'} ;",
            f"      pcn:conditions {lit(claim.get('conditions') or '')} .",
            "}",
            "",
            f"<{uri}provenance> {{",
            f"  <{uri}#claim> prov:wasDerivedFrom <{uri}#evidence1> .",
        ]
        for i, ev in enumerate(claim.get("evidence") or []):
            node = f"<{evidence_uri(claim, i)}>"
            lines += [
                f"  {node} a pcn:Evidence ;",
                f"      pcn:quote {lit(ev.get('quote'))} ;",
                f"      pcn:page {int_lit(ev.get('page') or 0)} ;",
                f"      pcn:segment {lit(ev.get('segment_id'))} ;",
                f"      prov:wasQuotedFrom <{paper_uri}> .",
            ]
            if i + 1 < len(claim.get("evidence") or []):
                lines += [f"  <{uri}#claim> prov:wasDerivedFrom "
                          f"<{evidence_uri(claim, i + 1)}> ."]
        # the cited paper is described inside the provenance graph, so the chain
        # claim -> evidence -> paper -> authors/year is complete within one document
        lines += [
            f"  <{paper_uri}> a pcn:Paper ;",
            f"      dct:title {lit(paper.get('title'))} ;",
            f"      pcn:doi {lit(paper.get('doi') or '')} ;",
            f"      pcn:authors {lit(', '.join(paper.get('authors') or []))} ;",
            f"      pcn:year {lit(str(paper.get('year') or ''))} ;",
            f"      pcn:sourceSha256 {lit(paper.get('sha256') or '')} .",
        ]
        lines += [
            "}",
            "",
            f"<{uri}pubinfo> {{",
            f"  <{uri}> prov:generatedAtTime \"{generated}\"^^xsd:dateTime ;",
            f"      pav:createdBy <{agent.get('uri') or BASE + 'agent/' + sha16(agent.get('name') or 'agent')}> ;",
            f"      pcn:claimId {lit(claim.get('id'))} ;",
            f"      pcn:creator {lit(agent.get('name') or 'agent')} ;",
            f"      pcn:confidence pcn:{claim.get('confidence') or 'high'} .",
            "}",
            "",
        ]
    return "\n".join(lines)


def render_claim_md(claims: list[dict], paper: dict, report: dict) -> str:
    lines = [f"# Nanopublications：{paper.get('title') or '论文'}", "",
             f"> 断言 {len(claims)} 条 · 检查 **{report.get('status')}** · "
             f"来源 `{paper.get('doi') or paper.get('title')}`", ""]
    lines += ["| 编号 | 断言（主语 — 谓词 — 宾语） | 条件 | 证据 |",
              "|-|-|-|-|"]
    for c in claims:
        ev = "；".join(f"`{e.get('segment_id')}`（第 {e.get('page')} 页）"
                       for e in (c.get("evidence") or [])) or "—"
        lines.append(f"| {c.get('id')} | {c.get('subject')} — `{c.get('predicate')}` — "
                     f"{c.get('object')} | {c.get('conditions') or '—'} | {ev} |")
    lines.append("")
    if report.get("issues_by_kind"):
        lines += ["## 自检发现", ""]
        for kind, n in report["issues_by_kind"].items():
            lines.append(f"- `{kind}` × {n}")
        lines.append("")
    return "\n".join(lines)


def _unused_guard():  # keeps linters quiet about unused import during refactors
    return re
