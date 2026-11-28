"""Self-checks for a parse. These are the checks a reviewer would run by hand.

Every check reports a number, not a boolean guess: character coverage, order
violations, empty-row tables, equation numbering gaps. A parse that cannot pass
a check is allowed to ship, but only with the failure written into the result.
"""
from __future__ import annotations

import re

from p2s_common import compact, norm

REPLACEMENT = "\ufffd"


def _text_of_page(page) -> str:
    return "".join(norm(l.get("text") or "") for l in page.get("lines", []))


def character_coverage(pages, accounted: str, removed: list) -> dict:
    raw = "".join(_text_of_page(p) for p in pages)
    total = len(compact(raw))
    acc = len(compact(accounted))
    removed_chars = len(compact(" ".join(r["text"] for r in removed)))
    covered = min(total, acc + removed_chars)
    ratio = (covered / total) if total else 1.0
    return {"chars_in_pdf_text_layer": total, "chars_accounted": covered,
            "chars_in_furniture": removed_chars,
            "coverage_ratio": round(ratio, 4), "pass": ratio >= 0.98}


def order_violations(pages) -> dict:
    """Within one band+column, reading order must be top-to-bottom."""
    bad = []
    for page in pages:
        ordered = page.get("ordered") or []
        by_stream: dict = {}
        for line in ordered:
            by_stream.setdefault(line.get("col"), []).append(line)
        for col, lines in by_stream.items():
            for a, b in zip(lines, lines[1:]):
                if b["bbox"][1] < a["bbox"][1] - 1.5:
                    bad.append({"page": page["n"], "col": col,
                                "prev": norm(a.get("text") or "")[:40],
                                "next": norm(b.get("text") or "")[:40]})
    return {"violations": len(bad), "examples": bad[:5], "pass": not bad}


def furniture_leak(furniture: dict, paragraphs) -> dict:
    keys = furniture.get("keys", set())
    body = " ".join(compact(p.get("text", "")).lower() for p in paragraphs)
    leaks = []
    for item in furniture.get("items", []):
        if item.get("is_page_number"):
            continue
        pat = compact(item["pattern"]).lower()
        if len(pat) > 6 and pat in body:
            leaks.append(item["pattern"])
    return {"leaked": leaks, "pass": not leaks}


def table_sanity(tables) -> dict:
    problems = []
    for t in tables:
        if t["rows"] < 2 or t["cols"] < 2:
            problems.append({"table": t.get("id"), "issue": "too_small",
                             "rows": t["rows"], "cols": t["cols"]})
        for i, row in enumerate(t["cells"]):
            if all(c.get("empty") for c in row):
                problems.append({"table": t.get("id"), "issue": "empty_row", "row": i})
        widths = {len(r) for r in t["cells"]}
        if len(widths) > 1:
            problems.append({"table": t.get("id"), "issue": "ragged_rows",
                             "widths": sorted(widths)})
        chars = sum(len(c.get("text", "")) for r in t["cells"] for c in r)
        if chars == 0:
            problems.append({"table": t.get("id"), "issue": "no_text"})
    return {"problems": problems[:10], "count": len(tables), "pass": not problems}


def _iou(a, b) -> float:
    if not a or not b:
        return 0.0
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if inter <= 0:
        return 0.0
    area_a = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / (area_a + area_b - inter)


def duplicate_paragraphs(paragraphs, min_chars: int = 80) -> dict:
    """Repeated long text. Only an overlapping bbox proves double extraction;
    the same sentence printed twice on different parts of a page is legitimate
    (word lists, repeated table rows), so it is reported, not failed."""
    seen, dups, overlapping = {}, [], []
    for p in paragraphs:
        key = compact(p.get("text", ""))
        if len(key) < min_chars:
            continue
        if key in seen:
            first = seen[key]
            rec = {"first": first["id"], "again": p["id"], "chars": len(key)}
            same_page = first.get("page") == p.get("page")
            if same_page and _iou(first.get("bbox"), p.get("bbox")) > 0.3:
                overlapping.append(rec)
            dups.append(rec)
        else:
            seen[key] = p
    return {"duplicates": dups[:5], "count": len(dups),
            "overlapping": overlapping[:5],
            "pass": False if overlapping else (None if dups else True),
            "note": ("overlapping bbox means the same block was extracted twice"
                     if overlapping else
                     "repeats without bbox overlap are reported for review only" if dups else "")}


def section_sanity(sections, paragraphs) -> dict:
    issues = []
    heads = [s for s in sections if s.get("title")]
    if not heads:
        issues.append("no headings detected")
    pages = [s["page"] for s in heads if s.get("page")]
    if pages != sorted(pages):
        issues.append("heading pages are not monotonic")
    prev = 0
    for s in heads:
        lvl = s.get("level") or 1
        if lvl - prev > 1:
            issues.append(f"level jump {prev}->{lvl} at {s['canonical']}")
        prev = lvl
    body_paras = [p for p in paragraphs if p.get("kind") == "body"]
    if body_paras and not heads:
        issues.append("body text but no headings")
    return {"issues": issues, "headings": len(heads), "pass": not issues}


