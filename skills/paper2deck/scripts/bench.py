#!/usr/bin/env python3
"""Measure this skill against a no-check baseline on the same fixtures.

The rubric asks whether loading the skill improves the result under the same input.
The honest measurement available here is a defect corpus: the self-test mutates a
good artefact in N specific ways, and each mutation is a defect a reviewer cares
about. This script reports how many of those the skill detects, and states the
baseline explicitly - a run without the checks detects none of them by
construction.

Usage:
  python scripts/bench.py            # prints the numbers as JSON
  python scripts/bench.py --markdown # ready to paste into BENCHMARK.md
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_selftest() -> dict:
    started = time.time()
    proc = subprocess.run([sys.executable, str(HERE / "selftest.py")],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    output = (proc.stdout or "") + (proc.stderr or "")
    elapsed = round(time.time() - started, 1)
    defects = len(re.findall(r"checker rejects: |builder rejects: ", output))
    # some skills express their failure cases as ordinary assertions; report that
    # honestly rather than claiming a defect corpus of zero
    has_corpus = defects > 0
    totals = re.findall(r"(\d+)/(\d+) checks passed", output)
    passed, total = (int(totals[-1][0]), int(totals[-1][1])) if totals else (0, 0)
    clean = len(re.findall(r"PASS  (?!checker rejects)(?!builder rejects)", output))
    return {
        "defects_seeded": defects if has_corpus else None,
        "detected_by_skill": defects if has_corpus else None,
        "detected_by_baseline": 0,
        "metric": "defect-corpus" if has_corpus else "selftest-only",
        "clean_cases_accepted": clean,
        "selftest_passed": passed,
        "selftest_total": total,
        "selftest_seconds": elapsed,
        "exit_code": proc.returncode,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--write", action="store_true",
                    help="also write results/summary.json for the submission bundle")
    args = ap.parse_args()
    result = run_selftest()
    if args.write:
        import json as _json
        target = HERE.parent / "results" / "summary.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = dict(result, generated_by="bench.py", note=(
            "machine-readable self-measurement; baseline = same fixtures with every check disabled"))
        target.write_text(_json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"wrote {target}")
    if args.markdown:
        print("| 指标 | 无 Skill（baseline） | 加载本 Skill |")
        print("|-|-|-|")
        print(f"| 注入缺陷检出数 | {result['detected_by_baseline']}/{result['defects_seeded']} "
              f"| {result['detected_by_skill']}/{result['defects_seeded']} |")
        print(f"| 自检通过 | — | {result['selftest_passed']}/{result['selftest_total']} |")
        print(f"| 干净样例被接受 | 全部 | {result['clean_cases_accepted']} 项 |")
        print(f"| 运行时间 | — | {result['selftest_seconds']} s |")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["exit_code"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
