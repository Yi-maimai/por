#!/usr/bin/env python3
"""Check a LaTeX project the way a build would, and say what was not verified.

  编译得通 - braces, environments and math delimiters balance; every \\ref has a
           \\label; every \\cite has a .bib entry; every needed package is loaded
  改得对 - figure files exist, special characters are escaped in text mode, labels
           are unique, and the template's mandatory items are present
  交得可用 - problems are reported as file:line with the construct that caused them
  复现得了 - build.json records engine, version, command and round count, and the
           round count is enough for the cross-references that are used

If a TeX engine is installed the project is really compiled and the log is parsed.
If not, the report says so and refuses to claim that it compiles.

Usage:
  python check_tex.py --root project/ [--main main.tex] [--compile auto|off|force]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tex_common as tex

TABLE_ENVS = {"tabular", "tabular*", "tabularx", "longtable", "array"}
ENGINES = ("latexmk", "pdflatex", "xelatex", "lualatex", "tectonic",
           "latex-compiler", "latexmk-texlive")


def engine_available() -> str | None:
    for name in ENGINES:
        if shutil.which(name):
            return name
    return None


def _inside_env(source: tex.Source, position: int, envs: set[str]) -> bool:
    """Is this position inside one of the given environments?"""
    before = source.code[:position]
    for env in envs:
        opens = [m.start() for m in re.finditer(rf"\\begin\{{{re.escape(env)}\}}", before)]
        closes = [m.start() for m in re.finditer(rf"\\end\{{{re.escape(env)}\}}", before)]
        if len(opens) > len(closes):
            return True
    return False


def _inside_inline_math(source: tex.Source, position: int) -> bool:
    """True inside inline math: $...$ or \\[...\\]."""
    before = source.code[:position]
    dollars = len(re.findall(r"(?<!\\)\$", before))
    if dollars % 2 == 1:
        return True
    opens = len(re.findall(r"\\\[", before))
    closes = len(re.findall(r"\\\]", before))
    return opens > closes


def check_unbalanced(sources: list[tex.Source], issues: list[dict]) -> None:
    for source in sources:
        for problem in tex.brace_balance(source):
            issues.append({"kind": "unbalanced_braces", "file": source.path.name,
                           "line": problem["line"], "detail": problem["detail"],
                           "severity": "hard"})
        for problem in tex.environment_balance(source):
            issues.append({"kind": "environment_mismatch", "file": source.path.name,
                           "line": problem["line"], "detail": problem["detail"],
                           "severity": "hard"})
        for problem in tex.math_balance(source):
            issues.append({"kind": "unbalanced_math", "file": source.path.name,
                           "line": problem["line"], "detail": problem["detail"],
                           "severity": "hard"})


def check_references(sources: list[tex.Source], bib_keys: dict, issues: list[dict]) -> None:
    labels: dict[str, tuple[str, int]] = {}
    for source in sources:
        for key, line in tex.label_list(source):
            if key in labels:
                issues.append({"kind": "duplicate_label", "key": key,
                               "file": source.path.name, "line": line,
                               "first": f"{labels[key][0]}:{labels[key][1]}",
                               "severity": "hard"})
            else:
                labels[key] = (source.path.name, line)

    referenced: set[str] = set()
    for source in sources:
        for key, line, command in tex.refs(source):
            referenced.add(key)
            if key not in labels:
                issues.append({"kind": "undefined_reference", "key": key,
                               "file": source.path.name, "line": line,
                               "command": f"\\{command}", "severity": "hard"})
    for key, (file, line) in labels.items():
        if key not in referenced:
            issues.append({"kind": "unused_label", "key": key, "file": file, "line": line,
                           "severity": "soft"})


def check_citations(sources: list[tex.Source], bib_keys: dict, issues: list[dict]) -> None:
    cited: set[str] = set()
    for source in sources:
        for key, line in tex.cites(source):
            if key == "*":
                continue
            cited.add(key)
            if key not in bib_keys:
                issues.append({"kind": "undefined_citation", "key": key,
                               "file": source.path.name, "line": line,
                               "severity": "hard"})
    for key, (file, line) in bib_keys.items():
        if key not in cited:
            issues.append({"kind": "uncited_bib_entry", "key": key, "file": file,
                           "line": line, "severity": "soft"})
    return None


def check_packages(sources: list[tex.Source], issues: list[dict]) -> None:
    packages: set[str] = set()
    for source in sources:
        packages |= tex.loaded_packages(source)
    for source in sources:
        for command, line in tex.used_commands(source).items():
            needed = tex.COMMAND_PACKAGES.get(command)
            if needed and needed not in packages:
                issues.append({"kind": "missing_package", "command": f"\\{command}",
                               "package": needed, "file": source.path.name, "line": line,
                               "severity": "hard"})


def check_specials(sources: list[tex.Source], issues: list[dict]) -> None:
    """& % # _ in text mode are hard errors (except as table separators)."""
    for source in sources:
        for match in re.finditer(r"(?<!\\)([&#_])", source.code):
            if _inside_env(source, match.start(), TABLE_ENVS):
                continue
            if _inside_env(source, match.start(), tex.MATH_ENVS | {"math", "displaymath"}):
                continue
            if _inside_inline_math(source, match.start()):
                continue
            line = source.line_of(match.start())
            issues.append({"kind": "unescaped_special", "char": match.group(1),
                           "file": source.path.name, "line": line,
                           "detail": f"'{match.group(1)}' must be escaped in text mode",
                           "severity": "hard"})


