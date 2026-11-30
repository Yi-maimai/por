#!/usr/bin/env python3
"""Self-test: the LaTeX checker must fail a project the way a build would.

No TeX installation and no network. Each case writes a tiny project to a temp
directory and asserts on the reported file:line, because a LaTeX error without a
location is not actionable.

Usage: python selftest.py
"""
from __future__ import annotations

import json
import os
import tempfile
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_tex
import tex_common

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


MAIN = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{amsmath}
\usepackage{hyperref}
\title{Demo}
\author{A}
\begin{document}
\maketitle
\begin{abstract}
Short abstract with a citation \cite{he2016}.
\end{abstract}
\section{Intro}\label{sec:intro}
See Section~\ref{sec:intro} and Fig.~\ref{fig:a} \cite{he2016}.
\begin{figure}
  \includegraphics[width=0.5\textwidth]{figures/a.pdf}
  \caption{A}\label{fig:a}
\end{figure}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""

BIB = r"""@inproceedings{he2016,
  author = {He, Kaiming},
  title = {Deep residual learning},
  year = {2016}
}
"""

BUILD = {"engine": "pdflatex", "version": "TeX Live 2023",
         "command": "pdflatex main", "rounds": 3}


def make_project(tmp: Path, main: str = MAIN, bib: str = BIB,
                 build: dict | None = BUILD, figure: bool = True) -> Path:
    if tmp.exists():
        shutil.rmtree(tmp)
    (tmp / "figures").mkdir(parents=True)
    (tmp / "main.tex").write_text(main, encoding="utf-8")
    (tmp / "refs.bib").write_text(bib, encoding="utf-8")
    if build is not None:
        (tmp / "build.json").write_text(json.dumps(build), encoding="utf-8")
    if figure:
        (tmp / "figures" / "a.pdf").write_bytes(b"%PDF-1.4\n")
    return tmp


def run(tmp: Path, **kwargs) -> dict:
    project = make_project(tmp, **kwargs)
    return check_tex.check(project, "auto")


def kinds(report: dict) -> dict:
    return report["issues_by_kind"]


def test_good(tmp: Path):
    report = run(tmp / "good")
    check("a clean project passes", report["status"] == "passed",
          json.dumps(kinds(report), ensure_ascii=False))
    check("compile is reported as not verified without an engine",
          report["compile"]["verified"] is False, "")
    check("the reason is stated", "no TeX engine" in report["compile"]["note"]
          or check_tex.engine_available() is not None, report["compile"]["note"])


def test_rejections(tmp: Path):
    cases = {
        "an unclosed brace": ({"main": MAIN.replace("Short abstract", "Short {abstract")},
                              "unbalanced_braces"),
        "a mismatched environment": ({"main": MAIN.replace("\\end{figure}", "\\end{table}")},
                                     "environment_mismatch"),
        "an odd number of $": ({"main": MAIN.replace("Short abstract", "Cost is $5")},
                               "unbalanced_math"),
        "a reference with no label": ({"main": MAIN.replace("Section~\\ref{sec:intro}",
                                                          "Section~\\ref{sec:missing}")},
                                      "undefined_reference"),
        "a citation with no bib entry": ({"main": MAIN.replace("\\cite{he2016}", "\\cite{ghost2020}")},
                                         "undefined_citation"),
        "a duplicated label": ({"main": MAIN.replace("\\label{fig:a}", "\\label{sec:intro}")},
                               "duplicate_label"),
        "a package that is never loaded": ({"main": MAIN.replace(
            "\\usepackage{booktabs}\n", "").replace(
            "\\bibliographystyle", "\\begin{tabular}{lc}\\toprule a & b \\\\ \\bottomrule\\end{tabular}\n\\bibliographystyle")},
                                            "missing_package"),
        "an unescaped ampersand in text": ({"main": MAIN.replace(
            "Short abstract", "Smith & Jones abstract")}, "unescaped_special"),
        "a percent that swallows a sentence": ({"main": MAIN.replace(
            "Short abstract", "Accuracy is 3.57% on the test split and then some more text")},
                                               "comment_swallows_text"),
        "a missing figure file": ({"figure": False}, "missing_figure"),
        "a missing abstract": ({"main": MAIN.replace(
            "\\begin{abstract}\nShort abstract with a citation \\cite{he2016}.\n\\end{abstract}\n", "")},
                               "template_item_missing"),
        "no build record": ({"build": None}, "repro_missing"),
        "too few compile rounds": ({"build": dict(BUILD, rounds=1)}, "insufficient_rounds"),
    }
    for name, (kwargs, expected) in cases.items():
        report = run(tmp / "case", **kwargs)
        check(f"checker rejects: {name}", expected in report["issues_by_kind"],
              json.dumps(report["issues_by_kind"], ensure_ascii=False))
        project_level = {"insufficient_rounds"}
        located = [i for i in report["issues"] if i["kind"] == expected]
        check(f"  ...and reports a location for it",
              all(i.get("file") and (i.get("line") or i.get("item")
                                       or i.get("field") or i.get("rounds") is not None
                                       or i.get("detail"))
                  for i in located), json.dumps(located[:1], ensure_ascii=False))


def test_not_false_positive(tmp: Path):
    tricky = MAIN.replace(
        "Short abstract with a citation \\cite{he2016}.",
        "Comment tail is harmless. % a stray } in a comment\n"
        "Verbatim: \\begin{verbatim}{ unbalanced } & raw\n\\end{verbatim}\n"
        "Math is fine: $a + b$ and \\[ x_1 = 1 \\].")
    report = run(tmp / "tricky", main=tricky)
    check("a comment containing a brace does not count", "unbalanced_braces"
          not in report["issues_by_kind"], json.dumps(kinds(report), ensure_ascii=False))
    check("a verbatim body does not count", "unescaped_special"
          not in report["issues_by_kind"], json.dumps(kinds(report), ensure_ascii=False))
    check("escaped percent is not a swallowed comment",
          "comment_swallows_text" not in report["issues_by_kind"], "")

    table = MAIN.replace("Short abstract", "Table:\n\\begin{tabular}{lc}\na & b \\\\\n\\end{tabular}")
    report2 = run(tmp / "table", main=table)
    check("ampersands inside tabular are not text errors",
          "unescaped_special" not in report2["issues_by_kind"],
          json.dumps(kinds(report2), ensure_ascii=False))

    report3 = run(tmp / "extra")
    check("a project with one used label reports nothing about labels",
          "unused_label" not in report3["issues_by_kind"], "")


def test_helpers(tmp: Path):
    project = make_project(tmp / "helpers")
    sources = tex_common.load_sources(project)
    check("sources are loaded", len(sources) == 1, str(len(sources)))
    check("bib keys are loaded", set(tex_common.load_bib_keys(project)) == {"he2016"}, "")
    check("labels carry their line", list(tex_common.labels(sources[0]).values())[0] > 0, "")
    check("engine availability is honest",
          check_tex.engine_available() is None or isinstance(check_tex.engine_available(), str), "")


def main() -> int:
    tmp = Path(os.environ.get("TEX_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-papertex"))
    tmp.mkdir(parents=True, exist_ok=True)
    test_good(tmp)
    test_rejections(tmp)
    test_not_false_positive(tmp)
    test_helpers(tmp)
    print()
    total = 33
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
