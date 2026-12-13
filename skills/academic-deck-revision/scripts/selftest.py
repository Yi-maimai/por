#!/usr/bin/env python3
"""Run the revision tool's own checks. Usage: python scripts/selftest.py"""
from __future__ import annotations
import runpy, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.argv = [str(HERE / "revise.py"), "--selftest"]
runpy.run_path(str(HERE / "revise.py"), run_name="__main__")
