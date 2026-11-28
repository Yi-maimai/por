"""Pure layout engine: page furniture, column detection, reading order, paragraphs.

Nothing here touches a PDF library. The input is a list of page dicts whose
lines carry text spans and bboxes; the output is ordered, de-columned,
paragraph-grouped text with provenance. That split is what makes the hard part
(multi-column order) testable without a PDF toolchain.
"""
from __future__ import annotations

import re
from statistics import median
from p2n_common import (bbox_of, center_y, height, is_bold, norm, span_size,
                        text_of, width, x_overlap)

PAGE_NUM_RE = re.compile(r"^[\s\-–—·]*(page\s*)?(\d{1,4}|[ivxlc]{1,7})(\s*/\s*\d{1,4})?[\s\-–—·]*$",
                         re.I)
SENTENCE_END = re.compile(r"[。．.!?！？:：;；]\s*$")
CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
STRUCT_START = re.compile(
    r"^(?:\d{1,2}(?:\.\d{1,3}){0,2}\.?\s+\S"
    r"|(?:abstract|introduction|related work|background|methods?|results?|discussion"
    r"|conclusions?|references|acknowledg\w*|appendix)\b"
    r"|(?:摘要|引言|前言|方法|结果|讨论|结论|参考文献|致谢|附录))", re.I)
CAPTION_START = re.compile(r"^(?:figure|fig\.?|table|图\s*\d|表\s*\d|scheme)\s*[0-9IVX]+",
                           re.I)


def is_caption_line(text: str) -> bool:
    return bool(CAPTION_START.match(text.strip()))


def _structural_start(text: str) -> bool:
    """A line that begins a section: numbering or a conventional heading word."""
    return len(text) <= 90 and bool(STRUCT_START.match(text))


# --------------------------------------------------------------------------- #
# 1. page furniture (headers, footers, page numbers)
# --------------------------------------------------------------------------- #
def _band(pages) -> tuple[float, float]:
    """Absolute y limits for the header and footer bands, from page height."""
    heights = [p["height"] for p in pages if p.get("height")]
    h = median(heights) if heights else 842.0
    return h * 0.075, h * 0.925


def furniture_key(text: str) -> str:
    """Digits collapsed so 'Page 3' and 'Page 4' compare equal."""
    t = norm(text).lower()
    t = re.sub(r"\d+", "#", t)
    return t.strip()


def detect_furniture(pages) -> dict:
    """Find text that repeats in the header/footer band across pages."""
    header_y, footer_y = _band(pages)
    counts: dict[str, dict] = {}
    for page in pages:
        seen = set()
        for line in page.get("lines", []):
            b = line.get("bbox")
            text = norm(text_of(line))
            if not b or not text:
                continue
            in_header = b[3] <= header_y + 2
            in_footer = b[1] >= footer_y - 2
            if not (in_header or in_footer):
                continue
            k = ("H:" if in_header else "F:") + furniture_key(text)
            if k in seen:
                continue
            seen.add(k)
            rec = counts.setdefault(k, {"kind": k[0], "pattern": text, "pages": [],
                                        "y": [], "is_page_number": bool(PAGE_NUM_RE.match(text))})
            rec["pages"].append(page["n"])
            rec["y"].append(round(b[3] if in_header else b[1], 1))

    total = max(1, len(pages))
    furniture = []
    for rec in counts.values():
        n = len(rec["pages"])
        # a page number is always furniture; other text needs repetition
        if rec["is_page_number"] or (n >= 3 and n >= 0.5 * total):
            furniture.append({
                "kind": "header" if rec["kind"] == "H" else "footer",
                "pattern": rec["pattern"],
                "pages": sorted(rec["pages"]),
                "count": n,
                "is_page_number": rec["is_page_number"],
                "y": round(median(rec["y"]), 1),
            })
    furniture.sort(key=lambda f: (f["kind"], -f["count"]))
    return {"header_y": round(header_y, 1), "footer_y": round(footer_y, 1),
            "items": furniture,
            "keys": {("H:" if f["kind"] == "header" else "F:") + furniture_key(f["pattern"])
                     for f in furniture}}


