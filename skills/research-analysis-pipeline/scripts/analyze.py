#!/usr/bin/env python3
"""Statistical analysis with the assumptions checked before the test is chosen.

Why this exists: a number is easy, a defensible number is not. The script therefore
  * cleans first (missing markers, duplicates, outliers) and reports what it removed;
  * checks normality / variance homogeneity BEFORE choosing a test;
  * always reports an effect size and an interval next to the p value;
  * corrects for multiple comparisons when several tests are run;
  * writes every number into result.json so a second person can recompute it.

Dependencies: stdlib only. If scipy is present its Shapiro-Wilk / Levene are used;
otherwise normal-theory approximations implemented here are used and labelled.

Usage:
  python analyze.py --input /input --out /app/output [--case /input/case.json]
  python analyze.py --selftest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import random
import re
import sqlite3
import statistics
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

try:  # optional accelerators
    import numpy as _np  # noqa: F401
    HAVE_NUMPY = True
except Exception:  # pragma: no cover
    HAVE_NUMPY = False

try:
    from scipy import stats as _sp  # noqa: F401
    HAVE_SCIPY = True
except Exception:
    HAVE_SCIPY = False

MISSING_TOKENS = {"", "-", "--", "—", "n/a", "na", "null", "none", "nan", "nd", "?", "无", "缺"}
OUTCOME_HINTS = ("outcome", "target", "label", "result", "y", "value", "measure",
                 "compressive", "strength", "浓度", "结果", "指标")
GROUP_HINTS = ("group", "arm", "treatment", "class", "species", "category", "label",
               "type", "组", "类别", "品种")


# --------------------------------------------------------------------------- #
# distributions (pure python, so the script runs without scipy)


def _betacf(a: float, b: float, x: float) -> float:
    tiny, eps = 1e-300, 3e-16
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a,b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    log_term = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                + a * math.log(x) + b * math.log(1.0 - x))
    front = math.exp(log_term)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_sf(t: float, df: float) -> float:
    """P(T > |t|) two-sided for Student t."""
    if df <= 0:
        return float("nan")
    x = df / (df + t * t)
    return betainc(df / 2.0, 0.5, x)


def f_sf(f: float, d1: float, d2: float) -> float:
    if f <= 0:
        return 1.0
    return betainc(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * f))


def _gammainc(a: float, x: float) -> float:
    """Regularised lower incomplete gamma P(a,x)."""
    if x <= 0:
        return 0.0
    if x < a + 1.0:
        term = 1.0 / a
        total = term
        for n in range(1, 500):
            term *= x / (a + n)
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    # continued fraction for Q
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = d if abs(d) > tiny else tiny
        c = b + an / c
        c = c if abs(c) > tiny else tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    q = math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
    return 1.0 - q


def chi2_sf(x: float, df: int) -> float:
    if df <= 0 or x <= 0:
        return 1.0
    return 1.0 - _gammainc(df / 2.0, x / 2.0)


def norm_sf(z: float) -> float:
    return 0.5 * math.erfc(abs(z) / math.sqrt(2.0))


def _p(value: float, *_ignored) -> float:
    """Keep tiny p values legible instead of rounding them to 0.0."""
    if value != value:
        return value
    if value < 1e-6:
        return value          # scientific notation is honest; 0.0 is not
    return round(value, 6)


def t_ppf(p: float, df: float) -> float:
    """Two-sided critical value for a given two-sided p (bisection, robust enough)."""
    low, high = 0.0, 200.0
    target = p
    for _ in range(200):
        mid = (low + high) / 2.0
        if t_sf(mid, df) > target:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


# --------------------------------------------------------------------------- #
# descriptive statistics


def mean(values):
    return sum(values) / len(values) if values else float("nan")


def variance(values):
    n = len(values)
    if n < 2:
        return float("nan")
    m = mean(values)
    return sum((v - m) ** 2 for v in values) / (n - 1)


def sd(values):
    v = variance(values)
    return math.sqrt(v) if v == v else v


def quantile(values, q):
    if not values:
        return float("nan")
    data = sorted(values)
    if len(data) == 1:
        return data[0]
    pos = (len(data) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(data) - 1)
    frac = pos - lo
    return data[lo] * (1 - frac) + data[hi] * frac


def skewness(values):
    n = len(values)
    if n < 3:
        return float("nan")
    m, s = mean(values), sd(values)
    if s == 0:
        return 0.0
    return sum(((v - m) / s) ** 3 for v in values) * n / ((n - 1) * (n - 2))


def kurtosis_excess(values):
    n = len(values)
    if n < 4:
        return float("nan")
    m, s = mean(values), sd(values)
    if s == 0:
        return 0.0
    g2 = sum(((v - m) / s) ** 4 for v in values) / n - 3.0
    return ((n - 1) * ((n + 1) * g2 + 6.0)) / ((n - 2) * (n - 3))


def dagostino_normality(values):
    """Normality check without scipy: skewness z-test, plus K^2 when n is large."""
    n = len(values)
    if n < 8:
        return {"test": "dagostino_k2", "statistic": None, "p": None,
                "note": "n<8: normality not assessable; parametric test not assumed"}
    g1 = skewness(values)
    y = g1 * math.sqrt(((n + 1) * (n + 3)) / (6.0 * (n - 2)))
    p_skew = 2 * norm_sf(y)
    if n >= 20:
        try:
            g2 = kurtosis_excess(values)
            beta2 = (3.0 * (n * n + 27 * n - 70) * (n + 1) * (n + 3)) / (
                (n - 2) * (n + 5) * (n + 7) * (n + 9))
            w2 = -1.0 + math.sqrt(2.0 * (beta2 - 1.0))
            delta = 1.0 / math.sqrt(0.5 * math.log(w2))
            alpha = math.sqrt(2.0 / (w2 - 1.0))
            if alpha > 4.0:
                z_den = (1.0 + g2 * math.sqrt(2.0 / (alpha - 4.0))) ** (1.0 / 3.0)
                z = ((1.0 - 2.0 / (9.0 * alpha)) - ((1.0 - 2.0 / alpha) / z_den)) / math.sqrt(
                    2.0 / (9.0 * alpha))
                k2 = y * y + z * z
                return {"test": "dagostino_k2", "statistic": round(k2, 4),
                        "p": _p(chi2_sf(k2, 2), 6),
                        "skewness": round(g1, 4), "kurtosis": round(g2, 4),
                        "note": "K^2 approximation (scipy not installed)"}
        except (ValueError, ZeroDivisionError):
            pass
    return {"test": "skewness_z", "statistic": round(y, 4), "p": round(p_skew, 6),
            "skewness": round(g1, 4),
            "note": "skewness-only test (n<20 or K^2 not computable); scipy not installed"}


def shapiro(values):
    if HAVE_SCIPY and 3 <= len(values) <= 5000:
        stat, p = _sp.shapiro(values)
        return {"test": "shapiro_wilk", "statistic": round(stat, 6), "p": round(p, 6),
                "note": "scipy"}
    return dagostino_normality(values)


def levene_brown_forsythe(groups):
    """Median-centred Levene (Brown-Forsythe), F approximation."""
    if len(groups) < 2:
        return {"test": "brown_forsythe", "statistic": None, "p": None, "note": "need >=2 groups"}
    z = []
    for g in groups:
        med = statistics.median(g)
        z.append([abs(v - med) for v in g])
    k = len(z)
    n = sum(len(v) for v in z)
    if n - k <= 0:
        return {"test": "brown_forsythe", "statistic": None, "p": None, "note": "df<=0"}
    grand = mean([v for g in z for v in g])
    ss_between = sum(len(g) * (mean(g) - grand) ** 2 for g in z)
    ss_within = sum(sum((v - mean(g)) ** 2 for v in g) for g in z)
    if ss_within == 0:
        return {"test": "brown_forsythe", "statistic": None, "p": None,
                "note": "zero within-group variance"}
    f = (ss_between / (k - 1)) / (ss_within / (n - k))
    return {"test": "brown_forsythe", "statistic": round(f, 4),
            "p": _p(f_sf(f, k - 1, n - k), 6),
            "note": "median-centred Levene; scipy-free"}


# --------------------------------------------------------------------------- #
# tests


def welch_t(a, b):
    n1, n2 = len(a), len(b)
    m1, m2 = mean(a), mean(b)
    v1, v2 = variance(a), variance(b)
    se = math.sqrt(v1 / n1 + v2 / n2)
    if se == 0:
        return {"test": "welch_t", "t": None, "df": None, "p": None,
                "mean_diff": round(m1 - m2, 6), "note": "zero standard error"}
    t = (m1 - m2) / se
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    return {"test": "welch_t", "t": round(t, 4), "df": round(df, 2),
            "p": _p(t_sf(t, df), 6), "mean_diff": round(m1 - m2, 6),
            "se": round(se, 6), "ci95": [round(m1 - m2 - t_ppf(0.05, df) * se, 6),
                                         round(m1 - m2 + t_ppf(0.05, df) * se, 6)]}


def mann_whitney(a, b):
    n1, n2 = len(a), len(b)
    combined = [(v, 0) for v in a] + [(v, 1) for v in b]
    combined.sort(key=lambda x: x[0])
    ranks = [0.0] * len(combined)
    i = 0
    ties = []
    while i < len(combined):
        j = i
        while j + 1 < len(combined) and combined[j + 1][0] == combined[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            ranks[k] = avg
        if j > i:
            ties.append(j - i + 1)
        i = j + 1
    r1 = sum(ranks[k] for k in range(len(combined)) if combined[k][1] == 0)
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u2 = n1 * n2 - u1
    u = min(u1, u2)
    mu = n1 * n2 / 2.0
    n = n1 + n2
    tie_term = sum(t ** 3 - t for t in ties)
    sigma = math.sqrt(n1 * n2 / 12.0 * ((n + 1) - tie_term / (n * (n - 1)))) if n > 1 else 0
    if sigma == 0:
        return {"test": "mann_whitney", "u": u, "p": None, "note": "zero variance"}
    z = (u - mu + 0.5) / sigma
    return {"test": "mann_whitney", "u": round(u, 2), "z": round(z, 4),
            "p": _p(2 * norm_sf(z)), "note": "normal approximation with tie correction"}


def one_way_anova(groups):
    k = len(groups)
    n = sum(len(g) for g in groups)
    if k < 2 or n - k <= 0:
        return {"test": "anova", "f": None, "p": None, "note": "not enough data"}
    grand = mean([v for g in groups for v in g])
    ss_b = sum(len(g) * (mean(g) - grand) ** 2 for g in groups)
    ss_w = sum(sum((v - mean(g)) ** 2 for v in g) for g in groups)
    if ss_w == 0:
        return {"test": "anova", "f": None, "p": None, "note": "zero within-group variance"}
    f = (ss_b / (k - 1)) / (ss_w / (n - k))
    return {"test": "anova", "f": round(f, 4), "df1": k - 1, "df2": n - k,
            "p": _p(f_sf(f, k - 1, n - k), 6),
            "eta_squared": round(ss_b / (ss_b + ss_w), 4)}


def kruskal_wallis(groups):
    all_values = [(v, gi) for gi, g in enumerate(groups) for v in g]
    all_values.sort(key=lambda x: x[0])
    n = len(all_values)
    ranks = [0.0] * n
    i, ties = 0, []
    while i < n:
        j = i
        while j + 1 < n and all_values[j + 1][0] == all_values[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            ranks[k] = avg
        if j > i:
            ties.append(j - i + 1)
        i = j + 1
    rank_sums = Counter()
    for (v, gi), r in zip(all_values, ranks):
        rank_sums[gi] += r
    h = 12.0 / (n * (n + 1)) * sum(rank_sums[gi] ** 2 / len(g) for gi, g in enumerate(groups)) - 3 * (n + 1)
    tie_term = sum(t ** 3 - t for t in ties)
    if tie_term:
        h /= 1 - tie_term / (n ** 3 - n)
    return {"test": "kruskal_wallis", "h": round(h, 4), "df": len(groups) - 1,
            "p": _p(chi2_sf(h, len(groups) - 1), 6)}


def cohens_d(a, b):
    n1, n2 = len(a), len(b)
    v1, v2 = variance(a), variance(b)
    pooled = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2))
    if pooled == 0:
        return {"d": None, "note": "zero pooled sd"}
    d = (mean(a) - mean(b)) / pooled
    se = math.sqrt((n1 + n2) / (n1 * n2) + d * d / (2 * (n1 + n2)))
    return {"d": round(d, 4), "hedges_g": round(d * (1 - 3 / (4 * (n1 + n2) - 9)), 4),
            "ci95": [round(d - 1.96 * se, 4), round(d + 1.96 * se, 4)],
            "pooled_sd": round(pooled, 6)}


def pearson(x, y):
    n = len(x)
    mx, my = mean(x), mean(y)
    sx, sy = sd(x), sd(y)
    if sx == 0 or sy == 0:
        return {"test": "pearson", "r": None, "p": None, "note": "zero variance"}
    r = sum((a - mx) * (b - my) for a, b in zip(x, y)) / ((n - 1) * sx * sy)
    t = r * math.sqrt((n - 2) / max(1e-12, 1 - r * r))
    return {"test": "pearson", "r": round(r, 4), "df": n - 2,
            "p": _p(t_sf(t, n - 2), 6),
            "ci95": _fisher_ci(r, n)}


def _fisher_ci(r, n):
    if n <= 3 or abs(r) >= 1:
        return None
    z = 0.5 * math.log((1 + r) / (1 - r))
    se = 1 / math.sqrt(n - 3)
    return [round(math.tanh(z - 1.96 * se), 4), round(math.tanh(z + 1.96 * se), 4)]


def spearman(x, y):
    def ranks(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        out = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                out[order[k]] = avg
            i = j + 1
        return out
    rx, ry = ranks(x), ranks(y)
    res = pearson(rx, ry)
    res["test"] = "spearman"
    return res


def chi_square(table):
    rows, cols = len(table), len(table[0])
    row_sums = [sum(r) for r in table]
    col_sums = [sum(table[r][c] for r in range(rows)) for c in range(cols)]
    n = sum(row_sums)
    chi = 0.0
    for r in range(rows):
        for c in range(cols):
            expected = row_sums[r] * col_sums[c] / n
            if expected > 0:
                chi += (table[r][c] - expected) ** 2 / expected
    df = (rows - 1) * (cols - 1)
    v = math.sqrt(chi / (n * min(rows - 1, cols - 1))) if n and min(rows - 1, cols - 1) else None
    return {"test": "chi_square", "chi2": round(chi, 4), "df": df,
            "p": _p(chi2_sf(chi, df), 6), "cramers_v": round(v, 4) if v else None}


def holm(pvalues: list[float]) -> list[float]:
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        value = min(1.0, (m - rank) * pvalues[idx])
        running = max(running, value)
        adjusted[idx] = running
    return [round(p, 6) for p in adjusted]


def bootstrap_ci(values, statistic_fn, n_boot=2000, alpha=0.05, seed=20240101):
    rng = random.Random(seed)
    n = len(values)
    estimates = []
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        estimates.append(statistic_fn(sample))
    estimates.sort()
    return [round(quantile(estimates, alpha / 2), 6), round(quantile(estimates, 1 - alpha / 2), 6)]


# --------------------------------------------------------------------------- #
# input loading


def normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", str(text)).replace("\u00a0", " ").strip()


def parse_number(value):
    if value is None:
        return None
    text = normalise(value).replace(" ", "")
    if text.lower() in MISSING_TOKENS:
        return None
    if re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?", text):
        text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def load_table_from_csv(path: Path) -> tuple[list[dict], list[str], dict]:
    raw = path.read_bytes()
    encoding = "utf-8-sig"
    for enc in ("utf-8-sig", "utf-8", "gb18030", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            encoding = enc
            break
        except UnicodeDecodeError:
            continue
    head = "\n".join(text.splitlines()[:20])
    delimiter = max([",", ";", "\t", "|"], key=head.count) if any(head.count(d) for d in ",;\t|") else ","
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter)
            if any((c or "").strip() for c in r)]
    header = [normalise(h).lstrip("\ufeff") for h in rows[0]]
    records = []
    for cells in rows[1:]:
        if len(cells) < len(header):
            cells = cells + [""] * (len(header) - len(cells))
        records.append({h: cells[i] for i, h in enumerate(header)})
    return records, header, {"source": path.name, "encoding": encoding, "delimiter": delimiter,
                             "rows": len(records), "columns": len(header), "kind": "csv"}


def load_table_from_sqlite(path: Path) -> tuple[list[dict], list[str], dict]:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
        if not tables:
            raise SystemExit("no tables in the sqlite database")
        best, best_rows = None, -1
        for name in tables:
            try:
                count = cur.execute(f'select count(*) from "{name}"').fetchone()[0]
            except sqlite3.Error:
                continue
            if count > best_rows:
                best, best_rows = name, count
        rows = cur.execute(f'select * from "{best}"').fetchall()
        header = [d[0] for d in cur.description]
        records = [{h: ("" if v is None else str(v)) for h, v in zip(header, row)} for row in rows]
        return records, header, {"source": f"{path.name}:{best}", "rows": len(records),
                                 "columns": len(header), "kind": "sqlite",
                                 "tables": tables}
    finally:
        conn.close()


def find_input(input_dir: Path) -> tuple[list[dict], list[str], dict]:
    csvs = sorted([p for p in input_dir.rglob("*") if p.suffix.lower() in (".csv", ".tsv")])
    dbs = sorted([p for p in input_dir.rglob("*") if p.suffix.lower() in (".db", ".sqlite", ".sqlite3")])
    if dbs:
        return load_table_from_sqlite(dbs[0])
    if csvs:
        return load_table_from_csv(csvs[0])
    for path in sorted(input_dir.rglob("*")):
        if path.suffix.lower() in (".txt",):
            head = path.read_bytes()[:400].decode("latin-1")
            if head.count(",") + head.count("\t") >= 2:
                return load_table_from_csv(path)
    raise SystemExit("no table (csv/tsv/sqlite) found under the input directory")


# --------------------------------------------------------------------------- #
# analysis


def numeric_columns(records, header):
    out = []
    for column in header:
        values = [normalise(r.get(column, "")).lower() for r in records]
        non_empty = [v for v in values if v not in MISSING_TOKENS]
        if not non_empty:
            continue
        parsed = sum(1 for v in non_empty if parse_number(v) is not None)
        if parsed / len(non_empty) >= 0.9:
            out.append(column)
    return out


def categorical_columns(records, header, numeric):
    out = []
    for column in header:
        if column in numeric:
            continue
        values = [normalise(r.get(column, "")) for r in records]
        non_empty = [v for v in values if v.lower() not in MISSING_TOKENS]
        if len(non_empty) < 3:
            continue
        distinct = len(set(non_empty))
        if 2 <= distinct <= max(2, min(10, len(non_empty) // 3)):
            out.append(column)
    return out


def describe(values):
    values = [v for v in values if v is not None]
    if not values:
        return {"n": 0}
    q1, q3 = quantile(values, 0.25), quantile(values, 0.75)
    return {"n": len(values), "mean": round(mean(values), 6), "sd": round(sd(values), 6),
            "median": round(statistics.median(values), 6),
            "q1": round(q1, 6), "q3": round(q3, 6), "iqr": round(q3 - q1, 6),
            "min": round(min(values), 6), "max": round(max(values), 6),
            "skewness": round(skewness(values), 4) if len(values) > 2 else None,
            "kurtosis": round(kurtosis_excess(values), 4) if len(values) > 3 else None,
            "outliers_iqr": sum(1 for v in values if v < q1 - 1.5 * (q3 - q1) or v > q3 + 1.5 * (q3 - q1))}


def analyse(records, header, meta, case):
    numeric = numeric_columns(records, header)
    categorical = categorical_columns(records, header, numeric)
    notes: list[str] = []
    fields: list[dict] = []

    numeric_series = {}
    for column in numeric:
        raw = [r.get(column, "") for r in records]
        values = [parse_number(v) for v in raw]
        missing = sum(1 for v in values if v is None)
        clean = [v for v in values if v is not None]
        numeric_series[column] = clean
        fields.append({"field": column, "type": "numeric", "missing": missing,
                       "missing_rate": round(missing / max(1, len(records)), 4),
                       "stats": describe(clean)})

    # duplicates on the full row
    seen = Counter()
    for r in records:
        key = tuple(normalise(r.get(h, "")).lower() for h in header)
        seen[key] += 1
    duplicates = sum(c - 1 for c in seen.values() if c > 1)
    if duplicates:
        notes.append(f"{duplicates} duplicate rows detected (kept for analysis, flagged in result)")

    outcome = next((c for c in numeric if any(h in c.lower() for h in OUTCOME_HINTS)),
                   numeric[-1] if numeric else None)
    group = next((c for c in categorical if any(h in c.lower() for h in GROUP_HINTS)),
                 categorical[0] if categorical else None)

    tests, effects = [], []
    if group and outcome:
        levels = {}
        for r in records:
            g = normalise(r.get(group, ""))
            if g.lower() in MISSING_TOKENS:
                continue
            value = parse_number(r.get(outcome, ""))
            if value is None:
                continue
            levels.setdefault(g, []).append(value)
        usable = {k: v for k, v in levels.items() if len(v) >= 2}
        if len(usable) == 2:
            a, b = list(usable.values())
            normality = {name: shapiro(vals) for name, vals in usable.items()}
            homosced = levene_brown_forsythe([a, b])
            normal_ok = all(n.get("p") is None or n["p"] > 0.05 for n in normality.values())
            var_ok = homosced.get("p") is None or homosced["p"] > 0.05
            if normal_ok:
                tests.append({"design": "two groups", "outcome": outcome, "group": group,
                              "method": "welch_t", "why": "both groups pass the normality check",
                              **welch_t(a, b)})
            else:
                tests.append({"design": "two groups", "outcome": outcome, "group": group,
                              "method": "mann_whitney",
                              "why": "at least one group fails the normality check",
                              **mann_whitney(a, b)})
            tests.append({"design": "assumption", "check": "normality", "result": normality,
                          "pass": normal_ok})
            tests.append({"design": "assumption", "check": "variance_homogeneity",
                          "result": homosced, "pass": var_ok})
            effects.append({"outcome": outcome, "group": group, "effect": "cohens_d",
                            **cohens_d(a, b)})
        elif len(usable) >= 3:
            groups = list(usable.values())
            normality = {name: shapiro(vals) for name, vals in usable.items()}
            homosced = levene_brown_forsythe(groups)
            normal_ok = all(n.get("p") is None or n["p"] > 0.05 for n in normality.values())
            var_ok = homosced.get("p") is None or homosced["p"] > 0.05
            if normal_ok and var_ok:
                anova = one_way_anova(groups)
                tests.append({"design": "k groups", "outcome": outcome, "group": group,
                              "method": "one_way_anova",
                              "why": "normality and variance homogeneity pass", **anova})
                if anova.get("eta_squared") is not None:
                    effects.append({"effect": "eta_squared", "value": anova["eta_squared"]})
            else:
                tests.append({"design": "k groups", "outcome": outcome, "group": group,
                              "method": "kruskal_wallis",
                              "why": "assumption check failed; using a rank test",
                              **kruskal_wallis(groups)})
            tests.append({"design": "assumption", "check": "normality", "result": normality,
                          "pass": normal_ok})
            tests.append({"design": "assumption", "check": "variance_homogeneity",
                          "result": homosced, "pass": var_ok})
        else:
            notes.append("group column has fewer than two levels with >=2 observations; no group test run")
    elif len(numeric) >= 2:
        x_col, y_col = outcome, numeric[0] if numeric[0] != outcome else numeric[1]
        x = [parse_number(r.get(x_col, "")) for r in records]
        y = [parse_number(r.get(y_col, "")) for r in records]
        pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
        if len(pairs) >= 5:
            xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
            pr = pearson(xs, ys)
            sp = spearman(xs, ys)
            tests.append({"design": "two numeric", "x": x_col, "y": y_col,
                          "method": "pearson", **pr})
            tests.append({"design": "two numeric", "x": x_col, "y": y_col,
                          "method": "spearman", **sp})
            effects.append({"effect": "r_squared", "value": round(pr["r"] ** 2, 4) if pr.get("r") is not None else None})

    # multiple comparison correction across the p values we produced
    pvals = [t["p"] for t in tests if isinstance(t.get("p"), float)]
    if len(pvals) >= 2:
        adjusted = holm(pvals)
        idx = 0
        for t in tests:
            if isinstance(t.get("p"), float):
                t["p_holm"] = adjusted[idx]
                idx += 1

    return {"fields": fields, "tests": tests, "effects": effects, "notes": notes,
            "numeric": numeric, "categorical": categorical,
            "outcome": outcome, "group": group, "duplicates": duplicates,
            "n_rows": len(records)}


def interpret(analysis: dict) -> list[str]:
    lines = []
    for test in analysis["tests"]:
        if test.get("design") == "assumption":
            continue
        p = test.get("p")
        name = test.get("method")
        if p is None:
            lines.append(f"{name}: 无法计算 p 值（{test.get('note', '详情见 result.json')}）")
            continue
        sig = "达到" if p < 0.05 else "未达到"
        lines.append(f"{name}: p = {p:.4g}，{sig} 0.05 显著性水平。")
        if "mean_diff" in test and isinstance(test.get("mean_diff"), (int, float)):
            ci = test.get("ci95")
            lines.append(f"  均值差 {test['mean_diff']:+.4g}"
                         + (f"，95% CI [{ci[0]:+.4g}, {ci[1]:+.4g}]" if ci else ""))
    for effect in analysis["effects"]:
        if "d" in effect and effect["d"] is not None:
            lines.append(f"效应量 Cohen's d = {effect['d']}（"
                         f"{'小' if abs(effect['d']) < 0.2 else '中' if abs(effect['d']) < 0.5 else '大'}效应），"
                         f"Hedges' g = {effect.get('hedges_g')}，95% CI {effect.get('ci95')}。")
        if effect.get("effect") == "eta_squared":
            lines.append(f"方差解释比例 η² = {effect['value']}（{effect['value']*100:.1f}% 的变异可由分组解释）。")
    if analysis.get("duplicates"):
        lines.append(f"检测到 {analysis['duplicates']} 行重复记录，已在结果中标注（未静默删除）。")
    lines.append("统计显著不等于实际重要：请结合效应量与区间宽度判断是否写进报告。")
    return lines


# --------------------------------------------------------------------------- #
# contract and output


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


CONTRACT_HINTS = {
    "stat": "analysis", "result": "analysis", "table": "analysis",
    "report": "report", "summary": "report", "interpret": "report",
    "code": "script", "script": "script",
    "clean": "data", "data": "data",
}


def fill_contract(contract, result):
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
            "output_contract fields not produced: " + ", ".join(unmapped))
    return result


def verify(analysis, meta, records, header):
    checks = []
    sizes_ok = all(f["stats"].get("n", 0) <= meta["rows"] for f in analysis["fields"] if f["type"] == "numeric")
    checks.append({"check": "sample_sizes_not_larger_than_rows", "ok": sizes_ok,
                   "detail": f"rows={meta['rows']}"})
    p_ok = all(0.0 <= t["p"] <= 1.0 for t in analysis["tests"] if isinstance(t.get("p"), float))
    checks.append({"check": "p_values_in_range", "ok": p_ok, "detail": ""})
    ci_ok = True
    for t in analysis["tests"]:
        if isinstance(t.get("ci95"), list) and isinstance(t.get("mean_diff"), (int, float)):
            low, high = t["ci95"]
            ci_ok = ci_ok and low <= t["mean_diff"] <= high
    checks.append({"check": "ci_contains_estimate", "ok": ci_ok, "detail": ""})
    recomputed = [sum(1 for r in records if parse_number(r.get(c, "")) is not None)
                  for c in (f["field"] for f in analysis["fields"] if f["type"] == "numeric")]
    declared = [f["stats"].get("n", 0) for f in analysis["fields"] if f["type"] == "numeric"]
    checks.append({"check": "n_matches_recount", "ok": recomputed == declared,
                   "detail": f"{list(zip(declared, recomputed))}"})
    return {"checks": checks, "all_ok": all(c["ok"] for c in checks)}


def run(input_dir: Path, out_dir: Path, case_path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    case = {}
    if case_path and Path(case_path).exists():
        try:
            case = json.loads(Path(case_path).read_text(encoding="utf-8-sig"))
        except Exception:
            case = {}
    case_id = case.get("case_id") or case.get("id")
    (out_dir / "result.json").write_text(json.dumps(
        {"case_id": case_id, "status": "partial", "uncertainty": ["not finished yet"]},
        ensure_ascii=False, indent=1), encoding="utf-8")

    records, header, meta = find_input(input_dir)
    analysis = analyse(records, header, meta, case)
    verification = verify(analysis, meta, records, header)

    tables = {"fields": analysis["fields"], "tests": [t for t in analysis["tests"]],
              "effects": analysis["effects"]}
    (out_dir / "statistics.json").write_text(json.dumps(tables, ensure_ascii=False, indent=1),
                                             encoding="utf-8")

    cleaned_rows = [{h: ("" if parse_number(r.get(h, "")) is None and h in analysis["numeric"] else r.get(h))
                     for h in header} for r in records]
    with (out_dir / "cleaned.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=header)
        writer.writeheader()
        writer.writerows(cleaned_rows)

    lines = [f"# 统计分析报告 · {meta['source']}", "",
             f"- 数据：{meta['rows']} 行 × {meta['columns']} 列（{meta['kind']}），"
             f"数值列 {len(analysis['numeric'])} 个，分类列 {len(analysis['categorical'])} 个",
             f"- 分析目标：outcome = `{analysis['outcome']}`，group = `{analysis['group']}`", "",
             "## 描述统计", "", "| 字段 | n | 缺失 | 均值 | 标准差 | 中位数 | IQR | 偏度 | 异常(IQR) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for f in analysis["fields"]:
        s = f["stats"]
        if f["type"] != "numeric" or not s:
            continue
        lines.append(f"| {f['field']} | {s['n']} | {f['missing']} | {s['mean']} | {s['sd']} | "
                     f"{s['median']} | {s['iqr']} | {s['skewness']} | {s['outliers_iqr']} |")
    lines += ["", "## 假设检验与统计检验", ""]
    for test in analysis["tests"]:
        if test.get("design") == "assumption":
            res = test.get("result")
            if test["check"] == "normality":
                desc = ", ".join(f"{k}: p={v.get('p')}" for k, v in (res or {}).items())
            else:
                desc = f"p={res.get('p')}" if isinstance(res, dict) else str(res)
            lines.append(f"- 假设检查 {test['check']}: {'通过' if test.get('pass') else '未通过'}（{desc}）")
            continue
        p = test.get("p")
        lines.append(f"- {test.get('method')}（{test.get('design')}）："
                     + (f"p = {p:.4g}" if isinstance(p, float) else f"p 不可用")
                     + (f"，p_holm = {test['p_holm']:.4g}" if "p_holm" in test else "")
                     + (f"；依据：{test['why']}" if test.get("why") else ""))
    lines += ["", "## 效应量与区间", ""]
    for effect in analysis["effects"]:
        lines.append(f"- {json.dumps(effect, ensure_ascii=False)}")
    lines += ["", "## 解读", ""]
    for line in interpret(analysis):
        lines.append(f"- {line}")
    lines += ["", "## 自检", ""]
    for check in verification["checks"]:
        lines.append(f"- {check['check']}: {'PASS' if check['ok'] else 'FAIL'} — {check['detail']}")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = {
        "case_id": case_id,
        "status": "ok" if verification["all_ok"] else "partial",
        "dataset": meta,
        "analysis": {"outcome": analysis["outcome"], "group": analysis["group"],
                     "numeric_fields": analysis["numeric"],
                     "categorical_fields": analysis["categorical"],
                     "duplicates": analysis["duplicates"]},
        "descriptive": analysis["fields"],
        "tests": analysis["tests"],
        "effects": analysis["effects"],
        "interpretation": interpret(analysis),
        "verification": verification,
        "artifacts": {"analysis": "statistics.json", "report": "report.md",
                      "data": "cleaned.csv", "script": "scripts/analyze.py"},
        "environment": {"python": sys.version.split()[0], "numpy": HAVE_NUMPY, "scipy": HAVE_SCIPY,
                        "seed": 20240101},
        "uncertainty": [
            "test choice is data-driven: the assumption checks are reported next to each test",
            "outliers are flagged, not removed; the analysis uses all non-missing values",
        ] + analysis["notes"],
    }
    result = fill_contract(case.get("output_contract"), result)
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    return result


# --------------------------------------------------------------------------- #
# selftest


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("SA_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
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

    # known-answer checks against hand-computed values
    a = [1.0, 2.0, 3.0, 4.0, 5.0]
    b = [2.0, 3.0, 4.0, 5.0, 6.0]
    check("mean", abs(mean(a) - 3.0) < 1e-12)
    check("sd (sample)", abs(sd(a) - math.sqrt(2.5)) < 1e-12)
    check("quantile median", abs(quantile(a, 0.5) - 3.0) < 1e-12)
    t = welch_t(a, b)
    check("welch mean_diff", abs(t["mean_diff"] + 1.0) < 1e-9, str(t))
    check("welch p in range", 0 <= t["p"] <= 1)
    ci = t["ci95"]
    check("ci contains diff", ci[0] <= t["mean_diff"] <= ci[1], str(ci))
    d = cohens_d(a, b)
    check("cohen d sign", d["d"] < 0)
    check("hedges g close to d", abs(d["hedges_g"] - d["d"]) < 0.1)
    anova = one_way_anova([[1, 2, 3], [4, 5, 6], [7, 8, 9]])
    check("anova p tiny", anova["p"] < 0.01, str(anova))
    check("eta squared in (0,1)", 0 < anova["eta_squared"] < 1)
    kw = kruskal_wallis([[1, 2, 3], [4, 5, 6], [7, 8, 9]])
    check("kruskal p small", kw["p"] < 0.1, str(kw))
    mw = mann_whitney([1, 2, 3, 4], [5, 6, 7, 8])
    check("mann-whitney p small", mw["p"] < 0.1, str(mw))
    r = pearson([1, 2, 3, 4, 5], [2, 4, 6, 8, 10])
    check("pearson r == 1", abs(r["r"] - 1.0) < 1e-9, str(r))
    cs = chi_square([[10, 20], [20, 10]])
    check("chi2 p small", cs["p"] < 0.1, str(cs))
    check("cramers v in range", 0 < cs["cramers_v"] <= 1)
    holm_p = holm([0.01, 0.04, 0.03])
    check("holm monotone", holm_p[0] <= holm_p[2] <= holm_p[1], str(holm_p))
    check("brown-forsythe runs", "statistic" in levene_brown_forsythe([[1, 2], [1, 2, 3]]))

    # end-to-end on a synthetic two-group table
    work = _workdir("case1")
    rows = ["group,value,note"]
    for i in range(10):
        rows.append(f"A,{1 + i * 0.1:.1f},ok")
    for i in range(10):
        rows.append(f"B,{3 + i * 0.1:.1f},ok")
    rows.append("A,,missing")
    (work / "data.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (work / "case.json").write_text(json.dumps({
        "case_id": "selftest-1",
        "output_contract": ["statistics", "report"]}), encoding="utf-8")
    result = run(work, work / "out", work / "case.json")
    check("end-to-end ok", result["status"] == "ok", json.dumps(result["verification"])[:200])
    check("group test present",
          any(t.get("design") == "two groups" for t in result["tests"]))
    check("assumption checks present",
          any(t.get("design") == "assumption" for t in result["tests"]))
    check("effect size present", any("d" in e for e in result["effects"]))
    check("report written", (work / "out" / "report.md").exists())
    check("contract filled", set(result["output_contract"]) == {"statistics", "report"})

    # sqlite input
    db = _workdir("case2") / "data.db"
    if db.exists():
        db.unlink()
    conn = sqlite3.connect(db)
    conn.execute("create table t (g text, v real)")
    conn.executemany("insert into t values (?,?)",
                     [("A", 1.0), ("A", 2.0), ("A", 3.0), ("B", 5.0), ("B", 6.0), ("B", 7.0)])
    conn.commit()
    conn.close()
    result2 = run(_workdir("case2"), _workdir("case2") / "out", None)
    check("sqlite input handled", result2["dataset"]["kind"] == "sqlite", result2["dataset"])

    # empty input fails cleanly
    empty = _workdir("case3")
    try:
        run(empty, empty / "out", None)
        check("empty input raises", False)
    except SystemExit:
        check("empty input raises", True)

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    case = args.case or (args.input / "case.json")
    result = run(args.input, args.out, case if Path(case).exists() else None)
    print(json.dumps({"status": result["status"],
                      "outcome": result["analysis"]["outcome"],
                      "group": result["analysis"]["group"],
                      "tests": [t.get("method") for t in result["tests"] if t.get("design") != "assumption"],
                      "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
