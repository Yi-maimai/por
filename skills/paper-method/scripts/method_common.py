"""Facts ledger utilities: numbers, deltas, splits, checklists.

A methods section is checkable in a way a discussion is not: every number in it
should exist in the configuration or the results table, and every "improves by X"
should follow by arithmetic. This module holds the comparison logic so the checker
stays short and the rules stay in one place.
"""
from __future__ import annotations

import re
import unicodedata

NUMBER_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w])")
PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
DELTA_RE = re.compile(r"(?:by|improves?|reduces?|increases?|drops?|gains?|提升|降低|下降|提高)"
                      r"[^.\d]{0,20}?(\d+(?:\.\d+)?)\s*(%|points?|个百分点)?", re.I)

# what a reproducible run has to state, and how to recognise each item
CHECKLIST = {
    "hardware": r"\b(gpu|cpu|tpu|a100|v100|rtx|nvidia|核心|显存)\b",
    "software_env": r"\b(python|pytorch|tensorflow|jax|cuda|cudnn|版本|version)\b",
    "seed": r"\b(seed|seeds|random state|随机种子)\b",
    "repetitions": r"\b(runs?|repeated|repeat|trials?|次|重复)\b",
    "optimizer": r"\b(sgd|adam|adamw|adagrad|rmsprop|优化器)\b",
    "learning_rate": r"\b(learning rate|lr|学习率)\b",
    "batch_size": r"\b(batch size|batch|批大小)\b",
    "epochs": r"\b(epochs?|iterations?|steps?|轮次|迭代)\b",
}

CONCRETE_LIMITATION = r"\b(when|if|only|unless|fails?|degrades?|breaks?|cannot|unable)\b|当|若|在.{0,12}时|仅"

SECTION_ROLES = {"setup", "data", "training", "evaluation", "baselines", "ablation",
                 "reproducibility", "limitations", "steps"}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


IDENTIFIER_RE = re.compile(r"(?:[A-Za-z][A-Za-z\-]*|top|Top)-\d+")


def prose_numbers(text: str) -> list[str]:
    """Numbers that are claims, not part of a name.

    "ResNet-50" and "top-1" carry digits that are identifiers; treating them as
    reported values makes every metric check wrong.
    """
    cleaned = IDENTIFIER_RE.sub(" ", norm(text))
    return numbers_of(cleaned)


def numbers_of(text: str) -> list[str]:
    """Numbers as written, normalised so 1.0 and 1 compare equal."""
    out = []
    for match in NUMBER_RE.finditer(norm(text)):
        raw = match.group(1)
        try:
            value = float(raw)
        except ValueError:
            continue
        out.append(f"{value:g}")
    return out


def all_numbers(source) -> set[str]:
    """Every numeric value reachable inside a nested structure."""
    found: set[str] = set()
    if isinstance(source, dict):
        for value in source.values():
            found |= all_numbers(value)
    elif isinstance(source, (list, tuple, set)):
        for value in source:
            found |= all_numbers(value)
    elif isinstance(source, bool):
        found |= set()
    elif isinstance(source, (int, float)):
        found.add(f"{float(source):g}")
    elif isinstance(source, str):
        found |= set(numbers_of(source))
    return found


def value_of(text: str) -> float | None:
    match = NUMBER_RE.search(norm(text))
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def close(a: float, b: float, tolerance: float = 0.011) -> bool:
    return abs(a - b) <= tolerance


def delta_matches(claim: str, a: float, b: float) -> bool:
    """Does a 'improves by X' statement equal a - b (or b - a)?"""
    for match in DELTA_RE.finditer(norm(claim)):
        try:
            stated = float(match.group(1))
        except ValueError:
            continue
        for diff in (a - b, b - a):
            if close(abs(diff), stated, max(0.011, 0.005 * abs(stated))):
                return True
    return False


def split_problem(splits: dict) -> str | None:
    """Splits must account for the whole dataset, whichever way they are given."""
    if not splits:
        return None
    sizes = {k: v for k, v in splits.items() if isinstance(v, (int, float))}
    if not sizes:
        return None
    total = sum(sizes.values())
    if any(isinstance(v, float) and v <= 1.0 for v in sizes.values()) and \
            all(isinstance(v, float) and v <= 1.0 for v in sizes.values()):
        if not close(total, 1.0, 0.02):
            return f"fractions sum to {total:g}, not 1.0"
        return None
    declared = splits.get("total")
    if isinstance(declared, (int, float)) and not close(total - declared
                                                        if "total" in sizes else total,
                                                        declared, 1.0):
        # when a total is part of the dict, compare the parts against it
        parts = sum(v for k, v in sizes.items() if k != "total")
        if not close(parts, declared, 1.0):
            return f"parts sum to {parts:g} but total is {declared:g}"
    return None


def best_row(rows: list[dict], metric: str, higher_is_better: bool = True) -> dict | None:
    candidates = [(row.get(metric), row) for row in rows
                  if isinstance(row.get(metric), (int, float))]
    if not candidates:
        return None
    return (max(candidates, key=lambda c: c[0]) if higher_is_better
            else min(candidates, key=lambda c: c[0]))[1]
