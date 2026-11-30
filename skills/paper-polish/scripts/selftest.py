#!/usr/bin/env python3
"""Self-test: the polish checker must reject bad edits, not just accept good ones.

No PDF and no network. The skill's whole claim is that a polish is auditable, so
the tests are mostly *rejections*: a dropped citation, a strengthened claim, a
gratuitous rewrite, a missing reason.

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

import check_edits as checker
import pol_common as common

FAILED: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("PASS  " if cond else "FAIL  ") + name + (f"   {detail}" if detail and not cond else ""))
    if not cond:
        FAILED.append(name)


UNIT1 = "It is important to note that the accuracy is 84.2% [12], and we may see a a gain."
UNIT2 = "The training time was very long."

UNITS = {
    "source": {"path": "demo.md"},
    "paragraphs": [{"id": "p001", "kind": "prose", "text": f"{UNIT1} {UNIT2}"}],
    "units": [
        {"id": "p001s001", "paragraph": "p001", "kind": "prose", "text": UNIT1,
         "lint": common.lint(UNIT1), "readability": common.readability(UNIT1)},
        {"id": "p001s002", "paragraph": "p001", "kind": "prose", "text": UNIT2,
         "lint": common.lint(UNIT2), "readability": common.readability(UNIT2)},
    ],
}

GOOD = {
    "register": "journal",
    "edits": [
        {"id": "p001s001", "original": UNIT1,
         "revised": "The accuracy is 84.2% [12], and we may see a gain.",
         "types": ["redundancy", "grammar"],
         "reason": "The lead-in adds nothing and the article is duplicated; numbers, citation and hedge are untouched.",
         "risk": "low"},
        {"id": "p001s002", "original": UNIT2,
         "revised": "The training time was substantial.",
         "types": ["register"], "reason": "'very long' is conversational register for a journal.",
         "risk": "low"},
    ],
}


def run(edits=None) -> dict:
    return checker.run(UNITS, edits or GOOD)


def mutated(fn) -> dict:
    data = copy.deepcopy(GOOD)
    fn(data)
    return data


def test_good():
    report = run()
    check("a faithful polish passes", report["status"] == "passed",
          json.dumps(report["issues_by_kind"], ensure_ascii=False))
    check("it reports what the lint found", report["lint_before"] > 0, "")
    check("lint is gone after the edits", report["lint_after"] == 0, str(report["lint_after"]))
    check("coverage counts edited prose units", report["edits"] == 2, str(report["edits"]))


def test_rejections():
    cases = {
        "original not quoted verbatim": lambda d: d["edits"][0].update(
            {"original": "Something else entirely."}),
        "a number changed": lambda d: d["edits"][0].update(
            {"revised": "The accuracy is 84.3% [12], and we may see a gain."}),
        "a citation dropped": lambda d: d["edits"][0].update(
            {"revised": "The accuracy is 84.2%, and we may see a gain."}),
        "a cross-reference changed": lambda d: d["edits"][0].update(
            {"original": "See Fig. 3 and the accuracy is 84.2% [12], and we may see a a gain.",
             "revised": "See Fig. 4 and the accuracy is 84.2% [12], and we may see a gain."}),
        "the hedge disappeared": lambda d: d["edits"][0].update(
            {"revised": "The accuracy is 84.2% [12], and we see a gain."}),
        "the claim was strengthened": lambda d: d["edits"][0].update(
            {"revised": "The accuracy proves 84.2% [12], and we may see a gain."}),
        "negation lost": lambda d: d["edits"][0].update(
            {"original": "The model does not overfit, and we may see a a gain.",
             "revised": "The model overfits, and we may see a gain."}),
        "a new undefined acronym": lambda d: d["edits"][0].update(
            {"revised": "The accuracy is 84.2% [12] under the MLP, and we may see a gain."}),
        "a new lint problem introduced": lambda d: d["edits"][0].update(
            {"revised": "The accuracy is 84.2% [12], and we may see a  a gain !!."}),
        "nothing was actually fixed": lambda d: d["edits"][1].update(
            {"revised": "The training time was very very long, too."}),
        "gratuitous rewrite of a clean sentence": lambda d: d["edits"].append(
            {"id": "p001s002", "original": UNIT2,
             "revised": "The training duration proved to be considerable.",
             "types": ["clarity"], "reason": "Replaced with a synonym chain for variety.",
             "risk": "low"}),
        "register lowered": lambda d: d["edits"][1].update(
            {"revised": "The training time was a lot of time, you know."}),
        "edit type outside the vocabulary": lambda d: d["edits"][0].update(
            {"types": ["vibes"]}),
        "reason too short": lambda d: d["edits"][0].update({"reason": "better"}),
        "reason is a generic label": lambda d: d["edits"][0].update({"reason": "improved clarity"}),
        "duplicate edit for one unit": lambda d: d["edits"].append(
            copy.deepcopy(d["edits"][0])),
        "edit for an unknown unit": lambda d: d["edits"][0].update({"id": "p999s001"}),
        "register not declared": lambda d: d.update({"register": "blogpost"}),
        "a length blow-up": lambda d: d["edits"][1].update(
            {"revised": "The training time was substantial, and this observation follows "
                        "from the fact that the computation required a great deal of time "
                        "on the available hardware, as is well known."}),
    }
    for name, fn in cases.items():
        report = run(mutated(fn))
        check(f"checker rejects: {name}", report["status"] != "passed",
              json.dumps(report["issues_by_kind"], ensure_ascii=False))


def test_not_false_positive():
    # "et al" -> "et al." is a punctuation fix, not a citation change
    unit = "Prior work (Zhang et al, 2019) reported this."
    units = {"units": [{"id": "u1", "kind": "prose", "text": unit, "lint": common.lint(unit)}]}
    edit = {"register": "journal", "edits": [
        {"id": "u1", "original": unit, "revised": "Prior work (Zhang et al., 2019) reported this.",
         "types": ["abbreviation"], "reason": "'et al' requires a period in this style.",
         "risk": "low"}]}
    report = checker.run(units, edit)
    check("fixing 'et al' is not a citation change", "author_year_changed" not in report["issues_by_kind"],
          json.dumps(report["issues_by_kind"], ensure_ascii=False))

    # removing a space before a comma is a real edit, not "changed nothing"
    space_unit = "The gain was 3.5% , which is small."
    space_units = {"units": [{"id": "u1", "kind": "prose", "text": space_unit,
                              "lint": common.lint(space_unit)}]}
    space_edit = {"register": "journal", "edits": [
        {"id": "u1", "original": space_unit, "revised": "The gain was 3.5%, which is small.",
         "types": ["punctuation"], "reason": "No space is set before a comma in English.",
         "risk": "low"}]}
    report2 = checker.run(space_units, space_edit)
    check("deleting a stray space counts as a change",
          "edit_changes_nothing" not in report2["issues_by_kind"],
          json.dumps(report2["issues_by_kind"], ensure_ascii=False))

    # "can't" -> "cannot" must not look like the hedge "can" disappearing
    contraction_unit = "We can't exclude an effect, although we may see one."
    contraction_units = {"units": [{"id": "u1", "kind": "prose", "text": contraction_unit,
                                    "lint": common.lint(contraction_unit)}]}
    contraction_edit = {"register": "journal", "edits": [
        {"id": "u1", "original": contraction_unit,
         "revised": "We cannot exclude an effect, although we may see one.",
         "types": ["register"], "reason": "Contractions are avoided in journal prose.",
         "risk": "low"}]}
    report3 = checker.run(contraction_units, contraction_edit)
    check("expanding a contraction is not a lost hedge",
          "hedge_weakened" not in report3["issues_by_kind"],
          json.dumps(report3["issues_by_kind"], ensure_ascii=False))


def test_helpers():
    check("sentence splitter keeps 'et al.' intact",
          common.split_sentences("Prior work (Zhang et al. 2019) did this. We extend it.") ==
          ["Prior work (Zhang et al. 2019) did this.", "We extend it."], "")
    check("sentence splitter keeps Fig. 3 intact",
          len(common.split_sentences("See Fig. 3 for details. The trend holds.")) == 2, "")
    check("numbers are extracted with decimals",
          common.numbers_of("from 84.2% to 87.6%") == ["84.2", "87.6"], "")

    tmp = Path(os.environ.get("POL_SELFTEST_DIR", Path(tempfile.gettempdir()) / "dsh-selftest-paperpolish"))
    tmp.mkdir(parents=True, exist_ok=True)
    man = tmp / "m.md"
    man.write_text("# T\n\nIn order to test the things, we ran it.\n", encoding="utf-8")
    import ingest
    data = ingest.ingest(man)
    check("ingest produces units", data["stats"]["units"] >= 2, str(data["stats"]))
    check("ingest reports lint", data["stats"]["lint_issues"] >= 1, str(data["stats"]))
    check("ingest flags a heading separately",
          any(u["kind"] == "heading" for u in data["units"]), "")

    import build_polish
    polished, applied = build_polish.build_text(UNITS, GOOD)
    check("polished text applies the revisions", "84.2% [12], and we may see a gain." in polished, "")
    check("polished text keeps unedited sentences", "nothing" not in polished, "")


def main() -> int:
    test_good()
    test_rejections()
    test_not_false_positive()
    test_helpers()
    print()
    total = 33
    print(f"{total - len(FAILED)}/{total} checks passed")
    if FAILED:
        print("failed:", ", ".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    raise SystemExit(main())
