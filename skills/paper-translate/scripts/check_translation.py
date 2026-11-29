#!/usr/bin/env python3
"""Check a translation against its source, segment by segment.

Four things a scientific translation must not lose, checked mechanically:

  段落全 - every segment has exactly one translation, none empty, none duplicated
  术语稳 - a locked glossary term appears as its locked rendering in every segment
           that uses it, and nowhere is it rendered two different ways
  关系准 - numbers, units, citation markers, figure/table numbers and negations
           survive; qualifiers ("may", "only", "except") are counted, not assumed
  可核验 - each finding names the segment, the page and the offending token

Usage:
  python check_translation.py --segments work/segments.json \
      --translation work/translation.jsonl --glossary work/glossary.csv \
      --report work/checks.json [--strict]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from glossary import load_glossary, term_pattern
from p2t_common import norm, read_json, write_json

NUMBER_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?![\w])")
UNIT_RE = re.compile(r"(?<![\w])(%|℃|°C|nm|μm|um|mm|cm|km|mL|ml|mg|kg|μg|ms|μs|min|"
                     r"eV|keV|meV|mV|kV|mA|mAh|Hz|kHz|MHz|GHz|MPa|GPa|kPa|Pa|dB|ppm|"
                     r"mol/L|wt%|at%)(?![\w])")
# bare single letters (g, s, A, M …) are units in a data table but "e.g." and
# "i.e." in running prose too, so they cost more precision than they add
CITE_SPAN_RE = re.compile(r"\[[^\]]{0,40}\]")
YEAR_RE = re.compile(r"(?:19|20)\d{2}")
# "CIFAR-10", "ResNet-50", "ImageNet-1K": the digits are part of a name, not a
# quantity. Capitalised only, so "layers-8" still counts as a quantity.
IDENT_RE = re.compile(r"[A-Z][A-Za-z\-]*-\d{1,4}[A-Za-z]?")
QUANT_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
                      r"(?:(?:st|nd|rd|th)\b|(?![\w]))")
CITE_RE = re.compile(r"\[\s*\d+(?:\s*[-,–]\s*\d+)*\s*\]")
FIGREF_RE = re.compile(r"\b(Fig(?:ure)?\.?|Table|Tab\.|Eq(?:uation)?\.?|Section)\s*"
                       r"(\d{1,3}(?:\.\d{1,2})?)", re.I)
FIGREF_ZH_RE = re.compile(r"(图|表|式|节)\s*(\d{1,3}(?:\.\d{1,2})?)")
NEG_EN_RE = re.compile(r"\b(not|no|never|none|neither|nor|without|cannot|fail(?:s|ed)?|"
                       r"un\w+|in\w{2,}?able)\b", re.I)
NEG_ZH_RE = re.compile(r"(不|无|未|非|没有|不能|无法|并非|绝不|毫无)")
MODAL_EN_RE = re.compile(r"\b(may|might|can|could|should|must|only|except|unless|"
                         r"approximately|about|up to|at most|at least)\b", re.I)
MODAL_ZH_RE = re.compile(r"(可能|也许|可以|能|应|应当|必须|须|需|仅|只|除|除非|约|近似|"
                         r"最多|至少)")
LATIN_RUN_RE = re.compile(r"[A-Za-z][A-Za-z\s\-]{25,}")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
REFERENCE_TYPES = {"reference", "formula", "toc_entry", "link", "front_matter", "figure_text"}
SKIP_INVARIANT_TYPES = {"formula"}


def load_translation(path: Path) -> dict:
    out = {}
    dupes = []
    if not path.exists():
        return {"items": out, "dupes": ["translation file missing"]}
    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            dupes.append(f"line {line_no}: not JSON")
            continue
        sid = str(rec.get("id") or "").strip()
        if not sid:
            dupes.append(f"line {line_no}: no id")
            continue
        if sid in out:
            dupes.append(f"duplicate id {sid}")
        out[sid] = rec
    return {"items": out, "dupes": dupes}


def numbers_of(text: str) -> list[str]:
    return [m.group(1).replace(",", "") for m in NUMBER_RE.finditer(text or "")]


def number_order_broken(src_nums: list[str], tgt_nums: list[str]) -> list[str]:
    """Which source numbers are out of order in the target.

    Presence alone is not enough: "152 layers, 8x deeper" translated as "8 layers,
    152x deeper" keeps both numbers and silently swaps their meanings. The target
    must contain the source numbers as an ordered subsequence (extra numbers are
    allowed, because a translation may legitimately introduce "第 1 名").
    """
    i, broken = 0, []
    for num in tgt_nums:
        if i < len(src_nums) and num == src_nums[i]:
            i += 1
        elif i < len(src_nums) and num not in src_nums[i:]:
            broken.append(num)
    if i < len(src_nums):
        broken.extend(src_nums[i:])
    return broken


def quantities_of(text: str) -> list[str]:
    """Numbers whose relative order carries meaning: not years, not citations.

    "152 layers, 8x deeper" reordered is a factual error; "the 1st place on the
    ILSVRC 2015 task" legitimately puts the year before the ordinal in Chinese,
    and a citation number is a pointer, not a quantity.
    """
    stripped = CITE_SPAN_RE.sub(" ", text or "")
    stripped = IDENT_RE.sub(" ", stripped)
    out = []
    for m in QUANT_RE.finditer(stripped):
        num = m.group(1).replace(",", "")
        if YEAR_RE.fullmatch(num):
            continue
        out.append(num)
    return out
    cjk = len(CJK_RE.findall(text or ""))
    latin = len(re.findall(r"[A-Za-z]", text or ""))
    total = cjk + latin
    return cjk / total if total else 0.0


def cjk_ratio(text: str) -> float:
    cjk = len(CJK_RE.findall(text or ""))
    latin = len(re.findall(r"[A-Za-z]", text or ""))
    total = cjk + latin
    return cjk / total if total else 0.0


def units_of(text: str) -> list[str]:
    return [m.group(1) for m in UNIT_RE.finditer(text or "")]


def check_segment(seg: dict, tr: dict, glossary) -> dict:
    src = seg.get("source") or ""
    tgt = (tr or {}).get("target") or ""
    issues = []

    def add(kind, token, note=""):
        issues.append({"kind": kind, "token": token, "note": note})

    if not tgt.strip():
        add("empty_translation", "")
        return {"issues": issues}

    is_ref = seg.get("type") in REFERENCE_TYPES
    if not is_ref:
        # numbers and units
        src_nums, tgt_nums = numbers_of(src), numbers_of(tgt)
        missing = [n for n in src_nums if n not in tgt_nums]
        if missing:
            add("number_lost", ", ".join(missing[:6]))
        src_units = units_of(src)
        tgt_units = units_of(tgt)
        lost_units = [u for u in src_units if u not in tgt_units]
        if lost_units:
            add("unit_lost", ", ".join(dict.fromkeys(lost_units)))

        # citation markers
        for m in CITE_RE.finditer(src):
            token = re.sub(r"\s+", "", m.group(0))
            if token.replace(" ", "") not in re.sub(r"\s+", "", tgt):
                add("citation_lost", token)

        # figure / table / equation references keep their number
        for m in FIGREF_RE.finditer(src):
            kind, num = m.group(1).lower(), m.group(2)
            if num not in re.findall(r"\d{1,3}(?:\.\d{1,2})?", tgt):
                add("crossref_number_lost", f"{kind} {num}")

        # negation must survive
        if NEG_EN_RE.search(src) and not NEG_ZH_RE.search(tgt):
            add("negation_lost", NEG_EN_RE.search(src).group(0))

        # qualifiers are weaker evidence: report, do not fail
        src_modal = {m.group(0).lower() for m in MODAL_EN_RE.finditer(src)}
        if src_modal and not MODAL_ZH_RE.search(tgt):
            add("qualifier_maybe_lost", ", ".join(sorted(src_modal)[:4]))

        # a body segment that is still English is untranslated
        if seg.get("type") in {"body", "abstract_heading", "heading", "title", "caption"}:
            ratio = cjk_ratio(tgt)
            if ratio < 0.2:
                add("not_translated", tgt[:40])
            elif ratio < 0.35:
                add("low_cjk_ratio", f"{ratio:.2f}")
            leftovers = [r.group(0).strip() for r in LATIN_RUN_RE.finditer(tgt)]
            if leftovers:
                add("latin_run_left", leftovers[0][:60])

        # numbers must keep their order, not just their presence
        swapped = number_order_broken(quantities_of(src), quantities_of(tgt))
        if swapped:
            add("number_order_changed", ", ".join(swapped[:6]))

        ratio = len(tgt) / max(1, len(src))
        if len(src) >= 200 and (ratio < 0.2 or ratio > 1.4):
            add("length_ratio", f"{ratio:.2f}")

        # Chinese style: ASCII punctuation next to CJK
        mixed = re.findall(r"[\u4e00-\u9fff][,;:!?]|[,;:!?][\u4e00-\u9fff]", tgt)
        if mixed:
            add("halfwidth_punctuation", mixed[0])



    # glossary: the locked rendering must be used here (reference entries stay in
    # their original language, so the glossary does not apply to them)
    if seg.get("type") not in REFERENCE_TYPES:
        for g in glossary:
            term = g["term_en"]
            zh = g.get("term_zh") or ""
            if not zh or g.get("do_not_translate") == "yes":
                continue
            if term_pattern(term).search(src) and norm(zh) not in norm(tgt):
                add("glossary_not_applied", f"{term} → {zh}")

    return {"issues": issues}


def glossary_consistency(segments, translation, glossary) -> dict:
    """Same source term rendered two ways anywhere in the document."""
    problems, applied = [], 0
    for g in glossary:
        term, zh = g["term_en"], g.get("term_zh") or ""
        if not zh or g.get("do_not_translate") == "yes":
            continue
        pat = term_pattern(term)
        hits = [s for s in segments
                if s.get("type") not in REFERENCE_TYPES and pat.search(s.get("source") or "")]
        if not hits:
            continue
        used = [s["id"] for s in hits
                if norm(zh) in norm((translation.get(s["id"]) or {}).get("target") or "")]
        applied += len(used)
        missing = [s["id"] for s in hits if s["id"] not in used]
        if missing:
            problems.append({"term": term, "expected": zh,
                             "segments_missing": missing[:8],
                             "coverage": round(len(used) / len(hits), 3)})
    return {"terms_checked": sum(1 for g in glossary if g.get("term_zh")),
            "applications": applied, "problems": problems,
            "pass": not problems}


def run(segments, translation, glossary, strict: bool) -> dict:
    items = translation["items"]
    seg_ids = [s["id"] for s in segments]
    missing = [s["id"] for s in segments if s["id"] not in items]
    unknown = [sid for sid in items if sid not in set(seg_ids)]

    per_segment = {}
    for seg in segments:
        res = check_segment(seg, items.get(seg["id"]), glossary)
        if res["issues"]:
            per_segment[seg["id"]] = {"page": seg.get("page"), "type": seg.get("type"),
                                      "issues": res["issues"]}

    by_kind: dict[str, int] = {}
    for rec in per_segment.values():
        for issue in rec["issues"]:
            by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1

    hard_kinds = {"empty_translation", "number_lost", "citation_lost", "negation_lost",
                  "glossary_not_applied", "not_translated", "crossref_number_lost",
                  "number_order_changed"}
    hard = sum(v for k, v in by_kind.items() if k in hard_kinds)

    consistency = glossary_consistency(segments, items, glossary)
    coverage = {
        "segments": len(segments),
        "translated": len(segments) - len(missing),
        "missing": missing[:20],
        "unknown_ids": unknown[:10],
        "coverage_ratio": round((len(segments) - len(missing)) / max(1, len(segments)), 4),
        "pass": not missing and not unknown,
    }

    status = "passed"
    if not coverage["pass"] or hard:
        status = "failed"
    elif by_kind or not consistency["pass"]:
        status = "partial"
    if strict and (by_kind or not consistency["pass"]):
        status = "failed"

    return {
        "status": status,
        "coverage": coverage,
        "glossary": consistency,
        "issues_by_kind": by_kind,
        "segments_with_issues": per_segment,
        "needs_human": [{"segment": sid, **rec} for sid, rec in list(per_segment.items())[:25]],
        "pass": status == "passed",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--segments", type=Path, required=True)
    ap.add_argument("--translation", type=Path, required=True)
    ap.add_argument("--glossary", type=Path, default=None)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    data = read_json(args.segments)
    segments = data.get("segments") or []
    translation = load_translation(args.translation)
    glossary = load_glossary(args.glossary) if args.glossary else []

    report = run(segments, translation, glossary, args.strict)
    if translation["dupes"]:
        report["translation_file_errors"] = translation["dupes"][:10]
        report["status"] = "failed"
    if args.report:
        write_json(args.report, report)
    print(json.dumps({k: report[k] for k in ("status", "coverage", "issues_by_kind")
                      if k in report}, ensure_ascii=False, indent=2)[:3000])
    print(json.dumps({"glossary_pass": report["glossary"]["pass"],
                      "terms_checked": report["glossary"]["terms_checked"]},
                     ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
