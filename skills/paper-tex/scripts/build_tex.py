#!/usr/bin/env python3
"""Assemble a LaTeX project from structured content, then check it.

The point is not to hide LaTeX behind JSON: it is to make the project *complete*
(preamble, sections, bib, figures, build record) so the check means something, and
to keep every generated file editable afterwards.

Outputs:
  main.tex, sections/*.tex, refs.bib, build.json, figures/  (only if missing)
  report.md, checks.json, result.json

Usage:
  python build_tex.py --paper work/paper.json --out /app/output [--case /input/case.json]
"""
from __future__ import annotations

import contract

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_tex
from tex_common import Source

DEFAULT_PACKAGES = ["amsmath", "amssymb", "graphicx", "booktabs", "hyperref", "xcolor"]


def bib_entry(entry: dict) -> str:
    kind = entry.get("type") or "misc"
    key = entry.get("key") or "ref"
    fields = []
    for name in ("author", "title", "year", "booktitle", "journal", "volume",
                 "number", "pages", "doi", "url", "publisher", "school"):
        if entry.get(name):
            fields.append(f"  {name} = {{{entry[name]}}},")
    return f"@{kind}{{{key},\n" + "\n".join(fields) + "\n}\n"


def write_project(paper: dict, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    (out / "sections").mkdir(exist_ok=True)
    (out / "figures").mkdir(exist_ok=True)

    documentclass = paper.get("documentclass") or "article"
    options = paper.get("class_options") or []
    packages = paper.get("packages") or DEFAULT_PACKAGES
    authors = paper.get("authors") or [{"name": "Author", "affiliation": ""}]

    lines = [f"\\documentclass[{','.join(options)}]{{{documentclass}}}" if options
             else f"\\documentclass{{{documentclass}}}", ""]
    lines.append("% packages: keep the list short; every entry here is a build dependency")
    for package in packages:
        lines.append(f"\\usepackage{{{package}}}")
    lines += ["", f"\\title{{{paper.get('title') or 'Untitled'}}}",
              "\\author{" + " \\and ".join(
                  a.get("name", "") + (f"\\\\{a['affiliation']}" if a.get("affiliation") else "")
                  for a in authors) + "}",
              "\\date{}", "", "\\begin{document}", "\\maketitle", ""]

    abstract = paper.get("abstract")
    if abstract:
        lines += ["\\begin{abstract}", abstract.strip(), "\\end{abstract}", ""]

    section_files = []
    for index, section in enumerate(paper.get("sections") or [], start=1):
        name = section.get("file") or f"{index:02d}-{(section.get('title') or 'section').lower().replace(' ', '-')}"
        name = "".join(ch if ch.isalnum() or ch in "-_" else "" for ch in name) or f"{index:02d}"
        body = []
        title = section.get("title") or f"Section {index}"
        body.append(f"\\section{{{title}}}" + (f"\\label{{{section['label']}}}"
                                               if section.get("label") else ""))
        if section.get("content"):
            body += ["", section["content"].strip(), ""]
        for figure in section.get("figures") or []:
            body += ["", "\\begin{figure}[t]", "  \\centering",
                     f"  \\includegraphics[width={figure.get('width') or '0.8\\textwidth'}]"
                     f"{{{figure.get('path')}}}",
                     f"  \\caption{{{figure.get('caption') or ''}}}",
                     f"  \\label{{{figure.get('label')}}}",
                     "\\end{figure}", ""]
        for table in section.get("tables") or []:
            spec = table.get("spec") or "l" * len(table.get("header") or ["c"])
            body += ["", "\\begin{table}[t]", "  \\centering",
                     f"  \\caption{{{table.get('caption') or ''}}}",
                     f"  \\label{{{table.get('label')}}}",
                     f"  \\begin{{tabular}}{{{spec}}}", "    \\toprule",
                     "    " + " & ".join(table.get("header") or []) + " \\\\", "    \\midrule"]
            for row in table.get("rows") or []:
                body.append("    " + " & ".join(str(cell) for cell in row) + " \\\\")
            body += ["    \\bottomrule", "  \\end{tabular}", "\\end{table}", ""]
        for equation in section.get("equations") or []:
            body += ["", "\\begin{equation}",
                     f"  {equation.get('latex')}" + (f" \\label{{{equation['label']}}}"
                                                     if equation.get("label") else ""),
                     "\\end{equation}", ""]
        (out / "sections" / f"{name}.tex").write_text("\n".join(body) + "\n", encoding="utf-8")
        section_files.append(name)
        lines.append(f"\\input{{sections/{name}}}")
        lines.append("")

    if paper.get("bibliography"):
        style = paper.get("bibliography_style") or "plain"
        lines += [f"\\bibliographystyle{{{style}}}", "\\bibliography{refs}", ""]
        (out / "refs.bib").write_text(
            "\n".join(bib_entry(entry) for entry in paper["bibliography"]), encoding="utf-8")
    lines.append("\\end{document}")
    (out / "main.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")

    build = paper.get("build") or {}
    engine = build.get("engine") or "pdflatex"
    rounds = build.get("rounds") or (3 if paper.get("bibliography") else 2)
    (out / "build.json").write_text(json.dumps({
        "engine": engine,
        "version": build.get("version") or "TeX Live 2023 (declared)",
        "command": build.get("command") or
        (f"{engine} -interaction=nonstopmode main && bibtex main && "
         f"{engine} -interaction=nonstopmode main && "
         f"{engine} -interaction=nonstopmode main") if paper.get("bibliography")
        else f"{engine} -interaction=nonstopmode main",
        "rounds": rounds,
        "packages": packages,
        "note": build.get("note") or "",
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    for figure in paper.get("all_figures") or []:
        target = out / figure["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            _make_placeholder(target, figure.get("caption") or figure["path"])
    return {"sections": len(section_files), "files": section_files}


def _make_placeholder(path: Path, caption: str) -> None:
    """A real one-page PDF so \\includegraphics resolves without shipping binaries."""
    try:
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page(width=360, height=200)
        page.insert_text((30, 90), "placeholder figure", fontsize=14)
        page.insert_text((30, 120), caption[:60], fontsize=8)
        path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(path))
        doc.close()
    except Exception:
        path.write_bytes(b"%PDF-1.4\n%% placeholder\n")


def render_report(report: dict, project: dict, paper: dict) -> str:
    compile_info = report.get("compile") or {}
    lines = [f"# LaTeX 工程报告：{paper.get('title') or 'Untitled'}", "",
             f"> 文件 {report.get('files')} · bib 条目 {report.get('bib_entries')} · "
             f"检查 **{report.get('status')}**", ""]
    if compile_info.get("verified"):
        lines += [f"编译：**已用 {compile_info.get('engine')} 实际编译通过**", ""]
    else:
        lines += ["编译：**未验证** —— " + (compile_info.get("note") or "未尝试"), ""]
    if report.get("issues"):
        lines += ["| 类型 | 位置 | 说明 |", "|-|-|-|"]
        for issue in report["issues"]:
            where = f"{issue.get('file', '')}:{issue.get('line', '')}".strip(":")
            detail = issue.get("detail") or issue.get("key") or issue.get("command") or ""
            lines.append(f"| `{issue['kind']}` | `{where or '—'}` | {detail} |")
        lines.append("")
    lines += ["## 文件结构", "", "```"]
    for name in project.get("files") or []:
        lines.append(f"sections/{name}.tex")
    lines += ["main.tex", "refs.bib", "build.json", "```", ""]
    return "\n".join(lines)



def _escape_tex(text: str) -> str:
    """Escape the characters that break a build, leaving inline math alone."""
    import re as _re

    parts = _re.split(r"(\$[^$]*\$)", text)
    out = []
    for part in parts:
        if len(part) > 2 and part.startswith("$") and part.endswith("$"):
            out.append(part)
            continue
        for char, escaped in (("\\", r"\textbackslash{}"), ("%", r"\%"), ("&", r"\&"),
                              ("#", r"\#"), ("_", r"\_")):
            part = part.replace(char, escaped)
        out.append(part)
    return "".join(out)


def _paper_from_markdown(path: Path) -> dict:
    """Turn markdown into the paper structure this skill expects.

    Deliberately shallow: headings become sections, prose becomes content, and
    citation-like tokens become bib stubs. The point is that one command works on
    the raw case input; the agent can refine the json afterwards.
    """
    import re as _re

    text = path.read_text(encoding="utf-8", errors="replace")
    title = ""
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            break
    sections, current = [], None
    for line in text.splitlines():
        head = _re.match(r"^(#{2,4})\s+(.+)$", line)
        if head:
            current = {"title": head.group(2).strip(), "label": "", "content": []}
            sections.append(current)
            continue
        if current is not None and line.strip():
            current["content"].append(line.strip())
    if not sections:
        sections = [{"title": "Body", "label": "", "content":
                     [ln.strip() for ln in text.splitlines() if ln.strip()]}]
    for index, section in enumerate(sections, start=1):
        section["label"] = f"sec:{index}"
        section["content"] = "\n\n".join(_escape_tex(line) for line in section["content"])
    cited = sorted(set(_re.findall(r"\[([A-Za-z][\w:-]{2,30})\]", text)))
    # an "Abstract"/"摘要" heading is the document's abstract, not a numbered section
    abstract = ""
    kept = []
    for section in sections:
        if not abstract and section["title"].strip().lower() in {"abstract", "summary", "摘要"}:
            abstract = section["content"]
            continue
        kept.append(section)
    if abstract and kept:
        sections = kept
        for index, section in enumerate(sections, start=1):
            section["label"] = f"sec:{index}"
    elif not abstract and sections:
        # 原文没有「摘要」标题：取首段起头，并在源码里注明这是替代写法，方便作者复核
        first = (sections[0].get("content") or "").strip()
        abstract = ("% note: the source had no abstract heading; the first paragraph is used "
                    "as the abstract - replace it before submission\n" + first[:1200])
    return {"title": title or path.stem, "documentclass": "article",
            "abstract": abstract,
            "sections": sections,
            "bibliography": [{"key": key, "type": "article", "author": "", "title": key,
                              "year": ""} for key in cited]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paper", type=Path, default=None)
    ap.add_argument("--manuscript", type=Path, default=None,
                    help="raw markdown manuscript; converted to the paper json internally")
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--compile", choices=("auto", "force", "off"), default="auto")
    args = ap.parse_args()

    if args.paper is None:
        if args.manuscript is None:
            raise SystemExit("pass --paper paper.json or --manuscript raw.md")
        paper = _paper_from_markdown(args.manuscript)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "paper.json").write_text(json.dumps(paper, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
    else:
        paper = json.loads(args.paper.read_text(encoding="utf-8-sig"))
    project = write_project(paper, args.out)
    report = check_tex.check(args.out, args.compile, "main.tex")
    # the contract asks editable outputs to ship an inspectable preview; without an
    # engine this is an approximate render, and it says so
    preview = render_source_preview(args.out, args.out / "preview.png", paper)

    (args.out / "checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    (args.out / "report.md").write_text(render_report(report, project, paper), encoding="utf-8")

    result = {
        "case_id": _case_id(args.case),
        "status": "ok" if report["pass"] else report["status"],
        "document": {"title": paper.get("title"), "documentclass": paper.get("documentclass"),
                     "sections": project["sections"],
                     "bibliography_entries": len(paper.get("bibliography") or [])},
        "compile": report.get("compile"),
        "repro": report.get("repro"),
        "checks": report,
        "preview": preview,
        "artifacts": {"main": "main.tex", "sections": "sections/", "bib": "refs.bib",
                      "build": "build.json", "report": "report.md"},
    }
    result = contract.apply(result, getattr(args, "case", None))
    (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    print(json.dumps({"status": result["status"], "files": report["files"],
                      "issues": report["issues_by_kind"],
                      "compile_verified": (report.get("compile") or {}).get("verified"),
                      "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0 if report["pass"] else 1



FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    r"C:\\Windows\\Fonts\\msyh.ttc",
    r"C:\\Windows\\Fonts\\simhei.ttf",
]


def _font(size: int):
    from PIL import ImageFont

    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size), Path(candidate).name
            except Exception:
                continue
    return ImageFont.load_default(), "pillow-default"


def render_source_preview(project: Path, out_png: Path, paper: dict | None = None) -> dict:
    """Draw a page image from the assembled source, labelled as approximate.

    Deliberately explicit about what it is: `preview_kind` and the footer both say
    this is not a TeX render, because a reviewer must never mistake it for the
    compiled output.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return {"status": "skipped", "reason": "Pillow not installed"}
    texts = []
    main = project / "main.tex"
    if main.exists():
        texts.append(main.read_text(encoding="utf-8", errors="replace"))
    for section in sorted((project / "sections").glob("*.tex")):
        texts.append(section.read_text(encoding="utf-8", errors="replace"))
    if not texts:
        return {"status": "skipped", "reason": "no source to preview"}

    # keep section titles, drop pure layout commands, and wrap long prose so the
    # page is readable instead of one truncated line per paragraph
    skip = ("\\documentclass", "\\usepackage", "\\begin", "\\end", "\\maketitle",
            "\\label", "\\caption", "\\input", "\\bibliography", "\\bibliographystyle",
            "\\centering", "\\includegraphics", "\\toprule", "\\midrule", "\\bottomrule")
    head_re = re.compile(r"^\\(section|subsection|subsubsection)\{(.+?)\}")
    lines: list[tuple[str, str]] = []
    for text in texts:
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("%"):
                continue
            head = head_re.match(line)
            if head:
                lines.append(("head", head.group(2)))
                continue
            if line.startswith(skip):
                continue
            line = (line.replace("\\cite{", "[").replace("\\ref{", "[")
                    .replace("\\eqref{", "[").replace("\\%", "%")
                    .replace("{", "[").replace("}", "]").replace("$", ""))
            current = ""
            for word in line.split():
                if len(current) + len(word) + 1 > 78:
                    lines.append(("body", current))
                    current = word
                else:
                    current = f"{current} {word}".strip()
            if current:
                lines.append(("body", current))
    if not lines:
        return {"status": "skipped", "reason": "source had no drawable text"}

    body_font, font_name = _font(18)
    title_font, _ = _font(26)
    head_font, _ = _font(21)
    width, height = 1240, 1754
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title = str((paper or {}).get("title") or "LaTeX source")
    draw.text((80, 70), title[:52], fill="black", font=title_font)
    draw.line((80, 110, width - 80, 110), fill="black")
    y = 140
    for kind, text in lines:
        if kind == "head":
            y += 6
            draw.text((80, y), text[:60], fill="black", font=head_font)
            y += 30
        else:
            draw.text((80, y), text, fill="black", font=body_font)
            y += 22
        if y > height - 90:
            break
    draw.text((80, height - 60),
              "approximate preview rendered from source (no TeX engine); "
              "not the compiled PDF", fill="grey", font=body_font)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_png)
    return {"status": "ok", "png": str(out_png), "font": font_name,
            "preview_kind": "approximate source render (no TeX engine)",
            "note": "this is NOT the compiled PDF"}


def _case_id(case_arg) -> str | None:
    if not case_arg:
        return None
    path = Path(case_arg)
    if not path.exists():
        return None
    try:
        case = json.loads(path.read_text(encoding="utf-8-sig"))
        return case.get("case_id") or case.get("id")
    except Exception:
        return None


if __name__ == "__main__":
    raise SystemExit(main())