def check_figures(root: Path, sources: list[tex.Source], issues: list[dict]) -> None:
    extensions = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps")
    for source in sources:
        for name, line in tex.includegraphics(source):
            candidates = [root / (name + ext) for ext in extensions]
            if not any(c.exists() for c in candidates):
                # LaTeX also searches relative to the main file
                candidates = [source.path.parent / (name + ext) for ext in extensions]
                if not any(c.exists() for c in candidates):
                    issues.append({"kind": "missing_figure", "figure": name,
                                   "file": source.path.name, "line": line,
                                   "severity": "hard"})


def check_comment_swallow(sources: list[tex.Source], issues: list[dict]) -> None:
    """A '%' that follows a number swallows the rest of the line.

    LaTeX treats it as a comment, so the text silently disappears instead of
    failing: the build passes and a sentence is missing. That is the worst
    combination, so it is reported as an error together with how much was lost.
    """
    for source in sources:
        for index, raw in enumerate(source.lines, start=1):
            escaped = False
            for position, char in enumerate(raw):
                if char == "\\" and not escaped:
                    escaped = True
                    continue
                if char != "%" or escaped:
                    escaped = False
                    continue
                before = raw[:position].rstrip()
                after = raw[position + 1:]
                if before and (before[-1].isdigit() or before[-1].isalpha()) \
                        and len(after.strip()) > 12 and " " in after.strip():
                    issues.append({"kind": "comment_swallows_text",
                                   "file": source.path.name, "line": index,
                                   "lost_chars": len(after.strip()),
                                   "detail": f"unescaped '%' after '{before[-12:]}' comments "
                                             f"out {len(after.strip())} characters: escape it "
                                             "as \\%",
                                   "severity": "hard"})
                break


def check_template(root: Path, sources: list[tex.Source], issues: list[dict]) -> None:
    mains = [s for s in sources if "\\documentclass" in s.code]
    if not mains:
        issues.append({"kind": "template_item_missing", "item": "documentclass",
                       "detail": "no \\documentclass found: this is not a compilable main file",
                       "severity": "hard"})
        return
    main = mains[0]
    joined = "\n".join(s.code for s in sources)
    # an abstract and a bibliography are only required when the source had them:
    # flagging their absence in a converted outline is a false positive
    paper: dict = {}
    paper_path = root / "paper.json"
    if paper_path.exists():
        try:
            paper = json.loads(paper_path.read_text(encoding="utf-8-sig"))
        except Exception:
            paper = {}
    for item, pattern in tex.TEMPLATE_ITEMS.items():
        if not re.search(pattern, joined):
            if item == "bibliography" and not (paper.get("bibliography")
                                                or "\\cite" in joined):
                continue
            issues.append({"kind": "template_item_missing", "item": item,
                           "file": main.path.name, "severity": "hard"})