def strip_furniture(pages, furniture: dict) -> dict:
    """Remove header/footer lines, keeping a record of what was dropped."""
    header_y, footer_y = furniture["header_y"], furniture["footer_y"]
    removed = []
    for page in pages:
        keep = []
        for line in page.get("lines", []):
            b = line.get("bbox")
            text = norm(text_of(line))
            if not b:
                keep.append(line)
                continue
            in_header = b[3] <= header_y + 2
            in_footer = b[1] >= footer_y - 2
            k = ("H:" if in_header else "F:") + furniture_key(text) if (in_header or in_footer) else ""
            if k and k in furniture["keys"]:
                removed.append({"page": page["n"], "text": text,
                                "bbox": [round(v, 1) for v in b],
                                "kind": "header" if in_header else "footer"})
            else:
                keep.append(line)
        page["body_lines"] = keep
    return {"removed": removed, "count": len(removed)}


# --------------------------------------------------------------------------- #
# 2. columns
# --------------------------------------------------------------------------- #
ANNOTATION_NUMBER_RE = re.compile(r"^\s*\d{1,3}(?:\.\d{1,3}){0,3}\s*$")


def detect_columns(lines, page_width: float, step: float = 2.0) -> list[list[float]]:
    """Column x-ranges from the horizontal coverage of narrow lines.

    A column is a densely covered x-interval; the gutter is a wide uncovered
    interval in the middle of the text block. Full-width lines are ignored so a
    two-column page with a spanning title still yields two columns. A narrow
    column of bare numbers (a hanging-indent reference list) is annotations, not
    a column, so it is left out of the histogram that decides the split.
    """
    if not lines:
        return [[0.0, page_width]]
    narrow = [l for l in lines
              if width(l["bbox"]) < 0.62 * page_width
              and not ANNOTATION_NUMBER_RE.match(text_of(l))]
    pool = narrow if len(narrow) >= max(4, 0.4 * len(lines)) else lines

    lo = min(l["bbox"][0] for l in pool)
    hi = max(l["bbox"][2] for l in pool)
    if hi - lo <= step:
        return [[lo, hi]]

    bins = int((hi - lo) / step) + 1
    occ = [0] * bins
    for l in pool:
        a = max(0, int((l["bbox"][0] - lo) / step))
        b = min(bins - 1, int((l["bbox"][2] - lo) / step))
        for i in range(a, b + 1):
            occ[i] += 1

    min_gap = max(9.0, 0.018 * page_width)
    gaps, run_start = [], None
    for i, v in enumerate(occ):
        if v == 0 and run_start is None:
            run_start = i
        elif v != 0 and run_start is not None:
            if (i - run_start) * step >= min_gap:
                gaps.append(lo + (run_start + i) / 2 * step)
            run_start = None
    if run_start is not None and (bins - run_start) * step >= min_gap:
        gaps.append(lo + (run_start + bins) / 2 * step)

    if not gaps:
        # No empty gutter: a two-column page can still show a low-density valley
        # between the columns when a long word leaves no blank band. A valley is
        # only a gutter if almost no line actually crosses it.
        mid_lo, mid_hi = int(bins * 0.28), int(bins * 0.72)
        seg = occ[mid_lo:mid_hi]
        if len(seg) >= 6:
            valley = min(seg)
            pos = mid_lo + seg.index(valley)
            left = sum(occ[:pos]) / max(1, pos)
            right = sum(occ[pos:]) / max(1, bins - pos)
            x_valley = lo + pos * step
            crossing = sum(1 for l in pool
                           if l["bbox"][0] < x_valley - 2 < l["bbox"][2])
            if (valley <= 0.3 * max(1.0, min(left, right)) and min(left, right) > 0
                    and crossing <= 0.08 * len(pool)):
                gaps = [x_valley]

    edges = [lo - 1] + gaps + [hi + 1]
    cols = [[edges[i], edges[i + 1]] for i in range(len(edges) - 1)]
    # drop slivers that hold almost no lines
    out = []
    for c in cols:
        n = sum(1 for l in pool if x_overlap(l["bbox"], [c[0], 0, c[1], 0]) > 0)
        if n >= max(2, 0.03 * len(pool)):
            out.append([round(c[0], 1), round(c[1], 1)])
    if len(out) < 2 and len(gaps) == 1:
        return [[round(edges[0] + 1, 1), round(gaps[0], 1)],
                [round(gaps[0], 1), round(edges[-1] - 1, 1)]]
    return out or [[lo, hi]]


def assign_columns(lines, cols) -> None:
    """Tag every line with col index (-1 = spans columns) in place.

    A line that sits left of every column - the entry number of a hanging-indent
    reference - is attached to the column it annotates, so it sorts with its own
    entry instead of drifting to the page edge.
    """
    for line in lines:
        b = line["bbox"]
        overlaps = [x_overlap(b, [c[0], 0, c[1], 0]) for c in cols]
        w = max(1.0, width(b))
        hit = [i for i, o in enumerate(overlaps) if o / w > 0.15]
        if len(hit) > 1:
            line["col"] = -1
        elif hit:
            line["col"] = hit[0]
        elif b[2] <= cols[0][0] + 2:
            line["col"] = 0
            line["annotation"] = True
        else:
            line["col"] = min(range(len(cols)),
                              key=lambda i: abs(b[0] - cols[i][0]))


