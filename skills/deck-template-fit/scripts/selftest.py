#!/usr/bin/env python3
"""Run the template fitter's own checks. Usage: python scripts/selftest.py"""
from __future__ import annotations
import runpy, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.argv = [str(HERE / \"tplfit.py\"), \"--selftest\"]
runpy.run_path(str(HERE / \"tplfit.py\"), run_name=\"__main__\")
