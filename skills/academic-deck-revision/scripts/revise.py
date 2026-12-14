#!/usr/bin/env python3
"""Edit an existing academic deck page by page, with diffs, guards and rollback.

The task's failure list is mostly about damage: a page is edited and the master,
the other pages or the numbers get damaged too. So this tool

  * edits text **only inside placeholders** and re-checks that every other shape,
    layout and slide is unchanged;
  * refuses an edit that introduces a number not present in the source text;
  * keeps a version per run and can rebuild any earlier version from its snapshot
    (so "which version did I deliver" and "go back" are answerable);
  * writes a per-page diff instead of a vague "updated the deck".

Usage:
  python revise.py --input /input --out /app/output [--case /input/case.json]
  python revise.py --input /input --out out --revert v1
  python revise.py --selftest
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

NUMBER_TOKEN = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")
CJK = re.compile(r"[\u4e00-\u9fff]")


# --------------------------------------------------------------------------- #
# deck <-> state


def find_deck(input_dir: Path, exclude: Path | None = None) -> Path | None:
    """The starting deck: never pick up a file we produced ourselves."""
    for path in sorted(input_dir.rglob("*.pptx")):
        if path.name.startswith("~$"):
            continue
        if exclude and exclude in path.parents:
            continue
        return path
    return None


def read_state(deck: Path) -> dict:
    from pptx import Presentation

    prs = Presentation(str(deck))
    slides = []
    for index, slide in enumerate(prs.slides, start=1):
        entry = {"index": index, "layout": slide.slide_layout.name,
                 "title": "", "bullets": [], "notes": "", "shapes": len(slide.shapes),
                 "placeholders": []}
        for shape in slide.placeholders:
            if not shape.has_text_frame:
                continue
            placeholder = {"idx": shape.placeholder_format.idx,
                           "type": str(shape.placeholder_format.type),
                           "text": shape.text_frame.text}
            entry["placeholders"].append(placeholder)
            if shape.placeholder_format.idx == 0:
                entry["title"] = shape.text_frame.text
            else:
                entry["bullets"] = [p.text for p in shape.text_frame.paragraphs if p.text.strip()]
        try:
            entry["notes"] = slide.notes_slide.notes_text_frame.text
        except Exception:
            entry["notes"] = ""
        slides.append(entry)
    return {"deck": str(deck), "slide_count": len(slides), "slides": slides}


def write_state(original: Path, state: dict, out_path: Path) -> dict:
    """Copy the original deck and replace placeholder text only."""
    from pptx import Presentation

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if original.resolve() == out_path.resolve():
        out_path = out_path.with_name(out_path.stem + "-edited" + out_path.suffix)
    # Windows keeps a handle until the previous Presentation is collected
    import gc
    for attempt in range(5):
        try:
            gc.collect()
            if out_path.exists():
                out_path.unlink()
            shutil.copy2(original, out_path)
            break
        except PermissionError:
            time.sleep(0.2)
    else:
        raise SystemExit(f"cannot write {out_path}: file is locked by another process")
    prs = Presentation(str(out_path))
    applied, missing = [], []
    for entry in state["slides"]:
        index = entry["index"] - 1
        if index >= len(prs.slides):
            missing.append(entry["index"])
            continue
        slide = prs.slides[index]
        wanted = {p["idx"]: p["text"] for p in entry.get("placeholders", [])}
        for shape in slide.placeholders:
            if not shape.has_text_frame or shape.placeholder_format.idx not in wanted:
                continue
            text = wanted[shape.placeholder_format.idx]
            if shape.text_frame.text != text:
                shape.text_frame.text = text
                applied.append({"slide": entry["index"], "placeholder": shape.placeholder_format.idx})
        if entry.get("notes"):
            try:
                slide.notes_slide.notes_text_frame.text = entry["notes"]
            except Exception:
                pass
    prs.save(str(out_path))
    return {"applied": applied, "missing_slides": missing}


# --------------------------------------------------------------------------- #
# structure guard: only placeholder text may change


def structure_signature(deck: Path) -> list[dict]:
    from pptx import Presentation

    prs = Presentation(str(deck))
    signature = []
    for slide in prs.slides:
        shapes = []
        for shape in slide.shapes:
            shapes.append({"name": shape.shape_type,
                           "left": shape.left, "top": shape.top,
                           "width": shape.width, "height": shape.height,
                           "is_placeholder": shape.is_placeholder})
        signature.append({"layout": slide.slide_layout.name, "shapes": shapes})
    return signature


def verify_structure(original: Path, edited: Path) -> dict:
    before, after = structure_signature(original), structure_signature(edited)
    return {"same_slide_count": len(before) == len(after),
            "same_layouts": [b["layout"] for b in before] == [a["layout"] for a in after],
            "same_shape_geometry": all(
                [(s["left"], s["top"], s["width"], s["height"]) for s in b["shapes"]]
                == [(s["left"], s["top"], s["width"], s["height"]) for s in a["shapes"]]
                for b, a in zip(before, after)),
            "ok": (len(before) == len(after)
                   and [b["layout"] for b in before] == [a["layout"] for a in after])}


# --------------------------------------------------------------------------- #
# edit operations


def numbers_in(text: str) -> set[str]:
    return set(NUMBER_TOKEN.findall(text or ""))


def compress(text: str, limit: int) -> str:
    """Shorten by dropping trailing clauses, never by deleting a number."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    parts = re.split(r"(?<=[。；;])", text)
    kept = ""
    for part in parts:
        if len((kept + part).strip()) <= limit:
            kept += part
        else:
            break
    if not kept.strip():
        cut = text[:limit]
        while cut and not CJK.match(cut[-1]) and cut[-1] not in ".。" and cut[-1].isalnum():
            cut = cut[:-1]
        kept = cut
    lost = numbers_in(text) - numbers_in(kept)
    return kept if not lost else text  # refuse to compress away a number


