"""Section structure: headings, hierarchy, abstract, references.

All heuristics are scored, and a heading is only promoted when two signals agree
(size and pattern) or when the name is one of the conventional section titles.
Anything uncertain is left as body text and reported, rather than guessed into
the outline.
"""
from __future__ import annotations

import re

from p2s_common import norm

NUMBER_RE = re.compile(r"^\s*((?:\d{1,2})(?:\.\d{1,3}){0,3})\.?\s+(\S.{0,90})$")
ROMAN_RE = re.compile(r"^\s*((?:[IVXLC]{1,6})\.)\s+(\S.{0,90})$")

KNOWN = {
    "abstract": "abstract", "摘要": "abstract", "summary": "abstract",
    "introduction": "introduction", "引言": "introduction", "前言": "introduction",
    "background": "introduction", "研究背景": "introduction",
    "related work": "related", "相关工作": "related",
    "methods": "method", "method": "method", "methodology": "method",
    "materials and methods": "method", "experimental": "method",
    "方法": "method", "材料与方法": "method", "实验": "method",
    "results": "results", "result": "results", "结果": "results",
    "discussion": "discussion", "讨论": "discussion",
    "conclusion": "conclusion", "conclusions": "conclusion", "结论": "conclusion",
    "limitations": "limitation", "局限": "limitation",
    "references": "references", "reference": "references",
    "bibliography": "references", "参考文献": "references",
    "acknowledgements": "acknowledgement", "acknowledgments": "acknowledgement",
    "致谢": "acknowledgement",
    "appendix": "appendix", "附录": "appendix",
    "supplementary": "appendix",
    "目录": "toc", "contents": "toc", "table of contents": "toc", "目 录": "toc",
}
REF_ENTRY_RE = re.compile(r"^\s*(\[\d{1,3}\]|\d{1,3}(?:\.\d{1,3})+\.?\s|\d{1,3}\.\s(?!\()|"
                          r"\d{1,3}\s+(?=[A-Z][a-z]+,\s))")
# hanging-indent styles put the entry number on a line of its own ("11.14").
# A bare integer is a page number in a wrapped citation, not an entry number.
REF_NUMBER_ONLY_RE = re.compile(r"^\s*\d{1,3}(?:\.\d{1,3}){1,3}\s*$")
# "… (2004) 11.15 S.R. Bishop…" : the next entry starts mid-string
INLINE_REF_SPLIT = re.compile(r"(?=(?<![\d.])\d{1,3}(?:\.\d{1,3}){1,3}\s+[A-Z])")
# In unnumbered styles a new entry begins at an author line; these openers mean
# the line continues the previous entry.
REF_CONT_RE = re.compile(
    r"^\s*(in\s|proceedings|proc\.|arxiv|corr\b|journal|pp\.|pages|vol\.|volume|"
    r"doi|url|https?://|and\s|&\s|\d{4}[a-z]?[.\s]|\(?\d{4}\)?)", re.I)

# Running stamps that are bigger than the body font but are not headings:
# arXiv/DOI banners, submission dates, preprint marks, bare figure axis labels.
JUNK_PATTERNS = [
    re.compile(r"^\s*arxiv:\S+", re.I),
    re.compile(r"^\s*doi:\s*10\.", re.I),
    re.compile(r"^\s*(preprint|under review|accepted|submitted)\b", re.I),
    re.compile(r"^\s*(received|revised|accepted)\s+\d", re.I),
    re.compile(r"^\s*\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", re.I),
    re.compile(r"^[\s\d.,%()\-–—/×+]+$"),          # "20 20", "1.5", "0 50 100"
    # Chinese manuscript cover matter and library catalogue lines
    re.compile(r"^\s*(分类号|中图分类号|密级|编号|学号|udc|学校代码|作者|指导教师|"
               r"申请学位|学科专业|培养单位|答辩日期|提交日期)\s*[:：]", re.I),
    re.compile(r"^\s*(分类号|密级|编号)[\s:：]", re.I),
    # unit-only labels from figure axes: "16.2 nm", "50 nm", "0.75 Agl - 0.25 Ag2MoO4"
    re.compile(r"^[\s\d.]+(nm|μm|um|mm|cm|m|v|mv|kv|a|ma|k|°c|c|s|ms|hz|khz|%|wt%|at%)$", re.I),
    # composition labels from phase diagrams: digits plus short formula tokens,
    # no ordinary lowercase word ("0.75 Agl - 0.25 Ag2MoO4")
    re.compile(r"^\s*[\d.]+\s*[A-Za-z][A-Za-z0-9.]*(\s*[-–]\s*[\d.]+\s*[A-Za-z][A-Za-z0-9.]*)+$"),
]
WORD_RE = re.compile(r"[A-Za-z\u4e00-\u9fff]")


