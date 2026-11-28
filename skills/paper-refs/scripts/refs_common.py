"""Citation and reference utilities: find them, parse them, format them, judge them.

Everything here is deliberately string-level and explainable: a reference manager
that cannot say *why* two entries are the same, or *why* a formatted entry is
wrong, is not auditable. So each step returns evidence:

  find_citations(text)  -> spans with the sentence they sit in
  parse_reference(raw)  -> fields + which pattern produced each field
  dedupe(entries)       -> groups with a stated reason
  format_entry(entry)   -> a string in one of four styles
  conformance(text)     -> the style rules the string violates
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

STYLES = ("vancouver", "apa", "ieee", "gbt7714")

NUM_CITE = re.compile(r"\[(\d+(?:\s*[-,–]\s*\d+)*)\]")
PAREN_NUM_CITE = re.compile(r"\((\d+(?:\s*[-,–]\s*\d+)*)\)")
AUTHOR_YEAR = re.compile(r"\(([A-Z][A-Za-z\-]+(?:\s+(?:et\s+al\.?|and\s+[A-Z][A-Za-z\-]+))?)"
                         r",?\s*(\d{4}[a-z]?)\)")
SUPER_CITE = re.compile(r"(?<![\w\]])(?:\^\{?(\d+(?:[,-]\d+)*)\}?|\u00b9|\u00b2|\u00b3)")
URL_RE = re.compile(r"https?://[^\s,;]+")
TYPE_MARKERS = {"[J]": "article", "[M]": "book", "[C]": "inproceedings",
                "[D]": "thesis", "[R]": "report", "[S]": "standard", "[N]": "newspaper",
                "[EB/OL]": "web", "[Z]": "misc"}

REQUIRED_FIELDS = {
    "article": ["authors", "year", "title", "venue"],
    "book": ["authors", "year", "title"],
    "inproceedings": ["authors", "year", "title", "venue"],
    "thesis": ["authors", "year", "title"],
    "preprint": ["authors", "year", "title"],
    "report": ["authors", "year", "title"],
    "web": ["title", "url"],
    "misc": ["title"],
}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


def compact(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", norm(text)).lower()


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, compact(a), compact(b)).ratio()


# ------------------------------------------------------------- finding citations

def expand_number_spec(spec: str) -> list[int]:
    """'3-5' -> [3,4,5]; '2,7' -> [2,7]."""
    out: list[int] = []
    for part in re.split(r"[,\s]+", spec or ""):
        if not part:
            continue
        range_match = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", part)
        if range_match:
            lo, hi = int(range_match.group(1)), int(range_match.group(2))
            if 0 < hi - lo <= 60:
                out.extend(range(lo, hi + 1))
                continue
            out.append(lo)
            continue
        if part.isdigit():
            out.append(int(part))
    return out


def find_citations(text: str) -> list[dict]:
    """Every in-text citation, with its form, numbers/authors and character span."""
    found: list[dict] = []
    for match in NUM_CITE.finditer(text or ""):
        found.append({"form": "numeric", "raw": match.group(0),
                      "numbers": expand_number_spec(match.group(1)),
                      "start": match.start(), "end": match.end()})
    for match in AUTHOR_YEAR.finditer(text or ""):
        found.append({"form": "author-year", "raw": match.group(0),
                      "author": match.group(1), "year": match.group(2),
                      "start": match.start(), "end": match.end()})
    for match in SUPER_CITE.finditer(text or ""):
        if not match.group(0):
            continue
        found.append({"form": "superscript", "raw": match.group(0),
                      "numbers": expand_number_spec(match.group(1) or ""),
                      "start": match.start(), "end": match.end()})
    return sorted(found, key=lambda c: c["start"])


# ------------------------------------------------------------- parsing a reference

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;]+)")
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def _clean(text: str) -> str:
    return str(text or "").strip(" .,;:")


def _looks_like_authors(segment: str) -> bool:
    if not segment or len(segment) > 200:
        return False
    low = segment.lower()
    if "doi" in low or "http" in low:
        return False
    if re.search(r"\bet al\b", low):
        return True
    if segment.count(",") >= 1 and re.search(r"[A-Z]", segment):
        return True
    tokens = re.findall(r"[A-Z][a-z]+", segment)
    if len(tokens) >= 2 and len(tokens) <= 12:
        return True
    # "Smith J" / "He K." — surname followed by an initial
    return bool(re.fullmatch(r"[A-Z][A-Za-z\-]+\s+[A-Z]\.?", segment.strip()))


def _pick_title(segments: list[str], author_segment: str | None) -> str | None:
    """The title is the most word-like segment that is not authors, venue or year."""
    best, best_score = None, -1
    for segment in segments:
        text = _clean(segment)
        if not (8 <= len(text) <= 220):
            continue
        low = text.lower()
        if low.startswith(("in:", "in ", "proceedings", "proc.")) or "doi" in low:
            continue
        if re.fullmatch(r"\d{4}[a-z]?", text) or re.match(r"^\d+\s*[-–:]", text):
            continue
        if author_segment and text == author_segment:
            continue
        score = len(re.findall(r"[A-Za-z\u4e00-\u9fff]{2,}", text))
        if re.search(r"\b\d{4}\b", text):
            score -= 2
        if text.endswith(":"):
            score -= 1
        if score > best_score:
            best, best_score = text, score
    return best


def parse_reference(raw: str) -> dict:
    """Best-effort structured fields from one reference string.

    Works from the segments a reference is actually made of ("Authors. Title.
    Venue. Year;volume:pages.") instead of fixed positions, and records which
    pattern produced each field so a wrong parse can be spotted.
    """
    text = norm(raw)
    entry: dict = {"raw": text, "evidence": {}}

    doi = DOI_RE.search(text)
    if doi:
        entry["doi"] = _clean(doi.group(1))
        entry["evidence"]["doi"] = "10.xxxx/ prefix followed by a slash path"
    url = URL_RE.search(text)
    if url:
        entry["url"] = _clean(url.group(0))

    for marker, kind in TYPE_MARKERS.items():
        if marker in text:
            entry["type"] = kind
            entry["evidence"]["type"] = marker
            break
    if "type" not in entry:
        lowered = text.lower()
        if "arxiv" in lowered or lowered.startswith("preprint") or "preprint" in lowered:
            entry["type"] = "preprint"
        elif re.search(r"\bin:\s|proceedings of|conference on|\bproc\.", lowered):
            entry["type"] = "inproceedings"
        elif re.search(r"\b(phd|master|doctoral|dissertation|thesis)\b", lowered):
            entry["type"] = "thesis"
        elif re.search(r"\b(vol\.|volume)\s*\d+|;\s*\d+\s*:", lowered) or \
                re.search(r"\bpp?\.\s*\d+", lowered):
            entry["type"] = "article"
        elif entry.get("url") and not entry.get("title"):
            entry["type"] = "web"
        else:
            entry["type"] = "misc"
        entry["evidence"]["type"] = "inferred from markers"

    year = YEAR_RE.search(text)
    if year:
        entry["year"] = year.group(0)
        entry["evidence"]["year"] = "first 4-digit year"

    body = re.sub(r"^\s*\[?\d+\]?[.)]?\s*", "", text)
    segments = [_clean(part) for part in re.split(r"(?<=\.)\s+|\s{2,}", body) if _clean(part)]
    author_segment = None
    if segments and _looks_like_authors(segments[0]):
        author_segment = segments[0]
        authors = [a.strip() for a in re.split(r";|,(?![^(]*\))", author_segment) if a.strip()]
        if authors:
            entry["authors"] = authors
            entry["evidence"]["authors"] = "first segment before the title"

    title = _pick_title(segments, author_segment)
    if title:
        entry["title"] = title
        entry["evidence"]["title"] = "highest-scoring non-author, non-venue segment"

    venue = None
    for segment in segments:
        match = re.match(r"^In:\s*(.+)$|^In\s+(.+)$", segment)
        if match:
            venue = _clean(match.group(1) or match.group(2))
            entry["evidence"]["venue"] = "'In:' prefix"
            break
    if not venue:
        for segment in segments:
            if segment == title or segment == author_segment:
                continue
            if re.fullmatch(r"\d{4}[a-z]?", segment) or re.match(r"^\d", segment):
                continue
            if re.search(r"(Journal|Letters|Review|Science|Nature|Transactions|"
                         r"Proceedings|学报|杂志|科学)", segment):
                venue = segment
                entry["evidence"]["venue"] = "venue-like name"
                break
    if not venue:
        for position, segment in enumerate(segments):
            if segment == title and position + 1 < len(segments):
                candidate = segments[position + 1]
                if candidate and not re.match(r"^\d", candidate) and \
                        not re.fullmatch(r"\d{4}", candidate):
                    venue = candidate
                    entry["evidence"]["venue"] = "segment after the title"
                    break
    if venue:
        entry["venue"] = venue

    volume = re.search(r"\b(?:vol\.|volume)\s*(\d+)", text, re.I)
    if volume:
        entry["volume"] = volume.group(1)
    issue = re.search(r"\((\d+)\)", text)
    if issue:
        entry["issue"] = issue.group(1)
    pages = re.search(r"\bpp?\.?\s*(\d+\s*[-–]\s*\d+)", text) or \
        re.search(r";\s*\d+\s*:\s*(\d+\s*[-–]\s*\d+)", text)
    if pages:
        entry["pages"] = pages.group(1).replace("–", "-").replace(" ", "")
    return entry


# ------------------------------------------------------------------- deduplication

def dedupe(entries: list[dict]) -> dict:
    """Group entries that describe the same work, with a stated reason.

    Only merges that can be justified are merged. Two papers by the same author in
    the same year are *not* the same work, so title similarity has to agree too.
    """
    groups: list[dict] = []
    reasons: list[dict] = []
    for index, entry in enumerate(entries):
        placed = False
        for group in groups:
            other = entries[group["members"][0]]
            reason = merge_reason(other, entry)
            if reason:
                group["members"].append(index)
                reasons.append({"a": group["members"][0], "b": index, "reason": reason})
                placed = True
                break
        if not placed:
            groups.append({"members": [index]})
    return {"groups": groups, "reasons": reasons,
            "duplicates": [g for g in groups if len(g["members"]) > 1]}


def merge_reason(a: dict, b: dict) -> str | None:
    if a.get("doi") and b.get("doi") and a["doi"].lower() == b["doi"].lower():
        return f"same DOI ({a['doi']})"
    title_a, title_b = a.get("title") or "", b.get("title") or ""
    if title_a and title_b:
        ratio = similarity(title_a, title_b)
        if ratio >= 0.95:
            if a.get("type") != b.get("type") and {"preprint", "article"} <= {a.get("type"), b.get("type")}:
                return f"preprint and published version share the title (similarity {ratio:.2f})"
            return f"titles match (similarity {ratio:.2f})"
        same_author = bool(a.get("authors") and b.get("authors")
                           and compact(a["authors"][0]) == compact(b["authors"][0]))
        if ratio >= 0.85 and same_author and a.get("year") == b.get("year"):
            return f"same first author, year and near-identical title (similarity {ratio:.2f})"
    return None


# --------------------------------------------------------------------- formatting

def _authors(entry: dict, style: str) -> str:
    authors = entry.get("authors") or []
    if not authors:
        return ""
    if style == "vancouver":
        first = authors[0]
        return first + (" et al." if len(authors) > 6 else "")
    if style == "apa":
        def apa_one(name: str) -> str:
            bits = name.replace(",", "").split()
            if len(bits) < 2:
                return name
            return f"{bits[-1]}, {' '.join(b[0] + '.' for b in bits[:-1])}"
        names = [apa_one(a) for a in authors[:20]]
        if len(names) > 1:
            return ", ".join(names[:-1]) + ", & " + names[-1]
        return names[0]
    return ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")


def format_entry(entry: dict, style: str, index: int = 1) -> str:
    """Render one reference in the requested style. Deterministic, no network."""
    authors = _authors(entry, style)
    year = entry.get("year") or "n.d."
    title = entry.get("title") or ""
    venue = entry.get("venue") or ""
    volume = entry.get("volume") or ""
    pages = entry.get("pages") or ""
    doi = entry.get("doi") or ""
    kind = entry.get("type") or "misc"

    if style == "vancouver":
        bits = [f"{authors}." if authors else "", f"{title}." if title else ""]
        if venue:
            bits.append(f"{venue}.")
        if year:
            bits.append(f"{year}")
        if volume:
            bits.append(f";{volume}")
        if pages:
            bits.append(f":{pages}")
        text = " ".join(b for b in bits if b).replace(" ;", ";").replace(" :", ":")
        if not text.endswith("."):
            text += "."
        if doi:
            text += f" doi:{doi}."
        return f"{index}. {text}"

    if style == "apa":
        bits = [f"{authors}" if authors else ""]
        bits.append(f"({year}).")
        if title:
            bits.append(f"{title}.")
        if venue:
            bits.append(f"*{venue}*" + (f", {volume}" if volume else "") + (f", {pages}" if pages else "") + ".")
        text = " ".join(b for b in bits if b).strip()
        if doi:
            text += f" https://doi.org/{doi}"
        return text

    if style == "ieee":
        bits = [f"[{index}]"]
        if authors:
            bits.append(f"{authors},")
        if title:
            bits.append(f"“{title},”")
        if venue:
            bits.append(f"{venue},")
        if volume:
            bits.append(f"vol. {volume},")
        if pages:
            bits.append(f"pp. {pages},")
        bits.append(f"{year}.")
        text = " ".join(bits)
        if doi:
            text += f" doi: {doi}."
        return text

    # gbt7714
    marker = next((m for m, k in TYPE_MARKERS.items() if k == kind), "[Z]")
    bits = [f"{authors}." if authors else "", f"{title}{marker}." if title else ""]
    if venue:
        bits.append(f"{venue},")
    if year:
        bits.append(f"{year}")
    if volume:
        bits.append(f"({volume})")
    if pages:
        bits.append(f":{pages}")
    text = " ".join(b for b in bits if b).replace(" ,", ",")
    if not text.endswith("."):
        text += "."
    if doi:
        text += f" DOI:{doi}."
    return f"[{index}] {text}"


def conformance(formatted: str, style: str, entry: dict) -> list[dict]:
    """Style rules the rendered string breaks. Kept to rules that are objective."""
    issues: list[dict] = []
    if not formatted.strip():
        return [{"kind": "empty_entry"}]
    if entry.get("year") and entry["year"] not in formatted:
        issues.append({"kind": "year_missing_from_output"})
    if entry.get("title") and compact(entry["title"])[:20] not in compact(formatted):
        issues.append({"kind": "title_missing_from_output"})
    if entry.get("doi") and entry["doi"] not in formatted:
        issues.append({"kind": "doi_dropped"})
    if style == "vancouver":
        if not re.match(r"^\d+\.\s", formatted):
            issues.append({"kind": "vancouver_needs_number_prefix"})
        if not formatted.rstrip().endswith("."):
            issues.append({"kind": "vancouver_needs_final_period"})
    elif style == "apa":
        if not re.search(r"\(\d{4}[a-z]?\)", formatted):
            issues.append({"kind": "apa_needs_parenthesised_year"})
    elif style == "ieee":
        if not formatted.startswith("["):
            issues.append({"kind": "ieee_needs_bracket_number"})
        if "“" not in formatted and '"' not in formatted:
            issues.append({"kind": "ieee_needs_quoted_title"})
    elif style == "gbt7714":
        if not any(marker in formatted for marker in TYPE_MARKERS):
            issues.append({"kind": "gbt_needs_type_marker"})
    return issues