# --------------------------------------------------------------------------- #
# 3. reading order
# --------------------------------------------------------------------------- #
def order_page(lines, cols) -> list[dict]:
    """Reading order: bands between spanning lines, columns inside a band."""
    if not lines:
        return []
    assign_columns(lines, cols)
    spanning = sorted([l for l in lines if l["col"] == -1], key=lambda l: l["bbox"][1])
    boundaries = [center_y(l["bbox"]) for l in spanning]
    bands: list[list[dict]] = [[] for _ in range(len(boundaries) + 1)]
    for line in lines:
        if line["col"] == -1:
            continue
        idx = sum(1 for b in boundaries if b < center_y(line["bbox"]))
        bands[idx].append(line)

    ordered: list[dict] = []
    for i, band in enumerate(bands):
        band.sort(key=lambda l: (l["col"], l["bbox"][1], l["bbox"][0]))
        ordered.extend(band)
        if i < len(spanning):
            ordered.append(spanning[i])
    for rank, line in enumerate(ordered):
        line["order"] = rank
    return ordered


# --------------------------------------------------------------------------- #
# 4. paragraphs
# --------------------------------------------------------------------------- #
def _join(left: str, right: str) -> str:
    if not left:
        return right
    if not right:
        return left
    if left.endswith("-") and len(left) > 1 and left[-2].isalpha():
        return left[:-1] + right            # de-hyphenate a broken word
    if CJK_RE.match(left[-1]) and CJK_RE.match(right[0]):
        return left + right                 # CJK needs no separator
    return left + " " + right


def group_paragraphs(ordered: list[dict], body_size: float) -> list[dict]:
    """Merge lines into paragraphs, recording why a break happened."""
    paragraphs: list[dict] = []
    cur = None
    for line in ordered:
        text = norm(text_of(line))
        if not text:
            continue
        b = line["bbox"]
        size = span_size(line) or body_size
        prev_line = cur["lines"][-1] if cur and cur["lines"] else None

        new_para, reason = False, ""
        if prev_line is None:
            new_para, reason = True, "start"
        else:
            pb = prev_line["bbox"]
            gap = b[1] - pb[3]
            lh = max(1.0, min(height(pb), height(b)))
            if line.get("col", 0) != prev_line.get("col", 0) and line.get("col", 0) != -1 and prev_line.get("col", 0) != -1:
                new_para, reason = True, "column_change"
            elif is_caption_line(text):
                new_para, reason = True, "caption_boundary"
            elif _structural_start(text):
                new_para, reason = True, "heading_boundary"
            elif is_bold(line) != is_bold(prev_line):
                new_para, reason = True, "weight_change"
            elif gap > 0.9 * lh:
                new_para, reason = True, "vertical_gap"
            elif abs(size - (span_size(prev_line) or body_size)) > 1.2:
                new_para, reason = True, "font_change"
            elif (b[0] - pb[0]) > max(8.0, 0.6 * size) and SENTENCE_END.search(text_of(prev_line)):
                new_para, reason = True, "indent_after_sentence"
            elif SENTENCE_END.search(text_of(prev_line)) and gap > 0.35 * lh:
                new_para, reason = True, "sentence_end"

        if new_para:
            continues = False
            if cur and reason in {"column_change", "vertical_gap"}:
                prev_text = text_of(prev_line) if prev_line else ""
                continues = bool(prev_text) and not SENTENCE_END.search(prev_text)
            cur = {
                "id": f"p{len(paragraphs) + 1:04d}",
                "lines": [],
                "text_parts": [],
                "page": line.get("page"),
                "col": line.get("col", 0),
                "bbox": list(b),
                "continues_from_prev": continues,
                "break_reason": reason,
                "size": round(size, 1),
            }
            paragraphs.append(cur)
        cur["lines"].append(line)
        cur["text_parts"].append(text_of(line))
        cur["bbox"] = bbox_of([{"bbox": cur["bbox"]}, {"bbox": b}])
        cur["pages"] = sorted({ln.get("page") for ln in cur["lines"] if ln.get("page")})

    for para in paragraphs:
        joined = ""
        for part in para["text_parts"]:
            joined = _join(joined, norm(part))
        para["text"] = joined
        para["n_lines"] = len(para["lines"])
        para["bold"] = sum(1 for ln in para["lines"] if is_bold(ln)) * 2 >= para["n_lines"]
        para["bbox"] = [round(v, 1) for v in para["bbox"]]
        del para["text_parts"]
        for ln in para["lines"]:
            ln.pop("spans", None)
    return paragraphs


