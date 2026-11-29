#!/usr/bin/env python3
"""Check a methods/experiments section against the facts it is supposed to report.

  写得全 - the sections that must exist do exist, every configured hyperparameter
           appears in the parameter table, every dataset is described, and the
           reproducibility checklist is covered
  写得准 - every number in the prose exists in the configuration or the results,
           parameter values equal the configuration, splits add up, and each
           "best"/"improves by X" claim is verified against the results table
  做得着 - a reader gets a command, a code revision, an environment and ordered
           steps that state input, operation and output
  说得住 - limitations name a concrete failure scenario, and known gaps in the
           ledger are surfaced instead of smoothed over

Usage:
  python check_method.py --methods work/methods.json --facts work/facts.json \
      [--report work/checks.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from method_common import (CHECKLIST, CONCRETE_LIMITATION, SECTION_ROLES, all_numbers,
                           best_row, close, delta_matches, norm, prose_numbers,
                           split_problem, value_of)

REQUIRED_SECTIONS = ["data", "training", "evaluation", "baselines", "reproducibility",
                     "limitations"]
BEST_WORDS = r"\b(best|highest|lowest|outperforms?|beats?|优于|最优|最佳)\b"


def text_of(section: dict) -> str:
    parts = [section.get("text") or "", section.get("command") or "",
             section.get("code") or "", section.get("env") or "",
             section.get("data_access") or ""]
    for step in section.get("steps") or []:
        parts += [step.get("input") or "", step.get("operation") or "",
                  step.get("output") or ""]
    return norm(" ".join(parts))


def check(methods: dict, facts: dict) -> dict:
    issues: list[dict] = []
    sections = {s.get("role"): s for s in methods.get("sections") or []}
    params = methods.get("params") or []
    claims = methods.get("claims") or []
    config = facts.get("config") or {}
    results = facts.get("results") or []
    by_result = {str(row.get("id")): row for row in results if row.get("id")}
    fact_numbers = all_numbers(facts) | {str(n) for n in facts.get("allowed_numbers") or []}

    # ---- 写得全：必备章节 ----
    for role in REQUIRED_SECTIONS:
        if role == "limitations" and (methods.get("limitations") or []):
            continue
        if role not in sections:
            issues.append({"kind": "section_missing", "section": role, "severity": "hard"})
    for role in sections:
        if role not in SECTION_ROLES:
            issues.append({"kind": "section_role_unknown", "section": role, "severity": "soft"})

    # ---- 写得准：正文数字必须在底稿里 ----
    for role, section in sections.items():
        if role == "limitations":
            # a limitation describes a hypothetical boundary ("below 64"), not a run:
            # holding it to the ledger would force authors to invent a config entry
            continue
        for number in prose_numbers(text_of(section)):
            if number not in fact_numbers:
                issues.append({"kind": "number_not_in_facts", "section": role,
                               "number": number, "severity": "hard"})

    # ---- 写得准：参数值必须与配置一致 ----
    param_names = set()
    for param in params:
        name = norm(param.get("name") or "")
        param_names.add(name.lower())
        value = value_of(str(param.get("value")))
        configured = config.get(name.lower()) or config.get(name)
        if configured is None:
            issues.append({"kind": "param_not_in_config", "param": name, "severity": "hard"})
        else:
            expected = value_of(str(configured.get("value")
                                    if isinstance(configured, dict) else configured))
            if value is not None and expected is not None and not close(value, expected):
                issues.append({"kind": "param_value_mismatch", "param": name,
                               "stated": value, "configured": expected, "severity": "hard"})
        source = norm(param.get("source") or "")
        if not source:
            issues.append({"kind": "param_source_missing", "param": name, "severity": "soft"})
        elif source.split(":")[0].strip() not in str(facts.get("sources") or "") and \
                not any(source.startswith(k) for k in ("config", "log", "code", "author")):
            issues.append({"kind": "param_source_unrecognised", "param": name,
                           "source": source, "severity": "soft"})

    for key in config:
        if key.lower() not in param_names:
            issues.append({"kind": "param_missing", "param": key, "severity": "soft"})

    # ---- 写得准：数据划分 ----
    datasets = facts.get("datasets") or []
    data_text = text_of(sections.get("data") or {})
    for dataset in datasets:
        name = norm(dataset.get("name") or "")
        if name and name.lower() not in data_text.lower():
            issues.append({"kind": "dataset_missing", "dataset": name, "severity": "hard"})
        problem = split_problem(dataset.get("splits") or {})
        if problem:
            issues.append({"kind": "split_mismatch", "dataset": name,
                           "detail": problem, "severity": "hard"})

    # ---- 写得准：论断与结果表对账 ----
    referenced = set()
    for claim in claims:
        text = norm(claim.get("text") or "")
        refs = [str(r) for r in claim.get("refs") or []]
        referenced.update(refs)
        for ref in refs:
            if ref not in by_result:
                issues.append({"kind": "claim_ref_unknown", "claim": claim.get("id"),
                               "ref": ref, "severity": "hard"})
        rows = [by_result[r] for r in refs if r in by_result]
        metric = claim.get("metric") or ""
        stated = claim.get("value")
        stated = float(stated) if isinstance(stated, (int, float)) else value_of(text)
        if metric and rows:
            values = [row.get(metric) for row in rows
                      if isinstance(row.get(metric), (int, float))]
            if not values:
                issues.append({"kind": "claim_metric_not_in_results", "claim": claim.get("id"),
                               "metric": metric, "severity": "hard"})
            elif stated is not None and not any(close(stated, v) for v in values):
                issues.append({"kind": "metric_mismatch", "claim": claim.get("id"),
                               "stated": stated, "table": values, "severity": "hard"})
        if len(rows) >= 2 and metric:
            a = rows[0].get(metric)
            b = rows[1].get(metric)
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                if re.search(r"\b(b[y]|improve|reduce|increase|gain|提升|降低|提高)", text, re.I) \
                        and not delta_matches(text, float(a), float(b)):
                    issues.append({"kind": "delta_mismatch", "claim": claim.get("id"),
                                   "text": text[:70],
                                   "expected_delta": round(abs(float(a) - float(b)), 3),
                                   "severity": "hard"})
        if re.search(BEST_WORDS, text, re.I) and metric and rows:
            higher = bool(claim.get("higher_is_better", True))
            best = best_row(results, metric, higher)
            if best and str(best.get("id")) not in refs:
                issues.append({"kind": "claim_contradicts_results", "claim": claim.get("id"),
                               "best_row": best.get("id"),
                               "best_value": best.get(metric), "severity": "hard"})

    for row in results:
        if str(row.get("id")) not in referenced:
            issues.append({"kind": "result_unreported", "result": row.get("id"),
                           "severity": "soft"})

    # ---- 做得着：可复现清单 ----
    joined = norm(" ".join(text_of(s) for s in sections.values()))
    environment = facts.get("environment") or {}
    applicable = {
        "hardware": bool(environment.get("hardware")),
        "software_env": bool(environment),
        "seed": bool((facts.get("runs") or [{}])[0].get("seed") is not None),
        "repetitions": bool((facts.get("runs") or [{}])[0].get("repetitions")),
        "optimizer": "optimizer" in config,
        "learning_rate": any(k in {k2.lower() for k2 in config} for k in ("learning_rate", "lr")),
        "batch_size": any(k.lower() == "batch_size" for k in config),
        "epochs": any(k.lower() == "epochs" for k in config),
    }
    for item, needed in applicable.items():
        if needed and not re.search(CHECKLIST[item], joined, re.I):
            issues.append({"kind": "setting_missing", "item": item, "severity": "hard"})

    repro = sections.get("reproducibility") or {}
    for field in ("command", "code", "env"):
        if not norm(repro.get(field) or ""):
            issues.append({"kind": "repro_incomplete", "field": field, "severity": "hard"})
    steps = sections.get("steps") or {}
    for index, step in enumerate(steps.get("steps") or [], start=1):
        for field in ("input", "operation", "output"):
            if not norm(step.get(field) or ""):
                issues.append({"kind": "step_incomplete", "step": index,
                               "field": field, "severity": "soft"})

    # ---- 说得住：限制要有具体失效场景 ----
    limitations = methods.get("limitations") or []
    if not limitations:
        issues.append({"kind": "limitations_missing", "severity": "hard"})
    for index, limitation in enumerate(limitations, start=1):
        text = norm(limitation.get("text") or limitation.get("failure_scenario") or "")
        scenario = norm(limitation.get("failure_scenario") or "")
        if not text:
            issues.append({"kind": "limitation_empty", "index": index, "severity": "hard"})
            continue
        if not re.search(CONCRETE_LIMITATION, text + " " + scenario, re.I):
            issues.append({"kind": "limitation_too_generic", "index": index,
                           "text": text[:70], "severity": "hard"})

    # ledger gaps must be surfaced, not smoothed away
    unsourced = [key for key, value in config.items()
                 if isinstance(value, dict) and not value.get("source")]
    if unsourced:
        uncertainty_text = norm(" ".join(methods.get("uncertainties") or []))
        missing = [k for k in unsourced if k.lower() not in uncertainty_text.lower()]
        if missing:
            issues.append({"kind": "uncertainty_unmarked", "params": missing[:6],
                           "severity": "hard"})

    by_kind: dict[str, int] = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
    hard = sum(1 for i in issues if i.get("severity") == "hard")
    status = "failed" if hard else ("partial" if issues else "passed")
    return {
        "status": status,
        "sections": len(sections),
        "params": len(params),
        "claims": len(claims),
        "results": len(results),
        "issues_by_kind": by_kind,
        "needs_human": [i for i in issues if i.get("severity") == "hard"][:25],
        "soft": [i for i in issues if i.get("severity") == "soft"][:25],
        "pass": status == "passed",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--methods", type=Path, required=True)
    ap.add_argument("--facts", type=Path, required=True)
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args()

    report = check(json.loads(args.methods.read_text(encoding="utf-8-sig")),
                   json.loads(args.facts.read_text(encoding="utf-8-sig")))
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "sections", "params", "claims",
                                             "issues_by_kind")},
                     ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