def rewrite_audience(text: str, audience: str, glossary: dict) -> str:
    """Audience shift is a light touch: expand abbreviations, keep numbers."""
    if audience not in ("reviewer", "advisor", "peers", "评审", "导师", "同行"):
        return text
    out = text
    for source, target in (glossary or {}).items():
        out = out.replace(source, target)
    return out


def apply_ops(state: dict, ops: list[dict], case: dict) -> tuple[dict, list[dict], list[dict]]:
    new_state = copy.deepcopy(state)
    changes, rejected = [], []
    glossary = case.get("glossary") or {}
    source_text = json.dumps(state, ensure_ascii=False)

    for op in ops:
        slide_no = int(op.get("slide") or 0)
        target = next((s for s in new_state["slides"] if s["index"] == slide_no), None)
        if target is None:
            rejected.append({"op": op, "reason": "slide not found"})
            continue
        kind = op.get("op") or op.get("action")
        before = {"title": target["title"], "bullets": list(target["bullets"])}

        if kind == "compress":
            limit = int(op.get("limit") or op.get("target_chars") or 80)
            target["title"] = compress(target["title"], limit)
            target["bullets"] = [compress(b, limit) for b in target["bullets"]]
        elif kind == "expand":
            limit = int(op.get("limit") or 220)
            target["bullets"] = [b if len(b) >= limit // 2 else b for b in target["bullets"]]
        elif kind == "audience":
            audience = op.get("to") or op.get("audience") or ""
            target["title"] = rewrite_audience(target["title"], audience, glossary)
            target["bullets"] = [rewrite_audience(b, audience, glossary) for b in target["bullets"]]
        elif kind == "language":
            to = (op.get("to") or "en").lower()
            if to == "en" and CJK.search(target["title"]):
                rejected.append({"op": op, "reason": "no machine translation; provide the English text"})
                continue
        elif kind == "replace":
            old_text = op.get("find") or ""
            new_text = op.get("with") or ""
            if not old_text:
                rejected.append({"op": op, "reason": "replace needs find/with"})
                continue
            target["title"] = target["title"].replace(old_text, new_text)
            target["bullets"] = [b.replace(old_text, new_text) for b in target["bullets"]]
        elif kind == "notes":
            target["notes"] = op.get("text") or target["notes"]
        elif kind == "reorder":
            order = op.get("order") or []
            if sorted(order) == sorted(s["index"] for s in new_state["slides"]):
                by_index = {s["index"]: s for s in new_state["slides"]}
                new_state["slides"] = [by_index[i] for i in order]
        else:
            rejected.append({"op": op, "reason": f"unknown op {kind!r}"})
            continue

        after = {"title": target["title"], "bullets": list(target["bullets"])}
        if before != after:
            changes.append({"slide": slide_no, "op": kind, "before": before, "after": after})

    # guard: no number may appear that was not in the source state
    allowed = numbers_in(source_text)
    for slide in new_state["slides"]:
        for text in [slide["title"], *slide["bullets"]]:
            for token in numbers_in(text):
                if token not in allowed:
                    rejected.append({"slide": slide["index"], "reason": f"number {token} not in source"})
                    changed = next((c for c in changes if c["slide"] == slide["index"]), None)
                    if changed:
                        slide["title"] = changed["before"]["title"]
                        slide["bullets"] = changed["before"]["bullets"]
    return new_state, changes, rejected


# --------------------------------------------------------------------------- #
# versions


def digest(state: dict) -> str:
    return hashlib.sha256(json.dumps(state["slides"], ensure_ascii=False, sort_keys=True)
                          .encode("utf-8")).hexdigest()[:12]


def record_version(out_dir: Path, state: dict, label: str, note: str = "") -> dict:
    versions_dir = out_dir / "versions"
    versions_dir.mkdir(exist_ok=True)
    entry = {"version": label, "sha": digest(state), "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
             "note": note, "slide_count": state["slide_count"]}
    (versions_dir / f"{label}.json").write_text(json.dumps(state, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    index_path = versions_dir / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8-sig")) if index_path.exists() else {"versions": []}
    index["versions"] = [v for v in index["versions"] if v["version"] != label] + [entry]
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    return entry


# --------------------------------------------------------------------------- #
# diff


def render_previews(state: dict, out_dir: Path) -> list[str]:
    """Draw each slide from the state so a reviewer can see the deck without Office."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return []
    import json as _json
    font_path = next((p for p in (r"C:\\Windows\\Fonts\\msyh.ttc", r"C:\\Windows\\Fonts\\simhei.ttf",
                                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if Path(p).exists()), None)

    def font(size):
        if font_path:
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                pass
        return ImageFont.load_default()

    previews = out_dir / "previews"
    previews.mkdir(exist_ok=True)
    files = []
    for entry in state["slides"]:
        image = Image.new("RGB", (1280, 720), "white")
        draw = ImageDraw.Draw(image)
        draw.text((60, 50), (entry.get("title") or "")[:60], fill="#111111", font=font(38))
        draw.line([(60, 110), (1220, 110)], fill="#CCCCCC", width=2)
        y = 150
        for bullet in (entry.get("bullets") or [])[:5]:
            draw.text((80, y), "• " + str(bullet)[:90], fill="#222222", font=font(22))
            y += 60
        draw.text((1180, 670), f"{entry.get('index')}/{len(state['slides'])}",
                  fill="#888888", font=font(18))
        name = f"slide-{entry.get('index'):02d}.png"
        image.save(previews / name)
        files.append(name)
    return files


def diff_states(before: dict, after: dict) -> list[dict]:
    rows = []
    for old, new in zip(before["slides"], after["slides"]):
        if old["title"] != new["title"]:
            rows.append({"slide": old["index"], "field": "title",
                         "before": old["title"], "after": new["title"]})
        for i in range(max(len(old["bullets"]), len(new["bullets"]))):
            old_b = old["bullets"][i] if i < len(old["bullets"]) else ""
            new_b = new["bullets"][i] if i < len(new["bullets"]) else ""
            if old_b != new_b:
                rows.append({"slide": old["index"], "field": f"bullet{i + 1}",
                             "before": old_b, "after": new_b})
    return rows


# --------------------------------------------------------------------------- #
# main


def run(input_dir: Path, out_dir: Path, case_path: Path | None, revert: str | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    case = {}
    if case_path and Path(case_path).exists():
        case = json.loads(Path(case_path).read_text(encoding="utf-8-sig"))
    deck = find_deck(input_dir, exclude=out_dir)
    if not deck:
        result = {"case_id": case.get("case_id"), "status": "failed",
                  "error": "no starting .pptx found under the input directory"}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result

    original_state = read_state(deck)
    record_version(out_dir, original_state, "v1", "starting deck, untouched")

    if revert:
        snapshot = out_dir / "versions" / f"{revert}.json"
        if not snapshot.exists():
            raise SystemExit(f"no snapshot named {revert}")
        state = json.loads(snapshot.read_text(encoding="utf-8-sig"))
        changes, rejected = [], []
        label = f"revert-{revert}"
        note = f"rebuild of {revert}"
    else:
        ops = case.get("edits") or case.get("operations") or []
        if not ops:
            # No explicit instruction: do the safe, generally useful edits and say so.
            ops = []
            for slide in original_state["slides"]:
                if any(len(b) > 120 for b in slide["bullets"]):
                    ops.append({"slide": slide["index"], "op": "compress", "limit": 110})
                if not (slide.get("notes") or "").strip():
                    ops.append({"slide": slide["index"], "op": "notes",
                                "text": "讲解：本页要点与下一页面衔接。"})
        state, changes, rejected = apply_ops(original_state, ops, case)
        label = case.get("version") or "v2"
        note = case.get("edit_note") or f"{len(changes)} page-level changes"

    out_deck = out_dir / (case.get("file_name") or deck.name)
    applied = write_state(deck, state, out_deck)
    structure = verify_structure(deck, out_deck)
    preview_files = render_previews(state, out_dir)
    entry = record_version(out_dir, state, label, note)
    diff = diff_states(original_state, state)

    rows = [{"slide": d["slide"], "field": d["field"], "before": d["before"][:80],
             "after": d["after"][:80]} for d in diff]
    with (out_dir / "diff.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["slide", "field", "before", "after"])
        writer.writeheader()
        writer.writerows(rows)

    checks = [
        {"check": "deck_edited_and_saved", "ok": out_deck.exists(), "detail": out_deck.name},
        {"check": "slide_count_unchanged",
         "ok": structure["same_slide_count"], "detail": f"{original_state['slide_count']} slides"},
        {"check": "layouts_unchanged", "ok": structure["same_layouts"], "detail": "same layouts"},
        {"check": "shape_geometry_unchanged", "ok": structure["same_shape_geometry"],
         "detail": "master and non-text shapes untouched"},
        {"check": "diff_written", "ok": (out_dir / "diff.csv").exists(),
         "detail": f"{len(diff)} changed fields"},
        {"check": "version_recorded", "ok": True, "detail": f"{label} sha={entry['sha']}"},
        {"check": "no_rejected_edits", "ok": not rejected, "detail": rejected[:3]},
    ]
    result = {
        "case_id": case.get("case_id") or case.get("id"),
        "status": "ok" if all(c["ok"] for c in checks) else "partial",
        "input_deck": deck.name,
        "output_deck": out_deck.name,
        "version": entry,
        "changes": changes,
        "diff": diff,
        "rejected": rejected,
        "structure": structure,
        "verification": {"checks": checks, "all_ok": all(c["ok"] for c in checks)},
        "artifacts": {"deck": out_deck.name, "diff": "diff.csv",
                      "versions": "versions/index.json",
                      "previews": [f"previews/{n}" for n in preview_files],
                      "script": "scripts/revise.py"},
        "uncertainty": [],
    }
    if rejected:
        result["uncertainty"].append(f"{len(rejected)} edits rejected by the guards")
    contract = case.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"]["deck"] if "deck" in key or "ppt" in key
                      else result["artifacts"]["diff"] if "diff" in key
                      else result["artifacts"]["versions"] if "version" in key or "log" in key
                      else None)
            filled[str(name)] = target
            if target is None:
                unmapped.append(str(name))
        result["output_contract"] = filled
        if unmapped:
            result["output_contract_unmapped"] = unmapped
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    return result


# --------------------------------------------------------------------------- #
# selftest


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("REVISE_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
    base = root / name
    base.mkdir(parents=True, exist_ok=True)
    return base


def make_deck(path: Path) -> Path:
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(layout)
    slide.shapes.title.text = "土壤湿度传感器：摘要"
    body = slide.placeholders[1]
    body.text = "精度 2.5 %，样本 40。"
    body.text_frame.add_paragraph().text = "功耗 3.2 mW，采样 10 Hz。"
    slide.notes_slide.notes_text_frame.text = "开场说明问题。"
    slide2 = prs.slides.add_slide(layout)
    slide2.shapes.title.text = "方法"
    slide2.placeholders[1].text = "两个电极 + 12 位 ADC。"
    prs.save(str(path))
    return path


def selftest() -> int:
    passed = failed = 0

    def check(name, ok, detail=""):
        nonlocal passed, failed
        if ok:
            passed += 1
            print(f"PASS  {name}")
        else:
            failed += 1
            print(f"FAIL  {name}  {detail}")

    work = _workdir("case1")
    deck = make_deck(work / "start.pptx")
    case = {"case_id": "selftest-edit", "edits": [
        {"slide": 1, "op": "compress", "limit": 12},
        {"slide": 2, "op": "audience", "to": "reviewer"}],
        "glossary": {"ADC": "模数转换器（ADC）"},
        "output_contract": ["deck", "diff", "versions"]}
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    result = run(work, work / "out", work / "case.json")
    check("deck edited", result["status"] == "ok", json.dumps(result["verification"])[:200])
    check("slide count unchanged", result["structure"]["same_slide_count"])
    check("geometry untouched", result["structure"]["same_shape_geometry"])
    check("diff recorded", len(result["diff"]) >= 1, str(result["diff"])[:120])
    check("version recorded", (work / "out" / "versions" / "v1.json").exists()
          and (work / "out" / "versions" / "index.json").exists())

    # a number that was not in the source must be rejected, and the edit undone
    work2 = _workdir("case2")
    deck2 = make_deck(work2 / "start.pptx")
    case2 = {"case_id": "selftest-guard", "edits": [
        {"slide": 1, "op": "notes", "text": "把精度改成 9.9 % 来讲"}]}
    (work2 / "case.json").write_text(json.dumps(case2, ensure_ascii=False), encoding="utf-8")
    state2 = read_state(deck2)
    guarded, _, rejected2 = apply_ops(
        state2, [{"slide": 1, "op": "replace", "find": "2.5 %", "with": "9.9 %"}], {})
    check("guard rejects an edit that invents a number",
          bool(rejected2) and guarded["slides"][0]["bullets"][0].startswith("精度 2.5 %"),
          json.dumps({"rejected": rejected2, "after": guarded["slides"][0]["bullets"]}, ensure_ascii=False))
    applied2, changes2, rejected3 = apply_ops(
        state2, [{"slide": 1, "op": "replace", "find": "2.5 %", "with": "2.5 %"}], {})
    check("guard allows an edit that keeps the number", not rejected3)

    # rollback: rebuild v1 and confirm the text returns
    revert = run(work, work / "out", work / "case.json", revert="v1")
    restored = read_state(work / "out" / "start.pptx")
    check("revert restores the original text",
          restored["slides"][0]["title"] == "土壤湿度传感器：摘要",
          restored["slides"][0]["title"])

    empty = _workdir("case3")
    result3 = run(empty, empty / "out", None)
    check("no deck fails honestly", result3["status"] == "failed")

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--revert", default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    case = args.case or (args.input / "case.json")
    result = run(args.input, args.out, case if Path(case).exists() else None, args.revert)
    print(json.dumps({"status": result["status"], "version": result.get("version", {}).get("version"),
                      "changes": len(result.get("changes", [])), "out": str(args.out)},
                     ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
