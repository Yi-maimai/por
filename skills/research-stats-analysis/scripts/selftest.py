#!/usr/bin/env python3
"""Run the analyser's own checks. Usage: python scripts/selftest.py"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.argv = [str(HERE / "analyze.py"), "--selftest"]
runpy.run_path(str(HERE / "analyze.py"), run_name="__main__")
