#!/usr/bin/env python3
"""Self-test: the methods checker must catch numbers that do not come from the ledger.

No network, no PDF. The tests are mostly rejections, because the failure this
skill exists to prevent is a smoothly written paragraph containing a value nobody
ever ran.

Usage: python selftest.py
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_method
import check_method as checker
from method_common import delta_matches, prose_numbers, split_problem

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


FACTS = {
    "config": {
        "optimizer": {"value": "SGD", "source": "config.yaml:train.optimizer"},
        "learning_rate": {"value": 0.1, "source": "config.yaml:train.lr"},
        "batch_size": {"value": 256, "source": "config.yaml:train.batch_size"},
        "epochs": {"value": 90, "source": "config.yaml:train.epochs"},
    },
    "datasets": [{"name": "ImageNet 2012", "version": "ILSVRC2012",
                  "splits": {"train": 1281167, "val": 50000, "total": 1331167}}],
    "environment": {"python": "3.12", "hardware": "8x A100"},
    "runs": [{"id": "r1", "seed": 0, "repetitions": 5}],
    "results": [
        {"id": "t1", "model": "VGG-16", "top1": 71.5},
        {"id": "t2", "model": "ResNet-50", "top1": 76.1},
        {"id": "t3", "model": "ResNet-152", "top1": 78.3},
    ],
    "allowed_numbers": [224, 10],
}

METHODS = {
    "paper": {"title": "Demo"},
    "sections": [
        {"role": "steps", "steps": [
            {"input": "ImageNet 2012 training split",
             "operation": "crop 224 pixel patches", "output": "batches of 256 images"}]},
        {"role": "data", "text": "We use ImageNet 2012 with 1281167 training images and "
                                 "50000 validation images."},
        {"role": "training", "text": "Models are trained for 90 epochs with batch size 256 "
                                     "and learning rate 0.1 under SGD, repeated with 5 seeds "
                                     "on 8x A100 GPUs."},
        {"role": "evaluation", "text": "We report top-1 accuracy on the 50000 validation images."},
        {"role": "baselines", "text": "We compare against VGG-16 under the same budget."},
        {"role": "reproducibility", "command": "python train.py --config config.yaml --seed 0",
         "code": "commit a1b2c3d", "env": "Python 3.12 on 8x A100"},
        {"role": "limitations", "text": "The recipe degrades when the batch size falls below 64."},
    ],
    "params": [
        {"name": "optimizer", "value": "SGD", "scope": "all", "source": "config.yaml:train.optimizer"},
        {"name": "learning_rate", "value": 0.1, "scope": "all", "source": "config.yaml:train.lr"},
        {"name": "batch_size", "value": 256, "scope": "all", "source": "config.yaml:train.batch_size"},
        {"name": "epochs", "value": 90, "scope": "all", "source": "config.yaml:train.epochs"},
    ],
    "claims": [
        {"id": "c1", "metric": "top1", "refs": ["t2", "t1"], "value": 76.1,
         "text": "ResNet-50 improves top-1 accuracy by 4.6 points over VGG-16."},
        {"id": "c2", "metric": "top1", "refs": ["t3"], "value": 78.3,
         "text": "ResNet-152 reaches the best top-1 accuracy of 78.3."},
    ],
    "limitations": [
        {"text": "The recipe degrades when the batch size falls below 64.",
         "failure_scenario": "when the batch size falls below 64"}],
    "uncertainties": [],
}


def run(methods=None, facts=None) -> dict:
    return checker.check(methods or METHODS, facts or FACTS)


def mutated(fn) -> dict:
    data = copy.deepcopy(METHODS)
    fn(data)
    return data


def test_good():
    report = run()
    check("a faithful methods section passes", report["status"] == "passed",
          json.dumps(report["issues_by_kind"], ensure_ascii=False))
    check("counts are reported", report["sections"] == 7 and report["params"] == 4, "")


def test_rejections():
    cases = {
        "a number that is not in the ledger": lambda d: d["sections"][2].update(
            {"text": "Models are trained for 120 epochs with batch size 256."}),
        "a parameter value that differs from the config": lambda d: d["params"][1].update(
            {"value": 0.01}),
        "a parameter that is not in the config": lambda d: d["params"].append(
            {"name": "dropout", "value": 0.5, "scope": "all", "source": "config.yaml"}),
        "a config key missing from the table": lambda d: d["params"].pop(),
        "a dataset that is never described": lambda d: d["sections"][1].update(
            {"text": "We use a large image dataset."}),
        "a mismatched metric": lambda d: d["claims"][0].update({"value": 80.0}),
        "a delta that does not follow from the table": lambda d: d["claims"][0].update(
            {"text": "ResNet-50 improves top-1 accuracy by 9.9 points over VGG-16."}),
        "a best claim the table contradicts": lambda d: d["claims"].append(
            {"id": "c3", "metric": "top1", "refs": ["t2"], "value": 76.1,
             "text": "ResNet-50 reaches the best top-1 accuracy."}),
        "a claim pointing at an unknown result": lambda d: d["claims"][0].update(
            {"refs": ["t2", "t99"]}),
        "a missing section": lambda d: d.update(
            {"sections": [s for s in d["sections"] if s["role"] != "baselines"]}),
        "a reproducibility block without a command": lambda d: d["sections"][5].update(
            {"command": ""}),
        "a step without an output": lambda d: d["sections"][0]["steps"][0].update(
            {"output": ""}),
        "a missing limitations list": lambda d: d.update({"limitations": []}),
        "a generic limitation": lambda d: d["limitations"][0].update(
            {"text": "The method has some limitations in general.",
             "failure_scenario": ""}),
        "a config gap that is smoothed over": lambda d: d["uncertainties"].clear(),
    }
    for name, fn in cases.items():
        methods = mutated(fn)
        facts = copy.deepcopy(FACTS)
        if name == "a config gap that is smoothed over":
            facts["config"]["momentum"] = {"value": 0.9}  # no source
        report = run(methods, facts)
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report["issues_by_kind"], ensure_ascii=False))


def test_not_false_positive():
    check("identifiers are not treated as reported values",
          prose_numbers("ResNet-50 and top-1 accuracy on 224 pixel crops") ==
          ["50", "224"] or prose_numbers("ResNet-50 and top-1 accuracy on 224 pixel crops") == ["224"],
          str(prose_numbers("ResNet-50 and top-1 accuracy on 224 pixel crops")))
    check("a name suffix is stripped before comparing",
          "50" not in prose_numbers("ResNet-50"), str(prose_numbers("ResNet-50")))

    check("split fractions that sum to one are fine",
          split_problem({"train": 0.8, "val": 0.1, "test": 0.1}) is None, "")
    check("split fractions that do not sum to one are caught",
          split_problem({"train": 0.8, "val": 0.1}) is not None, "")
    check("split sizes that add up to the total are fine",
          split_problem({"train": 100, "val": 20, "total": 120}) is None, "")
    check("split sizes that do not add up are caught",
          split_problem({"train": 100, "val": 20, "total": 150}) is not None, "")
    check("a correct delta is accepted", delta_matches("improves by 4.6 points", 76.1, 71.5), "")
    check("a wrong delta is rejected", not delta_matches("improves by 9.9 points", 76.1, 71.5), "")


def test_rendering():
    report = run()
    md = build_method.render(METHODS, FACTS, report)
    check("rendered text has the parameter table", "### 参数表" in md, "")
    check("rendered text has the reproducibility block", "python train.py" in md, "")
    check("rendered text shows the results table", "ResNet-152" in md, "")
    check("rendered text lists limitations with the scenario", "失效场景" in md, "")

    tmp = Path(os.environ.get("METHOD_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-papermethod"))
    tmp.mkdir(parents=True, exist_ok=True)
    build_method.write_csv(tmp / "params.csv", ["name", "value"],
                           [[p["name"], p["value"]] for p in METHODS["params"]])
    rows = (tmp / "params.csv").read_text(encoding="utf-8-sig").splitlines()
    check("params csv has a header plus every parameter", len(rows) == 5, str(len(rows)))


def main() -> int:
    test_good()
    test_rejections()
    test_not_false_positive()
    test_rendering()
    print()
    total = 30
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
