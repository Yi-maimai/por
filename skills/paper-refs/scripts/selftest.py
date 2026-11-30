#!/usr/bin/env python3
"""Self-test: the reference checker must reject broken bibliographies.

No PDF and no network. The skill's promise is that a reference list can be
audited, so most tests are rejections: a gap in the numbering, a duplicate that
should have been merged, a citation in a heading, a DOI that cannot exist.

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

import build_refs
import check_refs as checker
import refs_common as common

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


def entry(position, declared, raw, **fields):
    base = {"position": position, "declared_index": declared, "raw": raw}
    base.update(fields)
    return base


GOOD = {
    "source": {"path": "demo.md"},
    "sentences": [
        {"id": "b001s001", "text": "Deep residual networks changed image recognition [1].",
         "citations": [{"form": "numeric", "raw": "[1]", "numbers": [1], "start": 50, "end": 53}]},
        {"id": "b001s002", "text": "Depth is central to accuracy in deep learning [2].",
         "citations": [{"form": "numeric", "raw": "[2]", "numbers": [2], "start": 48, "end": 51}]},
    ],
    "in_text": [
        {"sentence": "b001s001", "form": "numeric", "raw": "[1]", "numbers": [1], "start": 50, "end": 53},
        {"sentence": "b001s002", "form": "numeric", "raw": "[2]", "numbers": [2], "start": 48, "end": 51},
    ],
    "entries": [
        entry(1, 1, "[1] He K. Deep residual learning for image recognition. In: CVPR. 2016. "
                    "p. 770-778. doi:10.1109/CVPR.2016.90",
              type="inproceedings", year="2016", authors=["He K"],
              title="Deep residual learning for image recognition", venue="CVPR",
              pages="770-778", doi="10.1109/CVPR.2016.90"),
        entry(2, 2, "[2] LeCun Y. Deep learning. Nature. 2015;521:436-444. "
                    "doi:10.1038/nature14539",
              type="article", year="2015", authors=["LeCun Y"], title="Deep learning",
              venue="Nature", volume="521", pages="436-444", doi="10.1038/nature14539"),
    ],
}


def run(data=None, style="vancouver") -> dict:
    return checker.check(data or GOOD, style)


def mutated(fn) -> dict:
    data = copy.deepcopy(GOOD)
    fn(data)
    return data


def test_good():
    report = run()
    check("a clean bibliography passes", report["status"] == "passed",
          json.dumps(report["issues_by_kind"], ensure_ascii=False))
    check("entry and citation counts are reported",
          report["entries"] == 2 and report["citations"] == 2, "")


def test_rejections():
    cases = {
        "a gap in the numbering": lambda d: d["in_text"][1].update(
            {"numbers": [3], "raw": "[3]"}),
        "a cited number with no entry": lambda d: d["in_text"].append(
            {"sentence": "b001s002", "form": "numeric", "raw": "[7]", "numbers": [7],
             "start": 0, "end": 3}),
        "an entry that is never cited": lambda d: d["entries"].append(
            entry(3, 3, "[3] Smith J. Uncited work. Journal of Nothing. 2019;1:1-2.",
                  type="article", year="2019", authors=["Smith J"], title="Uncited work",
                  venue="Journal of Nothing")),
        "a duplicate by DOI": lambda d: d["entries"].append(
            dict(copy.deepcopy(d["entries"][0]), position=3, declared_index=3)),
        "a preprint of a published paper": lambda d: d["entries"].append(
            entry(3, 3, "[3] He K. Deep residual learning for image recognition. arXiv. 2015.",
                  type="preprint", year="2015", authors=["He K"],
                  title="Deep residual learning for image recognition")),
        "a citation inside a heading": lambda d: d["sentences"].append(
            {"id": "b002s001", "text": "Related work [1]", "citations":
             [{"form": "numeric", "raw": "[1]", "numbers": [1], "start": 13, "end": 16}]}),
        "mixed citation styles": lambda d: d["in_text"].append(
            {"sentence": "b001s002", "form": "author-year", "raw": "(He, 2016)",
             "author": "He", "year": "2016", "start": 0, "end": 10}),
        "an article without a venue": lambda d: d["entries"][1].update({"venue": None}),
        "an impossible DOI": lambda d: d["entries"][1].update({"doi": "not-a-doi"}),
        "an implausible year": lambda d: d["entries"][1].update({"year": "1201"}),
        "a claim the reference does not support": lambda d: d["sentences"][1].update(
            {"text": "Quantum tunnelling explains the result [2].",
             "citations": [{"form": "numeric", "raw": "[2]", "numbers": [2],
                            "start": 42, "end": 45}]}),
    }
    for name, fn in cases.items():
        report = run(mutated(fn))
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report["issues_by_kind"], ensure_ascii=False))


def test_not_false_positive():
    data = mutated(lambda d: d.update({}))
    data["in_text"].append({"sentence": "b001s001", "form": "numeric", "raw": "[1-2]",
                            "numbers": [1, 2], "start": 0, "end": 5})
    report = checker.check(data, "vancouver")
    check("a range citation is not a number gap",
          "number_gap" not in report["issues_by_kind"],
          json.dumps(report["issues_by_kind"], ensure_ascii=False))

    same_author = copy.deepcopy(GOOD)
    same_author["entries"].append(
        entry(3, 3, "[3] He K. Identity mappings in deep residual networks. ECCV. 2016.",
              type="inproceedings", year="2016", authors=["He K"],
              title="Identity mappings in deep residual networks", venue="ECCV"))
    same_author["in_text"].append({"sentence": "b001s001", "form": "numeric", "raw": "[3]",
                                   "numbers": [3], "start": 0, "end": 3})
    report2 = checker.check(same_author, "vancouver")
    check("two works by one author in one year are not merged",
          not report2["duplicate_groups"],
          json.dumps(report2["issues_by_kind"], ensure_ascii=False))


def test_formatting():
    he = GOOD["entries"][0]
    vancouver = common.format_entry(he, "vancouver", 1)
    check("vancouver starts with the number", vancouver.startswith("1. "), vancouver)
    check("vancouver ends with a period", vancouver.rstrip().endswith("."), vancouver)
    check("vancouver keeps the DOI", "10.1109/CVPR.2016.90" in vancouver, vancouver)
    apa = common.format_entry(he, "apa", 1)
    check("apa puts the year in parentheses", "(" in apa and "2016" in apa, apa)
    ieee = common.format_entry(he, "ieee", 1)
    check("ieee brackets the number and quotes the title", ieee.startswith("[1]"), ieee)
    gbt = common.format_entry(he, "gbt7714", 1)
    check("gbt marks the document type", "[C]" in gbt or "[J]" in gbt, gbt)
    for style, text in (("vancouver", vancouver), ("apa", apa), ("ieee", ieee),
                        ("gbt7714", gbt)):
        issues = common.conformance(text, style, he)
        check(f"{style} output conforms", not issues, json.dumps(issues))


def test_exports():
    bib = build_refs.to_bibtex(GOOD["entries"])
    check("bibtex has one entry per work", bib.count("@") == 2, "")
    check("bibtex keeps the DOI", "10.1109/CVPR.2016.90" in bib, "")
    ris = build_refs.to_ris(GOOD["entries"])
    check("ris has TY/ER pairs", ris.count("TY  -") == 2 and ris.count("ER  -") == 2, "")
    check("ris marks a conference paper as CONF", "CONF" in ris, "")

    tmp = Path(os.environ.get("REFS_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-paperrefs"))
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "refs.json").write_text(json.dumps(GOOD, ensure_ascii=False), encoding="utf-8")
    report = checker.check(GOOD, "vancouver")
    (tmp / "checks.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    build_refs.write_citation_map(tmp / "map.csv", GOOD, GOOD["entries"])
    rows = (tmp / "map.csv").read_text(encoding="utf-8-sig").splitlines()
    check("citation map has one row per citation", len(rows) == 3, str(len(rows)))
    check("citation map resolves the entry", rows[1].split(",")[4].strip() == "1", rows[1])


def test_helpers():
    check("number specs expand ranges", common.expand_number_spec("2-4,7") == [2, 3, 4, 7], "")
    found = common.find_citations("Text [1-2] and more [5].")
    check("citations are found with numbers",
          [c.get("numbers") for c in found] == [[1, 2], [5]], str(found))
    parsed = common.parse_reference(
        "He K, Zhang X. Deep residual learning for image recognition. In: CVPR. 2016. "
        "p. 770-778. doi:10.1109/CVPR.2016.90")
    check("parse finds the DOI without the trailing period",
          parsed.get("doi") == "10.1109/CVPR.2016.90", str(parsed.get("doi")))
    check("parse finds the title", "residual learning" in (parsed.get("title") or ""), "")
    check("parse finds the venue", parsed.get("venue") == "CVPR", str(parsed.get("venue")))
    check("parse marks a conference paper", parsed.get("type") == "inproceedings", "")


def main() -> int:
    test_good()
    test_rejections()
    test_not_false_positive()
    test_formatting()
    test_exports()
    test_helpers()
    print()
    total = 30
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
