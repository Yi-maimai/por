"""Shared primitives for pdf-structure: normalisation, geometry, stable ids.

Every comparison in this skill (verbatim text, coverage, order sanity) goes
through `norm()` so that the extractor and the checker can never disagree about
what "the same text" means.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

SOFT_HYPHEN = "\u00ad"
LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi",
    "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
}
DASHES = {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
          "\u2014": "-", "\u2212": "-"}
QUOTES = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
          "\u00ab": '"', "\u00bb": '"'}


def norm(text: str) -> str:
    """NFKC, ligature/dash/quote folding, whitespace collapse."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text).replace(SOFT_HYPHEN, "")
    for a, b in LIGATURES.items():
        t = t.replace(a, b)
    for a, b in DASHES.items():
        t = t.replace(a, b)
    for a, b in QUOTES.items():
        t = t.replace(a, b)
    t = re.sub(r"[ \t\u00a0\u2000-\u200b]+", " ", t)
    t = re.sub(r"\s*\n\s*", "\n", t)
    return t.strip()


def compact(text: str) -> str:
    """Whitespace-free key, used for text identity and coverage counting."""
    return re.sub(r"\s+", "", norm(text))


def key_for(text: str) -> str:
    """Stable short id from content (stable across runs, unlike id())."""
    return hashlib.sha1(compact(text).encode("utf-8")).hexdigest()[:10]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8-sig") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2, sort_keys=False)
        fh.write("\n")
    tmp.replace(path)


# --- geometry ---------------------------------------------------------------
def bbox_of(items) -> list[float]:
    """Union bbox of anything carrying a bbox."""
    xs0, ys0, xs1, ys1 = [], [], [], []
    for it in items:
        b = it.get("bbox") if isinstance(it, dict) else it
        if not b:
            continue
        xs0.append(b[0]); ys0.append(b[1]); xs1.append(b[2]); ys1.append(b[3])
    if not xs0:
        return [0.0, 0.0, 0.0, 0.0]
    return [min(xs0), min(ys0), max(xs1), max(ys1)]


def height(b) -> float:
    return max(0.0, b[3] - b[1])


def width(b) -> float:
    return max(0.0, b[2] - b[0])


def center_y(b) -> float:
    return (b[1] + b[3]) / 2.0


def x_overlap(a, b) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0]))


def y_overlap(a, b) -> float:
    return max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def vertical_gap(a, b) -> float:
    """Positive when a is above b with a gap; negative when they overlap."""
    return b[1] - a[3]


def close_vertically(a, b, tol: float) -> bool:
    return abs(center_y(a) - center_y(b)) <= tol


def text_of(line: dict) -> str:
    if line.get("text") is not None:
        return line["text"]
    return "".join(s.get("text", "") for s in line.get("spans") or [])


def span_size(line: dict) -> float:
    sizes = [s.get("size", 0) for s in line.get("spans") or [] if s.get("text")]
    if sizes:
        return max(sizes)
    return line.get("size", 0.0) or 0.0


def is_bold(line: dict) -> bool:
    spans = [s for s in line.get("spans") or [] if s.get("text")]
    if not spans:
        return bool(line.get("bold"))
    return sum(1 for s in spans if s.get("bold")) * 2 >= len(spans)


def median(values, default=0.0):
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return default
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2.0


def majority(values, default=None):
    counts: dict = {}
    for v in values:
        if v is None:
            continue
        counts[v] = counts.get(v, 0) + 1
    if not counts:
        return default
    return max(counts.items(), key=lambda kv: kv[1])[0]
