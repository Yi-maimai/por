"""Map the case's output_contract fields into result.json.

The runtime contract says result.json must carry "all original output_contract
fields and case_id". The case file is the only authority on what those fields are,
so this module reads it at run time and fills what it can, listing what it could
not fill instead of inventing a value.

Kept dependency-free so every skill can import it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")


def _declared_fields(case: dict) -> list[str]:
    for key in ("output_contract", "outputs", "required_outputs", "output_fields"):
        value = case.get(key)
        if isinstance(value, list):
            return [str(v) for v in value]
        if isinstance(value, dict):
            return [str(k) for k in value]
    return []


def _hunt(result, wanted: str, depth: int = 0):
    """Find a value anywhere in the result whose key matches the field name."""
    if depth > 4 or not wanted:
        return None
    if isinstance(result, dict):
        for key, value in result.items():
            if _norm(key) == wanted:
                return value
        for value in result.values():
            found = _hunt(value, wanted, depth + 1)
            if found is not None:
                return found
    elif isinstance(result, list):
        for value in result[:20]:
            found = _hunt(value, wanted, depth + 1)
            if found is not None:
                return found
    return None


def apply(result: dict, case_path) -> dict:
    """Attach output_contract values to `result`; never raise."""
    try:
        path = Path(str(case_path)) if case_path else None
        if not path or not path.exists():
            result.setdefault("output_contract", {})
            result.setdefault("output_contract_note",
                              f"case file not found at {case_path}; contract fields unknown")
            return result
        case = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:  # pragma: no cover - defensive
        result.setdefault("output_contract", {})
        result["output_contract_note"] = f"case file unreadable: {exc}"
        return result

    fields = _declared_fields(case)
    if not fields:
        result.setdefault("output_contract", {})
        result["output_contract_note"] = "case.json declares no output_contract fields"
        return result

    mapped, unmapped = {}, []
    for field in fields:
        value = _hunt(result, _norm(field))
        if value is None:
            unmapped.append(field)
        mapped[field] = value

    result["output_contract"] = mapped
    result["output_contract_fields"] = fields
    if unmapped:
        result["output_contract_unmapped"] = unmapped
        uncertainty = result.setdefault("uncertainty", [])
        if isinstance(uncertainty, list):
            uncertainty.append(
                f"output_contract field(s) not produced by this run: {', '.join(unmapped)}")
    return result