def text_health(pages) -> dict:
    raw = "".join(_text_of_page(p) for p in pages)
    n = max(1, len(raw))
    repl = raw.count(REPLACEMENT) / n
    ctrl = len(re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", raw)) / n
    return {"replacement_ratio": round(repl, 5), "control_ratio": round(ctrl, 5),
            "pass": repl < 0.01 and ctrl < 0.005}


def column_sanity(pages) -> dict:
    """Catch pages that were read as one column although the text is in two.

    Reading order inside a single detected column is trivially monotonic, so
    `order_violations` cannot see this failure. The evidence is in the line
    starts: two clusters of x0 separated by a wide gap mean two columns.
    """
    suspects = []
    for page in pages:
        lines = page.get("ordered") or []
        detected = len(page.get("columns") or [])
        if len(lines) < 8 or not page.get("width"):
            continue
        xs = sorted(l["bbox"][0] for l in lines)
        widest, at = 0.0, 0
        for a, b in zip(xs, xs[1:]):
            if b - a > widest:
                widest, at = b - a, a
        if widest < 0.15 * page["width"]:
            continue
        gutter = at + widest / 2
        # a real gutter is crossed by (almost) no line; a centred title, an
        # indented quote or a wide figure also leaves a gap but lines cross it
        crossing = sum(1 for l in lines
                       if l["bbox"][0] < gutter - 2 < l["bbox"][2])
        if crossing > 0.08 * len(lines):
            continue
        left = sum(1 for x in xs if x <= at)
        right = len(xs) - left
        # wide gap + both sides populated = the page really has two columns
        if left >= 0.25 * len(xs) and right >= 0.2 * len(xs) and detected < 2:
            suspects.append({"page": page["n"], "detected_columns": detected,
                             "gap": round(widest, 1),
                             "left_lines": left, "right_lines": right})
    return {"suspected_single_column_pages": suspects, "count": len(suspects),
            "pass": not suspects,
            "note": "" if not suspects else
            "lines form two x-clusters but the page was read as one column; "
            "body text from the two columns may be interleaved"}


def text_layer(pages) -> dict:
    """Pages that are pictures with a header, not text: they need OCR.

    A scanned paper still has *a* text layer (the running head and page number),
    so coverage looks perfect while the body is invisible. This check looks at
    the page itself instead of the text.
    """
    suspects = []
    for page in pages:
        pw = page.get("width") or 1
        ph = page.get("height") or 1
        covered = 0.0
        for img in page.get("images", []):
            b = img.get("bbox") if isinstance(img, dict) else img
            if not b:
                continue
            covered += max(0.0, (b[2] - b[0])) * max(0.0, (b[3] - b[1]))
        ratio = min(1.0, covered / (pw * ph))
        lines = len(page.get("lines", []))
        chars = sum(len(l.get("text") or "") for l in page.get("lines", []))
        if ratio > 0.45 and (lines < 20 or chars < 400):
            suspects.append({"page": page["n"], "image_coverage": round(ratio, 2),
                             "text_lines": lines, "text_chars": chars})
    return {"image_only_pages": suspects, "count": len(suspects),
            "pass": not suspects,
            "note": "" if not suspects else
            "these pages carry a picture instead of a text layer; the visible text is "
            "only the running head, so OCR is required before parsing"}


def geometry_available(doc) -> dict:
    return {"geometry": bool(doc.get("geometry")),
            "note": "without line coordinates columns cannot be separated; "
                    "reading order falls back to the PDF text stream",
            "pass": bool(doc.get("geometry"))}





def run_all(doc, removed, paragraphs, tables, equations, sections, furniture,
            eq_report) -> dict:
    accounted = " ".join(p.get("text", "") for p in paragraphs)
    for t in tables:
        accounted += " " + " ".join(c.get("text", "") for r in t["cells"] for c in r)
    for e in equations:
        accounted += " " + e.get("raw", "")
    for s in sections:
        accounted += " " + (s.get("title") or "")

    checks = {
        "coverage": character_coverage(doc["pages"], accounted, removed),
        "reading_order": order_violations(doc["pages"]),
        "columns": column_sanity(doc["pages"]),
        "furniture_leak": furniture_leak(furniture, paragraphs),
        "tables": table_sanity(tables),
        "duplicates": duplicate_paragraphs(paragraphs),
        "sections": section_sanity(sections, paragraphs),
        "text_health": text_health(doc["pages"]),
        "text_layer": text_layer(doc["pages"]),
        "geometry": geometry_available(doc),
        "equations": eq_report,
    }
    failed = [k for k, v in checks.items() if v.get("pass") is False]
    warned = [k for k, v in checks.items() if v.get("pass") is None]
    status = "passed" if not failed else ("partial" if len(failed) <= 2 else "failed")
    return {"status": status, "failed": failed, "warned": warned, "checks": checks}
