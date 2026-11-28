#!/usr/bin/env python3
"""Build nanopublications from claims, then verify and export them.

Input is the claims file the agent writes (one atomic claim per entry, each with
a verbatim evidence quote). Output is a TriG document with one nanopublication
per claim, plus machine-readable and human-readable exports.

The build refuses to guess: an unknown predicate, an empty subject or a claim
without evidence is an error, not a warning, because a wrong nanopublication is
worse than none.

Usage:
  python build_nanopubs.py --claims work/claims.json --segments work/segments.json \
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

import check_nanopubs as checker
import np_vocab as vocab
from np_common import norm, read_json, write_json
from np_vocab import CLAIM_TYPES, PREDICATES


def validate_input(claims: dict) -> list[dict]:
    """Reject a claims file that cannot become a valid nanopublication.

    Duplicates are caught here rather than in the TriG: the nanopub id is derived
    from the assertion, so two identical claims collapse into one graph and the
    loss would be silent.
    """
    problems = []
    seen: dict[str, str] = {}
    for claim in claims.get("claims") or []:
        cid = claim.get("id") or "?"
        if not norm(str(claim.get("subject") or "")):
            problems.append({"claim": cid, "kind": "missing_subject"})
        if not norm(str(claim.get("object") or "")):
            problems.append({"claim": cid, "kind": "missing_object"})
        pred = claim.get("predicate")
        if pred not in PREDICATES:
            problems.append({"claim": cid, "kind": "unknown_predicate", "value": pred})
        if (claim.get("claim_type") or "") not in CLAIM_TYPES:
            problems.append({"claim": cid, "kind": "unknown_claim_type",
                             "value": claim.get("claim_type")})
        if not claim.get("evidence"):
            problems.append({"claim": cid, "kind": "missing_evidence"})
        for ev in claim.get("evidence") or []:
            if not norm(str(ev.get("quote") or "")):
                problems.append({"claim": cid, "kind": "empty_quote"})
            if not ev.get("segment_id"):
                problems.append({"claim": cid, "kind": "missing_segment_id"})
        key = f"{norm(str(claim.get('subject')))}|{pred}|{norm(str(claim.get('object')))}"
        if key in seen:
            problems.append({"claim": cid, "kind": "duplicate_assertion",
                             "same_as": seen[key]})
        else:
            seen[key] = cid
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--claims", type=Path, required=True)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    claims_doc = read_json(args.claims)
    segments_data = read_json(args.segments)
    claims = claims_doc.get("claims") or []
    paper = dict(claims_doc.get("paper") or {})
    paper.setdefault("sha256", (segments_data.get("source") or {}).get("sha256"))
    if not paper.get("title"):
        paper["title"] = ((segments_data.get("title") or {}).get("text")
                          if isinstance(segments_data.get("title"), dict)
                          else segments_data.get("title")) or ""

    args.out.mkdir(parents=True, exist_ok=True)
    input_problems = validate_input(claims_doc)
    if input_problems:
        result = {
            "case_id": _case_id(args.case),
            "status": "failed",
            "error": "claims file is not nanopublication-ready",
            "problems": input_problems[:40],
            "checks": {"status": "failed", "nanopubs": 0,
                       "issues_by_kind": {p["kind"]: 0 for p in input_problems}},
            "paper": paper,
        }
        result = contract.apply(result, getattr(args, "case", None))
        write_json(args.out / "result.json", result)
        print(json.dumps({"status": "failed", "problems": input_problems[:10]},
                         ensure_ascii=False, indent=2))
        return 2

    agent = claims_doc.get("agent") or {"name": "paper-nanopub skill",
                                        "uri": "https://w3id.org/paper-claim-notes/agent/skill"}
    trig = vocab.to_trig(claims, paper, agent)
    (args.out / "nanopubs.trig").write_text(trig, encoding="utf-8")

    report = checker.check(trig, segments_data, paper)
    if args.strict and report["status"] == "partial":
        report["status"] = "failed"

    write_json(args.out / "nanopubs.json", {
        "paper": paper,
        "claims": claims,
        "nanopub_ids": [vocab.nanopub_uri(c) for c in claims],
    })
    write_claims_csv(args.out / "claims.csv", claims)
    (args.out / "nanopubs.md").write_text(
        vocab.render_claim_md(claims, paper, report), encoding="utf-8")
    write_json(args.out / "checks.json", report)
    write_json(args.out / "segments.json", segments_data)

    result = {
        "case_id": _case_id(args.case),
        "status": "ok" if report["status"] == "passed" else report["status"],
        "paper": paper,
        "claims": claims,
        "nanopubs": [{"uri": vocab.nanopub_uri(c), "claim_id": c.get("id"),
                      "subject": c.get("subject"), "predicate": c.get("predicate"),
                      "object": c.get("object"), "conditions": c.get("conditions"),
                      "claim_type": c.get("claim_type"),
                      "confidence": c.get("confidence"),
                      "evidence": c.get("evidence")} for c in claims],
        "checks": report,
        "quality": segments_data.get("quality", {}),
        "uncertainty": segments_data.get("uncertainty", []),
        "changes": segments_data.get("changes", []),
        "artifacts": {"trig": "nanopubs.trig", "json": "nanopubs.json",
                      "csv": "claims.csv", "markdown": "nanopubs.md",
                      "segments": "segments.json"},
    }
    write_json(args.out / "result.json", result)
    print(json.dumps({
        "status": result["status"],
        "nanopubs": report.get("nanopubs"),
        "claims": len(claims),
        "issues": report.get("issues_by_kind"),
        "out": str(args.out),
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


def write_claims_csv(path: Path, claims: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "subject", "predicate", "object", "conditions",
                    "claim_type", "confidence", "evidence_segments", "pages"])
        for c in claims:
            ev = c.get("evidence") or []
            w.writerow([c.get("id"), c.get("subject"), c.get("predicate"),
                        c.get("object"), c.get("conditions"), c.get("claim_type"),
                        c.get("confidence"),
                        " ".join(str(e.get("segment_id")) for e in ev),
                        ",".join(str(e.get("page")) for e in ev)])


if __name__ == "__main__":
    raise SystemExit(main())
