#!/usr/bin/env python3
"""Produce a demonstration run so the bundle carries real artifacts.

Builds the example template, fits the example slides into it, and leaves the outputs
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
    subprocess.run([sys.executable, str(EXAMPLE / "make_template.py")], cwd=str(work), check=True)
    for name in ("case.json", "paper.md"):
        if (EXAMPLE / name).exists():
            shutil.copy(EXAMPLE / name, work / name)
    proc = subprocess.run([sys.executable, str(HERE / "scripts" / "tplfit.py"),
                           "--input", str(work), "--out", str(out),
                           "--case", str(work / "case.json")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(proc.stdout[-800:])
    if proc.returncode not in (0, 1):
        print(proc.stderr[-400:], file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
