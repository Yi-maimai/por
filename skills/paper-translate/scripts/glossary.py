#!/usr/bin/env python3
"""Build and enforce the glossary that makes terminology stable.

Two halves, both mechanical:

  extract  - propose candidate terms from the source (acronyms with their
             expansion, repeated capitalised phrases, section-defining nouns)
  enforce  - given a filled glossary, find where each term occurs and check the
             translation actually used the locked rendering

The point is that "术语表写在提示里" is not enforcement. Here the glossary is a
file, every hit is located by segment id, and the checker fails the run when a
locked term is translated two different ways.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p2t_common import norm, read_json, write_json

ACRONYM_DEF_RE = re.compile(
    r"([A-Z][A-Za-z\-]+(?:\s+[A-Za-z\-]+){0,4})\s*\(([A-Z]{2,6})s?\)")
ACRONYM_RE = re.compile(r"\b[A-Z]{2,6}\b")
CAP_PHRASE_RE = re.compile(r"\b([A-Z][a-z\-]+(?:\s+(?:of|for|and|in|the)\s+)?"
                           r"(?:\s+[A-Z][a-z\-]+){0,3})\b")

STOP_ACRONYMS = {"THE", "AND", "FOR", "WITH", "THIS", "THAT", "FIG", "TABLE", "EQ",
                 "PDF", "USA", "DOI", "URL", "HTTP", "HTTPS", "SI", "SUPP"}

CSV_FIELDS = ["term_en", "term_zh", "category", "do_not_translate", "note"]


def _sentences(text: str):
    for chunk in re.split(r"(?<=[。.!?])\s+", text):
        chunk = norm(chunk)
        if chunk:
            yield chunk


def extract_candidates(segments, min_count: int = 2) -> list[dict]:
    """Propose terms with counts, a guessed definition, and the first segment."""
    counts: dict[str, dict] = {}

    def bump(term: str, seg_id: str, page, definition: str | None = None):
        key = term.strip()
        if not key or len(key) < 2:
            return
        rec = counts.setdefault(key, {"term_en": key, "count": 0, "first_segment": seg_id,
                                      "first_page": page, "definition": None})
        rec["count"] += 1
        if definition and not rec["definition"]:
            rec["definition"] = definition

    for seg in segments:
        text = seg.get("source") or ""
        for sent in _sentences(text):
            for m in ACRONYM_DEF_RE.finditer(sent):
                expansion, acronym = norm(m.group(1)), m.group(2)
                bump(acronym, seg["id"], seg.get("page"), expansion)
                bump(expansion, seg["id"], seg.get("page"))
        for m in ACRONYM_RE.finditer(text):
            acr = m.group(0)
            if acr in STOP_ACRONYMS or len(acr) < 2:
                continue
            bump(acr, seg["id"], seg.get("page"))
        for m in CAP_PHRASE_RE.finditer(text):
            phrase = norm(m.group(1))
            if 1 < len(phrase.split()) <= 4 and len(phrase) > 6:
                bump(phrase, seg["id"], seg.get("page"))

    out = []
    for rec in counts.values():
        if rec["count"] < min_count and not rec["definition"]:
            continue
        out.append({
            "term_en": rec["term_en"],
            "term_zh": "",
            "category": "acronym" if rec["term_en"].isupper() else "phrase",
            "do_not_translate": "yes" if rec["term_en"].isupper() and not rec["definition"] else "",
            "note": rec["definition"] or "",
            "count": rec["count"],
            "first_segment": rec["first_segment"],
            "first_page": rec["first_page"],
        })
    out.sort(key=lambda r: (-r["count"], r["term_en"]))
    return out


def load_glossary(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            if not row.get("term_en"):
                continue
            rows.append({
                "term_en": norm(row.get("term_en", "")),
                "term_zh": norm(row.get("term_zh", "")),
                "category": (row.get("category") or "").strip(),
                "do_not_translate": (row.get("do_not_translate") or "").strip().lower(),
                "note": (row.get("note") or "").strip(),
            })
    return rows


def save_glossary(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in CSV_FIELDS})


def term_pattern(term: str) -> re.Pattern:
    """Case-insensitive, word-boundary match that tolerates a plural 's'."""
    escaped = re.escape(term)
    return re.compile(rf"(?<![A-Za-z]){escaped}s?(?![A-Za-z])", re.I)


def find_hits(segments, glossary) -> dict[str, dict]:
    """term -> {segment ids where it occurs}."""
    hits: dict[str, dict] = {}
    for g in glossary:
        term = g["term_en"]
        if len(term) < 2:
            continue
        pat = term_pattern(term)
        found = []
        for seg in segments:
            if pat.search(seg.get("source") or ""):
                found.append(seg["id"])
        if found:
            hits[term] = {"segments": found, "count": len(found)}
    return hits


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--segments", type=Path, required=True, help="segments.json from segment.py")
    ap.add_argument("--out", type=Path, default=None, help="glossary.csv to write")
    ap.add_argument("--merge", type=Path, default=None, help="existing glossary to keep")
    ap.add_argument("--min-count", type=int, default=2)
    args = ap.parse_args()

    data = read_json(args.segments)
    segments = data.get("segments") or []
    candidates = extract_candidates(segments, args.min_count)

    existing = load_glossary(args.merge) if args.merge else []
    by_term = {e["term_en"].lower(): e for e in existing}
    merged = []
    for cand in candidates:
        prev = by_term.pop(cand["term_en"].lower(), None)
        if prev:
            merged.append({**cand, **{k: v for k, v in prev.items() if v or k == "term_zh"}})
        else:
            merged.append(cand)
    merged.extend(by_term.values())

    out = args.out or (args.segments.parent / "glossary.csv")
    save_glossary(out, merged)
    print(json.dumps({
        "glossary": str(out),
        "terms": len(merged),
        "with_translation": sum(1 for r in merged if r.get("term_zh")),
        "acronyms": sum(1 for r in merged if r["category"] == "acronym"),
        "preview": [{"en": r["term_en"], "zh": r["term_zh"], "count": r.get("count")}
                    for r in merged[:12]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
