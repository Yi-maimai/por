#!/usr/bin/env python3
"""Run one case end to end and write the structured result the platform reads.

Order of work: discover inputs -> extract evidence -> (agent-authored plan) ->
validate -> build -> render -> result.json. Each stage writes its own report, so
a partial run still leaves an honest, inspectable trail.

The plan is authored by the agent, not by this script: a script cannot decide
what a paper's main line is. What the script does is refuse to ship a deck whose
plan cannot be checked against the paper.

Usage:
  python run_pipeline.py --case /input/case.json --input-dir /input \
      --workdir /app/work --out /app/output
  python run_pipeline.py ... --scaffold        # write a TODO plan skeleton first
  python run_pipeline.py ... --plan my-plan.json
  python run_pipeline.py ... --only validate   # ingest+validate, no deck
"""
from __future__ import annotations

import contract

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2p_common import read_json, write_json  # noqa: E402

HERE = Path(__file__).resolve().parent
PY = sys.executable

PAPER_SUFFIXES = {".pdf", ".md", ".txt", ".text"}
TEMPLATE_SUFFIXES = {".pptx", ".potx", ".ppt"}


def find_case_file(case: Path, input_dir: Path) -> Path | None:
    if case and case.exists():
        return case
    for name in ("case.json", "input.json", "task.json"):
        cand = input_dir / name
        if cand.exists():
            return cand
    return None


def discover(case: dict | None, input_dir: Path) -> dict:
    papers, templates = [], []
    if input_dir.exists():
        for p in sorted(input_dir.rglob("*")):
            if not p.is_file():
                continue
            suf = p.suffix.lower()
            if suf in PAPER_SUFFIXES:
                papers.append(p)
            elif suf in TEMPLATE_SUFFIXES:
                templates.append(p)
    declared = []
    if case:
        blob = json.dumps(case, ensure_ascii=False)
        declared = sorted({m.group(1) for m in
                           re.finditer(r'"([^"]+\.(?:pdf|pptx|potx|md))"', blob, re.I)})
    return {"papers": [str(p) for p in papers],
            "templates": [str(p) for p in templates],
            "declared": declared}


def case_id_of(case: dict | None) -> str:
    if not case:
        return "unknown"
    for key in ("case_id", "id", "challenge_id", "slug"):
        if case.get(key):
            return str(case[key])
    return "unknown"


def constraints_of(case: dict | None, plan: dict | None) -> dict:
    out = {}
    for src in (case or {}, (plan or {}).get("constraints") or {},
                (plan or {}).get("limits") or {}):
        if not isinstance(src, dict):
            continue
        for key in ("max_slides", "slide_limit", "slides", "minutes", "audience",
                    "language", "template", "constraints"):
            if src.get(key) not in (None, ""):
                out[key] = src[key]
    return out


def run(cmd: list[str], label: str) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    out = (proc.stdout or "").strip()
    payload = None
    if out.startswith("{"):
        try:
            payload = json.loads(out)
        except json.JSONDecodeError:
            payload = None
    return {"label": label, "cmd": cmd, "returncode": proc.returncode,
            "result": payload, "stdout": out[-4000:], "stderr": (proc.stderr or "")[-4000:]}


def scaffold_plan(paper: dict, case_id: str) -> dict:
    """A plan skeleton with real evidence ids and no invented content."""
    secs = paper.get("sections", [])
    units = paper.get("units", [])
    slides = [{
        "id": "s1", "layout": "title",
        "title": paper.get("title") or "TODO: 论文标题",
        "claim": "TODO: 用一句话说清这篇论文解决了什么问题",
        "bullets": ["TODO: 作者 / 单位 / 发表信息"],
        "evidence": [{"unit": "page:1", "page": 1, "quote": ""}],
        "notes": {"transition": "TODO: 开场一句话，说明为什么这个题目值得听",
                  "emphasis": "TODO", "delivery": "TODO", "qa": []},
    }]
    for i, sec in enumerate(secs[:4], start=2):
        slides.append({
            "id": f"s{i}", "layout": "content",
            "title": f"TODO: {sec.get('title', '')}"[:60],
            "claim": "TODO: 这一页只讲一个主张",
            "bullets": ["TODO: 3 条以内短语", "TODO: 数字必须来自原文"],
            "evidence": [{"unit": sec["id"], "page": sec.get("page"), "quote": ""}],
            "notes": {"transition": "TODO", "emphasis": "TODO", "delivery": "TODO", "qa": []},
        })
    for unit in units[:2]:
        slides.append({
            "id": f"s{len(slides) + 1}", "layout": "figure",
            "title": f"TODO: {unit.get('label', unit['id'])}",
            "claim": "TODO: 这张图支撑的主张",
            "bullets": ["TODO: 读图要点"],
            "evidence": [{"unit": unit["id"], "page": unit.get("page"),
                          "quote": unit.get("text", "")[:120]}],
            "visual": {"type": unit.get("kind", "figure"), "unit": unit["id"],
                       "label": unit.get("label", unit["id"])},
            "notes": {"transition": "TODO", "emphasis": "TODO", "delivery": "TODO", "qa": []},
        })
    return {"case_id": case_id, "scaffold": True,
            "paper": {"title": paper.get("title", ""), "authors": [], "venue": "",
                      "short_cite": ""},
            "narrative": {"thesis": "TODO", "arc": ["问题", "方法", "证据", "结论"]},
            "slides": slides}


