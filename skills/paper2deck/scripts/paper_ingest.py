#!/usr/bin/env python3
"""Extract a citable text layer from a paper.

The output (paper.json) is the evidence base for the whole skill: every slide
claim must quote or point at something this step produced. Nothing here
summarises or interprets the paper - it only records what is literally on the
page, so a later claim can be checked against it.

Backends are tried in order of information richness and degrade honestly:

  pymupdf   text blocks + caption boxes + rendered figure crops (best)
  pdfplumber text blocks + caption boxes (no rendering)
  pypdf     text only
  pdftotext text only, page breaks preserved
  text      a .txt/.md source that already holds the paper text

Usage:
  python paper_ingest.py --input paper.pdf --out paper.json [--figdir figures]
  python paper_ingest.py --input paper.md  --out paper.json
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2p_common import normalize, sha256_file, write_json  # noqa: E402

CAPTION_RE = re.compile(
    r"^\s*(?:(fig(?:ure)?\.?)|(table)|(图)|(表))\s*([0-9]{1,3}|[IVX]{1,4})\b[.:：、]?\s*(.*)$",
    re.IGNORECASE,
)
HEADING_RE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){0,2})\.?\s+([A-Z\u4e00-\u9fff][^\n]{0,70})$")
BACK_MATTER = re.compile(r"^\s*(references|bibliography|acknowledg|参考文献|致谢|附录|appendix)\b", re.I)


def _blocks_pymupdf(path: Path):
    import fitz  # type: ignore

    doc = fitz.open(path)
    pages = []
    for pno, page in enumerate(doc, start=1):
        blocks = []
        for b in page.get_text("blocks"):
            x0, y0, x1, y1, text = b[0], b[1], b[2], b[3], b[4]
            text = (text or "").strip()
            if text:
                blocks.append({"text": text, "bbox": [round(v, 2) for v in (x0, y0, x1, y1)]})
        blocks.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))
        pages.append({"n": pno, "blocks": blocks, "size": [page.rect.width, page.rect.height]})
    return pages, "pymupdf", doc


def _blocks_pdfplumber(path: Path):
    import pdfplumber  # type: ignore

    pages = []
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            blocks = []
            for line in (page.extract_text_lines() or []):
                text = (line.get("text") or "").strip()
                if text:
                    blocks.append(
                        {
                            "text": text,
                            "bbox": [round(line["x0"], 2), round(line["top"], 2),
                                     round(line["x1"], 2), round(line["bottom"], 2)],
                        }
                    )
            pages.append({"n": pno, "blocks": blocks,
                          "size": [float(page.width), float(page.height)]})
    return pages, "pdfplumber", None


def _text_pypdf(path: Path):
    from pypdf import PdfReader  # type: ignore

    reader = PdfReader(str(path))
    return [_page_from_text(i + 1, (p.extract_text() or "")) for i, p in enumerate(reader.pages)], "pypdf"


def _text_pdftotext(path: Path):
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("pdftotext not installed")
    out = path.with_suffix(".pdftotext.txt")
    subprocess.run([exe, "-layout", str(path), str(out)], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw = out.read_text(encoding="utf-8", errors="replace")
    out.unlink(missing_ok=True)
    return [_page_from_text(i + 1, chunk) for i, chunk in enumerate(raw.split("\f")) if chunk.strip()], "pdftotext"


def _page_from_text(n: int, text: str) -> dict:
    """One block per line: keeps headings and captions individually matchable,
    which paragraph-sized blocks would defeat."""
    text = text.replace("\r\n", "\n")
    blocks = []
    for ln in text.split("\n"):
        ln = ln.strip()
        if ln:
            blocks.append({"text": ln, "bbox": None})
    return {"n": n, "blocks": blocks, "size": None}


def _text_backend(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    # strip light markdown so headings and captions match the same patterns as a PDF
    lines = []
    for ln in text.replace("\r\n", "\n").split("\n"):
        ln = re.sub(r"^\s{0,3}#{1,6}\s*", "", ln)
        ln = ln.replace("**", "").replace("__", "")
        lines.append(ln)
    return [_page_from_text(1, "\n".join(lines))], "text"


def extract_pages(path: Path):
    errors = []
    # a .md/.txt draft must never go through a PDF backend: PyMuPDF will happily
    # open it, but then nothing strips the markdown, so headings vanish and every
    # evidence id in the plan points at a unit that does not exist
    if path.suffix.lower() in {".txt", ".md", ".text"}:
        return _text_backend(path), errors
    for name, fn in (
        ("pymupdf", _blocks_pymupdf),
        ("pdfplumber", _blocks_pdfplumber),
        ("pypdf", _text_pypdf),
        ("pdftotext", _text_pdftotext),
    ):
        try:
            result = fn(path)
            # backends that keep the open document around return three values
            # (pages, backend, doc); the caller contract is two, so normalise here
            # instead of making every caller know which backend it got.
            if isinstance(result, tuple) and len(result) == 3:
                pages, backend_name, _doc = result
                return (pages, backend_name), errors
            return result, errors
        except ImportError:
            errors.append(f"{name}: not installed")
        except Exception as exc:  # pragma: no cover - backend specific
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
    if path.suffix.lower() in {".txt", ".md", ".text"}:
        return _text_backend(path), errors
    raise RuntimeError(
        "no PDF text backend available; install one of pymupdf / pdfplumber / "
        "pypdf / poppler-utils, or pass an already-extracted .txt/.md file. "
        "tried: " + "; ".join(errors or ["nothing"])
    )


def _crop_figures(doc, pages, figures, figdir: Path) -> None:
    """Render the region above each caption as the figure image."""
    if doc is None:
        return
    figdir.mkdir(parents=True, exist_ok=True)
    for fig in figures:
        page_entry = pages[fig["page"] - 1]
        blocks = page_entry["blocks"]
        cap_y = fig.get("caption_y")
        if cap_y is None:
            continue
        above = [b for b in blocks if b["bbox"] and b["bbox"][3] <= cap_y + 1]
        if not above:
            continue
        top = min(b["bbox"][1] for b in above)
        left = min(b["bbox"][0] for b in above)
        right = max(b["bbox"][2] for b in above)
        # keep a tight band: from just under the previous block to the caption
        prev_bottom = max([b["bbox"][3] for b in above if b["bbox"][3] < cap_y - 4] or [top])
        clip = (_clamp(left, 0, page_entry["size"][0]), _clamp(prev_bottom + 2, 0, cap_y),
                _clamp(right, 0, page_entry["size"][0]), _clamp(cap_y - 2, 0, cap_y))
        if clip[2] - clip[0] < 60 or clip[3] - clip[1] < 60:
            continue
        try:
            import fitz  # type: ignore
            pix = doc[fig["page"] - 1].get_pixmap(clip=fitz.Rect(*clip), dpi=200)
            out = figdir / f"{fig['id'].replace(':', '-')}.png"
            pix.save(str(out))
            fig["image"] = str(out)
        except Exception as exc:  # pragma: no cover
            fig["image_error"] = f"{type(exc).__name__}: {exc}"


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _guess_title(pages, sections, figures) -> str:
    """First substantial block that is not a heading or a caption, page 1 first."""
    skip = {s["title"] for s in sections}
    fig_blocks = {f["text"] for f in figures}
    ordered = sorted(pages, key=lambda p: p["n"])
    for page in ordered:
        for block in page["blocks"]:
            text = normalize(block["text"])
            if not (15 <= len(text) <= 240):
                continue
            if text in skip or text in fig_blocks:
                continue
            if text.endswith(("。", ".")) and len(text) > 120:
                continue
            return text
    return ""


def build(path: Path, figdir: Path | None):
    (pages_blocks, backend), errors = extract_pages(path)
    doc = None
    pages = pages_blocks

    full_text, sections, figures = [], [], []
    for page in pages:
        page_text = "\n".join(b["text"] for b in page["blocks"])
        page["text"] = page_text
        full_text.append(page_text)

        for block in page["blocks"]:
            text = normalize(block["text"])
            m = CAPTION_RE.match(text)
            if m and len(text) <= 400 and len(m.group(6) or "") >= 8:
                kind = "table" if (m.group(2) or m.group(4)) else "figure"
                number = m.group(5)
                fig_id = f"{'tab' if kind == 'table' else 'fig'}:{number}"
                if not any(f["id"] == fig_id for f in figures):
                    figures.append({
                        "id": fig_id, "kind": kind, "label": m.group(0).split(".")[0][:16].strip(),
                        "number": number, "page": page["n"], "text": text,
                        "bbox": block["bbox"],
                        "caption_y": block["bbox"][3] if block["bbox"] else None,
                    })
                continue
            h = HEADING_RE.match(text)
            if h and len(text) <= 90 and not text.endswith(("。", ".", ";", "：")):
                sections.append({"id": f"sec:{len(sections) + 1}", "number": h.group(1),
                                 "title": h.group(2).strip(), "page": page["n"],
                                 "level": h.group(1).count(".") + 1})

    if backend == "pymupdf":
        try:
            import fitz  # type: ignore
            doc = fitz.open(path)
        except Exception:
            doc = None
    if figdir and figures and doc is not None:
        _crop_figures(doc, pages, figures, figdir)

    title = _guess_title(pages, sections, figures)
    data = {
        "source": {
            "path": str(path),
            "sha256": sha256_file(path),
            "backend": backend,
            "pages": len(pages),
            "backend_errors": errors,
            "extracted_text_chars": sum(len(t) for t in full_text),
        },
        "title": title,
        "pages": [{"n": p["n"], "text": p["text"]} for p in pages],
        "sections": sections,
        "units": figures,
        "stats": {
            "has_figure_images": any(f.get("image") for f in figures),
            "sections_found": len(sections),
            "units_found": len(figures),
            "needs_manual_text": sum(len(t) for t in full_text) < 400,
        },
    }
    return data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--figdir", type=Path, default=None,
                    help="where to write rendered figure crops (pymupdf only)")
    args = ap.parse_args()

    if not args.input.exists():
        print(json.dumps({"status": "failed", "error": f"input not found: {args.input}"},
                         ensure_ascii=False))
        return 2
    try:
        data = build(args.input, args.figdir)
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
        return 3
    write_json(args.out, data)
    print(json.dumps({
        "status": "ok",
        "out": str(args.out),
        "backend": data["source"]["backend"],
        "pages": data["source"]["pages"],
        "chars": data["source"]["extracted_text_chars"],
        "units": data["stats"]["units_found"],
        "sections": data["stats"]["sections_found"],
        "figure_images": data["stats"]["has_figure_images"],
        "backend_errors": data["source"]["backend_errors"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
