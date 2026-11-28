#!/usr/bin/env python3
"""Read a manuscript and cut it into addressable sentences.

Every later edit refers to a unit id, so the polish report can point at exactly
what changed. The reader handles the formats a paper actually arrives in: plain
text, markdown, LaTeX source, .docx and PDF.

Usage:
  python ingest.py --input manuscript.docx --out work
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pol_common import lint, norm, readability, split_sentences

# LaTeX commands, table rows, bullets and block quotes are not prose to polish.
# Markdown headings are kept: terminology introduced in a heading matters.
SKIP_LINE = re.compile(
    r"^\s*(\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^}]*\})*|%|[-*+]\s|\d+[.)]\s|\||>|<)+")
HEADING_PREFIX = re.compile(r"^#{1,6}\s*")


def read_docx(path: Path) -> list[dict]:
    """Paragraphs via python-docx when available, else via the XML in the zip."""
    blocks: list[dict] = []
    try:
        import docx  # type: ignore

        document = docx.Document(str(path))
        for para in document.paragraphs:
            text = norm(para.text)
            if text:
                blocks.append({"text": text, "style": (para.style.name if para.style else "")})
        return blocks
    except Exception:
        pass
    with zipfile.ZipFile(path) as zf:
        xml = zf.read("word/document.xml").decode("utf-8", "replace")
    for para in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        text = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", para, re.S))
        text = norm(re.sub(r"<[^>]+>", "", text))
        if text:
            blocks.append({"text": text, "style": ""})
    return blocks


def read_pdf(path: Path) -> list[dict]:
    import pymupdf

    blocks: list[dict] = []
    doc = pymupdf.open(str(path))
    for number, page in enumerate(doc, start=1):
        raw = page.get_text("text")
        for chunk in re.split(r"\n\s*\n", raw):
            text = norm(chunk)
            if text:
                blocks.append({"text": text, "page": number})
    doc.close()
    return blocks


def read_text(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    blocks = []
    for chunk in re.split(r"\n\s*\n", text):
        stripped = chunk.strip()
        if not stripped:
            continue
        if all(SKIP_LINE.match(line) for line in stripped.splitlines()):
            continue  # LaTeX commands, table rows, bullets: not prose to polish
        text = norm(" ".join(HEADING_PREFIX.sub("", line) for line in stripped.splitlines()))
        blocks.append({"text": text})
    return blocks


def ingest(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        blocks = read_docx(path)
    elif suffix == ".pdf":
        blocks = read_pdf(path)
    else:
        blocks = read_text(path)

    paragraphs, units = [], []
    for p_index, block in enumerate(blocks, start=1):
        text = block["text"]
        kind = "heading" if (len(text) < 90 and not text.endswith(".")) else "prose"
        pid = f"p{p_index:03d}"
        paragraphs.append({"id": pid, "kind": kind, "page": block.get("page"), "text": text})
        if kind == "heading":
            units.append({"id": f"{pid}h", "paragraph": pid, "index": 0,
                          "kind": "heading", "page": block.get("page"), "text": text,
                          "lint": lint(text), "readability": readability(text)})
            continue
        for s_index, sentence in enumerate(split_sentences(text), start=1):
            units.append({
                "id": f"{pid}s{s_index:03d}", "paragraph": pid, "index": s_index,
                "kind": "prose", "page": block.get("page"), "text": sentence,
                "lint": lint(sentence), "readability": readability(sentence),
            })

    lint_total = sum(len(u["lint"]) for u in units)
    return {
        "source": {"path": str(path), "suffix": suffix, "sha256": _sha256(path)},
        "paragraphs": paragraphs,
        "units": units,
        "stats": {
            "paragraphs": len(paragraphs),
            "units": len(units),
            "prose_units": sum(1 for u in units if u["kind"] == "prose"),
            "lint_issues": lint_total,
            "lint_by_kind": _lint_histogram(units),
            "words": sum(u["readability"]["words"] for u in units),
        },
    }


def _lint_histogram(units: list[dict]) -> dict:
    hist: dict[str, int] = {}
    for unit in units:
        for issue in unit["lint"]:
            hist[issue["kind"]] = hist.get(issue["kind"], 0) + 1
    return dict(sorted(hist.items(), key=lambda kv: -kv[1]))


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

    data = ingest(args.input)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "units.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"units": data["stats"]["units"],
                      "prose": data["stats"]["prose_units"],
                      "lint": data["stats"]["lint_issues"],
                      "by_kind": data["stats"]["lint_by_kind"],
                      "out": str(args.out / "units.json")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
