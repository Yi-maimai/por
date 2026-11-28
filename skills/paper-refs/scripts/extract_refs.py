#!/usr/bin/env python3
"""Split a manuscript into its citations, its reference list, and the link between them.

The reference section is found by heading, and each entry is parsed into fields
with the evidence for each field recorded. In-text citations are located with the
sentence they sit in, because "does this citation support that claim?" is a
sentence-level question.

Usage:
  python extract_refs.py --input manuscript.md --out work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from refs_common import (find_citations, norm, parse_reference, similarity)

REF_HEADING = re.compile(r"^\s*(?:\d+\.?\s*)?(references|reference list|bibliography|"
                         r"works cited|参考文献)\s*$", re.I)
ENTRY_START = re.compile(r"^\s*(?:\[(\d+)\]|(\d+)\.)\s*")


def _light(text: str) -> str:
    """Collapse spaces but keep line breaks: reference lists are line-oriented and
    flattening them into one string loses every entry boundary."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def read_manuscript(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pymupdf

        doc = pymupdf.open(str(path))
        text = "\n\n".join(page.get_text("text") for page in doc)
        doc.close()
        return [_light(chunk) for chunk in re.split(r"\n\s*\n", text) if chunk.strip()]
    if suffix == ".docx":
        try:
            import docx  # type: ignore

            return [_light(p.text) for p in docx.Document(str(path)).paragraphs if p.text.strip()]
        except Exception:
            pass
    raw = path.read_text(encoding="utf-8", errors="replace")
    return [_light(chunk) for chunk in re.split(r"\n\s*\n", raw) if chunk.strip()]


def split_reference_section(blocks: list[str]) -> tuple[list[str], list[str], int | None]:
    body: list[str] = []
    refs: list[str] = []
    in_refs = False
    heading_at = None
    for index, block in enumerate(blocks):
        # markdown headings arrive with their '#': strip it before matching
        line = re.sub(r"^#{1,6}\s*", "", block.strip()).strip()
        if not in_refs and REF_HEADING.match(line):
            in_refs = True
            heading_at = index
            continue
        if in_refs:
            # entries can be separated by blank lines or by a leading [n]/n.
            for piece in re.split(r"\n(?=\s*(?:\[\d+\]|\d+\.\s))", line):
                if piece.strip():
                    refs.append(piece.strip())
        else:
            body.append(re.sub(r"\s*\n\s*", " ", line))
    return body, refs, heading_at


def split_entries(refs: list[str]) -> list[dict]:
    """One reference per entry, with the raw numbering it arrived with."""
    entries: list[dict] = []
    for chunk in refs:
        for line in re.split(r"\n+", chunk):
            line = line.strip()
            if not line:
                continue
            starts = list(ENTRY_START.finditer(line))
            if not starts:
                if entries and len(line) > 40:
                    # a wrapped continuation of the previous entry
                    entries[-1]["raw"] += " " + line
                elif len(line) > 40:
                    entries.append({"raw": line, "declared_index": None})
                continue
            for i, match in enumerate(starts):
                end = starts[i + 1].start() if i + 1 < len(starts) else len(line)
                text = line[match.start():end].strip()
                declared = int(match.group(1) or match.group(2))
                entries.append({"raw": text, "declared_index": declared})
    return entries


def build(input_path: Path) -> dict:
    blocks = read_manuscript(input_path)
    body, ref_blocks, heading_at = split_reference_section(blocks)
    raw_entries = split_entries(ref_blocks)

    entries = []
    for position, raw_entry in enumerate(raw_entries, start=1):
        parsed = parse_reference(raw_entry["raw"])
        entries.append({
            "position": position,
            "declared_index": raw_entry.get("declared_index"),
            "raw": raw_entry["raw"],
            **parsed,
        })

    sentences = []
    in_text: list[dict] = []
    for s_index, paragraph in enumerate(body, start=1):
        for piece_index, sentence in enumerate(re.split(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])", paragraph), start=1):
            sentence = sentence.strip()
            if not sentence:
                continue
            unit_id = f"b{s_index:03d}s{piece_index:03d}"
            citations = find_citations(sentence)
            sentences.append({"id": unit_id, "text": sentence, "citations": citations})
            for citation in citations:
                in_text.append({"sentence": unit_id, **citation})

    numeric = sorted({n for c in in_text if c["form"] in {"numeric", "superscript"}
                      for n in c.get("numbers") or []})
    author_years = [f"{c['author']} ({c['year']})" for c in in_text if c["form"] == "author-year"]

    return {
        "source": {"path": str(input_path), "suffix": input_path.suffix.lower(),
                   "sha256": _sha256(input_path)},
        "structure": {"reference_heading_block": heading_at,
                      "body_paragraphs": len(body), "reference_blocks": len(ref_blocks)},
        "sentences": sentences,
        "in_text": in_text,
        "summary": {"sentences_with_citations": sum(1 for s in sentences if s["citations"]),
                    "citations": len(in_text),
                    "numeric_numbers": numeric,
                    "author_year": author_years,
                    "entries": len(entries)},
        "entries": entries,
    }


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("/app/work"))
    args = ap.parse_args()

    data = build(args.input)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "refs.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    print(json.dumps({"citations": data["summary"]["citations"],
                      "entries": data["summary"]["entries"],
                      "numbers": len(data["summary"]["numeric_numbers"]),
                      "out": str(args.out / "refs.json")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
