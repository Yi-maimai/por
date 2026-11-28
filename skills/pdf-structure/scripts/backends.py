"""PDF backends. Each returns the same page/line/span structure, or refuses.

Order of preference is by how much geometry survives:

  pymupdf      spans + sizes + vector rules + images (best)
  pdfplumber   chars + lines + rects
  pdfminer     chars with size (pure Python, common in scientific images)
  pdftotext    -bbox-layout XHTML: word boxes, no fonts (poppler)
  pypdf        text only  -> geometry=False, columns cannot be recovered
  pdftotext    text only  -> geometry=False

A backend that is missing raises BackendUnavailable; the registry records which
ones were tried and why they failed, so the result can state the truth instead
of pretending the parse used a layout engine.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from p2s_common import bbox_of, norm


class BackendUnavailable(RuntimeError):
    pass


def _line(bbox, spans) -> dict:
    text = norm("".join(s["text"] for s in spans))
    return {"bbox": [round(float(v), 2) for v in bbox], "spans": spans, "text": text,
            "size": max([s.get("size") or 0 for s in spans] or [0])}


# --------------------------------------------------------------------------- #
def pymupdf_backend(path: Path) -> dict:
    try:
        import pymupdf as fitz  # PyMuPDF >= 1.24
    except ImportError:
        try:
            import fitz  # older PyMuPDF; the name is deprecated but functional
        except ImportError as exc:
            raise BackendUnavailable("pymupdf not installed") from exc

    doc = fitz.open(str(path))
    pages = []
    for pno, page in enumerate(doc, start=1):
        lines = []
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                spans = []
                for s in line.get("spans", []):
                    if not s.get("text"):
                        continue
                    flags = s.get("flags", 0)
                    spans.append({"text": s["text"], "bbox": [round(v, 2) for v in s["bbox"]],
                                  "size": round(s.get("size", 0), 2),
                                  "font": s.get("font", ""),
                                  "bold": bool(flags & 16) or "bold" in s.get("font", "").lower(),
                                  "italic": bool(flags & 2) or "italic" in s.get("font", "").lower()})
                if spans:
                    lines.append(_line(bbox_of(spans), spans))
        rules = []
        try:
            for d in page.get_drawings():
                r = d.get("rect")
                if r:
                    rules.append({"bbox": [round(r.x0, 2), round(r.y0, 2),
                                           round(r.x1, 2), round(r.y1, 2)]})
        except Exception:
            pass
        images = []
        for img in page.get_images(full=True):
            try:
                for r in page.get_image_rects(img[0]):
                    images.append({"bbox": [round(r.x0, 2), round(r.y0, 2),
                                            round(r.x1, 2), round(r.y1, 2)]})
            except Exception:
                pass
        pages.append({"n": pno, "width": round(page.rect.width, 2),
                      "height": round(page.rect.height, 2),
                      "lines": lines, "rules": rules, "images": images})
    doc.close()
    return {"pages": pages, "geometry": True, "fonts": True, "rules": True}


# --------------------------------------------------------------------------- #
def pdfplumber_backend(path: Path) -> dict:
    try:
        import pdfplumber  # type: ignore
    except ImportError as exc:
        raise BackendUnavailable("pdfplumber not installed") from exc

    pages = []
    with pdfplumber.open(str(path)) as pdf:
        for pno, page in enumerate(pdf.pages, start=1):
            lines = []
            by_key: dict = {}
            for ch in page.chars:
                key = (round(ch["top"], 1), round(ch["size"], 1))
                by_key.setdefault(key, []).append(ch)
            for (top, size), chars in sorted(by_key.items()):
                chars.sort(key=lambda c: c["x0"])
                text = "".join(c.get("text", "") for c in chars)
                if not text.strip():
                    continue
                b = [min(c["x0"] for c in chars), top,
                     max(c["x1"] for c in chars), max(c["bottom"] for c in chars)]
                lines.append(_line(b, [{"text": text, "bbox": [float(v) for v in b],
                                        "size": float(size), "font": "", "bold": False,
                                        "italic": False}]))
            rules = []
            for obj in list(page.lines) + list(page.rects):
                if obj.get("x0") is None:
                    continue
                rules.append({"bbox": [round(obj["x0"], 2), round(obj["top"], 2),
                                       round(obj["x1"], 2), round(obj["bottom"], 2)]})
            pages.append({"n": pno, "width": round(float(page.width), 2),
                          "height": round(float(page.height), 2),
                          "lines": lines, "rules": rules,
                          "images": [{"bbox": [round(i["x0"], 2), round(i["top"], 2),
                                               round(i["x1"], 2), round(i["bottom"], 2)]}
                                     for i in page.images if i.get("x0") is not None]})
    return {"pages": pages, "geometry": True, "fonts": False, "rules": True}


# --------------------------------------------------------------------------- #
def pdfminer_backend(path: Path) -> dict:
    try:
        from pdfminer.high_level import extract_pages  # type: ignore
        from pdfminer.layout import LTChar, LTCurve, LTFigure, LTLine, LTTextLine  # type: ignore
    except ImportError as exc:
        raise BackendUnavailable("pdfminer.six not installed") from exc

    pages = []
    for pno, layout in enumerate(extract_pages(str(path)), start=1):
        lines, rules, images = [], [], []

        def walk(obj, depth=0):
            if depth > 6:
                return
            if isinstance(obj, LTTextLine):
                spans, text = [], ""
                for ch in obj:
                    if not isinstance(ch, LTChar):
                        continue
                    text += ch.get_text()
                if text.strip():
                    try:
                        size = max(ch.size for ch in obj if isinstance(ch, LTChar))
                        font = next((ch.fontname for ch in obj if isinstance(ch, LTChar)), "")
                    except ValueError:
                        size, font = 0.0, ""
                    spans.append({"text": text, "bbox": [round(v, 2) for v in obj.bbox],
                                  "size": round(size, 2), "font": font or "",
                                  "bold": "Bold" in (font or ""),
                                  "italic": "Italic" in (font or "")})
                    lines.append(_line(obj.bbox, spans))
                return
            if isinstance(obj, (LTLine, LTCurve)):
                rules.append({"bbox": [round(v, 2) for v in obj.bbox]})
                return
            if isinstance(obj, LTFigure):
                images.append({"bbox": [round(v, 2) for v in obj.bbox]})
            for child in getattr(obj, "_objs", []) or []:
                walk(child, depth + 1)

        walk(layout)
        pages.append({"n": pno,
                      "width": round(float(getattr(layout, "width", 0)), 2),
                      "height": round(float(getattr(layout, "height", 0)), 2),
                      "lines": lines, "rules": rules, "images": images})
    return {"pages": pages, "geometry": True, "fonts": True, "rules": True}


# --------------------------------------------------------------------------- #
def pdftotext_bbox_backend(path: Path) -> dict:
    exe = shutil.which("pdftotext")
    if not exe:
        raise BackendUnavailable("pdftotext not installed")
    proc = subprocess.run([exe, "-bbox-layout", "-enc", "UTF-8", str(path), "-"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or "<page" not in (proc.stdout or ""):
        raise BackendUnavailable("pdftotext -bbox-layout produced no pages")
    pages = []
    root = ET.fromstring(proc.stdout.encode("utf-8"))
    ns = {"x": "http://www.w3.org/1999/xhtml"}
    for pno, page in enumerate(root.iter("{http://www.w3.org/1999/xhtml}page"), start=1):
        w = float(page.get("width") or 0)
        h = float(page.get("height") or 0)
        words = []
        for word in page.iter("{http://www.w3.org/1999/xhtml}word"):
            text = (word.text or "").strip()
            if not text:
                continue
            words.append({"text": text,
                          "bbox": [float(word.get("xMin")), float(word.get("yMin")),
                                   float(word.get("xMax")), float(word.get("yMax"))]})
        lines = _group_words(words)
        pages.append({"n": pno, "width": round(w, 2), "height": round(h, 2),
                      "lines": lines, "rules": [], "images": []})
    return {"pages": pages, "geometry": True, "fonts": False, "rules": False}


def _group_words(words) -> list[dict]:
    if not words:
        return []
    words = sorted(words, key=lambda x: (round((x["bbox"][1] + x["bbox"][3]) / 2, 1), x["bbox"][0]))
    rows: list[list[dict]] = []
    for word in words:
        cy = (word["bbox"][1] + word["bbox"][3]) / 2
        placed = False
        for row in rows:
            ref = (row[-1]["bbox"][1] + row[-1]["bbox"][3]) / 2
            tol = 0.6 * max(1.0, word["bbox"][3] - word["bbox"][1])
            if abs(cy - ref) <= tol:
                row.append(word)
                placed = True
                break
        if not placed:
            rows.append([word])
    lines = []
    for row in rows:
        row.sort(key=lambda x: x["bbox"][0])
        parts, cur = [], [row[0]]
        for prev, w in zip(row, row[1:]):
            gap = w["bbox"][0] - prev["bbox"][2]
            if gap > 2.2 * max(1.0, w["bbox"][3] - w["bbox"][1]):
                parts.append(cur)
                cur = [w]
            else:
                cur.append(w)
        parts.append(cur)
        for group in parts:
            b = bbox_of(group)
            spans = [{"text": " ".join(w["text"] for w in group),
                      "bbox": [round(v, 2) for v in b],
                      "size": round(max(1.0, b[3] - b[1]), 2), "font": "",
                      "bold": False, "italic": False}]
            lines.append(_line(b, spans))
    return lines


# --------------------------------------------------------------------------- #
def text_only_backend(path: Path) -> dict:
    """Last resort: text with no coordinates. Columns cannot be recovered."""
    pages = []
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(path))
        for pno, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(_pages_from_text(pno, text))
        return {"pages": pages, "geometry": False, "fonts": False, "rules": False}
    except ImportError:
        pass
    # the sandbox advertises a text-extraction tool; accept it under any of the
    # names the platform uses instead of insisting on poppler's binary
    candidates = ["pdftotext", "pdf-text-tool", "pdftext", "pdftotext-tool",
                  "pdf_to_text", "pdftexttool"]
    exe = next((found for found in (shutil.which(c) for c in candidates) if found), None)
    if not exe:
        raise BackendUnavailable(
            "no pypdf and no text-extraction tool (looked for: " + ", ".join(candidates) + ")")
    is_poppler = "pdftotext" in Path(exe).name.lower()
    cmd = ([exe, "-layout", "-enc", "UTF-8", str(path), "-"] if is_poppler
           else [exe, str(path)])
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0 and not is_poppler:
        alt = subprocess.run([exe, "--output", "-", str(path)], capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
        if alt.returncode == 0 and (alt.stdout or "").strip():
            proc = alt
    if proc.returncode != 0:
        raise BackendUnavailable(f"pdftotext failed: {(proc.stderr or '')[:120]}")
    for pno, chunk in enumerate((proc.stdout or "").split("\f"), start=1):
        if chunk.strip():
            pages.append(_pages_from_text(pno, chunk))
    return {"pages": pages, "geometry": False, "fonts": False, "rules": False}


def _pages_from_text(n: int, text: str) -> dict:
    lines = []
    for raw in text.split("\n"):
        if not raw.strip():
            continue
        lines.append({"bbox": [0.0, 0.0, 0.0, 0.0], "text": norm(raw),
                      "size": 0.0, "spans": [{"text": raw, "bbox": [0, 0, 0, 0],
                                              "size": 0.0, "font": "", "bold": False,
                                              "italic": False}]})
    return {"n": n, "width": 595.0, "height": 842.0, "lines": lines,
            "rules": [], "images": []}


# --------------------------------------------------------------------------- #
BACKENDS = [
    ("pymupdf", pymupdf_backend),
    ("pdfplumber", pdfplumber_backend),
    ("pdfminer", pdfminer_backend),
    ("pdftotext-bbox", pdftotext_bbox_backend),
    ("text-only", text_only_backend),
]


def extract(path: Path, prefer: str | None = None) -> tuple[dict, list[dict], str]:
    """Try backends in order; return (doc, attempts, backend_name)."""
    attempts = []
    order = list(BACKENDS)
    if prefer:
        order.sort(key=lambda kv: 0 if kv[0] == prefer else 1)
    for name, fn in order:
        try:
            result = fn(path)
        except BackendUnavailable as exc:
            attempts.append({"backend": name, "status": "unavailable", "reason": str(exc)})
            continue
        except Exception as exc:  # corrupt / encrypted / unsupported
            attempts.append({"backend": name, "status": "failed",
                             "reason": f"{type(exc).__name__}: {exc}"})
            continue
        total = sum(len(p["lines"]) for p in result["pages"])
        if total == 0:
            attempts.append({"backend": name, "status": "empty",
                             "reason": "no text lines extracted (scanned or image-only?)"})
            continue
        attempts.append({"backend": name, "status": "used",
                         "lines": total, "pages": len(result["pages"]),
                         "geometry": result["geometry"]})
        result["attempts"] = attempts
        return result, attempts, name
    return ({"pages": [], "geometry": False, "attempts": attempts}, attempts, "none")


def looks_encrypted(path: Path) -> bool:
    exe = shutil.which("qpdf")
    if not exe:
        return False
    try:
        proc = subprocess.run([exe, "--requires-password", str(path)],
                              capture_output=True, text=True)
        return proc.returncode == 0
    except Exception:
        return False
