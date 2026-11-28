#!/usr/bin/env python3
"""End-to-end self test on the bundled synthetic example.

Proves the wiring without a PDF backend and without network: extract -> validate
-> build -> reopen. Rendering is reported, not required, because a headless
LibreOffice may be absent; the test says so instead of failing silently.

Usage:
  python scripts/selftest.py [--keep]
Exit code 0 = pipeline healthy, 1 = a check failed.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PY = sys.executable


def make_workdir() -> Path:
    """A writable scratch dir: system temp if allowed, else next to the skill."""
    try:
        d = Path(tempfile.mkdtemp(prefix="p2d-selftest-"))
        (d / "probe").mkdir()
        (d / "probe").rmdir()
        return d
    except Exception:
        import shutil
        d = ROOT / "_selftest_tmp"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
        return d


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keep", action="store_true", help="keep the scratch dir")
    args = ap.parse_args()

    tmp = make_workdir()
    work, out = tmp / "work", tmp / "out"
    example = ROOT / "examples"
    checks: list[tuple[str, bool, str]] = []

    cmd = [PY, str(HERE / "run_pipeline.py"),
           "--case", str(example / "example-input" / "case.json"),
           "--input-dir", str(example / "example-input"),
           "--workdir", str(work), "--out", str(out),
           "--plan", str(example / "example-plan.json")]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    checks.append(("pipeline exit", proc.returncode == 0,
                   (proc.stderr or proc.stdout)[-300:]))

    result_path = out / "result.json"
    ok = result_path.exists()
    checks.append(("result.json written", ok, str(result_path)))
    if not ok:
        return report(checks, tmp, args.keep)

    result = json.loads(result_path.read_text(encoding="utf-8"))
    checks.append(("validation passed",
                   result["checks"]["validation"]["status"] == "passed",
                   result["checks"]["validation"]["status"]))
    slides = result.get("slides") or []
    checks.append(("8 slides", len(slides) == 8, str(len(slides))))
    checks.append(("every slide has evidence",
                   all(s.get("evidence") for s in slides), ""))
    checks.append(("every slide has notes",
                   all((s.get("notes") or {}).get("transition") for s in slides), ""))
    checks.append(("deck exists", (out / "deck.pptx").exists(), ""))
    checks.append(("evidence map written", (out / "evidence-map.md").exists(), ""))
    build_report = (result["checks"].get("build") or {}).get("report") or {}
    verify = build_report.get("verify", {})
    checks.append(("deck reopens", verify.get("reopen_ok") is True, ""))
    checks.append(("all slides have notes in pptx",
                   verify.get("slides_with_notes") == len(slides),
                   str(verify.get("slides_with_notes"))))
    render_report = (result["checks"].get("render") or {}).get("report") or {}
    render_status = render_report.get("status")
    checks.append(("render step reported honestly", render_status in {"ok", "degraded"},
                   str(render_status)))
    if render_status == "degraded":
        checks.append(("degraded reason recorded",
                       bool((render_report.get("pdf") or {}).get("reason")), ""))
    checks.append(("status is ok or partial", result["status"] in {"ok", "partial"},
                   result["status"]))

    # the contract fields asked for by the example case must all be present
    for field in ("case_id", "status", "slides", "evidence_map", "artifacts",
                  "sources", "uncertainty", "changes"):
        checks.append((f"contract field {field}", field in result, ""))
    return report(checks, tmp, args.keep)


def report(checks, tmp: Path, keep: bool) -> int:
    failed = [c for c in checks if not c[1]]
    for name, ok_, extra in checks:
        print(("PASS  " if ok_ else "FAIL  ") + name + (f"   ({extra})" if extra and not ok_ else ""))
    print()
    print(f"{len(checks) - len(failed)}/{len(checks)} checks passed; workdir {tmp}")
    if not keep:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