def is_junk_heading(text: str) -> bool:
    if not WORD_RE.search(text):
        return True
    if len(WORD_RE.findall(text)) < 2:
        return True
    # a lone lowercase word is a table column header, not a section title
    if len(text.split()) == 1 and text[:1].islower() and not re.search(r"[\u4e00-\u9fff]", text):
        return True
    return any(p.search(text) for p in JUNK_PATTERNS)


def _canon_title(text: str) -> str:
    t = norm(text).strip()
    t = re.sub(r"^[\d.]+\s*", "", t)
    t = t.strip(" :：.　")
    return t


def classify_title(text: str) -> str | None:
    key = _canon_title(text).lower()
    if key in KNOWN:
        return KNOWN[key]
    for name, role in KNOWN.items():
        if key.startswith(name + " ") and len(key) - len(name) < 24:
            return role
    return None


STOP_WORDS = {"with", "of", "and", "or", "for", "to", "in", "on", "the", "a", "an",
              "by", "from", "as", "at", "into", "that", "which", "is", "are", "was"}


TOC_LINE_RE = re.compile(r"(?:\.\s*){6,}\s*\d{0,3}\s*$|…{2,}\s*\d{0,3}\s*$")


def is_toc_line(text: str) -> bool:
    """A table-of-contents entry: dot leaders and a page number."""
    return bool(TOC_LINE_RE.search(text or ""))


def looks_like_title(text: str) -> bool:
    """Title case, short, no terminal punctuation, not ending mid-phrase."""
    words = text.split()
    if not 1 <= len(words) <= 12:
        return False
    if re.search(r"[。.!?；;,，、]\s*$", text):
        return False
    if words[-1].lower().strip(".,;:") in STOP_WORDS:
        return False
    if re.search(r"[\u4e00-\u9fff]", text):
        return len(text) <= 40
    caps = sum(1 for w in words if w[:1].isupper())
    digits = sum(1 for ch in text if ch.isdigit())
    if digits > 0.3 * len(text):
        return False
    return caps >= 0.6 * len(words)