def merge_cross_page(paragraphs: list[dict]) -> list[dict]:
    """Join a paragraph cut by a page break with the one that continues it.

    Only body paragraphs are merged, and only when the earlier one does not end
    a sentence while the next one starts as a continuation (lowercase latin or
    CJK). Headings and table-adjacent text are left alone.
    """
    out: list[dict] = []
    for para in paragraphs:
        prev = out[-1] if out else None
        mergeable = (
            prev is not None
            and prev.get("kind") == "body"
            and para.get("kind") == "body"
            and prev.get("pages") and para.get("page")
            and para["page"] == prev["pages"][-1] + 1
            and not SENTENCE_END.search(prev.get("text", ""))
            and para.get("text")
        )
        if mergeable:
            head = para["text"][:1]
            if head.islower() or CJK_RE.match(head):
                prev["text"] = _join(prev["text"], para["text"])
                prev["pages"] = sorted(set(prev["pages"] + (para.get("pages") or [para["page"]])))
                prev["bbox"] = [min(prev["bbox"][0], para["bbox"][0]),
                                min(prev["bbox"][1], para["bbox"][1]),
                                max(prev["bbox"][2], para["bbox"][2]),
                                max(prev["bbox"][3], para["bbox"][3])]
                prev["n_lines"] = prev.get("n_lines", 1) + para.get("n_lines", 1)
                prev["continued_across_pages"] = True
                continue
        out.append(para)
    return out


def best_gutter(lines, min_side: float = 0.2) -> tuple[float, float | None]:
    """Widest horizontal gap between the right edge of one group of lines and the
    left edge of the next, when the lines are ordered by their left edge.

    This finds a real column gutter even when a few full-width lines (running
    heads, footnotes) would confuse a coverage histogram: those lines widen the
    prefix extent, so a gutter only survives if the two blocks truly separate.
    """
    n = len(lines)
    if n < 6:
        return 0.0, None
    ordered = sorted(lines, key=lambda l: l["bbox"][0])
    prefix_max = []
    cur = -1e9
    for l in ordered:
        cur = max(cur, l["bbox"][2])
        prefix_max.append(cur)
    suffix_min = [0.0] * n
    cur = 1e9
    for i in range(n - 1, -1, -1):
        cur = min(cur, ordered[i]["bbox"][0])
        suffix_min[i] = cur
    best_gap, best_x = 0.0, None
    for k in range(1, n):
        if k < min_side * n or (n - k) < min_side * n:
            continue
        gap = suffix_min[k] - prefix_max[k - 1]
        if gap > best_gap:
            best_gap, best_x = gap, (prefix_max[k - 1] + suffix_min[k]) / 2
    return best_gap, best_x


def strong_two_column(lines, page_width: float, min_lines: int = 10) -> float | None:
    """Return the gutter x when the page itself proves it has two columns.

    The document vote must not overrule a page that shows a clean gutter with
    populated text on both sides: reference sections of single-column books are
    routinely set in two columns, and forcing those to one column interleaves
    the two lists line by line.
    """
    if len(lines) < min_lines:
        return None
    gap, x = best_gutter(lines, min_side=0.25)
    if x is None or gap < max(12.0, 0.03 * page_width):
        return None
    left = [l for l in lines if l["bbox"][2] <= x]
    right = [l for l in lines if l["bbox"][0] >= x]
    if len(left) < 0.25 * len(lines) or len(right) < 0.2 * len(lines):
        return None
    # both blocks must run down the page, not sit in one corner
    for side in (left, right):
        span = max(l["bbox"][3] for l in side) - min(l["bbox"][1] for l in side)
        if span < 0.25 * (max(l["bbox"][3] for l in lines)):
            return None
    return x


