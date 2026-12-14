#!/usr/bin/env python3
"""Produce a demonstration run so the bundle carries real artifacts.

Builds the example starting deck, applies the example edits, and leaves the outputs
in the directory given as argv[1].
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # package root
EXAMPLE = HERE / "examples" / "worked-example"


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
    out.mkdir(parents=True, exist_ok=True)
    work = out.parent / (out.name + "-input")  # self-contained, sandbox-safe
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(EXAMPLE / "make_start.py")], cwd=str(work), check=True)
    shutil.copy(EXAMPLE / "case.json", work / "case.json")
    proc = subprocess.run([sys.executable, str(HERE / "scripts" / "revise.py"),
                           "--input", str(work), "--out", str(out),
                           "--case", str(work / "case.json")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(proc.stdout[-800:])
    if proc.returncode not in (0, 1):
        print(proc.stderr[-400:], file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
