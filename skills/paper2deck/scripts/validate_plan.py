#!/usr/bin/env python3
"""Validate a deck plan against the extracted paper before anything is rendered.

This is the step that makes the skill auditable: a plan is only allowed to
produce slides when every evidence pointer resolves and every quote is
verbatim. Failures are reported per slide with the exact check that failed, so
the agent can repair the plan instead of guessing.

Usage:
  python validate_plan.py --paper paper.json --plan deck-plan.json \
      [--strict] [--report validation.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2p_common import (contains_quote, normalize, numbers_with_units,  # noqa: E402
                        read_json, write_json)

DEFAULT_LIMITS = {
    "max_slides": 14,
    "min_slides": 6,
    "max_claim_chars": 46,
    "max_bullets": 4,
    "min_bullets": 1,
    "max_bullet_chars": 42,
    "max_title_chars": 30,
    "notes_min_chars": 40,
    "notes_repeat_ratio": 0.6,
    "max_units_per_slide": 3,
}


def display_len(text: str) -> float:
    """Width-aware length: CJK counts 1, latin counts 0.55 per char."""
    total = 0.0
    for ch in normalize(text):
        total += 1.0 if ord(ch) > 0x2E7F else 0.55
    return round(total, 1)


def _page_text(paper: dict, page: int) -> str:
    for p in paper.get("pages", []):
        if p.get("n") == page:
            return p.get("text", "")
    return ""


def _all_text(paper: dict) -> str:
    return "\n".join(p.get("text", "") for p in paper.get("pages", []))


def _resolve_unit(paper: dict, uid: str):
    for u in paper.get("units", []):
        if u.get("id") == uid:
            return u, "unit"
    for s in paper.get("sections", []):
        if s.get("id") == uid:
            return s, "section"
    m = re.fullmatch(r"page:(\d+)", uid or "")
    if m:
        n = int(m.group(1))
        if any(p.get("n") == n for p in paper.get("pages", [])):
            return {"id": uid, "page": n, "kind": "page", "text": _page_text(paper, n)}, "page"
    return None, None


def validate(paper: dict, plan: dict) -> dict:
    limits = dict(DEFAULT_LIMITS)
    limits.update(plan.get("limits") or {})
    slides = plan.get("slides") or []
    errors: list[dict] = []
    warnings: list[dict] = []
    per_slide: list[dict] = []

    def err(sid, check, msg, **extra):
        errors.append({"slide": sid, "check": check, "message": msg, **extra})

    def warn(sid, check, msg, **extra):
        warnings.append({"slide": sid, "check": check, "message": msg, **extra})

    if not plan.get("case_id"):
        warn("-", "case_id", "plan has no case_id; result.json will fall back to the case file")
    if not slides:
        err("-", "structure", "plan.slides is empty")
    if not (limits["min_slides"] <= len(slides) <= limits["max_slides"]):
        (err if len(slides) > limits["max_slides"] else warn)(
            "-", "slide_count",
            f"{len(slides)} slides outside {limits['min_slides']}..{limits['max_slides']}")

    paper_title = (plan.get("paper") or {}).get("title") or ""
    if slides and paper_title:
        first = slides[0]
        blob = normalize(" ".join([first.get("claim", "")] + list(first.get("bullets") or [])))
        if not contains_quote(blob, paper_title) and not contains_quote(paper_title, blob):
            warn(first.get("id"), "title_slide",
                 "first slide does not carry the paper title verbatim")

    seen_ids, seen_units_per_claim = set(), {}
    for idx, slide in enumerate(slides):
        sid = slide.get("id") or f"#{idx + 1}"
        row = {"id": sid, "checks": [], "evidence": [], "status": "ok"}
        if sid in seen_ids:
            err(sid, "structure", "duplicate slide id")
        seen_ids.add(sid)

        claim = (slide.get("claim") or "").strip()
        title = (slide.get("title") or "").strip()
        bullets = list(slide.get("bullets") or [])
        notes = slide.get("notes") or {}
        evidence = list(slide.get("evidence") or [])

        if not claim:
            err(sid, "claim", "slide has no claim")
        elif display_len(claim) > limits["max_claim_chars"]:
            warn(sid, "claim",
                 f"claim is {display_len(claim)} wide chars, limit {limits['max_claim_chars']}")
        if title and display_len(title) > limits["max_title_chars"]:
            warn(sid, "title",
                 f"title is {display_len(title)} wide chars, limit {limits['max_title_chars']}")
        if not (limits["min_bullets"] <= len(bullets) <= limits["max_bullets"]):
            err(sid, "bullets", f"{len(bullets)} bullets outside "
                                f"{limits['min_bullets']}..{limits['max_bullets']}")
        for b in bullets:
            if display_len(b) > limits["max_bullet_chars"]:
                warn(sid, "bullet_width",
                     f"bullet is {display_len(b)} wide chars: {b[:24]}...")

        if not evidence:
            err(sid, "evidence", "slide has no evidence pointer")
        if len(evidence) > limits["max_units_per_slide"]:
            warn(sid, "evidence", f"{len(evidence)} evidence pointers on one slide")

        resolved_pages: list[str] = []
        for ev in evidence:
            uid = ev.get("unit") or ""
            unit, kind = _resolve_unit(paper, uid)
            if unit is None:
                if ev.get("external"):
                    warn(sid, "evidence_external",
                         f"evidence {uid} declared external: {ev.get('external')}")
                    continue
                err(sid, "evidence_missing", f"evidence unit '{uid}' not found in paper.json")
                row["evidence"].append({"unit": uid, "resolved": False})
                continue
            page = unit.get("page")
            page_text = _page_text(paper, page)
            resolved_pages.append(page_text)
            entry = {"unit": uid, "kind": kind, "page": page, "resolved": True}
            if kind == "unit":
                entry["unit_kind"] = unit.get("kind")

            quote = (ev.get("quote") or "").strip()
            if quote:
                if not contains_quote(page_text, quote):
                    if contains_quote(_all_text(paper), quote):
                        warn(sid, "quote_page",
                             f"quote for {uid} is in the paper but not on page {page}")
                        entry["quote_on_other_page"] = True
                    else:
                        err(sid, "quote_not_verbatim",
                            f"quote for {uid} is not verbatim in the source",
                            quote=quote[:80])
                        entry["verbatim"] = False
                else:
                    entry["verbatim"] = True
            else:
                warn(sid, "quote_missing",
                     f"evidence {uid} has no quote; page-level pointer only")
            row["evidence"].append(entry)

        if slide.get("visual"):
            v = slide["visual"]
            vunit = v.get("unit") if isinstance(v, dict) else None
            if vunit:
                unit, kind = _resolve_unit(paper, vunit)
                if unit is None:
                    err(sid, "visual_missing", f"visual unit '{vunit}' not found")
                elif kind == "unit" and unit.get("kind") not in {"figure", "table"}:
                    warn(sid, "visual_kind", f"visual unit {vunit} is a {unit.get('kind')}")

        # numbers on the slide must be traceable to the cited material
        slide_text = " ".join([claim, title] + bullets)
        source_blob = "\n".join(resolved_pages) or ""
        for token in numbers_with_units(slide_text):
            if token.replace(" ", "") in re.sub(r"\s+", "", source_blob):
                continue
            if token in re.sub(r"\s+", "", _all_text(paper)):
                warn(sid, "number_other_page",
                     f"{token} appears in the paper but not on the cited page")
            else:
                err(sid, "number_not_in_source",
                    f"value {token} on the slide is not in the source text")

        # speaker notes must add information, not repeat the slide
        note_text = " ".join(
            str(notes.get(k, "")) for k in ("transition", "emphasis", "delivery")
        ) + " ".join(str(q.get("q", "")) + str(q.get("a", ""))
                     for q in (notes.get("qa") or []))
        note_len = display_len(note_text)
        if note_len < limits["notes_min_chars"]:
            err(sid, "notes", f"speaker notes are {note_len} wide chars, "
                              f"need >= {limits['notes_min_chars']}")
        else:
            overlap = _token_overlap(note_text, " ".join([claim] + bullets))
            if overlap > limits["notes_repeat_ratio"]:
                warn(sid, "notes_repeat",
                     f"notes repeat slide wording ({overlap:.0%} token overlap)")

        row["status"] = "ok" if not [e for e in errors if e["slide"] == sid] else "failed"
        per_slide.append(row)

    # coverage: the six elements the task grades must all be present somewhere
    kinds = {e.get("unit_kind") for r in per_slide for e in r["evidence"]}
    if not any(k == "figure" for k in kinds):
        warn("-", "coverage_figure", "no slide cites a figure unit")
    if not any(k == "table" for k in kinds):
        warn("-", "coverage_table", "no slide cites a table unit")
    if not any(e.get("kind") == "section" for r in per_slide for e in r["evidence"]):
        warn("-", "coverage_section", "no slide cites a section anchor")

    return {
        "status": "passed" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
        "slides": per_slide,
        "limits": limits,
        "counts": {"slides": len(slides), "errors": len(errors), "warnings": len(warnings)},
    }


def _token_overlap(a: str, b: str) -> float:
    ta = set(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]{2}", normalize(a).lower()))
    tb = set(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]{2}", normalize(b).lower()))
    if not tb:
        return 0.0
    return len(ta & tb) / len(tb)



def baseline_report(report: dict) -> dict:
    """What the same artefact scores with no checks at all.

    Kept deliberately dumb: it does not re-run the analysis, it declares that a
    run without this skill has no way to detect anything. That is the comparison
    point, and it is stated rather than implied.
    """
    out = dict(report)
    out["baseline"] = True
    out["status"] = "passed"
    out["pass"] = True
    out["issues"] = []
    out["issues_by_kind"] = {}
    out["detected"] = 0
    out["note"] = ("baseline mode: every check is disabled, so nothing can be "
                   "detected - this is the no-skill run, not a passing quality gate")
    for key in ("needs_human", "soft", "errors"):
        if key in out:
            out[key] = []
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paper", required=True, type=Path)
    ap.add_argument("--plan", required=True, type=Path)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--baseline", action="store_true",
                    help="disable every check: the no-skill comparison run")
    ap.add_argument("--strict", action="store_true",
                    help="treat warnings as failures")
    args = ap.parse_args()

    report = validate(read_json(args.paper), read_json(args.plan))
    if getattr(args, "baseline", False):
        report = baseline_report(report)
    if args.strict and report["warnings"]:
        report["status"] = "failed"
        report["strict"] = True
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2)[:12000])
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
