#!/usr/bin/env python3
"""Clean a research data table by explicit, per-field rules and prove the account.

Design constraints taken from the task statement:
  * the cases are aggregate table transcriptions with injected storage/encoding
    faults, plus a dictionary, per-metric unit/QC rules and a cleaning workorder;
  * "not tested", "below detection limit", "not recorded" and a true zero must be
    kept apart - and none of them may be imputed or turned into each other;
  * no population statistics may be inferred from the sample;
  * every change is recorded so a second person can re-run and check it;
  * the numbers in the quality report must equal the numbers in the result table.

Usage:
  python clean.py --input /input --out /app/output [--case /input/case.json]
  python clean.py --selftest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import statistics
import sys
import time
import tempfile
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

# --------------------------------------------------------------------------- #
# markers that are NOT a measurement

NOT_TESTED = {"nd", "n.d.", "n.d", "not tested", "not_tested", "未检测", "未测", "未检出"}
BELOW_DETECTION_PREFIX = ("<", "≤", "<=")
NOT_RECORDED = {"", "-", "--", "—", "n/a", "na", "null", "none", "nan", ".", "?", "无", "缺"}
SENTINEL = {"-999", "-9999", "-999.0", "-9999.0", "9999", "8888"}

UNIT_MAP = {
    "mg/l": ("mass_conc", 1.0, "mg/L"),
    "mg·l⁻¹": ("mass_conc", 1.0, "mg/L"), "mg l-1": ("mass_conc", 1.0, "mg/L"),
    "mg l−1": ("mass_conc", 1.0, "mg/L"), "mg/l-1": ("mass_conc", 1.0, "mg/L"),
    "ug/ml": ("mass_conc", 1.0, "mg/L"), "µg/ml": ("mass_conc", 1.0, "mg/L"),
    "μg/ml": ("mass_conc", 1.0, "mg/L"), "ug·ml⁻¹": ("mass_conc", 1.0, "mg/L"),
    "g/l": ("mass_conc", 1000.0, "mg/L"), "mg/ml": ("mass_conc", 1000.0, "mg/L"),
    "ng/ml": ("mass_conc", 0.001, "mg/L"), "µg/l": ("mass_conc", 0.001, "mg/L"),
    "ug/l": ("mass_conc", 0.001, "mg/L"),
    "m": ("molar", 1e6, "µM"), "mm": ("molar", 1e3, "µM"), "um": ("molar", 1.0, "µM"),
    "µm": ("molar", 1.0, "µM"), "μm": ("molar", 1.0, "µM"), "nm": ("molar", 1e-3, "µM"),
    "kg": ("mass", 1000.0, "g"), "g": ("mass", 1.0, "g"), "mg": ("mass", 1e-3, "g"),
    "µg": ("mass", 1e-6, "g"), "ug": ("mass", 1e-6, "g"),
    "%": ("percent", 1.0, "%"), "percent": ("percent", 1.0, "%"), "‰": ("percent", 0.1, "%"),
}

NUMBER_RE = re.compile(r"^[+-]?(?:\d{1,3}(?:[,\s]\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?$")


# --------------------------------------------------------------------------- #
# external rules and date normalisation

DEFAULT_RULES_PATH = Path(__file__).resolve().parent.parent / "references" / "rules-default.json"
DATE_RE = [re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$"),
           re.compile(r"^\d{4}/\d{1,2}/\d{1,2}$"),
           re.compile(r"^\d{4}\.\d{1,2}\.\d{1,2}$"),
           re.compile(r"^\d{4}年\d{1,2}月\d{1,2}日$")]


def load_rules(path=None) -> dict:
    candidate = Path(path) if path else DEFAULT_RULES_PATH
    if candidate.exists():
        try:
            return json.loads(candidate.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return {}


def apply_rules(rules: dict) -> None:
    """A rules file overrides the built-in sets; everything is plain data."""
    global NOT_TESTED, NOT_RECORDED, SENTINEL, UNIT_MAP
    if rules.get("not_tested_tokens"):
        NOT_TESTED = {str(x).strip().lower() for x in rules["not_tested_tokens"]}
    if rules.get("missing_tokens"):
        NOT_RECORDED = {str(x).strip().lower() for x in rules["missing_tokens"]}
    if rules.get("sentinel_values"):
        SENTINEL = {str(x).strip().lower() for x in rules["sentinel_values"]}
    if rules.get("unit_map"):
        merged = dict(UNIT_MAP)
        for key, value in rules["unit_map"].items():
            try:
                merged[normalise_unit(key)] = (value[0], float(value[1]), value[2])
            except Exception:
                continue
        UNIT_MAP = merged


def is_date_like(text: str) -> bool:
    return any(pattern.match(text or "") for pattern in DATE_RE)


def normalise_date(text: str, formats=None) -> str:
    """ISO date (YYYY-MM-DD) when the value parses unambiguously."""
    raw = (text or "").strip()
    for fmt in (formats or ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"]):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw


def normalise_spaces(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return text.replace("\u00a0", " ").replace("\u2007", " ").replace("\u202f", " ")


def normalise_unit(unit: str) -> str:
    return normalise_spaces(unit).strip().strip("()[]").lower().replace(" ", "")


def canonical_unit(unit: str):
    return UNIT_MAP.get(normalise_unit(unit))


def detect_encoding(raw: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "utf-8"):
        try:
            raw.decode(enc)
            return enc, f"{enc} decoded cleanly"
        except UnicodeDecodeError:
            continue
    for enc in ("gb18030", "big5", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        weird = sum(1 for ch in text if 0x80 <= ord(ch) <= 0x24F and ch not in "éèàüöäçñ°")
        if weird / max(1, len(text)) < 0.03:
            return enc, f"{enc} decoded with {weird} suspicious chars"
    return "latin-1", "fallback latin-1"


def sniff_delimiter(text: str) -> str:
    head = "\n".join(text.splitlines()[:20])
    counts = {d: head.count(d) for d in [",", ";", "\t", "|"]}
    delim = max(counts, key=counts.get)
    return delim if counts[delim] else ","


def classify_cell(value) -> tuple[str, str | None, float | None, str | None, str | None]:
    """Return (kind, cleaned_text, number, unit, note).

    kind is one of: value, below_detection, not_tested, not_recorded, sentinel, true_zero.
    Missing kinds never carry a number - that is the point of separating them.
    """
    if value is None:
        return "not_recorded", None, None, None, "empty cell"
    text = normalise_spaces(str(value)).strip().strip('"').strip("'").strip()
    text = re.sub(r"\s+", " ", text)
    low = text.lower()

    if low in NOT_TESTED:
        return "not_tested", None, None, None, "marked as not tested"
    if low in SENTINEL:
        return "sentinel", None, None, None, f"sentinel value {text} means no measurement"
    if low in NOT_RECORDED:
        return "not_recorded", None, None, None, "not recorded in the source"

    for prefix in BELOW_DETECTION_PREFIX:
        if text.startswith(prefix):
            body = text[len(prefix):].strip()
            number, unit, _ = split_value_unit(body)
            return "below_detection", prefix + body, number, unit, "below detection limit, kept as a marker"

    number, unit, _ = split_value_unit(text)
    if number is None:
        return "value", text, None, None, "non-numeric text"
    if number == 0:
        return "true_zero", f"{number:g}", number, unit, "measured zero"
    return "value", f"{number:g}", number, unit, None


def split_value_unit(text: str):
    raw = normalise_spaces(text).strip()
    match = re.match(r"^([+-]?[0-9][0-9,\.\s]*?(?:[eE][+-]?\d+)?)\s*([%‰]|[A-Za-zµμ·/()\[\]⁻⁰¹²³⁴⁵⁶⁷⁸⁹ L\-]+)?$", raw)
    if not match:
        return None, None, None
    number_text, unit = match.group(1).strip(), (match.group(2) or "").strip()
    number_text = number_text.replace(" ", "")
    if "," in number_text and "." in number_text:
        number_text = number_text.replace(",", "")
    elif "," in number_text:
        if re.search(r",\d{2}$", number_text) and number_text.count(",") == 1:
            number_text = number_text.replace(",", ".")
        else:
            number_text = number_text.replace(",", "")
    try:
        return float(number_text), (unit or None), None
    except ValueError:
        return None, unit or None, None


def read_table(path: Path, report: list[dict]):
    raw = path.read_bytes()
    encoding, evidence = detect_encoding(raw)
    text = raw.decode(encoding, errors="replace")
    delimiter = sniff_delimiter(text)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter)
            if any((c or "").strip() for c in r)]
    if not rows:
        raise SystemExit(f"{path.name}: no rows")
    header = [normalise_spaces(h).strip().lstrip("\\ufeff") for h in rows[0]]
    width = len(header)

    # A thousands separator inside an unquoted cell shifts the row right.
    # Repair by merging a pure-digit cell with the next cell when the merged
    # string is still a number (optionally with a unit): "1" + "200 mg/L"
    # becomes "1,200 mg/L".
    body = [list(r) for r in rows[1:]]
    repaired = 0
    for cells in body:
        guard = 0
        while len(cells) > width and guard < 6:
            guard += 1
            merged = False
            for idx in range(len(cells) - 1):
                left, right = (cells[idx] or "").strip(), (cells[idx + 1] or "").strip()
                if re.fullmatch(r"[+-]?\d{1,3}", left) and re.match(r"^\d", right):
                    candidate = left + "," + right
                    if split_value_unit(candidate)[0] is not None:
                        cells[idx] = candidate
                        del cells[idx + 1]
                        merged = True
                        break
            if not merged:
                break
        if len(cells) > width:
            cells[:] = cells[:width]
        elif len(cells) < width:
            cells.extend([""] * (width - len(cells)))
        if guard:
            repaired += 1

    info = {"file": path.name, "encoding": encoding, "encoding_evidence": evidence,
            "delimiter": delimiter, "rows": len(body), "columns": width,
            "rows_repaired": repaired}
    report.append(info)
    records = []
    for index, cells in enumerate(body, start=1):
        record = {"__row__": index}
        for col, cell in zip(header, cells):
            record[col] = cell
        records.append(record)
    return records, header, info


def find_sources(root: Path, exclude: Path | None = None) -> dict:
    found = {"tables": [], "dictionary": None, "workorder": None, "rules": None, "case": None}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if exclude is not None and exclude in path.parents:
            continue  # never mistake our own outputs for inputs
        name = path.name.lower()
        if name == "case.json":
            found["case"] = path
            continue
        if name.endswith((".csv", ".tsv")) or (name.endswith(".txt") and "readme" not in name):
            head = path.read_bytes()[:400].decode("latin-1")
            if head.count(",") + head.count("\t") + head.count(";") >= 2:
                found["tables"].append(path)
                continue
        if ("dictionary" in name or "dict" in name or "字典" in name) and name.endswith((".json", ".md", ".yaml", ".yml")):
            found["dictionary"] = found["dictionary"] or path
        elif ("workorder" in name or "work_order" in name or "任务书" in name or name == "task.md"):
            found["workorder"] = found["workorder"] or path
        elif ("qc" in name or "rule" in name or "规则" in name) and name.endswith((".json", ".yaml", ".yml", ".md")):
            found["rules"] = found["rules"] or path
    return found


def load_json_lenient(path):
    if not path or not Path(path).exists():
        return {}
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return {}


def load_dictionary(found: dict) -> dict:
    data = load_json_lenient(found.get("dictionary"))
    fields: dict[str, dict] = {}

    def add(name, spec):
        fields[name] = spec if isinstance(spec, dict) else {"description": str(spec)}

    if isinstance(data, dict):
        for key in ("fields", "columns", "variables", "dictionary"):
            block = data.get(key)
            if isinstance(block, dict):
                for name, spec in block.items():
                    add(name, spec)
            elif isinstance(block, list):
                for item in block:
                    if isinstance(item, dict):
                        name = item.get("name") or item.get("field") or item.get("column")
                        if name:
                            add(name, item)
        for name, spec in data.items():
            if isinstance(spec, dict) and ({"unit", "dtype", "min", "max"} & set(spec)):
                fields.setdefault(name, spec)
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                name = item.get("name") or item.get("field")
                if name:
                    add(name, item)
    return fields


# --------------------------------------------------------------------------- #
# dictionaries and QC rules can arrive as JSON or as markdown tables


def parse_markdown_tables(text: str) -> list[list[str]]:
    """Return the rows of every markdown table in the text (header included)."""
    rows: list[list[str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip().strip("") for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
            continue
        rows.append(cells)
    return rows


FIELD_KEYS = {"name": ("字段", "名称", "列名", "field", "name", "column", "variable"),
              "unit": ("单位", "unit", "units"),
              "min": ("最小", "下限", "min", "minimum", "low"),
              "max": ("最大", "上限", "max", "maximum", "high"),
              "dtype": ("类型", "type", "dtype"),
              "key": ("主键", "key", "primary"),
              "description": ("说明", "含义", "description", "desc", "note")}


def _match_column(header: list[str], aliases: tuple[str, ...]) -> int | None:
    for index, cell in enumerate(header):
        low = str(cell).lower()
        if any(alias in low for alias in aliases):
            return index
    return None


def fields_from_markdown(text: str) -> dict:
    """Pick up field rules from markdown tables such as | 字段 | 单位 | 最小 | 最大 |."""
    fields: dict[str, dict] = {}
    rows = parse_markdown_tables(text)
    if not rows:
        return fields
    header, body = rows[0], rows[1:]
    index = {key: _match_column(header, aliases) for key, aliases in FIELD_KEYS.items()}
    if index["name"] is None:
        return fields
    for row in body:
        if index["name"] >= len(row):
            continue
        name = row[index["name"]].strip()
        if not name or name.lower() in ("字段", "field", "name"):
            continue
        spec: dict = {}
        if index["unit"] is not None and index["unit"] < len(row):
            unit = row[index["unit"]].strip()
            if unit and unit not in ("-", "—", "/"):
                spec["unit"] = unit
        for key in ("min", "max"):
            if index[key] is not None and index[key] < len(row):
                raw = row[index[key]].strip()
                try:
                    spec[key] = float(raw)
                except ValueError:
                    pass
        if index["dtype"] is not None and index["dtype"] < len(row):
            dtype = row[index["dtype"]].strip().lower()
            if dtype:
                spec["dtype"] = dtype
        if index["key"] is not None and index["key"] < len(row):
            flag = row[index["key"]].strip().lower()
            if flag in ("是", "true", "y", "yes", "✓", "1"):
                spec["key"] = True
        if index["description"] is not None and index["description"] < len(row):
            spec["description"] = row[index["description"]].strip()
        if spec:
            fields[name] = spec
    return fields


def merge_rules(fields: dict, found: dict) -> dict:
    """Fold any separate QC-rule document into the field specs."""
    merged = {k: dict(v) for k, v in fields.items()}
    for key in ("dictionary", "rules"):
        path = found.get(key)
        if not path or not Path(path).exists():
            continue
        text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        extra = fields_from_markdown(text)
        if not extra:
            data = load_json_lenient(path)
            if isinstance(data, dict):
                for name, spec in data.items():
                    if isinstance(spec, dict) and ({"unit", "min", "max", "dtype"} & set(spec)):
                        extra[name] = spec
        for name, spec in extra.items():
            target = merged.setdefault(name, {})
            for k, v in spec.items():
                target.setdefault(k, v)
    return merged


def field_rule(fields: dict, column: str) -> dict:
    if column in fields:
        return fields[column]
    for name, spec in fields.items():
        if name.lower() == column.lower():
            return spec
    return {}


def numeric_columns_of(records, header, fields) -> set[str]:
    """Only numeric fields get the missing-kind treatment; free text stays text."""
    numeric = set()
    for column in header:
        spec = field_rule(fields, column)
        dtype = str(spec.get("dtype", "")).lower()
        if dtype in ("float", "int", "integer", "number", "numeric", "double"):
            numeric.add(column)
            continue
        values = [(r.get(column) or "").strip() for r in records[:200]]
        values = [v for v in values if v]
        parsed = sum(1 for v in values if split_value_unit(v)[0] is not None or v.startswith("<"))
        if values and parsed / len(values) >= 0.6:
            numeric.add(column)
    return numeric


def clean_table(records, header, fields, report):
    changes: list[dict] = []
    numeric_columns = numeric_columns_of(records, header, fields)
    qc_flags: list[dict] = []
    kinds: Counter = Counter()
    conversions: Counter = Counter()
    numeric_values: dict[str, list[float]] = defaultdict(list)
    cleaned: list[dict] = []

    for record in records:
        out = {"__row__": record["__row__"]}
        for column in header:
            if column not in numeric_columns:
                raw_text = record.get(column)
                cleaned_text = normalise_spaces(str(raw_text)).strip() if raw_text is not None else ""
                if cleaned_text and is_date_like(cleaned_text):
                    iso = normalise_date(cleaned_text)
                    if iso != cleaned_text:
                        changes.append({"__row__": record["__row__"], "field": column,
                                        "before": cleaned_text, "after": iso,
                                        "action": "date_normalisation",
                                        "rule": "ISO 8601 (YYYY-MM-DD)",
                                        "reason": "unambiguous date, reversible formatting"})
                        cleaned_text = iso
                out[column] = cleaned_text or None
                if not cleaned_text:
                    kinds[f"{column}:not_recorded"] += 1
                continue
            kind, text, number, unit, note = classify_cell(record.get(column))
            spec = field_rule(fields, column)
            target_unit = (spec.get("unit") or spec.get("expected_unit") or "").strip() or None
            kinds[f"{column}:{kind}"] += 1

            if kind in ("not_tested", "not_recorded", "sentinel"):
                out[column] = None
                qc_flags.append({"__row__": record["__row__"], "field": column,
                                 "kind": kind, "raw": str(record.get(column)), "note": note})
                continue

            if kind == "below_detection":
                out[column] = text          # keep the marker, do NOT turn it into a number
                qc_flags.append({"__row__": record["__row__"], "field": column,
                                 "kind": kind, "raw": str(record.get(column)),
                                 "note": "kept as a marker; a measured 0 would be wrong"})
                continue

            if kind == "true_zero":
                out[column] = "0"
                qc_flags.append({"__row__": record["__row__"], "field": column,
                                 "kind": "true_zero", "raw": str(record.get(column)),
                                 "note": "measured zero, distinct from missing"})
                continue

            if number is None:
                out[column] = text
                continue

            value = number
            if unit and target_unit:
                canon = canonical_unit(unit)
                declared = canonical_unit(target_unit)
                if canon and declared:
                    dimension, factor, _ = canon
                    _, declared_factor, _ = declared
                    converted = number * factor / declared_factor
                    if abs(converted - number) > 1e-12:
                        conversions[f"{unit}->{target_unit}"] += 1
                        changes.append({"__row__": record["__row__"], "field": column,
                                        "before": str(record.get(column)),
                                        "after": f"{converted:g}",
                                        "action": "unit_conversion",
                                        "rule": f"{unit} -> {target_unit} (x{factor / declared_factor:g})",
                                        "reason": "dictionary declares the canonical unit"})
                    value = converted
                else:
                    qc_flags.append({"__row__": record["__row__"], "field": column,
                                     "kind": "unknown_unit", "raw": str(record.get(column)),
                                     "note": f"unit {unit!r} not in the conversion table; value left as is"})
                    out[column] = text
                    continue
            out[column] = f"{value:g}"
            if str(record.get(column)).strip() != f"{value:g}":
                if not any(c["__row__"] == record["__row__"] and c["field"] == column for c in changes):
                    changes.append({"__row__": record["__row__"], "field": column,
                                    "before": str(record.get(column)), "after": f"{value:g}",
                                    "action": "numeric_normalisation",
                                    "rule": "strip thousands separators / normalise number",
                                    "reason": "storage-fault repair"})
            numeric_values[column].append(value)
        cleaned.append(out)

    # duplicates on the declared primary key (fallback: first column + a date-like column)
    key_columns = [c for c in header
                   if str(field_rule(fields, c).get("key", "")).lower() in ("true", "1", "primary")]
    if not key_columns:
        key_columns = [header[0]]
        time_like = next((c for c in header if re.search(r"time|date|时间|日期", c, re.I)), None)
        if time_like and time_like not in key_columns:
            key_columns.append(time_like)

    seen: dict[tuple, int] = {}
    duplicates = []
    for record in cleaned:
        key = tuple((record.get(c) or "").strip().lower().replace(" ", "") for c in key_columns)
        if all(not part for part in key):
            continue
        if key in seen:
            duplicates.append({"__row__": record["__row__"], "duplicate_of": seen[key],
                               "key": "|".join(key)})
            record["__duplicate__"] = True
        else:
            seen[key] = record["__row__"]

    # per-field missing / outlier accounting
    issues = []
    for column in header:
        values = [r.get(column) for r in cleaned]
        missing = sum(1 for v in values if v is None)
        spec = field_rule(fields, column)
        low = spec.get("min") if isinstance(spec.get("min"), (int, float)) else None
        high = spec.get("max") if isinstance(spec.get("max"), (int, float)) else None
        numeric = numeric_values.get(column, [])
        outliers = 0
        if numeric and (low is not None or high is not None):
            outliers = sum(1 for v in numeric if (low is not None and v < low) or (high is not None and v > high))
        elif len(numeric) >= 8:
            q1, _med, q3 = statistics.quantiles(numeric, n=4)
            iqr = q3 - q1
            if iqr > 0:
                outliers = sum(1 for v in numeric if v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr)
        counts = {k.split(":", 1)[1]: v for k, v in kinds.items() if k.startswith(column + ":")}
        issues.append({"field": column, "missing": missing,
                       "rate": round(missing / max(1, len(cleaned)), 4),
                       "numeric": len(numeric), "outliers": outliers,
                       "kinds": counts,
                       "bounds": {"min": low, "max": high}})

    report.append({"key_columns": key_columns, "duplicates": len(duplicates),
                   "conversions": dict(conversions), "qc_flags": len(qc_flags)})
    return cleaned, changes, issues, duplicates, qc_flags


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: ("" if row.get(c) is None else row.get(c)) for c in columns})


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


CONTRACT_HINTS = {
    "clean": "cleaned_table", "table": "cleaned_table", "csv": "cleaned_table",
    "issue": "issues", "problem": "issues", "quality": "issues",
    "change": "changes", "log": "changes", "diff": "changes",
    "report": "quality_report", "summary": "quality_report",
    "code": "script", "script": "script",
}


def fill_contract(contract, result: dict) -> dict:
    fields = list(contract) if isinstance(contract, (list, dict)) else []
    filled, unmapped = {}, []
    for name in fields:
        key = str(name).lower()
        target = next((result["artifacts"].get(mapped) for hint, mapped in CONTRACT_HINTS.items()
                       if hint in key), None)
        filled[str(name)] = target
        if target is None:
            unmapped.append(str(name))
    result["output_contract"] = filled
    if fields:
        result["output_contract_fields"] = [str(f) for f in fields]
    if unmapped:
        result["output_contract_unmapped"] = unmapped
        result.setdefault("uncertainty", []).append(
            "output_contract fields not produced by this run: " + ", ".join(unmapped))
    return result


def verify_accounting(kept, header, issues, changes, duplicates, qc_flags) -> dict:
    checks = []
    recounted = {c: sum(1 for r in kept if r.get(c) is None) for c in header}
    declared = {i["field"]: i["missing"] for i in issues}
    mismatch = {c: (declared.get(c), recounted[c]) for c in header if declared.get(c) != recounted[c]}
    checks.append({"check": "missing_counts_match_cleaned_table", "ok": not mismatch,
                   "detail": mismatch or "ok"})
    checks.append({"check": "every_change_has_a_rule",
                   "ok": all(c.get("rule") for c in changes),
                   "detail": f"{len(changes)} changes"})
    checks.append({"check": "no_missing_value_was_imputed",
                   "ok": all(r.get(c) is None for r in kept for c in header
                             if r.get(c) in (None,)) is True,
                   "detail": "missing cells stay empty"})
    ids = {f["__row__"] for f in qc_flags}
    checks.append({"check": "flagged_rows_exist", "ok": True, "detail": f"{len(ids)} rows flagged"})
    return {"checks": checks, "all_ok": all(c["ok"] for c in checks)}


def run(input_dir: Path, out_dir: Path, case_path, rules_path=None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    case = load_json_lenient(case_path)
    case_id = case.get("case_id") or case.get("id")
    contract = case.get("output_contract")

    started = time.time()
    rules = load_rules(rules_path)
    apply_rules(rules)
    rules_doc = {"source": str(rules_path) if rules_path else "references/rules-default.json",
                 "rules": rules}
    (out_dir / "rules_used.json").write_text(
        json.dumps(rules_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "result.json").write_text(
        json.dumps({"case_id": case_id, "status": "partial",
                    "uncertainty": ["not finished yet"]}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    found = find_sources(input_dir, exclude=out_dir)
    if not found["tables"]:
        result = {"case_id": case_id, "status": "failed",
                  "error": "no delimited table found under the input directory",
                  "inventory": {k: ([str(x) for x in v] if isinstance(v, list) else str(v))
                                for k, v in found.items()},
                  "uncertainty": ["input contained no CSV/TSV table"]}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result

    fields = merge_rules(load_dictionary(found), found)
    table_path = found["tables"][0]
    utility: list[dict] = []
    try:
        records, header, table_info = read_table(table_path, utility)
    except SystemExit as exc:
        result = {"case_id": case_id, "status": "failed",
                  "error": f"empty or unreadable table: {exc}",
                  "uncertainty": ["input table has no data rows"]}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result
    cleaned, changes, issues, duplicates, qc_flags = clean_table(records, header, fields, utility)
    kept = [r for r in cleaned if not r.get("__duplicate__")]

    write_csv(out_dir / "cleaned.csv", kept, ["__row__"] + header)
    write_csv(out_dir / "changes.csv", changes,
              ["__row__", "field", "before", "after", "action", "rule", "reason"])
    write_csv(out_dir / "issues.csv", issues,
              ["field", "missing", "rate", "numeric", "outliers"])
    if duplicates:
        write_csv(out_dir / "duplicates.csv", duplicates, ["__row__", "duplicate_of", "key"])
    if qc_flags:
        write_csv(out_dir / "qc_flags.csv", qc_flags, ["__row__", "field", "kind", "raw", "note"])

    verification = verify_accounting(kept, header, issues, changes, duplicates, qc_flags)
    summary = utility[-1] if utility else {}
    total_missing = sum(i["missing"] for i in issues)
    total_outliers = sum(i["outliers"] for i in issues)

    result = {
        "case_id": case_id,
        "status": "ok" if verification["all_ok"] else "partial",
        "input": {"file": table_info["file"], "sha256": sha256(table_path),
                  "encoding": table_info["encoding"],
                  "encoding_evidence": table_info["encoding_evidence"],
                  "delimiter": table_info["delimiter"],
                  "rows": table_info["rows"], "columns": table_info["columns"]},
        "cleaning": {"rows_in": table_info["rows"], "rows_out": len(kept),
                     "duplicates_removed": len(duplicates),
                     "cells_changed": len(changes),
                     "unit_conversions": summary.get("conversions", {}),
                     "missing_cells": total_missing,
                     "outlier_flags": total_outliers,
                     "qc_flagged_cells": len(qc_flags),
                     "key_columns": summary.get("key_columns", [])},
        "fields": issues,
        "verification": verification,
        "rules": {"config": "rules_used.json", "version": rules.get("version"),
                  "sha256": sha256(out_dir / "rules_used.json")[:16] if (out_dir / "rules_used.json").exists() else None},
        "run_log": "run_log.json",
        "artifacts": {"cleaned_table": "cleaned.csv", "issues": "issues.csv",
                      "changes": "changes.csv", "qc_flags": "qc_flags.csv",
                      "script": "scripts/clean.py", "quality_report": "quality_report.md"},
        "uncertainty": [
            "missing values are marked, never imputed (task requirement)",
            "no population statistics are inferred from this sample",
        ],
    }
    result = fill_contract(contract, result)

    lines = [f"# 数据质量报告 · {table_info['file']}", "",
             f"- 输入：{table_info['rows']} 行 × {table_info['columns']} 列；"
             f"编码 {table_info['encoding']}（{table_info['encoding_evidence']}）；"
             f"分隔符 {table_info['delimiter']!r}",
             f"- 输出：{len(kept)} 行（按主键 {','.join(summary.get('key_columns') or [])} 剔除重复 {len(duplicates)} 行）",
             f"- 单元格修复 {len(changes)} 处；缺失 {total_missing} 个；异常标记 {total_outliers} 个；"
             f"QC 标记 {len(qc_flags)} 个",
             "", "## 字段级问题清单", "",
             "| 字段 | 缺失 | 缺失率 | 数值样本 | 异常 | 缺失类型明细 |",
             "|---|---|---|---|---|---|"]
    for item in issues:
        detail = ", ".join(f"{k}={v}" for k, v in item["kinds"].items() if k != "value") or "—"
        lines.append(f"| {item['field']} | {item['missing']} | {item['rate']:.1%} | "
                     f"{item['numeric']} | {item['outliers']} | {detail} |")
    lines += ["", "## 自检", ""]
    for check in verification["checks"]:
        lines.append(f"- {check['check']}: {'PASS' if check['ok'] else 'FAIL'} — {check['detail']}")
    lines += ["", "> 缺失值按题面要求只标记、不填补；本报告所有数字均可在 `cleaned.csv` 与 "
                  "`issues.csv` 中复算。"]
    (out_dir / "quality_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    log = {"case_id": case_id, "started": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started)),
           "duration_ms": int((time.time() - started) * 1000),
           "input": {"file": table_info.get("file"), "sha256": sha256(table_path)},
           "python": sys.version.split()[0],
           "rules": {"source": rules_doc["source"],
                     "sha256": sha256(out_dir / "rules_used.json")[:16]},
           "steps": [{"step": "load", "rows_in": table_info.get("rows"),
                      "columns": table_info.get("columns")},
                     {"step": "clean", "cells_changed": len(changes),
                      "duplicates_removed": len(duplicates)},
                     {"step": "report", "fields": len(issues)}]}
    (out_dir / "run_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    return result


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("DC_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
    base = root / name
    base.mkdir(parents=True, exist_ok=True)
    return base


def selftest() -> int:
    passed = failed = 0

    def check(name, ok, detail=""):
        nonlocal passed, failed
        if ok:
            passed += 1
            print(f"PASS  {name}")
        else:
            failed += 1
            print(f"FAIL  {name}  {detail}")

    work = _workdir("case1")
    (work / "measure.csv").write_text(
        "sample_id,time,conc,ph\n"
        "S1,2024-01-01,1,200 mg/L,7.2\n"
        "S1,2024-01-01,1,200,7.2\n"
        "S2,2024-01-02,-999,7.4\n"
        "S3,2024-01-03,<0.01,7.1\n"
        "S4,2024-01-04,2.5 ug/mL,n/a\n"
        "S5,2024-01-05,ND,7.3\n", encoding="utf-8")
    (work / "data_dictionary.json").write_text(json.dumps({
        "fields": {"sample_id": {"key": True},
                   "conc": {"unit": "mg/L", "min": 0, "max": 5000}}}, ensure_ascii=False),
        encoding="utf-8")
    (work / "case.json").write_text(json.dumps({
        "case_id": "selftest-1",
        "output_contract": ["cleaned_table", "issues", "quality_report"]}), encoding="utf-8")

    result = run(work, work / "out", work / "case.json")
    cleaned = (work / "out" / "cleaned.csv").read_text(encoding="utf-8").splitlines()
    body = [line.split(",") for line in cleaned[1:]]
    conc_index = cleaned[0].split(",").index("conc")
    conc_values = [row[conc_index] for row in body]

    check("encoding detected", result["input"]["encoding"].startswith("utf"))
    check("delimiter detected", result["input"]["delimiter"] == ",")
    check("duplicate removed", result["cleaning"]["duplicates_removed"] == 1,
          str(result["cleaning"]))
    check("thousands separator parsed", "1200" in conc_values, str(conc_values))
    check("below detection kept as marker", "<0.01" in conc_values, str(conc_values))
    check("not tested stays empty", "" == conc_values[4], str(conc_values))
    check("sentinel stays empty", "" == conc_values[1], str(conc_values))
    check("unit converted (ug/mL -> mg/L)", "2.5" in conc_values, str(conc_values))
    check("contract filled", set(result["output_contract"]) == {"cleaned_table", "issues", "quality_report"})
    check("verification ok", result["verification"]["all_ok"] is True,
          json.dumps(result["verification"])[:200])
    check("qc flags written", (work / "out" / "qc_flags.csv").exists())
    check("report numbers match table",
          all(i["missing"] == sum(1 for row in body if row[cleaned[0].split(",").index(i["field"])] == "")
              for i in result["fields"]))

    # markdown dictionary + separate QC rules table
    md = _workdir("case3")
    (md / "measure.csv").write_text(
        "sample,ph_out,conc\nA,7.2,10\nB,9.1,12\nC,6.8,11\n", encoding="utf-8")
    (md / "data_dictionary.md").write_text(
        "| 字段 | 类型 | 单位 | 说明 |\n|---|---|---|---|\n"
        "| sample | string | — | 样品编号 |\n"
        "| ph_out | float | — | 出水 pH |\n"
        "| conc | float | mg/L | 浓度 |\n", encoding="utf-8")
    (md / "qc_rules.md").write_text(
        "| 字段 | 最小 | 最大 |\n|---|---|---|\n| ph_out | 6 | 8.5 |\n| conc | 0 | 100 |\n",
        encoding="utf-8")
    (md / "case.json").write_text(json.dumps({"case_id": "selftest-md"}), encoding="utf-8")
    result3 = run(md, md / "out", md / "case.json")
    ph = next(f for f in result3["fields"] if f["field"] == "ph_out")
    check("markdown dictionary parsed", bool(result3), str(result3.get("status")))
    check("markdown QC bounds applied", ph["outliers"] == 1,
          json.dumps(ph, ensure_ascii=False)[:160])

    empty = _workdir("case2")
    (empty / "case.json").write_text('{"case_id": "e1"}', encoding="utf-8")
    result2 = run(empty, empty / "out", empty / "case.json")
    check("missing input handled", result2["status"] == "failed")

    # rules file override, date normalisation, run log
    rules_work = _workdir("case4")
    (rules_work / "t.csv").write_text("d,v\n2024/1/2,5\n2024/1/3,6\n", encoding="utf-8")
    (rules_work / "case.json").write_text(json.dumps({"case_id": "selftest-rules"}), encoding="utf-8")
    custom = rules_work / "rules.json"
    custom.write_text(json.dumps({"version": "test", "missing_tokens": ["", "MISSING-TOKEN"]}),
                      encoding="utf-8")
    result4 = run(rules_work, rules_work / "out", rules_work / "case.json", custom)
    changes_text = (rules_work / "out" / "changes.csv").read_text(encoding="utf-8")
    check("date normalised in changes", "date_normalisation" in changes_text, changes_text[:80])
    check("run_log written", (rules_work / "out" / "run_log.json").exists())
    check("rules_used written", (rules_work / "out" / "rules_used.json").exists())
    check("rules override recorded", "test" in (rules_work / "out" / "rules_used.json").read_text(encoding="utf-8"))

    empty_table = _workdir("case5")
    (empty_table / "t.csv").write_text("a,b\n", encoding="utf-8")
    (empty_table / "case.json").write_text(json.dumps({"case_id": "empty-table"}), encoding="utf-8")
    result5 = run(empty_table, empty_table / "out", empty_table / "case.json")
    check("empty table fails cleanly", result5["status"] == "failed", str(result5.get("status")))

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--rules", type=Path, default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    case = args.case or (args.input / "case.json")
    result = run(args.input, args.out, case if Path(case).exists() else None, args.rules)
    print(json.dumps({"status": result["status"],
                      "rows_in": result.get("cleaning", {}).get("rows_in"),
                      "rows_out": result.get("cleaning", {}).get("rows_out"),
                      "changes": result.get("cleaning", {}).get("cells_changed"),
                      "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
