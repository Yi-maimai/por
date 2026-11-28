"""Formula lines: detect them, keep them verbatim, restore super/subscripts.

The skill does not try to understand the maths. It keeps the line exactly as
printed, records its number and page, and marks superscript/subscript spans from
their font size and baseline so that a downstream reader can still tell
x^2 from x2. When a span cannot be classified the text is left plain and the
equation is flagged low confidence - never silently "fixed".
"""
from __future__ import annotations

import re

from p2t_common import center_y, norm, text_of

EQ_NUMBER_RE = re.compile(r"[（(]\s*(\d{1,3}[a-z]?)\s*[)）]\s*$")
MATH_HINT = re.compile(r"[=≈≤≥±∓∑∏∫√∞∂∇α-ωΑ-Ω]/×·⋅^_]")
SYMBOL_MAP = {
    "a": "α", "b": "β", "g": "γ", "d": "δ", "e": "ε", "z": "ζ", "h": "η",
    "q": "θ", "i": "ι", "k": "κ", "l": "λ", "m": "μ", "n": "ν", "x": "ξ",
    "p": "π", "r": "ρ", "s": "σ", "t": "τ", "u": "υ", "f": "φ", "c": "χ",
    "y": "ψ", "w": "ω", "D": "Δ", "S": "Σ", "W": "Ω", "F": "Φ", "P": "Ψ",
}


def is_equation_line(line, body_size: float) -> bool:
    text = norm(text_of(line))
    if not text or len(text) > 220:
        return False
    has_number = bool(EQ_NUMBER_RE.search(text))
    has_math = bool(MATH_HINT.search(text))
    short = len(text) <= 90
    if has_number and (has_math or len(text) <= 60):
        return True
    if has_math and short and "=" in text:
        return True
    return False


def _span_script(span, line_bbox, body_size: float) -> str | None:
    size = span.get("size") or body_size
    if size >= 0.82 * body_size:
        return None
    b = span.get("bbox")
    if not b:
        return None
    up = center_y(b) < center_y(line_bbox) - 0.08 * max(1.0, line_bbox[3] - line_bbox[1])
    return "sup" if up else "sub"


def decorate(line, body_size: float) -> tuple[str, list[dict]]:
    """Line text with <sup>/<sub> markers, plus a record of each script span."""
    spans = [s for s in line.get("spans") or [] if s.get("text")]
    if not spans:
        return norm(text_of(line)), []
    parts, notes = [], []
    for s in spans:
        text = s["text"]
        font = (s.get("font") or "")
        if "symbol" in font.lower():
            text = "".join(SYMBOL_MAP.get(ch, ch) for ch in text)
        script = _span_script(s, line["bbox"], body_size)
        if script == "sup":
            parts.append(f"<sup>{text}</sup>")
        elif script == "sub":
            parts.append(f"<sub>{text}</sub>")
        else:
            parts.append(text)
        if script:
            notes.append({"text": text, "script": script,
                          "size": round(s.get("size") or 0, 1),
                          "bbox": [round(v, 1) for v in (s.get("bbox") or [])]})
    out = " ".join(parts)
    out = re.sub(r"\s+([,.;:)\]])", r"\1", out)
    out = re.sub(r"(<sup>|</sup>|<sub>|</sub>)\s+", r"\1", out)
    return out.strip(), notes


def extract_equations(ordered_lines, body_size: float) -> list[dict]:
    """Equation lines, pairing a centred formula with a right-hand number line.

    Journals frequently put the formula and its "(3)" on the same baseline but
    as two separate text objects, so the number arrives as its own line. Pairing
    them by vertical overlap is what makes the numbering usable downstream.
    """
    eqs = []
    consumed: set[int] = set()
    number_only = re.compile(r"^\s*[（(]\s*(\d{1,3}[a-z]?)\s*[)）]\s*$")

    for i, line in enumerate(ordered_lines):
        if i in consumed:
            continue
        raw = norm(text_of(line))
        if not raw:
            continue
        paired_number = None
        if i + 1 < len(ordered_lines):
            nxt = ordered_lines[i + 1]
            m_num = number_only.match(norm(text_of(nxt)))
            same_row = abs(center_y(nxt["bbox"]) - center_y(line["bbox"])) <= 6
            if m_num and same_row and is_equation_line(line, body_size):
                paired_number = m_num.group(1)
                consumed.add(i + 1)

        if not is_equation_line(line, body_size) and paired_number is None:
            continue

        md, notes = decorate(line, body_size)
        m = EQ_NUMBER_RE.search(raw)
        number = m.group(1) if m else paired_number
        confidence = "high"
        if number and not m and paired_number:
            confidence = "medium"          # number came from a neighbouring line
        if not notes and re.search(r"\d", raw) and body_size and len(raw) > 12:
            confidence = "medium" if confidence == "high" else "low"
        eqs.append({
            "id": f"eq{len(eqs) + 1:03d}",
            "number": number,
            "page": line.get("page"),
            "bbox": [round(v, 1) for v in line["bbox"]],
            "raw": raw,
            "markdown": md,
            "scripts": notes,
            "confidence": confidence,
        })
    return eqs


def numbering_report(equations) -> dict:
    nums = [e["number"] for e in equations if e.get("number")]
    numeric = [int(re.match(r"\d+", n).group(0)) for n in nums if re.match(r"\d+", n)]
    gaps = []
    for a, b in zip(numeric, numeric[1:]):
        if b - a != 1:
            gaps.append([a, b])
    return {"count": len(equations), "numbered": len(nums),
            "sequence_gaps": gaps,
            "continuous": not gaps}
