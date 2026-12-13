#!/usr/bin/env python3
"""Run the five-stage analysis chain in one environment and keep the evidence.

    import -> clean -> analyse -> figure -> report

Why a chain instead of five scripts: the failure mode this task names is that each
step works alone but the numbers stop agreeing downstream. So this runner

  * writes a manifest after every step (a crash leaves a resumable state);
  * records the row count before and after each transformation;
  * generates the report *from* the step results, never by retyping a number;
  * re-checks that every number in the report can be found in a result file;
  * can resume: `--resume` skips steps whose outputs still hash-match the manifest.

The three stages are the same engines used by the standalone skills (clean / stats /
figure); they are vendored under scripts/ so the package has no external dependency.

Usage:
  python pipeline.py --input /input --out /app/output [--case /input/case.json] [--resume]
  python pipeline.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analyze as stats_engine  # noqa: E402
import clean as clean_engine  # noqa: E402
import viz as viz_engine  # noqa: E402


# --------------------------------------------------------------------------- #
# manifest helpers


def sha256(path: Path) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


class Manifest:
    def __init__(self, out_dir: Path, resume: bool):
        self.path = out_dir / "run_manifest.json"
        self.out_dir = out_dir
        self.data = load_json(self.path) if (resume and self.path.exists()) else {}
        self.data.setdefault("steps", [])
        self.data.setdefault("created", time.strftime("%Y-%m-%dT%H:%M:%S"))
        self.resume = resume

    def previous(self, name: str) -> dict | None:
        for step in self.data["steps"]:
            if step.get("step") == name and step.get("status") == "ok":
                return step
        return None

    def record(self, name, status, started, outputs, inputs, extra=None, error=None):
        step = {"step": name, "status": status,
                "started": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started)),
                "duration_ms": int((time.time() - started) * 1000),
                "inputs": [{"path": str(p.relative_to(self.out_dir)) if str(p).startswith(str(self.out_dir)) else str(p),
                            "sha256": sha256(Path(p))} for p in inputs],
                "outputs": [{"path": str(p.relative_to(self.out_dir)) if str(p).startswith(str(self.out_dir)) else str(p),
                             "sha256": sha256(Path(p))} for p in outputs]}
        if extra:
            step.update(extra)
        if error:
            step["error"] = error
        self.data["steps"] = [s for s in self.data["steps"] if s.get("step") != name] + [step]
        write_json(self.path, self.data)
        return step

    def usable(self, name: str) -> bool:
        prev = self.previous(name)
        if not prev or not self.resume:
            return False
        for item in prev.get("outputs", []):
            path = self.out_dir / item["path"]
            if not path.exists() or sha256(path) != item["sha256"]:
                return False
        return True


def run_step(manifest, name, func, inputs, out_dir, extra=None, reload=None):
    if manifest.usable(name):
        print(f"[skip] {name}: outputs already match the manifest")
        # return the *payload*, not the manifest record, so downstream steps still work
        if reload is not None:
            return reload()
        return load_json(out_dir / "result.json")
    started = time.time()
    try:
        payload = func()
        outputs = []
        for candidate in out_dir.rglob("*"):
            if candidate.is_file():
                outputs.append(candidate)
        step = manifest.record(name, "ok", started, outputs, inputs, extra=extra)
        print(f"[ok]   {name} ({step['duration_ms']} ms, {len(outputs)} outputs)")
        return payload
    except Exception as exc:
        manifest.record(name, "failed", started, [], inputs, error=str(exc))
        print(f"[fail] {name}: {exc}")
        traceback.print_exc()
        raise SystemExit(1)


# --------------------------------------------------------------------------- #
# stage 0: scan the input


def scan(input_dir: Path, case_path: Path) -> dict:
    case = load_json(case_path) if case_path and Path(case_path).exists() else {}
    files = []
    for path in sorted(input_dir.rglob("*")):
        if path.is_file():
            files.append({"name": path.name, "bytes": path.stat().st_size,
                          "kind": "table" if path.suffix.lower() in (".csv", ".tsv", ".db", ".sqlite", ".sqlite3")
                          else "meta"})
    return {"case_id": case.get("case_id") or case.get("id"),
            "output_contract": case.get("output_contract"),
            "files": files}


# --------------------------------------------------------------------------- #
# stage 4: report, rebuilt from the step results (never retyped)


NUM_RE = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?![\w.])")


def collect_numbers(obj, out: set[str]) -> None:
    if isinstance(obj, dict):
        for value in obj.values():
            collect_numbers(value, out)
    elif isinstance(obj, list):
        for value in obj:
            collect_numbers(value, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        value = float(obj)
        for digits in (2, 3, 4, 6):
            out.add(f"{value:.{digits}g}")
            out.add(f"{value:g}")
        out.add(str(int(value)) if value.is_integer() else f"{value:.6g}")


def build_report(clean_result, stats_result, viz_result) -> tuple[str, dict]:
    cl = clean_result.get("cleaning", {})
    st = stats_result.get("analysis", {})
    fig = viz_result.get("figure", {})
    tests = [t for t in stats_result.get("tests", []) if t.get("design") != "assumption"]
    effects = stats_result.get("effects", [])
    lines = ["# 多步骤分析报告", "",
             "本报告的每个数字都由脚本从各步骤结果直接填入，没有手工抄写。", "",
             "## 1. 数据导入与清洗", "",
             f"- 输入 {cl.get('rows_in', 'n/a')} 行，清洗后 {cl.get('rows_out', 'n/a')} 行",
             f"- 按主键剔除重复 {cl.get('duplicates_removed', 'n/a')} 行",
             f"- 单元格修复 {cl.get('cells_changed', 'n/a')} 处，缺失 {cl.get('missing_cells', 'n/a')} 个，"
             f"异常标记 {cl.get('outlier_flags', 'n/a')} 个", ""]
    lines += ["## 2. 统计分析", ""]
    if st.get("outcome"):
        lines.append(f"- 结局变量 `{st['outcome']}`，分组变量 `{st.get('group')}`")
    for test in tests:
        p = test.get("p")
        p_text = f"{p:.4g}" if isinstance(p, (int, float)) else "不可用"
        lines.append(f"- {test.get('method')}：p = {p_text}"
                     + (f"；依据：{test.get('why')}" if test.get("why") else ""))
    for effect in effects:
        if "d" in effect and effect["d"] is not None:
            lines.append(f"- Cohen's d = {effect['d']}（95% CI {effect.get('ci95')}）")
        elif effect.get("effect") == "eta_squared":
            lines.append(f"- η² = {effect['value']}")
    lines += ["", "## 3. 图件", "",
              f"- 图型：{fig.get('chart')}；理由：{fig.get('why')}",
              f"- 文件：`{fig.get('svg')}`（矢量），`fig.get('png')` = {fig.get('png')}",
              f"- 绘制点数：{fig.get('points')}", ""]
    lines += ["## 4. 可复现信息", "",
              "- 每步的输入输出与哈希记录在 `run_manifest.json`",
              "- 重复运行会复用哈希一致的产物（`--resume`）", ""]
    return "\n".join(lines) + "\n", {"cl": cl, "tests": tests, "effects": effects, "fig": fig}


def check_report_digits(report_text: str, sources: list[dict]) -> dict:
    # heading ordinals ("## 1.") are layout, not data
    text = re.sub(r"(?m)^#+\s*\d+\.", "#", report_text)
    # conventions, not measurements
    for phrase in ("95% CI", "95 % CI", "0.05 显著性水平"):
        text = text.replace(phrase, "CI")
    allowed: set[str] = set()
    for source in sources:
        collect_numbers(source, allowed)
    numbers = NUM_RE.findall(text)
    missing = [n for n in numbers if n not in allowed and f"{float(n):g}" not in allowed]
    return {"numbers_found": len(numbers), "not_traceable": missing,
            "ok": not missing}


# --------------------------------------------------------------------------- #
# main pipeline


def run(input_dir: Path, out_dir: Path, case_path, resume: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = Manifest(out_dir, resume)
    case = load_json(case_path) if case_path and Path(case_path).exists() else {}
    case_id = case.get("case_id") or case.get("id")

    write_json(out_dir / "result.json",
               {"case_id": case_id, "status": "partial", "uncertainty": ["pipeline not finished"]})

    scan_dir = out_dir / "00_scan"
    clean_dir = out_dir / "01_clean"
    stats_dir = out_dir / "02_stats"
    fig_dir = out_dir / "03_figure"
    for directory in (scan_dir, clean_dir, stats_dir, fig_dir):
        directory.mkdir(parents=True, exist_ok=True)

    scan_info = run_step(manifest, "import_scan",
                         lambda: scan(input_dir, case_path),
                         inputs=[case_path] if case_path and Path(case_path).exists() else [],
                         out_dir=scan_dir,
                         reload=lambda: load_json(scan_dir / "fields.json"))
    write_json(scan_dir / "fields.json", scan_info)

    clean_result = run_step(manifest, "clean",
                            lambda: clean_engine.run(input_dir, clean_dir, case_path),
                            inputs=[case_path] if case_path and Path(case_path).exists() else [],
                            out_dir=clean_dir)
    write_json(clean_dir / "result.json", clean_result)

    # downstream stages must read the cleaned table and nothing else: their
    # discovery would otherwise pick changes.csv / issues.csv from the same folder
    if not (clean_dir / "cleaned.csv").exists():
        raise SystemExit("clean step produced no cleaned.csv; nothing to analyse")

    for stage_dir in (stats_dir, fig_dir):
        only = stage_dir / "_in"
        only.mkdir(parents=True, exist_ok=True)
        shutil.copy2(clean_dir / "cleaned.csv", only / "cleaned.csv")

    stats_result = run_step(manifest, "analyse",
                            lambda: stats_engine.run(stats_dir / "_in", stats_dir, case_path),
                            inputs=[clean_dir / "cleaned.csv"],
                            out_dir=stats_dir)
    write_json(stats_dir / "result.json", stats_result)

    viz_result = run_step(manifest, "figure",
                          lambda: viz_engine.run(fig_dir / "_in", fig_dir, case_path),
                          inputs=[clean_dir / "cleaned.csv"],
                          out_dir=fig_dir)
    write_json(fig_dir / "result.json", viz_result)

    report_text, report_data = build_report(clean_result, stats_result, viz_result)
    digits = check_report_digits(report_text, [clean_result, stats_result, viz_result])

    def write_report():
        (out_dir / "report.md").write_text(report_text, encoding="utf-8")
        return report_data

    run_step(manifest, "report", write_report,
             inputs=[clean_dir / "result.json", stats_dir / "result.json", fig_dir / "result.json"],
             out_dir=out_dir, extra={"digits_check": digits})

    steps = manifest.data["steps"]
    checks = [
        {"check": "all_steps_ok", "ok": all(s["status"] == "ok" for s in steps),
         "detail": [f"{s['step']}:{s['status']}" for s in steps]},
        {"check": "row_count_recorded", "ok": isinstance(clean_result.get("cleaning", {}).get("rows_in"), int),
         "detail": f"rows_in={clean_result.get('cleaning', {}).get('rows_in')}"},
        {"check": "figure_produced", "ok": bool(viz_result.get("figure", {}).get("svg")),
         "detail": viz_result.get("figure", {}).get("svg")},
        {"check": "report_numbers_traceable", "ok": digits["ok"],
         "detail": f"{digits['numbers_found']} numbers, missing={digits['not_traceable'][:5]}"},
        {"check": "manifest_written", "ok": (out_dir / "run_manifest.json").exists(),
         "detail": str(len(steps)) + " steps"},
    ]
    result = {
        "case_id": case_id,
        "status": "ok" if all(c["ok"] for c in checks) else "partial",
        "pipeline": {"stages": ["import", "clean", "analyse", "figure", "report"],
                     "steps": [{"step": s["step"], "status": s["status"],
                                "duration_ms": s["duration_ms"]} for s in steps]},
        "cleaning": clean_result.get("cleaning"),
        "analysis": {"outcome": stats_result.get("analysis", {}).get("outcome"),
                     "group": stats_result.get("analysis", {}).get("group"),
                     "tests": [t.get("method") for t in stats_result.get("tests", [])
                               if t.get("design") != "assumption"]},
        "figure": viz_result.get("figure"),
        "verification": {"checks": checks, "all_ok": all(c["ok"] for c in checks)},
        "artifacts": {"report": "report.md", "manifest": "run_manifest.json",
                      "cleaned": "01_clean/cleaned.csv", "issues": "01_clean/issues.csv",
                      "statistics": "02_stats/statistics.json",
                      "figure_svg": "03_figure/figures/figure1.svg",
                      "figure_png": "03_figure/figures/figure1.png",
                      "script": "scripts/pipeline.py"},
        "uncertainty": [],
    }
    if not digits["ok"]:
        result["uncertainty"].append(
            "report numbers not traceable to results: " + ", ".join(digits["not_traceable"][:5]))
    contract = case.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"].get("report") if "report" in key
                      else result["artifacts"].get("figure_svg") if "fig" in key or "image" in key
                      else result["artifacts"].get("cleaned") if "clean" in key or "data" in key
                      else result["artifacts"].get("statistics") if "stat" in key
                      else result["artifacts"].get("manifest") if "manifest" in key or "log" in key
                      else None)
            filled[str(name)] = target
            if target is None:
                unmapped.append(str(name))
        result["output_contract"] = filled
        if unmapped:
            result["output_contract_unmapped"] = unmapped
            result["uncertainty"].append("contract fields not produced: " + ", ".join(unmapped))
    write_json(out_dir / "result.json", result)
    return result


# --------------------------------------------------------------------------- #
# selftest


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("PIPE_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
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
    rows = ["group,value,replicate"]
    for i in range(8):
        rows.append(f"A,{10 + i * 0.5:.1f},{i + 1}")
    for i in range(8):
        rows.append(f"B,{12 + i * 0.5:.1f},{i + 1}")
    rows.append("A,,")
    (work / "measure.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (work / "case.json").write_text(json.dumps({
        "case_id": "selftest-chain",
        "output_contract": ["report", "cleaned_data", "statistics", "figure"]},
        ensure_ascii=False), encoding="utf-8")

    out = work / "out"
    shutil.rmtree(out, ignore_errors=True)
    result = run(work, out, work / "case.json")
    check("pipeline ok", result["status"] == "ok", json.dumps(result["verification"])[:200])
    check("five stages ran", len(result["pipeline"]["steps"]) == 5,
          str([s["step"] for s in result["pipeline"]["steps"]]))
    check("manifest written", (out / "run_manifest.json").exists())
    check("cleaned table exists", (out / "01_clean" / "cleaned.csv").exists())
    check("statistics exists", (out / "02_stats" / "statistics.json").exists())
    check("figure svg exists", (out / "03_figure" / "figures" / "figure1.svg").exists())
    check("report exists", (out / "report.md").exists())
    check("report numbers traceable",
          next(c for c in result["verification"]["checks"]
               if c["check"] == "report_numbers_traceable")["ok"])
    check("contract filled", set(result.get("output_contract", {})) ==
          {"report", "cleaned_data", "statistics", "figure"})

    resumed = run(work, out, work / "case.json", resume=True)
    skipped = [s for s in resumed["pipeline"]["steps"]]
    check("resume keeps the chain consistent", resumed["status"] == "ok", str(skipped))

    # a broken input must fail loudly, not silently produce an empty report
    bad = _workdir("case2")
    (bad / "case.json").write_text('{"case_id": "bad"}', encoding="utf-8")
    try:
        run(bad, bad / "out", bad / "case.json")
        check("broken input fails", False)
    except SystemExit:
        check("broken input fails", True)
    check("failed run leaves a manifest", (bad / "out" / "run_manifest.json").exists())

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    case = args.case or (args.input / "case.json")
    result = run(args.input, args.out, case if Path(case).exists() else None, resume=args.resume)
    print(json.dumps({"status": result["status"],
                      "steps": [s["step"] for s in result["pipeline"]["steps"]],
                      "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