def normalise_columns(page_cols: dict, page_widths: dict, page_line_counts: dict,
                      min_lines: int = 8, vote_share: float = 0.6,
                      protect: set | None = None) -> tuple[dict, list[str]]:
    """Make the column count consistent across a document.

    A paper does not change its column count page by page; a page that looks
    single-column is usually a page dominated by a full-width table or figure.
    The majority vote therefore overrides outliers - except pages in `protect`,
    which carry their own gutter evidence.
    """
    notes: list[str] = []
    protect = protect or set()
    votes: dict[int, int] = {}
    for n, cols in page_cols.items():
        if page_line_counts.get(n, 0) >= min_lines:
            votes[len(cols)] = votes.get(len(cols), 0) + 1
    if not votes:
        return page_cols, notes
    target, seen = max(votes.items(), key=lambda kv: kv[1])
    total = sum(votes.values())
    if seen < vote_share * total or target not in (1, 2):
        return page_cols, notes

    gutters = [cols[0][1] for cols in page_cols.values()
               if len(cols) == 2 and cols[0][1] > 0]
    gutter = median(gutters) if gutters else None
    changed = 0
    out = {}
    for n, cols in page_cols.items():
        if len(cols) == target or page_line_counts.get(n, 0) < min_lines or n in protect:
            out[n] = cols
            continue
        width = page_widths.get(n) or 600
        if target == 2 and gutter:
            out[n] = [[0.0, gutter], [gutter, width]]
            changed += 1
        elif target == 1:
            out[n] = [[0.0, width]]
            changed += 1
        else:
            out[n] = cols
    if changed:
        notes.append(f"column count normalised to {target} on {changed} outlier page(s) "
                     f"using the document majority ({seen}/{total} pages); "
                     "a full-width table or figure on those pages had hidden the gutter")
    return out, notes


CJK_CHAR_RE = re.compile(r"[\u3400-\u9fff]")


def reflow_fragments(lines, page_width: float) -> list[dict]:
    """Merge text objects that are pieces of one visual line.

    Some PDFs (many Chinese theses, and anything produced by a per-word exporter)
    place every word or glyph as its own text object. Left alone, each fragment
    becomes a paragraph and the outline, the tables and the readings all fall
    apart. Fragments are merged when they share a baseline and are horizontally
    adjacent; CJK pieces tolerate a wider gap than Latin ones because CJK setting
    inserts space between glyphs without a space character.
    """
    if len(lines) < 2:
        return lines
    heights = sorted(max(1.0, l["bbox"][3] - l["bbox"][1]) for l in lines)
    tol = max(1.5, 0.55 * heights[len(heights) // 2])

    ordered = sorted(lines, key=lambda l: ((l["bbox"][1] + l["bbox"][3]) / 2, l["bbox"][0]))
    rows: list[list[dict]] = []
    for line in ordered:
        cy = (line["bbox"][1] + line["bbox"][3]) / 2
        if rows and abs((rows[-1][0]["bbox"][1] + rows[-1][0]["bbox"][3]) / 2 - cy) <= tol:
            rows[-1].append(line)
        else:
            rows.append([line])

    out: list[dict] = []
    merged = 0
    for row in rows:
        row.sort(key=lambda l: l["bbox"][0])
        cur = dict(row[0])
        cur["spans"] = list(row[0].get("spans") or [])
        for nxt in row[1:]:
            gap = nxt["bbox"][0] - cur["bbox"][2]
            h = max(1.0, cur["bbox"][3] - cur["bbox"][1])
            cjk_pair = (CJK_CHAR_RE.search(text_of(cur) or "")
                        and CJK_CHAR_RE.search(text_of(nxt) or ""))
            limit = max(0.35 * h, 2.0) if not cjk_pair else 0.95 * h
            if -1.0 <= gap <= limit:
                joiner = "" if cjk_pair else " "
                cur["text"] = (text_of(cur).rstrip() + joiner + text_of(nxt).lstrip()).strip()
                cur["bbox"] = [cur["bbox"][0], min(cur["bbox"][1], nxt["bbox"][1]),
                               nxt["bbox"][2], max(cur["bbox"][3], nxt["bbox"][3])]
                cur["spans"] = list(cur.get("spans") or []) + list(nxt.get("spans") or [])
                merged += 1
            else:
                out.append(cur)
                cur = dict(nxt)
                cur["spans"] = list(nxt.get("spans") or [])
        out.append(cur)
    out.sort(key=lambda l: (l["bbox"][1], l["bbox"][0]))
    return out


def body_font_size(pages, lines_key="body_lines") -> float:
    """Size that covers most characters: the body font, not a heading average.

    A median over lines is skewed by many short heading lines; weighting by
    character count picks the size the prose is actually set in.
    """
    weight: dict[float, int] = {}
    for page in pages:
        for line in page.get(lines_key, []):
            s = round(span_size(line), 1)
            if not s:
                continue
            weight[s] = weight.get(s, 0) + max(1, len(text_of(line)))
    if not weight:
        return 10.0
    return max(weight.items(), key=lambda kv: kv[1])[0]