def contract_fields(case: dict | None) -> list[str]:
    if not case:
        return []
    oc = case.get("output_contract")
    if isinstance(oc, dict):
        fields = oc.get("fields") if isinstance(oc.get("fields"), list) else list(oc.keys())
        return [str(f) for f in fields]
    if isinstance(oc, list):
        out = []
        for item in oc:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                out.append(str(item.get("name") or item.get("field") or item.get("key") or ""))
        return [f for f in out if f]
    return []


def contract_value(field: str, result: dict):
    key = field.lower().replace("-", "_")
    mapping = {
        "case_id": result["case_id"], "status": result["status"],
        "manifest": result["artifacts"], "artifacts": result["artifacts"],
        "slides": result["slides"], "pages": result["slides"],
        "evidence_map": result["evidence_map"], "sources": result["sources"],
        "uncertainty": result["uncertainty"], "changes": result["changes"],
        "sources_uncertainty_changes": {"sources": result["sources"],
                                        "uncertainty": result["uncertainty"],
                                        "changes": result["changes"]},
        "checks": result["checks"], "summary": result.get("summary"),
    }
    return mapping.get(key)


def write_evidence_md(path: Path, slides: list, paper: dict) -> None:
    lines = ["# 页级证据映射 / Page-level evidence map", "",
             f"- 论文: `{paper['source']['path']}`",
             f"- SHA256: `{paper['source']['sha256']}`",
             f"- 抽取后端: {paper['source']['backend']}（{paper['source']['pages']} 页）", "",
             "| 页 | 主张 | 证据 | 原文字段 |", "|-|-|-|-|"]
    for s in slides:
        cites = ", ".join(f"{e.get('unit')} p.{e.get('page')}"
                          for e in s["evidence"]) or "—"
        quote = (s["evidence"][0].get("quote", "") if s["evidence"] else "")[:60]
        lines.append(f"| {s['page']} | {s['claim']} | {cites} | {quote} |")
    lines += ["", "## 讲稿要点", ""]
    for s in slides:
        n = s["notes"]
        lines.append(f"### p{s['page']} {s['title']}")
        if n.get("transition"):
            lines.append(f"- 承接：{n['transition']}")
        if n.get("emphasis"):
            lines.append(f"- 强调：{n['emphasis']}")
        for qa in n.get("qa") or []:
            lines.append(f"- Q: {qa.get('q', '')} → A: {qa.get('a', '')}")
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_skill_version() -> str:
    doc = HERE.parent / "SKILL.md"
    if doc.exists():
        for line in doc.read_text(encoding="utf-8").splitlines():
            if line.startswith("version:"):
                return line.split(":", 1)[1].strip()
    return "0"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", type=Path, default=Path("/input/case.json"))
    ap.add_argument("--input-dir", type=Path, default=Path("/input"))
    ap.add_argument("--workdir", type=Path, default=Path("/app/work"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--plan", type=Path, default=None)
    ap.add_argument("--paper", type=Path, default=None)
    ap.add_argument("--template", type=Path, default=None)
    ap.add_argument("--template-mode", choices=["layouts", "deck"], default="layouts")
    ap.add_argument("--scaffold", action="store_true")
    ap.add_argument("--only", choices=["validate", "build"], default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    args.workdir.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "preview").mkdir(exist_ok=True)

    case_path = find_case_file(args.case, args.input_dir)
    case = read_json(case_path) if case_path and case_path.exists() else None
    case_id = case_id_of(case)
    inv = discover(case, args.input_dir)

    result: dict = {
        "case_id": case_id,
        "status": "failed",
        "skill": {"name": "paper2deck", "version": read_skill_version()},
        "inputs": {"case_file": str(case_path) if case_path else None,
                   "papers": inv["papers"], "templates": inv["templates"],
                   "declared_paths": inv["declared"]},
        "constraints": constraints_of(case, None),
        "artifacts": {}, "slides": [], "evidence_map": [], "checks": {},
        "sources": [], "uncertainty": [], "changes": [],
    }

    paper_path = args.paper
    if paper_path is None and inv["papers"]:
        if len(inv["papers"]) == 1:
            paper_path = Path(inv["papers"][0])
        else:
            paper_path = max((Path(p) for p in inv["papers"]),
                             key=lambda p: p.stat().st_size)
            result["uncertainty"].append(
                f"input has several paper-like files; used {paper_path.name}")
    if paper_path is None:
        result["error"] = "no paper input found (.pdf/.md/.txt) under the input directory"
        result = contract.apply(result, getattr(args, "case", None))
        write_json(args.out / "result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
        return 2

    paper_json = args.workdir / "paper.json"
    figdir = args.workdir / "figures"
    result["checks"]["ingest"] = run(
        [PY, str(HERE / "paper_ingest.py"), "--input", str(paper_path),
         "--out", str(paper_json), "--figdir", str(figdir)], "ingest")
    if result["checks"]["ingest"]["returncode"] != 0 or not paper_json.exists():
        result["error"] = "paper extraction failed; see checks.ingest"
        write_json(args.out / "result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
        return 3

    paper = read_json(paper_json)
    result["sources"].append({
        "kind": "paper", "path": str(paper_path),
        "sha256": paper["source"]["sha256"], "pages": paper["source"]["pages"],
        "backend": paper["source"]["backend"],
        "chars": paper["source"]["extracted_text_chars"],
        "units": paper["stats"]["units_found"],
        "sections": paper["stats"]["sections_found"],
    })
    if paper["source"]["backend_errors"]:
        result["uncertainty"].append(
            "extraction backends unavailable: " + "; ".join(paper["source"]["backend_errors"]))
    if paper["stats"]["needs_manual_text"]:
        result["uncertainty"].append(
            "very little text extracted; the PDF may be scanned or image-only (OCR needed)")

    plan_path = args.plan or (args.workdir / "deck-plan.json")
    if args.scaffold or not plan_path.exists():
        write_json(plan_path, scaffold_plan(paper, case_id))
        result["changes"].append(f"wrote plan scaffold at {plan_path}; fill the TODOs, "
                                 "then rerun without --scaffold")
        result["error"] = "plan scaffold only; no deck built"
        result["artifacts"] = {"paper_json": str(paper_json), "plan": str(plan_path)}
        write_json(args.out / "result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
        return 4

    plan = read_json(plan_path)
    result["constraints"] = constraints_of(case, plan)

    val_report = args.workdir / "validation.json"
    result["checks"]["validate"] = run(
        [PY, str(HERE / "validate_plan.py"), "--paper", str(paper_json),
         "--plan", str(plan_path), "--report", str(val_report)]
        + (["--strict"] if args.strict else []), "validate")
    validation = read_json(val_report) if val_report.exists() else {"status": "unknown"}
    result["checks"]["validation"] = validation
    if validation.get("status") != "passed":
        result["error"] = "plan failed evidence validation; see checks.validation.errors"
        result["artifacts"] = {"paper_json": str(paper_json), "plan": str(plan_path)}
        write_json(args.out / "result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
        return 5
    if args.only == "validate":
        result["status"] = "partial"
        result["error"] = "validate-only run; deck not built"
        write_json(args.out / "result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2)[:2000])
        return 0

    template = args.template or (Path(inv["templates"][0]) if inv["templates"] else None)
    deck = args.out / "deck.pptx"
    build_report = args.workdir / "build.json"
    build_cmd = [PY, str(HERE / "build_deck.py"), "--plan", str(plan_path),
                 "--paper", str(paper_json), "--out", str(deck),
                 "--report", str(build_report)]
    if template:
        build_cmd += ["--template", str(template), "--template-mode", args.template_mode]
    result["checks"]["build"] = run(build_cmd, "build")
    build = read_json(build_report) if build_report.exists() else {"status": "unknown"}
    result["checks"]["build"]["report"] = build
    deck_missing = not deck.exists()
    if deck_missing and build.get("status") != "partial":
        result["error"] = "deck build failed; see checks.build"
        write_json(args.out / "result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])
        return 6
    if deck_missing:
        # python-pptx 不在：仍然交付计划、大纲与预览，并写明缺什么
        result["status"] = "partial"
        uncertainty = result.setdefault("uncertainty", [])
        if isinstance(uncertainty, list):
            uncertainty.append(
                "no .pptx was produced because python-pptx is not installed; the deck plan, "
                "the markdown outline and the rendered PNG previews are still delivered")
        result.setdefault("artifacts", {})["outline"] = str(args.out / "deck.outline.md")

    render_report = args.workdir / "render.json"
    result["checks"]["render"] = run(
        [PY, str(HERE / "render_preview.py"), "--deck", str(deck),"--plan", str(plan_path),
         "--outdir", str(args.out / "preview"), "--report", str(render_report)], "render")
    render = read_json(render_report) if render_report.exists() else {"status": "unknown"}
    result["checks"]["render"]["report"] = render

    evidence_map = []
    for i, sp in enumerate(plan.get("slides") or [], start=1):
        evidence_map.append({
            "page": i, "id": sp.get("id"),
            "title": sp.get("title") or sp.get("claim"),
            "claim": sp.get("claim"), "bullets": sp.get("bullets") or [],
            "visual": sp.get("visual"), "evidence": sp.get("evidence") or [],
            "notes": sp.get("notes") or {},
        })
    result["slides"] = evidence_map
    result["evidence_map"] = [{"page": e["page"], "claim": e["claim"],
                               "cites": [x.get("unit") for x in e["evidence"]]}
                              for e in evidence_map]
    result["artifacts"] = {
        "deck": str(deck),
        "pdf": render.get("pdf", {}).get("pdf"),
        "preview_dir": str(args.out / "preview"),
        "plan": str(plan_path),
        "paper_json": str(paper_json),
        "validation": str(val_report) if val_report.exists() else None,
    }
    write_json(args.out / "deck-plan.json", plan)
    write_json(args.out / "paper.json", paper)
    write_evidence_md(args.out / "evidence-map.md", evidence_map, paper)

    if build.get("degradations"):
        result["changes"].extend(
            f"{d.get('slide')}: {d.get('what')} {d.get('detail', '')}".strip()
            for d in build["degradations"])
    if render.get("status") != "ok":
        result["uncertainty"].append(
            "export preview unavailable: " + str(render.get("pdf", {}).get("reason")
                                                 or render.get("status")))
    fonts = render.get("fonts") or {}
    if fonts.get("missing"):
        result["uncertainty"].append("fonts not installed locally, viewer may substitute: "
                                     + ", ".join(fonts["missing"]))
    if not template:
        result["uncertainty"].append(
            "no template supplied; the deck uses the skill's neutral built-in layout, "
            "not an institutional master")

    oc_fields = contract_fields(case)
    if oc_fields:
        result["output_contract"] = {f: contract_value(f, result) for f in oc_fields}
        result["output_contract_fields"] = oc_fields
    else:
        result["output_contract"] = {
            "case_id": case_id, "status": result["status"],
            "artifacts": result["artifacts"], "slides": evidence_map,
        }

    verify = build.get("verify") or {}
    ok = (validation.get("status") == "passed"
          and verify.get("issues") in ([], None)
          and render.get("status") == "ok")
    result["status"] = "ok" if ok else "partial"
    result["summary"] = (f"{len(evidence_map)} 页；证据校验通过；"
                         f"渲染 {render.get('status')}；"
                         f"{len(result['changes'])} 项降级记录")
    if not ok:
        result["error"] = ("deck built and validated, but deliverable is incomplete: "
                           + ("rendered preview missing; " if render.get("status") != "ok" else "")
                           + ("deck self-check issues; " if verify.get("issues") else ""))
    write_json(args.out / "result.json", result)
    print(json.dumps({"status": result["status"], "case_id": case_id,
                      "slides": len(evidence_map), "artifacts": result["artifacts"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
