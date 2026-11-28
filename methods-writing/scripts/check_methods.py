#!/usr/bin/env python3
"""check_methods.py — validate a methods/experiments draft: element coverage,
parameter source annotations, and reproducibility checklist.

Usage:
    check_methods.py --text methods.md [--out check.json]

Checks:
  - the six elements (steps, setup, params, dataset, baseline, reproducibility) are present
  - parameter assignments (name=value) that lack a source marker are flagged
  - reproducibility items (code version, environment, seed, command, data access) are checked
"""
import argparse
import json
import re
import sys

ELEMENTS = {
    "steps": r"方法步骤|步骤|procedure|pipeline|training procedure|step",
    "setup": r"实验设置|设置|setup|environment|hardware|training setting",
    "params": r"参数|hyperparameter|parameter|learning rate|batch size",
    "dataset": r"数据集|数据|dataset|corpus|train/valid/test|training set",
    "baseline": r"对照|基线|baseline|comparison|compared with",
    "repro": r"复现|可复现|reproduc|limitation|限制",
}
PARAM_RE = re.compile(r"(\b[a-zA-Z][\w-]*\b)\s*[=:]\s*([\d.eE+-]+)")
SOURCE_RE = re.compile(r"(来源|src:|source:|config|\.yaml|\.yml|\.json|log|作者确认|author)", re.I)
REPRO_ITEMS = {
    "code_version": r"code version|commit|git|代码版本|版本号",
    "environment": r"environment|conda|requirements|docker|环境",
    "seed": r"random seed|随机种子|seed\s*[=:]\s*\d+",
    "command": r"command|run command|python .*\.py|训练命令|命令",
    "data_access": r"data access|download|获取|available at|data is available",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--out", default="check.json")
    args = ap.parse_args()

    with open(args.text, encoding="utf-8", errors="replace") as f:
        text = f.read()

    report = {"elements": {}, "params": {}, "repro": {}, "flags": {}}

    for name, pat in ELEMENTS.items():
        report["elements"][name] = bool(re.search(pat, text, re.I))
    report["elements"]["all_present"] = all(report["elements"].values())

    unsourced = []
    params = []
    # line-based: a parameter is sourced only if its own line carries a source marker
    for line in text.splitlines():
        for m in PARAM_RE.finditer(line):
            params.append((m.group(1), m.group(2)))
            if not SOURCE_RE.search(line):
                unsourced.append(f"{m.group(1)}={m.group(2)}")
    report["params"] = {"assignments": len(params), "unsourced": sorted(set(unsourced))[:60]}

    for name, pat in REPRO_ITEMS.items():
        report["repro"][name] = bool(re.search(pat, text, re.I))
    report["repro"]["all_present"] = all(report["repro"].values())

    report["flags"] = {
        "missing_elements": [k for k, v in report["elements"].items() if k != "all_present" and not v],
        "unsourced_params": len(report["params"]["unsourced"]),
        "missing_repro": [k for k, v in report["repro"].items() if k != "all_present" and not v],
    }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nwrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