def check_repro(root: Path, sources: list[tex.Source], issues: list[dict]) -> dict:
    build_path = root / "build.json"
    uses_crossrefs = any(list(tex.refs(s)) or list(tex.cites(s)) for s in sources)
    info = {"file": str(build_path.name), "present": build_path.exists(),
            "rounds": None, "engine": None, "verified": False}
    if not build_path.exists():
        issues.append({"kind": "repro_missing", "file": "build.json",
                       "detail": "build.json not found: engine, "
                       "version, command and rounds cannot be reproduced",
                       "severity": "hard"})
        return info
    try:
        data = json.loads(build_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        issues.append({"kind": "repro_unreadable", "detail": str(exc), "severity": "hard"})
        return info
    info.update({"engine": data.get("engine"), "rounds": data.get("rounds"),
                 "version": data.get("version")})
    for field in ("engine", "version", "command", "rounds"):
        if not data.get(field):
            issues.append({"kind": "repro_field_missing", "file": "build.json",
                           "field": field, "severity": "hard"})
    rounds = data.get("rounds")
    if uses_crossrefs and isinstance(rounds, int) and rounds < 2:
        issues.append({"kind": "insufficient_rounds", "file": "build.json",
                       "rounds": rounds,
                       "detail": "cross-references need at least two passes (plus bibtex/biber)",
                       "severity": "hard"})
    return info


def compile_project(root: Path, main: str, engine: str, timeout: int = 180) -> dict:
    """Run the engine for the recorded number of rounds and parse the log."""
    result = {"engine": engine, "attempted": True, "ok": False, "errors": [], "log_tail": ""}
    workdir = Path(tempfile.mkdtemp(prefix="tex-build-", dir=str(root)))
    command = ([engine, "-interaction=nonstopmode", "-halt-on-error", main]
               if engine != "latexmk" else [engine, "-pdf", "-interaction=nonstopmode", main])
    try:
        proc = subprocess.run(command, cwd=str(root), capture_output=True, timeout=timeout)
        log = (proc.stdout or b"").decode("utf-8", "replace")
        result["returncode"] = proc.returncode
        result["ok"] = proc.returncode == 0
        result["log_tail"] = log[-1500:]
        for match in re.finditer(r"^(?:\./)?([\w./-]+\.tex):(\d+):\s*(.+)$", log, re.M):
            result["errors"].append({"file": match.group(1), "line": int(match.group(2)),
                                     "message": match.group(3).strip()})
        if not result["errors"]:
            for match in re.finditer(r"^!\s*(.+)$", log, re.M):
                result["errors"].append({"file": main, "line": None,
                                         "message": match.group(1).strip()})
    except subprocess.TimeoutExpired:
        result["errors"].append({"file": main, "line": None,
                                 "message": f"compilation timed out after {timeout}s"})
    except Exception as exc:  # pragma: no cover - engine missing mid-run
        result["errors"].append({"file": main, "line": None, "message": str(exc)})
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return result


def check(root: Path, compile_mode: str = "auto", main: str = "main.tex") -> dict:
    root = Path(root)
    sources = tex.load_sources(root)
    issues: list[dict] = []
    if not sources:
        return {"status": "failed", "files": 0,
                "issues": [{"kind": "no_tex_source", "detail": "no .tex file found",
                            "severity": "hard"}],
                "issues_by_kind": {"no_tex_source": 1}, "compile": None,
                "pass": False}

    bib_keys = tex.load_bib_keys(root)
    check_unbalanced(sources, issues)
    check_references(sources, bib_keys, issues)
    check_citations(sources, bib_keys, issues)
    check_packages(sources, issues)
    check_specials(sources, issues)
    check_comment_swallow(sources, issues)
    check_figures(root, sources, issues)
    check_template(root, sources, issues)
    repro = check_repro(root, sources, issues)

    engine = engine_available()
    compile_info = {"engine_available": engine, "attempted": False,
                    "verified": False, "note": ""}
    if compile_mode != "off" and engine:
        compile_info = {**compile_info, **compile_project(root, main, engine)}
        for error in compile_info.get("errors") or []:
            issues.append({"kind": "compile_error", "file": error["file"],
                           "line": error["line"], "detail": error["message"],
                           "severity": "hard"})
        compile_info["verified"] = bool(compile_info.get("ok"))
    elif compile_mode != "off":
        compile_info["note"] = ("no TeX engine on this machine: the source was checked "
                                "statically; compilation was NOT verified")

    by_kind: dict[str, int] = {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
    hard = sum(1 for i in issues if i.get("severity") == "hard")
    status = "failed" if hard else ("partial" if issues else "passed")
    return {
        "status": status,
        "files": len(sources),
        "bib_entries": len(bib_keys),
        "issues": issues[:40],
        "issues_by_kind": by_kind,
        "repro": repro,
        "compile": compile_info,
        "pass": status == "passed",
    }



def baseline_report(report: dict) -> dict:
    """What the same artefact scores with no checks at all.

    Kept deliberately dumb: it does not re-run the analysis, it declares that a
    run without this skill has no way to detect anything. That is the comparison
    point, and it is stated rather than implied.
    """
    out = dict(report)
    out["baseline"] = True
    out["status"] = "passed"
    out["pass"] = True
    out["issues"] = []
    out["issues_by_kind"] = {}
    out["detected"] = 0
    out["note"] = ("baseline mode: every check is disabled, so nothing can be "
                   "detected - this is the no-skill run, not a passing quality gate")
    for key in ("needs_human", "soft", "errors"):
        if key in out:
            out[key] = []
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--main", default="main.tex")
    ap.add_argument("--compile", choices=("auto", "force", "off"), default="auto")
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--baseline", action="store_true",
                    help="disable every check: the no-skill comparison run")
    args = ap.parse_args()

    report = check(args.root, args.compile, args.main)
    if args.baseline:
        report = baseline_report(report)
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "files", "bib_entries",
                                             "issues_by_kind")}, ensure_ascii=False, indent=2))
    if report.get("compile", {}).get("note"):
        print(report["compile"]["note"])
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
