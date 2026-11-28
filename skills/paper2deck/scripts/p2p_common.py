"""Shared helpers for the paper2deck skill.

Text normalisation here is the single source of truth for every verbatim
evidence check in the pipeline: extraction, validation and reporting must all
compare text the same way, otherwise a quote can "look" present and still fail.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

SOFT_HYPHEN = "\u00ad"


def nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def normalize(text: str) -> str:
    """Normalise for comparison: NFKC, unify dashes/quotes, collapse spaces.

    Whitespace is collapsed to a single ASCII space, but never removed: CJK
    text keeps its meaning without spaces, so the compact form below is used
    for containment tests.
    """
    if not text:
        return ""
    t = nfkc(text).replace(SOFT_HYPHEN, "")
    # de-hyphenate line breaks produced by PDF column layout: "informa-\ntion"
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)
    t = t.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    for a, b in (("\u201c", '"'), ("\u201d", '"'), ("\u2018", "'"), ("\u2019", "'")):
        t = t.replace(a, b)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def compact(text: str) -> str:
    """Whitespace-free comparison key (CJK and latin alike)."""
    return re.sub(r"\s+", "", normalize(text)).lower()


def contains_quote(haystack: str, quote: str) -> bool:
    if not quote.strip():
        return False
    return compact(quote) in compact(haystack)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    tmp.replace(path)


# --- numeric grounding -------------------------------------------------------
# A slide number must be traceable to the source text. Units are part of the
# token: "12%" and "12" are different claims, and so are "3.2 nm" and "3.2 um".
UNIT_TAIL = (
    r"%(?![\w])|°C|℃|K(?![a-zA-Z])|nm|μm|um|mm|cm|km|mL|ml|μL|L(?![a-zA-Z])|"
    r"mg|μg|ug|kg|g(?![a-zA-Z])|ms|μs|us|ns|min|h(?![a-zA-Z])|s(?![a-zA-Z])|"
    r"eV|meV|keV|mV|kV|V(?![a-zA-Z])|mA|A(?![a-zA-Z])|mAh|Hz|kHz|MHz|GHz|"
    r"MPa|GPa|kPa|Pa|dB|ppm|mol|M(?![a-zA-Z])|x(?![a-zA-Z])|×|"
    r"times|fold|layers|epochs|steps|params|B(?![a-zA-Z])|MB|GB|KB"
)
NUMBER_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(" + UNIT_TAIL + r")?")


def numbers_with_units(text: str) -> list[str]:
    """Extract number(+unit) tokens, normalised, order preserved, de-duplicated."""
    out: list[str] = []
    for m in NUMBER_RE.finditer(nfkc(text or "")):
        num, unit = m.group(1), (m.group(2) or "")
        token = f"{num}{unit}".replace(" ", "")
        if len(num) == 1 and not unit:
            continue  # bare single digits are noise (page refs, list markers)
        if token not in out:
            out.append(token)
    return out
