"""Shared rules for judging an introduction and a related-work section.

The judgements that matter here are qualitative, so each one is turned into the
narrowest mechanical signal that still means something:

  cliché openings            a fixed list of empty phrases
  a concrete gap             a gap marker plus at least one citation
  a grouped related work     declared themes, each with a comparison statement
  an unsupported claim       a claim with neither a citation nor own-result evidence

Nothing here decides whether the prose is good. It decides whether each sentence
has a source behind it, and refuses the four failure modes reviewers name most.
"""
from __future__ import annotations

import re
import unicodedata

# openings that say nothing: "in recent years X has attracted much attention"
CLICHES = [
    r"in recent years[^.]{0,80}(attracted|gained|drawn)[^.]{0,40}attention",
    r"has attracted (much|considerable|increasing) attention",
    r"with the (rapid )?development of",
    r"plays an important role in",
    r"is of great significance",
    r"近年来[^。]{0,30}(广泛关注|受到重视|发展迅速|飞速发展)",
    r"具有重要的(理论|现实|研究)意义",
    r"随着[^。]{0,20}的发展",
]
GAP_MARKERS = [
    r"\bhowever\b", r"\byet\b", r"\bremains?\b", r"\black(s|ing)?\b", r"\bunaddressed\b",
    r"\bunclear\b", r"\blimited\b", r"\bno (existing|prior)\b", r"\bneither\b",
    r"\bsuffer(s|ed)?\b", r"\bfail(s|ed)? to\b", r"\bopen (problem|question)\b",
    r"尚未", r"仍未", r"缺乏", r"不足", r"无法", r"局限", r"空白", r"未解决",
]
LIMITATION_MARKERS = [
    r"\blimited to\b", r"\bonly\b", r"\bassumes?\b", r"\brequires?\b", r"\bfails? (when|to)\b",
    r"\bcannot\b", r"\bdoes not\b", r"\bunder (the )?assumption", r"\bscal(e|es|ing) poorly\b",
    r"\bsaturat(e|es|ed|ing)\b", r"\bstops?\b", r"\bdegrades?\b",
    r"\bunder-?parameterised\b", r"\bno longer\b",
    r"仅", r"只", r"依赖", r"假设", r"无法", r"难以", r"limitation", r"trade-off",
]
COMPARISON_MARKERS = [
    r"\bwhereas\b", r"\bunlike\b", r"\bin contrast\b", r"\bcompared (with|to)\b",
    r"\bmore (general|robust|efficient)\b", r"\bdiffer(s)? in\b", r"\btrade-?off\b",
    r"\bwhile\b", r"\bbut\b",
    r"相比", r"不同", r"区别", r"权衡", r"代价",
]
STRONG_CLAIMS = [
    r"\bfirst\b", r"\bnovel\b", r"\bunprecedented\b", r"\bstate-of-the-art\b",
    r"\bprove[sd]?\b", r"\bguarantee[sd]?\b", r"\balways\b", r"\bnever\b",
    r"首次", r"首创", r"最优", r"彻底",
]
# a related-work sentence that is only a list of papers and citations
LIST_ONLY = re.compile(r"^[\s\w\-,;:().\[\]]{0,40}$")

ROLES = {"background", "problem", "related", "gap", "contributions", "roadmap"}
CLAIM_TYPES = {"prior-work", "background-fact", "author-judgment", "own-result", "limitation"}
STOPWORDS = set("""a an the of and or for to in on at by with from is are was were be been
this that these those we our it its as such than then thus however therefore can may
show shows study paper method results""".split())


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


def compact(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", norm(text)).lower()


def matches(patterns: list[str], text: str) -> list[str]:
    low = (text or "").lower()
    return [p for p in patterns if re.search(p, low)]


def content_words(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z\u4e00-\u9fff]{3,}", (text or "").lower())
    return {w for w in words if w not in STOPWORDS}


def topical_overlap(claim: str, title: str) -> float:
    a, b = content_words(claim), content_words(title)
    if not a or not b:
        return 1.0  # nothing to compare; do not invent a problem
    return len(a & b) / max(1, min(len(a), len(b)))


# ------------------------------------------------------------------------ pool

def load_pool(data: dict | list) -> dict:
    """Reference pool: id -> entry. Accepts a list or {entries: [...]}."""
    entries = data.get("entries") if isinstance(data, dict) else data
    pool = {}
    for index, entry in enumerate(entries or [], start=1):
        key = str(entry.get("id") or entry.get("key") or f"p{index:02d}")
        record = " ".join(str(entry.get(f) or "") for f in
                           ("title", "finding", "limitation", "venue"))
        authors = entry.get("authors") or []
        if authors:
            record += " " + str(authors[0])
        pool[key] = {
            "id": key,
            "match_text": norm(record),
            "title": norm(entry.get("title") or ""),
            "authors": entry.get("authors") or [],
            "year": str(entry.get("year") or ""),
            "venue": norm(entry.get("venue") or ""),
            "finding": norm(entry.get("finding") or ""),
            "limitation": norm(entry.get("limitation") or ""),
            "must_cite": bool(entry.get("must_cite")),
        }
    return pool


def render_citation(keys: list[str], pool: dict) -> str:
    """Numeric citations in the order the pool defines, e.g. [2,5]."""
    order = {key: index for index, key in enumerate(pool, start=1)}
    numbers = sorted(order.get(k, 0) for k in keys if k in order)
    if not numbers:
        return ""
    return "[" + ",".join(str(n) for n in numbers) + "]"