def detect_headings(paragraphs, body_size: float) -> list[dict]:
    """Score every paragraph as a heading; keep those above the bar.

    Three guards keep the outline honest: numbering alone is not enough (bulleted
    text and figure labels are numbered too), nothing after the references
    heading can be a heading, and a title that already appeared is a running
    header, not a new section.
    """
    # table of contents: its entries are titles, but they are links, not sections
    toc_idx = next((i for i, p in enumerate(paragraphs)
                    if classify_title(norm(p.get("text", ""))) == "toc"), None)
    toc_end = None
    if toc_idx is not None:
        for j in range(toc_idx + 1, len(paragraphs)):
            role = classify_title(norm(paragraphs[j].get("text", "")))
            if role and role not in {"toc", "abstract"}:
                toc_end = j
                break

    ref_idx = next((i for i, p in enumerate(paragraphs)
                    if classify_title(norm(p.get("text", ""))) == "references"
                    and not is_toc_line(norm(p.get("text", "")))), None)
    # everything on the cover page before the abstract is imprint, not outline
    cover_end = next((i for i, p in enumerate(paragraphs[:40])
                      if classify_title(norm(p.get("text", ""))) in {"abstract", "introduction"}), 0)

    cands = []
    size_buckets = sorted({round(p.get("size") or body_size, 1) for p in paragraphs})
    for idx, p in enumerate(paragraphs):
        text = norm(p.get("text", ""))
        if not text or len(text) > 140:
            continue
        if is_junk_heading(text):
            continue
        if is_toc_line(text):
            # contents entries repeat every title; letting them into the candidate
            # pool silently steals the real heading's place during de-duplication
            continue
        if idx < cover_end and p.get("page") == paragraphs[0].get("page"):
            continue
        if toc_idx is not None and toc_end is not None and toc_idx < idx < toc_end:
            continue
        # After the reference heading, an entry-shaped line is never a section, but
        # a real appendix title ("A. Object Detection", "Appendix B") still is - that
        # is what closes the list. Anything else stays a heading and ends the list.
        if ref_idx is not None and idx > ref_idx:
            if REF_ENTRY_RE.match(text) or REF_NUMBER_ONLY_RE.match(text):
                continue
        size = p.get("size") or body_size
        size_ratio = size / body_size if body_size else 1.0
        score, signals = 0.0, []

        m_num = NUMBER_RE.match(text)
        m_roman = ROMAN_RE.match(text)
        role = classify_title(text)
        short = len(text) <= 80 and p.get("n_lines", 1) <= 2
        no_end = not re.search(r"[。.!?；;]\s*$", text)
        typographic = bool(p.get("bold")) or size_ratio >= 1.02

        if role:
            score += 0.55
            signals.append(f"known:{role}")
        if m_num:
            # a numbered line only counts when something else supports it: numbered
            # bullets share the leading digits but are not titles
            multi_level = m_num.group(1).count(".") >= 1
            if typographic or multi_level or looks_like_title(text):
                score += 0.35
                signals.append(f"numbering:{m_num.group(1)}")
        if m_roman and typographic:
            score += 0.25
            signals.append("roman")
        if size_ratio >= 1.18:
            score += 0.35
            signals.append(f"size+{(size_ratio - 1) * 100:.0f}%")
        elif size_ratio >= 1.06:
            score += 0.2
            signals.append("size+")
        if p.get("bold") and short and no_end:
            score += 0.15
            signals.append("bold")
        if short and no_end:
            score += 0.15
            signals.append("short")
        if p.get("n_lines", 1) > 2:
            score -= 0.4
        if text.endswith(("。", ".")):
            score -= 0.25

        if score >= 0.5:
            number = m_num.group(1) if m_num else (m_roman.group(1).rstrip(".") if m_roman else None)
            level = None
            if number:
                level = number.count(".") + 1
            cands.append({
                "para_index": idx, "page": p.get("page"), "bbox": p.get("bbox"),
                "text": text, "number": number, "level": level,
                "role": role, "score": round(score, 2), "signals": signals,
                "size": round(size, 1),
            })

    # a title that reappears at the top of a page is a running header: keep the
    # strongest occurrence (the real heading is set larger/bolder than the head)
    best: dict[str, dict] = {}
    for c in cands:
        key = _canon_title(c["text"]).lower()
        cur = best.get(key)
        if cur is None or (c["score"], c["size"]) > (cur["score"], cur["size"]) or (
                c["score"] == cur["score"] and c["page"] < cur["page"]):
            if cur is not None:
                c["signals"] = c["signals"] + ["replaced-running-header"]
            best[key] = c
    cands = sorted(best.values(), key=lambda c: c["para_index"])

    # size-only headings fall back to a size ranking when no numbering exists
    sizes = sorted([c["size"] for c in cands if c["level"] is None], reverse=True)
    for c in cands:
        if c["level"] is None:
            if c["role"]:
                c["level"] = 1
            else:
                rank = sizes.index(c["size"]) if c["size"] in sizes else len(sizes)
                c["level"] = min(3, 1 + rank // 3)
        c["role"] = c["role"] or "section"

    # never jump more than one level at a time
    prev = 0
    for c in cands:
        if c["level"] > prev + 1:
            c["level"] = prev + 1
            c["signals"].append("level-clamped")
        prev = c["level"]
    return cands


def build_sections(paragraphs, headings, body_size: float) -> list[dict]:
    sections, current = [], None
    head_by_index = {h["para_index"]: h for h in headings}
    for idx, p in enumerate(paragraphs):
        if idx in head_by_index:
            h = head_by_index[idx]
            current = {
                "id": f"sec{len(sections) + 1}",
                "title": h["text"],
                "canonical": _canon_title(h["text"]),
                "role": h["role"],
                "number": h["number"],
                "level": h["level"],
                "page": h["page"],
                "bbox": h["bbox"],
                "para_start": idx,
                "para_end": idx,
                "confidence": h["score"],
                "signals": h["signals"],
            }
            sections.append(current)
            p["kind"] = "heading"
            p["section_id"] = current["id"]
            p["heading_level"] = h["level"]
            continue
        if current is None:
            current = {"id": "sec0", "title": "", "canonical": "", "role": "front",
                       "number": None, "level": 1, "page": p.get("page"), "bbox": None,
                       "para_start": 0, "para_end": 0, "confidence": 1.0,
                       "signals": ["implicit-front-matter"]}
            sections.insert(0, current)
        current["para_end"] = idx
        # table-of-contents entries are titles, but they are not body text
        p["kind"] = ("toc_entry" if (current.get("role") == "toc" or is_toc_line(norm(p.get("text", ""))))
                     else "body")
        p["section_id"] = current["id"]
    for s in sections:
        s["n_paragraphs"] = max(0, s["para_end"] - s["para_start"])
    return sections


def split_references_linewise(paragraphs, ref_sec) -> list[dict]:
    """Rebuild a hanging-indent reference list from raw lines.

    In that layout the entry number is a separate text block sitting on the same
    baseline as the first line of its entry, so paragraph order alone cannot pair
    them. Rows are rebuilt per page column by baseline, then split at numbers.
    """
    lines = []
    for p in paragraphs[ref_sec["para_start"] + 1: ref_sec["para_end"] + 1]:
        for line in (p.get("lines") or []):
            text = norm(line.get("text") or "")
            if text and line.get("bbox"):
                lines.append({"text": text, "bbox": line["bbox"],
                              "page": line.get("page") or p.get("page"),
                              "col": line.get("col", 0)})
    if len(lines) < 6:
        return []

    heights = sorted(max(2.0, l["bbox"][3] - l["bbox"][1]) for l in lines)
    tol = max(1.5, 0.6 * heights[len(heights) // 2])

    groups: dict[tuple, list[dict]] = {}
    for line in lines:
        col = line["col"] if line["col"] not in (None, -1) else 0
        groups.setdefault((line["page"], col), []).append(line)

    entries: list[dict] = []
    cur = None
    for key in sorted(groups):
        page, col = key
        rows: list[list[dict]] = []
        for line in sorted(groups[key], key=lambda l: (l["bbox"][1], l["bbox"][0])):
            cy = (line["bbox"][1] + line["bbox"][3]) / 2
            if rows and abs((rows[-1][0]["bbox"][1] + rows[-1][0]["bbox"][3]) / 2 - cy) <= tol:
                rows[-1].append(line)
            else:
                rows.append([line])
        for row in rows:
            row.sort(key=lambda l: l["bbox"][0])
            text = norm(" ".join(r["text"] for r in row))
            if not text:
                continue
            bbox = [min(r["bbox"][0] for r in row), min(r["bbox"][1] for r in row),
                    max(r["bbox"][2] for r in row), max(r["bbox"][3] for r in row)]
            if REF_ENTRY_RE.match(text) or REF_NUMBER_ONLY_RE.match(text):
                if cur:
                    entries.append(cur)
                cur = {"page": page, "bbox": list(bbox), "parts": [text]}
            elif cur is not None:
                cur["parts"].append(text)
                cur["bbox"] = [min(cur["bbox"][0], bbox[0]), min(cur["bbox"][1], bbox[1]),
                               max(cur["bbox"][2], bbox[2]), max(cur["bbox"][3], bbox[3])]
            else:
                cur = {"page": page, "bbox": list(bbox), "parts": [text]}
    if cur:
        entries.append(cur)

    out = []
    for i, e in enumerate(entries, start=1):
        text = " ".join(e["parts"])
        marker = REF_ENTRY_RE.match(text)
        out.append({"id": f"ref{i:03d}",
                    "marker": marker.group(1).strip() if marker else None,
                    "page": e["page"], "bbox": [round(v, 1) for v in e["bbox"]],
                    "text": text,
                    "split_confidence": "high" if marker else "medium",
                    "method": "linewise",
                    **reference_fields(text)})
    return out



YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")
DOI_RE = re.compile(r"\b10\.\d{4,9}/\S+")


def reference_fields(text: str) -> dict:
    """Split a reference string into the fields a reader would search on.

    Deliberately conservative: a field is only reported when the pattern is clear,
    because a wrong year is worse than no year when the entries are used for lookup.
    """
    body = re.sub(r"^\s*\[\d+\]\s*", "", text or "")
    fields: dict = {}
    year = YEAR_RE.search(body)
    if year:
        fields["year"] = year.group(0)
    doi = DOI_RE.search(body)
    if doi:
        fields["doi"] = doi.group(0).rstrip(".")
    head = re.match(r"(.{5,180}?)\.\s+(.+)", body)
    if head:
        authors, rest = head.group(1).strip(), head.group(2).strip()
        if re.search(r"[A-Z][a-z]+", authors) and "," in authors or " and " in authors:
            fields["authors"] = authors
            title = re.split(r"\.\s", rest, maxsplit=1)[0].strip()
            if 8 <= len(title) <= 220:
                fields["title"] = title
    return fields


def split_references(paragraphs, sections) -> list[dict]:
    """Entries after the references heading, split on the entry marker.

    Splitting on paragraph boundaries is not enough: reference lists are set
    tight, so a paragraph often holds a dozen entries. The split therefore
    happens line by line, and only falls back to paragraph text when the
    backend gave no lines.
    """
    ref_sec = next((s for s in sections if s.get("role") == "references"), None)
    if not ref_sec:
        return []

    entries: list[dict] = []
    cur = None
    prev_chunk = ""
    streak = 0

    def starts_entry(text: str) -> bool:
        if REF_NUMBER_ONLY_RE.match(text):
            # the number sits in its own narrow column; the text follows it
            return cur is not None
        if REF_ENTRY_RE.match(text):
            return True
        if not prev_chunk or not prev_chunk.rstrip().endswith((".", "。")):
            return False
        if REF_CONT_RE.match(text):
            return False
        head = text.split()[:4]
        caps = sum(1 for w in head if w[:1].isupper())
        return caps >= 2 and len(text) > 12

    for p in paragraphs[ref_sec["para_start"] + 1: ref_sec["para_end"] + 1]:
        chunks = []
        for line in p.get("lines") or []:
            text = norm(line.get("text") or "")
            if text:
                chunks.append((text, line.get("bbox") or p.get("bbox"),
                               line.get("page") or p.get("page")))
        if not chunks:
            chunks = [(norm(p.get("text", "")), p.get("bbox"), p.get("page"))]
        for text, bbox, page in chunks:
            if not text:
                continue
            # a hanging-indent list can arrive with the next entry's number stuck
            # to the tail of the previous line: split inline, not just at line start
            parts = INLINE_REF_SPLIT.split(text)
            for part in parts:
                piece = part.strip()
                if not piece:
                    continue
                if starts_entry(piece) or cur is None:
                    if cur:
                        entries.append(cur)
                    cur = {"page": page, "bbox": list(bbox or [0, 0, 0, 0]),
                           "parts": [piece], "marker": bool(REF_ENTRY_RE.match(piece))}
                    streak = 0
                else:
                    streak += 1
                    # an index or appendix after the list starts several unnumbered
                    # lines in a row; closing here keeps the list from swallowing it
                    if streak >= 4 and len(entries) >= 3:
                        prev_chunk = piece
                        break
                    cur["parts"].append(piece)
                    if bbox and cur["bbox"]:
                        cur["bbox"] = [min(cur["bbox"][0], bbox[0]),
                                       min(cur["bbox"][1], bbox[1]),
                                       max(cur["bbox"][2], bbox[2]),
                                       max(cur["bbox"][3], bbox[3])]
                prev_chunk = piece
    if cur:
        entries.append(cur)

    out = []
    for i, e in enumerate(entries, start=1):
        text = " ".join(e["parts"])
        marker = REF_ENTRY_RE.match(text)
        out.append({"id": f"ref{i:03d}",
                    "marker": marker.group(1).strip() if marker else None,
                    "page": e["page"], "bbox": [round(v, 1) for v in e["bbox"]],
                    "text": text,
                    "split_confidence": "high" if marker else "medium",
                    "method": "paragraph",
                    **reference_fields(text)})

    # a hanging-indent list (number in its own column) survives better when the
    # rows are rebuilt by baseline; keep whichever reading found more entries
    linewise = split_references_linewise(paragraphs, ref_sec)
    if len(linewise) > len(out):
        return linewise
    return out


def guess_front_matter(paragraphs, sections) -> dict:
    """Title / authors / abstract, each with an explicit confidence."""
    front = [p for p in paragraphs[:8]]
    if not front:
        return {"title": None, "authors": [], "abstract": None}
    sizes = [(p.get("size") or 0, i, p) for i, p in enumerate(front)]
    title = max(sizes, key=lambda t: (t[0], -t[1]))[2] if sizes else None
    out = {"title": {"text": norm(title.get("text", "")), "page": title.get("page"),
                     "bbox": title.get("bbox"), "source": "largest-font-front-matter",
                     "confidence": "medium"},
           "authors": [], "abstract": None}

    for p in front:
        text = norm(p.get("text", ""))
        if not text or p is title:
            continue
        if re.search(r"@|\buniversity\b|\bUniversity\b|大学|学院|研究所|\bInstitute\b", text) and len(text) < 220:
            out["authors"].append({"text": text, "page": p.get("page"),
                                   "bbox": p.get("bbox"), "confidence": "low",
                                   "reason": "affiliation keywords"})

    abs_sec = next((s for s in sections if s.get("role") == "abstract"), None)
    if abs_sec:
        parts = [p for p in paragraphs[abs_sec["para_start"] + 1: abs_sec["para_end"] + 1]]
        if parts:
            out["abstract"] = {
                "text": " ".join(norm(p.get("text", "")) for p in parts),
                "page": parts[0].get("page"), "bbox": parts[0].get("bbox"),
                "section_id": abs_sec["id"], "confidence": "high",
            }
    return out
