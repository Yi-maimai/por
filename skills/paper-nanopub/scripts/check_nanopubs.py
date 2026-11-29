#!/usr/bin/env python3
"""Validate nanopublications by parsing them back, not by trusting the builder.

Four questions, each decided by a machine:

  读得懂 - does the TriG parse, and does every nanopub have the four graphs with
           the np: head links, a controlled predicate and complete metadata?
  对得上 - does each evidence quote exist verbatim in the segment it names, on the
           page it names, and does it actually contain the claim's subject/object?
  追得回 - is the chain claim -> evidence -> paper -> authors/year complete inside
           the document, so a reader can walk back to the source?
  拆得细 - is the assertion atomic (one subject, one predicate, one object, no
           conjunction list, conditions stated) rather than a paragraph?

Usage:
  python check_nanopubs.py --trig work/nanopubs.trig --segments work/segments.json
  python check_nanopubs.py --trig ... --paper work/paper.json --report work/checks.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from np_common import compact, norm, read_json, write_json
from np_vocab import CLAIM_TYPES, NP, PCN, PAV, PREDICATES, PROV

CONJUNCTION_RE = re.compile(r"(，|,|；|;|\band\b|同时|并且|以及|而且|此外|另外)")
# sentence enders: CJK ones always end a sentence; an ASCII '.' only does when it
# is followed by a space or the end of the string, so "3.57%" is not a sentence
SENTENCE_END_RE = re.compile(r"[。！？；]|\.(?=\s|$)")
MAX_CLAIM_CHARS = 80
HEAD_LINKS = {"hasAssertion": "#assertion", "hasProvenance": "#provenance",
              "hasPublicationInfo": "#pubinfo"}


def _q(uri) -> str:
    return str(uri)


def load_graph(trig_text: str):
    from rdflib import Dataset

    ds = Dataset()
    ds.parse(data=trig_text, format="trig")
    return ds


def nanopubs_in(ds) -> list[str]:
    """Subjects of np:hasAssertion in any graph, i.e. the nanopubs themselves.

    rdflib queries the default graph unless told otherwise, and these triples live
    in the head graph, so the graphs are walked explicitly.
    """
    from rdflib import URIRef

    pred = URIRef(NP + "hasAssertion")
    found = set()
    for graph in ds.graphs():
        for subject, _, _ in graph.triples((None, pred, None)):
            found.add(_q(subject))
    return sorted(found)


def check(trig_text: str, segments_data: dict | None, paper_meta: dict | None) -> dict:
    issues: list[dict] = []
    try:
        ds = load_graph(trig_text)
    except Exception as exc:
        return {"status": "failed",
                "issues": [{"kind": "trig_parse_error", "detail": f"{type(exc).__name__}: {exc}"}],
                "issues_by_kind": {"trig_parse_error": 1},
                "nanopubs": 0, "pass": False}

    seg_index = {s["id"]: s for s in (segments_data or {}).get("segments") or []}
    nps = nanopubs_in(ds)
    if not nps:
        issues.append({"kind": "no_nanopubs", "detail": "no np:hasAssertion found"})

    for np_uri in nps:
        tag = np_uri.rsplit("/", 1)[-1]
        head = f"{np_uri}Head"
        assertion = f"{np_uri}assertion"
        prov = f"{np_uri}provenance"
        pubinfo = f"{np_uri}pubinfo"

        # ---- 读得懂：四图齐全、head 链接正确 ----
        graphs = {str(g.identifier) for g in ds.graphs()}
        for graph_name, label in ((head, "head"), (assertion, "assertion"),
                                  (prov, "provenance"), (pubinfo, "pubinfo")):
            if graph_name not in graphs:
                issues.append({"kind": "missing_graph", "np": tag, "graph": label})

        def rows(graph_uri: str, predicate: str):
            from rdflib import URIRef

            graph = ds.graph(URIRef(graph_uri))
            return list(graph.triples((None, URIRef(predicate), None)))

        links = {p: rows(head, NP + p) for p in HEAD_LINKS}
        for key, got in links.items():
            suffix = HEAD_LINKS[key]
            if not any(str(o).endswith(suffix) for _, _, o in got):
                issues.append({"kind": "head_link_missing", "np": tag, "link": key,
                               "expected": suffix})

        # ---- 拆得细：一条断言一个主谓宾，谓词受控，条件在 ----
        claim_rows = rows(assertion, "http://www.w3.org/1999/02/22-rdf-syntax-ns#type")
        subject = rows(assertion, PCN + "subject")
        predicate = rows(assertion, PCN + "predicate")
        obj = rows(assertion, PCN + "object")
        ctype = rows(assertion, PCN + "claimType")
        cond = rows(assertion, PCN + "conditions")

        if len({str(o) for _, _, o in subject}) > 1:
            issues.append({"kind": "multiple_subjects", "np": tag})
        if not subject or not norm(str(subject[0][2] if subject else "")):
            issues.append({"kind": "subject_missing", "np": tag})
        if not obj or not norm(str(obj[0][2] if obj else "")):
            issues.append({"kind": "object_missing", "np": tag})
        if len(predicate) != 1:
            issues.append({"kind": "predicate_not_single", "np": tag,
                           "count": len(predicate)})
        pred = str(predicate[0][2]).rsplit("/", 1)[-1] if predicate else ""
        if pred not in PREDICATES:
            issues.append({"kind": "predicate_not_in_vocabulary", "np": tag,
                           "predicate": pred})

        claim_type = str(ctype[0][2]).rsplit("/", 1)[-1] if ctype else ""
        if claim_type not in CLAIM_TYPES:
            issues.append({"kind": "claim_type_invalid", "np": tag, "claim_type": claim_type})

        s_text = norm(str(subject[0][2])) if subject else ""
        o_text = norm(str(obj[0][2])) if obj else ""
        joined = f"{s_text}{o_text}"
        if len(joined) > MAX_CLAIM_CHARS:
            issues.append({"kind": "claim_too_wide", "np": tag, "chars": len(joined)})
        if SENTENCE_END_RE.search(s_text) or SENTENCE_END_RE.search(o_text):
            issues.append({"kind": "claim_multiple_sentences", "np": tag})
        if CONJUNCTION_RE.search(s_text + " " + o_text):
            issues.append({"kind": "claim_compound", "np": tag,
                           "detail": "conjunction inside subject/object suggests two claims"})

        conditions = norm(str(cond[0][2])) if cond else ""
        if claim_type in {"empirical", "comparison"} and not conditions:
            issues.append({"kind": "conditions_missing", "np": tag, "claim_type": claim_type})

        # ---- 对得上：证据逐字、页码一致、覆盖主宾 ----
        evidences = rows(prov, PCN + "quote")
        if not evidences:
            issues.append({"kind": "evidence_missing", "np": tag})
        quotes = [str(o) for _, _, o in evidences]
        pages = [int(o) for _, _, o in rows(prov, PCN + "page") if str(o).isdigit()]
        seg_ids = [str(o) for _, _, o in rows(prov, PCN + "segment")]

        for quote, page, sid in zip(quotes, pages + [None] * len(quotes),
                                    seg_ids + [None] * len(quotes)):
            seg = seg_index.get(sid or "")
            if seg is None:
                issues.append({"kind": "evidence_segment_unknown", "np": tag, "segment": sid})
                continue
            if compact(quote) not in compact(seg.get("source") or ""):
                issues.append({"kind": "quote_not_verbatim", "np": tag, "segment": sid})
            if page is not None and seg.get("page") is not None and page != seg.get("page"):
                issues.append({"kind": "evidence_page_mismatch", "np": tag,
                               "claimed": page, "actual": seg.get("page")})
            source = compact(seg.get("source") or "").lower()
            quote_c = compact(quote).lower()
            for surface, label in ((s_text, "subject"), (o_text, "object")):
                if not surface:
                    continue
                needle = compact(surface).lower()
                if needle not in source and needle not in quote_c:
                    issues.append({"kind": "evidence_does_not_cover_" + label,
                                   "np": tag, "surface": surface[:40]})

        # ---- 追得回：论文元数据与生成信息 ----
        paper_rows = rows(prov, "http://purl.org/dc/terms/title")
        if not paper_rows:
            issues.append({"kind": "paper_node_missing", "np": tag})
        for field, label in ((PCN + "authors", "authors"), (PCN + "year", "year"),
                             (PROV + "wasQuotedFrom", "wasQuotedFrom")):
            if not rows(prov, field):
                issues.append({"kind": "provenance_field_missing", "np": tag, "field": label})
        for field, label in ((PAV + "createdBy", "createdBy"),
                             (PROV + "generatedAtTime", "generatedAtTime"),
                             (PCN + "claimId", "claimId"),
                             (PCN + "creator", "creator")):
            if not rows(pubinfo, field):
                issues.append({"kind": "pubinfo_field_missing", "np": tag, "field": label})

    # duplicate assertions
    seen: dict[str, str] = {}
    for np_uri in nps:
        from rdflib import URIRef

        a = ds.graph(URIRef(f"{np_uri}assertion"))
        key = "|".join(sorted(f"{s}|{p}|{o}" for s, p, o in a))
        if key in seen:
            issues.append({"kind": "duplicate_assertion", "np": np_uri.rsplit("/", 1)[-1],
                           "same_as": seen[key]})
        else:
            seen[key] = np_uri.rsplit("/", 1)[-1]

    by_kind: dict[str, int] = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
    hard = {"trig_parse_error", "missing_graph", "head_link_missing", "subject_missing",
            "object_missing", "predicate_not_in_vocabulary", "predicate_not_single",
            "quote_not_verbatim", "evidence_segment_unknown", "evidence_missing",
            "evidence_page_mismatch", "paper_node_missing", "no_nanopubs"}
    hard_count = sum(v for k, v in by_kind.items() if k in hard)
    status = "failed" if hard_count else ("partial" if by_kind else "passed")
    return {"status": status, "nanopubs": len(nps), "issues_by_kind": by_kind,
            "needs_human": issues[:30], "pass": status == "passed"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trig", type=Path, required=True)
    ap.add_argument("--segments", type=Path, default=None)
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args()

    trig_text = args.trig.read_text(encoding="utf-8-sig")
    segments = read_json(args.segments) if args.segments and args.segments.exists() else None
    report = check(trig_text, segments, None)
    if args.report:
        write_json(args.report, report)
    print(json.dumps({k: report[k] for k in ("status", "nanopubs", "issues_by_kind")
                      if k in report}, ensure_ascii=False, indent=2)[:2500])
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
