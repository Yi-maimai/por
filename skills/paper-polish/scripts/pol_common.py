"""Shared text utilities for academic polishing: split, lint, and preserve.

The whole point of this skill is that a polish must be *checkable*. That needs
three things in one place:

  - a sentence splitter that does not cut inside "et al." or "Fig. 3"
  - a linter that can say what is wrong with a sentence before anyone rewrites it
  - preservation helpers (numbers, citations, hedges, negation, cross-references)
    so a rewrite cannot quietly strengthen a claim or drop a citation
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

# ---------------------------------------------------------------- normalisation

def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = text.replace("\u00a0", " ").replace("\u2212", "-")
    return re.sub(r"\s+", " ", text).strip()


def compact(text: str) -> str:
    return re.sub(r"\s+", "", norm(text)).lower()


def key_for(text: str, length: int = 10) -> str:
    return hashlib.sha256(compact(text).encode("utf-8")).hexdigest()[:length]


# ------------------------------------------------------------------- splitting

ABBREVIATIONS = {
    "al", "e.g", "i.e", "fig", "figs", "eq", "eqs", "tab", "ref", "refs", "vs",
    "cf", "et", "sec", "no", "approx", "resp", "dr", "prof", "st", "etc", "min",
    "max", "avg", "sd", "ca", "viz", "ibid",
}
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[\"'])")
TRAILING_ABBREV = re.compile(r"([A-Za-z][A-Za-z.]*)\.$")


def split_sentences(paragraph: str) -> list[str]:
    """Split prose into sentences, keeping citations and abbreviations intact."""
    text = norm(paragraph)
    if not text:
        return []
    pieces: list[str] = []
    start = 0
    for match in SENTENCE_END.finditer(text):
        candidate = text[start:match.start() + 1].strip()
        tail = TRAILING_ABBREV.search(text[start:match.start() + 1].strip())
        if tail and tail.group(1).lower().rstrip(".") in ABBREVIATIONS:
            continue
        if re.search(r"\b[A-Z]\.$", candidate):  # an initial such as "J."
            continue
        pieces.append(candidate)
        start = match.end()
    rest = text[start:].strip()
    if rest:
        pieces.append(rest)
    return [p for p in pieces if p]


# ----------------------------------------------------------------- preservation

NUMBER_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w])")
CITATION_RE = re.compile(r"\[(\d+(?:\s*[-,–]\s*\d+)*)\]")
AUTHOR_YEAR_RE = re.compile(r"\(([A-Z][A-Za-z\-]+(?:\s+et\s+al\.?)?,?\s*\d{4}[a-z]?)\)")
CROSSREF_RE = re.compile(r"\b(Fig(?:ure)?s?\.?|Table|Eq(?:uation)?\.?|Section|Sec\.|"
                          r"Appendix|Algorithm)s?\s*\(?(\d+[a-z]?|[A-Z]\d*)\)?")
ACRONYM_RE = re.compile(r"\b([A-Z]{2,}[A-Z0-9\-]*)\b")
# hedges soften a claim; absolutes harden it. Moving a sentence from hedge to
# absolute changes what the paper claims, which is the failure this skill exists
# to prevent.
HEDGES = {
    "may", "might", "could", "can", "suggest", "suggests", "suggested", "appear",
    "appears", "seem", "seems", "likely", "unlikely", "possible", "possibly",
    "probably", "presumably", "tend", "tends", "indicate", "indicates", "imply",
    "implies", "approximately", "about", "around", "roughly", "often", "usually",
    "generally", "typically", "somewhat", "relatively", "arguably", "potential",
    "potentially", "candidate", "plausible", "consistent with",
}
ABSOLUTES = {
    "prove", "proves", "proved", "proof", "demonstrate", "demonstrates", "show",
    "shows", "establish", "establishes", "confirm", "confirms", "always", "never",
    "clearly", "obviously", "undoubtedly", "definitely", "certainly", "must",
    "guarantee", "guarantees", "all", "none", "every", "completely", "totally",
    "invariably", "unquestionably", "conclusively", "proven",
}
NEGATIONS = {"not", "no", "never", "none", "n't", "without", "neither", "nor",
             "cannot", "fail", "fails", "failed", "absence", "lack", "lacks"}

UNIT_WORDS = {"%", "ml", "mg", "g", "kg", "mm", "cm", "nm", "µm", "μm", "s", "ms",
              "min", "h", "k", "m", "v", "kv", "hz", "khz", "mhz", "ghz", "pa",
              "kpa", "mpa", "gpa", "k", "°c", "c", "mol", "mm", "ppm", "db"}


def numbers_of(text: str) -> list[str]:
    return [m.group(1).replace(",", "") for m in NUMBER_RE.finditer(text or "")]


def citations_of(text: str) -> list[str]:
    out = []
    for m in CITATION_RE.finditer(text or ""):
        for part in re.split(r"[,\s]+", m.group(1)):
            if part:
                out.append(part.replace("–", "-"))
    return out


def author_years_of(text: str) -> list[str]:
    """Author-year citations, canonicalised so "et al" vs "et al." is not a change."""
    out = []
    for match in AUTHOR_YEAR_RE.finditer(text or ""):
        value = match.group(1).lower().replace(".", "")
        out.append(re.sub(r"\s+", " ", value))
    return out


def crossrefs_of(text: str) -> list[str]:
    return [f"{m.group(1).lower()}{m.group(2)}" for m in CROSSREF_RE.finditer(text or "")]


def acronyms_of(text: str) -> list[str]:
    return sorted({m.group(1) for m in ACRONYM_RE.finditer(text or "")})


def hedges_of(text: str) -> list[str]:
    low = (text or "").lower()
    found = set()
    for word in HEDGES:
        # "can" inside "can't" is a negation, not the hedge; dropping the apostrophe
        # must not be reported as weakening a claim
        pattern = r"\bcan\b(?!')" if word == "can" else rf"\b{re.escape(word)}\b"
        if re.search(pattern, low):
            found.add(word)
    return sorted(found)


def absolutes_of(text: str) -> list[str]:
    low = (text or "").lower()
    return sorted({w for w in ABSOLUTES if re.search(rf"\b{re.escape(w)}\b", low)})


def negations_of(text: str) -> int:
    low = (text or "").lower()
    return sum(1 for w in NEGATIONS
               if re.search(rf"\b{re.escape(w)}\b", low) or (w == "n't" and "n't" in low))


# ----------------------------------------------------------------------- lints

LINT_RULES = [
    ("doubled_word", re.compile(r"\b(\w+)\s+\1\b", re.I),
     "a word is repeated"),
    ("space_before_punct", re.compile(r"\s+[,.;:!?]"),
     "space before punctuation"),
    ("missing_space_after_punct", re.compile(r"[,;:][A-Za-z]"),
     "missing space after punctuation"),
    ("et_al_missing_period", re.compile(r"\bet al(?!\.)"),
     "'et al' should be 'et al.'"),
    ("wordy_in_order_to", re.compile(r"\bin order to\b", re.I),
     "'in order to' can be 'to'"),
    ("wordy_due_to_fact", re.compile(r"\bdue to the fact that\b", re.I),
     "'due to the fact that' can be 'because'"),
    ("wordy_it_is_important", re.compile(r"\bit is (important|interesting|worth) to note that\b", re.I),
     "empty lead-in"),
    ("nominalisation", re.compile(r"\bthe\s+\w{4,}(?:tion|ment|ance|ence)\s+of\b", re.I),
     "nominalisation can be a verb"),
    ("contraction", re.compile(r"\b\w+'(?:s|t|re|ve|ll|d|m)\b"),
     "contractions are not academic register"),
    ("colloquial", re.compile(r"\b(a lot of|lots of|kind of|sort of|huge|big|"
                              r"really|very|pretty|stuff|things|get|got|nice)\b", re.I),
     "colloquial wording"),
    ("exclamation", re.compile(r"!"), "exclamation mark in academic prose"),
    ("personal_opinion", re.compile(r"\b(I think|I believe|we think|we believe|we feel|in my opinion|in our opinion)\b", re.I),
     "opinion phrasing"),
    ("vague_quantifier", re.compile(r"\b(some|many|few|several|various)\b", re.I),
     "vague quantifier - give the number if known"),
    ("double_paren", re.compile(r"\(\s*[^)]*\(\s*"), "nested parentheses"),
    ("hyphen_inconsistency", re.compile(r"\b\w+-\w+\b\s*,\s*\b\w+\w+\b"),
     "check hyphenation consistency"),

    # ---- 中文规则（英文稿不会命中，中文稿才会）----
    ("cn_cliche", re.compile(r"近年来[，,]?.{0,14}(受到|引起|得到).{0,10}(广泛)?(关注|重视|瞩目)"),
     "空转铺垫：直接说具体问题"),
    ("cn_redundant_verb", re.compile(r"(进行|开展|作了).{0,8}(研究|分析|探讨|实验|计算)"),
     "「进行了…研究」可简化为「研究了」"),
    ("cn_weasel", re.compile(r"(一定程度上|某种程度|相对来说|从某种意义上|或多或少)"),
     "模糊限定，能删则删或给出依据"),
    ("cn_colloquial", re.compile(r"(很多|好多|非常|特别|挺|蛮|一下子|差不多)"),
     "口语化用词"),
    ("cn_absolute", re.compile(r"(完全|绝对|必然|毫无疑问|一定|彻底)"),
     "绝对化表述，需要证据或改为限定"),
    ("cn_passive_redundant", re.compile(r"被.{0,12}所"),
     "「被…所」是冗余被动"),
    ("cn_halfwidth_punct", re.compile(r"[\u4e00-\u9fff],|,[\u4e00-\u9fff]"),
     "中文句子里用了半角逗号"),
    ("cn_repeated_word", re.compile(r"([\u4e00-\u9fff]{2})\1"),
     "叠词重复"),
]


def lint(text: str) -> list[dict]:
    """Mechanical problems in a sentence, each with a rule name and a hint."""
    found = []
    for kind, pattern, hint in LINT_RULES:
        match = pattern.search(text or "")
        if match:
            found.append({"kind": kind, "match": match.group(0)[:40], "hint": hint})
    return found


def lint_count(text: str) -> int:
    return len(lint(text))


def readability(text: str) -> dict:
    """Cheap, defensible proxies: long sentences and heavy noun stacks read badly."""
    words = re.findall(r"[A-Za-z][A-Za-z\-']+", text or "")
    sentences = max(1, len(re.split(r"[.!?]+", text or "")) - 1)
    long_words = [w for w in words if len(w) > 12]
    return {
        "words": len(words),
        "avg_sentence_words": round(len(words) / sentences, 1),
        "long_word_ratio": round(len(long_words) / max(1, len(words)), 3),
    }
