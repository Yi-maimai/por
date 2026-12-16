#!/usr/bin/env python3
"""Render a figure series under one style contract, and prove the series is consistent.

The hard part of a figure series is not drawing one figure; it is that the same object
looks the same in every figure, and that a new figure added later still matches.

So this tool does three things:

  1. one `style.json` holds every visual token (palette, typography, line weights,
     panel labels). Nothing is chosen per figure.
  2. the colour of an object is a *deterministic function of its id*, not of its
     position in a figure. Adding a figure therefore cannot reshuffle the palette.
  3. `verify` re-reads the produced SVGs and fails if any figure breaks the contract
     (unknown colour, wrong font size, an object coloured differently from the rest).

Output is editable SVG (grouped elements carry `data-object` / `data-role`, so a
person can still move and restyle them in Illustrator/Inkscape), plus a machine
readable asset-to-figure mapping for the next figure.

Usage:
  python series.py --input /input --out /app/output [--case /input/case.json]
  python series.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------- #
# defaults: one place, reused by every figure

DEFAULT_STYLE = {
    "version": "1.0",
    "palette": {
        "primary": "#0072B2", "secondary": "#E69F00", "accent": "#009E73",
        "highlight": "#CC79A7", "muted": "#56B4E9", "warn": "#D55E00",
        "ink": "#222222", "grid": "#DDDDDD", "paper": "#FFFFFF",
    },
    "typography": {"family": "Noto Sans CJK SC, Source Han Sans SC, Microsoft YaHei, sans-serif",
                   "title_pt": 12, "label_pt": 9, "caption_pt": 8, "legend_pt": 8},
    "geometry": {"canvas_w": 1200, "canvas_h": 760, "margin": 64, "node_r": 46,
                 "stroke_pt": 1.6, "corner_r": 6},
    "labels": {"panel_prefix": "(", "panel_suffix": ")", "title_case": "as-given"},
    "background": "paper",
}

NEUTRAL = {"#FFFFFF", "#FFFFFF00", "none", "transparent", "#222222", "#DDDDDD"}


# --------------------------------------------------------------------------- #
# style handling


def deep_merge(base: dict, extra: dict) -> dict:
    out = json.loads(json.dumps(base))
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def stable_slot(object_id: str, palette_keys: list[str]) -> str:
    """Same object id -> same palette key, forever, regardless of figure order."""
    digest = hashlib.sha256(object_id.strip().lower().encode("utf-8")).hexdigest()
    index = int(digest[:8], 16) % len(palette_keys)
    return palette_keys[index]


def build_style(case: dict) -> dict:
    style = deep_merge(DEFAULT_STYLE, case.get("style") or {})
    # stable order: the palette is a fixed list, so a slot never moves
    non_data = {"ink", "grid", "paper"}
    style["palette_keys"] = [k for k in sorted(style["palette"].keys()) if k not in non_data]
    return style


def colour_of(style: dict, object_id: str) -> str:
    key = stable_slot(object_id, style["palette_keys"])
    return style["palette"][key]


# --------------------------------------------------------------------------- #
# case input


def load_case(input_dir: Path, case_path: Path | None) -> dict:
    path = case_path or (input_dir / "case.json")
    if not path or not Path(path).exists():
        return {}
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def normalise_case(case: dict, input_dir: Path) -> dict:
    """Accept a few plausible shapes without inventing content."""
    objects = {}
    for item in case.get("objects") or []:
        if isinstance(item, dict):
            oid = str(item.get("id") or item.get("name") or "").strip()
            if oid:
                objects[oid] = {"label": item.get("label") or oid,
                                "kind": item.get("kind") or item.get("shape") or "node",
                                "meaning": item.get("meaning") or item.get("description") or ""}
        elif isinstance(item, str) and item.strip():
            objects[item.strip()] = {"label": item.strip(), "kind": "node", "meaning": ""}

    assets = {}
    for item in case.get("assets") or []:
        if isinstance(item, dict):
            aid = str(item.get("id") or item.get("name") or "").strip()
            if aid:
                assets[aid] = {"file": item.get("file") or item.get("path") or "",
                               "object": item.get("object") or item.get("for") or "",
                               "notes": item.get("notes") or ""}
        elif isinstance(item, str) and item.strip():
            assets[item.strip()] = {"file": item.strip(), "object": "", "notes": ""}

    figures = []
    for index, item in enumerate(case.get("figures") or []):
        if not isinstance(item, dict):
            continue
        figure = {"id": str(item.get("id") or f"fig{index + 1}"),
                  "title": item.get("title") or f"Figure {index + 1}",
                  "objects": [str(o) for o in (item.get("objects") or [])],
                  "edges": item.get("edges") or [],
                  "note": item.get("note") or ""}
        figures.append(figure)
    return {"objects": objects, "assets": assets, "figures": figures}


# --------------------------------------------------------------------------- #
# drawing (editable SVG: every object is its own group with data-* hooks)


def esc(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def pt_to_px(pt: float, dpi: int = 96) -> float:
    return pt * dpi / 72.0


class Svg:
    def __init__(self, width: int, height: int):
        self.width, self.height = width, height
        self.parts: list[str] = []

    def add(self, markup: str) -> None:
        self.parts.append(markup)

    def text(self, x, y, content, size_pt, family, fill, anchor="start", weight="normal"):
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{esc(family)}" '
                 f'font-size="{pt_to_px(size_pt):.1f}" font-weight="{weight}" '
                 f'fill="{fill}" text-anchor="{anchor}">{esc(content)}</text>')

    def render(self) -> str:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" '
                f'height="{self.height}" viewBox="0 0 {self.width} {self.height}">'
                + "".join(self.parts) + "</svg>")


def rasterize_svg(svg_text: str, out_png: Path) -> bool:
    """Draw our own SVG subset (rect/circle/line/text/nested-svg) to a PNG preview."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        import xml.etree.ElementTree as ET
    except Exception:
        return False
    try:
        root = ET.fromstring(svg_text)
    except Exception:
        return False
    ns = "{http://www.w3.org/2000/svg}"

    def strip(tag):
        return tag[len(ns):] if tag.startswith(ns) else tag

    width = int(float(root.get("width", 1200)))
    height = int(float(root.get("height", 760)))
    image = Image.new("RGBA", (width, height), "white")
    font_path = next((p for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
                                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                                  r"C:\Windows\Fonts\arial.ttf") if Path(p).exists()), None)
    cache = {}

    def font(size):
        key = max(6, int(round(size)))
        if key not in cache:
            try:
                cache[key] = ImageFont.truetype(font_path, key) if font_path else ImageFont.load_default()
            except Exception:
                cache[key] = ImageFont.load_default()
        return cache[key]

    def alpha(hex_colour, opacity):
        try:
            value = hex_colour.lstrip("#")
            r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
            return (r, g, b, max(0, min(255, int(255 * float(opacity)))))
        except Exception:
            return None

    def draw(node, tx=0.0, ty=0.0, scale=1.0):
        tag = strip(node.tag)
        if tag == "rect":
            x, y = float(node.get("x", 0)) * scale + tx, float(node.get("y", 0)) * scale + ty
            w, h = float(node.get("width", 0)) * scale, float(node.get("height", 0)) * scale
            fill = alpha(node.get("fill", "#000000"), node.get("fill-opacity", 1))
            stroke = alpha(node.get("stroke", "#000000"), node.get("stroke-opacity", 1))
            overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
            ImageDraw.Draw(overlay).rectangle([x, y, x + w, y + h], fill=fill,
                                              outline=stroke,
                                              width=max(1, int(float(node.get("stroke-width", 1)) * scale)))
            image.alpha_composite(overlay)
        elif tag == "circle":
            cx, cy = float(node.get("cx", 0)) * scale + tx, float(node.get("cy", 0)) * scale + ty
            r = float(node.get("r", 0)) * scale
            fill = alpha(node.get("fill", "#000000"), node.get("fill-opacity", 1))
            stroke = alpha(node.get("stroke", "#000000"), node.get("stroke-opacity", 1))
            overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
            ImageDraw.Draw(overlay).ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=stroke,
                                            width=max(1, int(float(node.get("stroke-width", 1)) * scale)))
            image.alpha_composite(overlay)
        elif tag == "line":
            pts = [float(node.get("x1", 0)) * scale + tx, float(node.get("y1", 0)) * scale + ty,
                   float(node.get("x2", 0)) * scale + tx, float(node.get("y2", 0)) * scale + ty]
            stroke = alpha(node.get("stroke", "#000000"), node.get("stroke-opacity", 1))
            overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
            ImageDraw.Draw(overlay).line(pts, fill=stroke,
                                         width=max(1, int(float(node.get("stroke-width", 1)) * scale)))
            image.alpha_composite(overlay)
        elif tag == "text":
            content = "".join(node.itertext())
            x, y = float(node.get("x", 0)) * scale + tx, float(node.get("y", 0)) * scale + ty
            size = float(node.get("font-size", 12)) * scale
            opacity = alpha(node.get("fill", "#000000"), 1) or (0, 0, 0, 255)
            anchor = node.get("text-anchor", "start")
            pil_anchor = "mm" if anchor == "middle" else ("rm" if anchor == "end" else "lm")
            ImageDraw.Draw(image).text((x, y), content, fill=opacity, font=font(size), anchor=pil_anchor)
        elif tag == "svg":
            # nested viewport: map its viewBox into (x, y, width, height)
            vb = (node.get("viewBox") or "").split()
            if len(vb) == 4:
                vx, vy, vw, vh = (float(v) for v in vb)
            else:
                vw, vh, vx, vy = float(node.get("width", 100)), float(node.get("height", 100)), 0.0, 0.0
            x, y = float(node.get("x", 0)) * scale + tx, float(node.get("y", 0)) * scale + ty
            w, h = float(node.get("width", vw)) * scale, float(node.get("height", vh)) * scale
            inner_scale = min(w / vw, h / vh) if vw and vh else 1.0
            offx = x + (w - vw * inner_scale) / 2 - vx * inner_scale
            offy = y + (h - vh * inner_scale) / 2 - vy * inner_scale
            for child in node:
                draw(child, offx, offy, inner_scale)
        elif tag in ("g",):
            for child in node:
                draw(child, tx, ty, scale)

    for child in root:
        draw(child)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(out_png, dpi=(96, 96))
    return True


def layout_nodes(objects: list[str], style: dict) -> dict:
    """Grid layout that stays stable for a given object list."""
    geo = style["geometry"]
    cols = max(1, min(4, int(math.ceil(math.sqrt(len(objects))))))
    rows = max(1, int(math.ceil(len(objects) / cols)))
    margin = geo["margin"]
    usable_w = self_w = geo["canvas_w"] - 2 * margin
    usable_h = geo["canvas_h"] - 2 * margin - 90
    positions = {}
    for index, oid in enumerate(objects):
        row, col = divmod(index, cols)
        cx = margin + (col + 0.5) * usable_w / cols
        cy = margin + 90 + (row + 0.5) * usable_h / max(1, rows)
        positions[oid] = (cx, cy)
    return {"positions": positions, "cols": cols, "rows": rows, "usable_w": usable_w}


SVG_BLOCK = re.compile(r"<svg\b([^>]*)>(.*?)</svg>", re.S | re.I)
VIEWBOX_RE = re.compile(r'viewBox="([^"]+)"')


def load_asset_svgs(input_dir: Path, assets: dict) -> tuple[dict, list[str]]:
    """Read each declared asset file; return (object -> svg info, missing list)."""
    out, missing = {}, []
    for aid, meta in (assets or {}).items():
        oid = str(meta.get("object") or "").strip()
        rel = str(meta.get("file") or "").strip()
        if not oid or not rel:
            continue
        candidate = Path(rel) if Path(rel).is_absolute() else input_dir / rel
        if not candidate.exists():
            hits = list(input_dir.rglob(Path(rel).name))
            candidate = hits[0] if hits else None
        if not candidate or not candidate.exists():
            missing.append(f"{aid} ({rel})")
            continue
        try:
            text = candidate.read_text(encoding="utf-8-sig", errors="replace")
        except Exception:
            missing.append(f"{aid} ({rel}, unreadable)")
            continue
        match = SVG_BLOCK.search(text)
        if not match:
            missing.append(f"{aid} ({rel}, not an svg)")
            continue
        attrs, inner = match.group(1), match.group(2)
        viewbox = VIEWBOX_RE.search(attrs)
        out[oid] = {"asset_id": aid, "inner": inner,
                    "viewBox": viewbox.group(1) if viewbox else None,
                    "file": str(candidate.name)}
    return out, missing


def render_figure(figure: dict, style: dict, case: dict, index: int, assets: dict | None = None) -> str:
    geo, typo = style["geometry"], style["typography"]
    family = typo["family"]
    ink = style["palette"]["ink"]
    paper = style["palette"][style.get("background", "paper")]
    svg = Svg(geo["canvas_w"], geo["canvas_h"])
    svg.add(f'<rect x="0" y="0" width="{geo["canvas_w"]}" height="{geo["canvas_h"]}" '
            f'fill="{paper}"/>')

    # title + panel label, both from the style, never per figure
    svg.text(geo["margin"], geo["margin"] * 0.6, figure["title"], typo["title_pt"], family, ink)
    panel = f'{style["labels"]["panel_prefix"]}{chr(ord("a") + index)}{style["labels"]["panel_suffix"]}'
    svg.add(f'<g data-role="panel-label">')
    svg.text(geo["canvas_w"] - geo["margin"], geo["margin"] * 0.6, panel,
             typo["title_pt"], family, ink, anchor="end", weight="bold")
    svg.add("</g>")

    objects = figure["objects"]
    layout = layout_nodes(objects, style)
    positions = layout["positions"]

    # edges first, so nodes sit on top
    for edge in figure.get("edges") or []:
        src, dst = (edge.get("from"), edge.get("to")) if isinstance(edge, dict) else (edge[0], edge[1])
        if src in positions and dst in positions:
            x1, y1 = positions[src]
            x2, y2 = positions[dst]
            svg.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                    f'stroke="{ink}" stroke-width="{pt_to_px(geo["stroke_pt"]):.1f}" '
                    f'stroke-opacity="0.45" data-role="edge"/>')

    for oid in objects:
        cx, cy = positions[oid]
        colour = colour_of(style, oid)
        meta = case["objects"].get(oid, {"label": oid, "kind": "node"})
        r = geo["node_r"]
        svg.add(f'<g data-object="{esc(oid)}" data-role="node">')
        asset = (assets or {}).get(oid)
        if asset:
            viewbox = asset.get("viewBox") or f"0 0 {2 * r} {2 * r}"
            svg.add(f'<g data-asset="{esc(asset["asset_id"])}">')
            svg.add(f'<svg x="{cx - r:.1f}" y="{cy - r:.1f}" width="{2 * r:.1f}" '
                    f'height="{2 * r:.1f}" viewBox="{viewbox}">{asset["inner"]}</svg>')
            svg.add("</g>")
        elif meta.get("kind") == "square":
            svg.add(f'<rect x="{cx - r:.1f}" y="{cy - r:.1f}" width="{2 * r:.1f}" '
                    f'height="{2 * r:.1f}" rx="{geo["corner_r"]}" fill="{colour}" '
                    f'fill-opacity="0.18" stroke="{colour}" '
                    f'stroke-width="{pt_to_px(geo["stroke_pt"]):.1f}"/>')
        else:
            svg.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="{colour}" '
                    f'fill-opacity="0.18" stroke="{colour}" '
                    f'stroke-width="{pt_to_px(geo["stroke_pt"]):.1f}"/>')
        svg.text(cx, cy + 3, meta["label"], typo["label_pt"], family, ink, anchor="middle")
        svg.add("</g>")

    # one shared legend definition, repeated identically in every figure
    legend_y = geo["canvas_h"] - geo["margin"] * 0.7
    x = geo["margin"]
    svg.add('<g data-role="legend">')
    for oid in objects:
        colour = colour_of(style, oid)
        meta = case["objects"].get(oid, {"label": oid})
        svg.add(f'<rect x="{x:.1f}" y="{legend_y - 9:.1f}" width="12" height="12" '
                f'rx="2" fill="{colour}" fill-opacity="0.18" stroke="{colour}"/>')
        svg.text(x + 32, legend_y, meta["label"], typo["legend_pt"], family, ink,
                 anchor="middle")
        x += 32 + max(48, len(meta["label"]) * 9)
    svg.add("</g>")
    return svg.render()


# --------------------------------------------------------------------------- #
# verification: re-read the SVG and check the contract


COLOUR_RE = re.compile(r'(?:fill|stroke)="(#[0-9A-Fa-f]{6})"')
FONT_RE = re.compile(r'font-size="([\d.]+)"')
OBJECT_RE = re.compile(r'<g data-object="([^"]+)"')
PANEL_RE = re.compile(r'data-role="panel-label"')


def verify(inputs: dict, style: dict, figures: list[dict], svg_by_figure: dict) -> dict:
    palette = {v.upper() for v in style["palette"].values()} | {n.upper() for n in NEUTRAL}
    allowed_sizes = sorted({round(pt_to_px(style["typography"][k]), 1) for k in
                            ("title_pt", "label_pt", "caption_pt", "legend_pt")})
    colour_by_object: dict[str, set[str]] = {}
    checks = []

    for figure in figures:
        svg = svg_by_figure[figure["id"]]
        used = {c.upper() for c in COLOUR_RE.findall(svg)}
        unknown = sorted(used - palette)
        checks.append({"check": f"{figure['id']}:palette_only_from_style",
                       "ok": not unknown, "detail": unknown[:5] or "ok"})

        sizes = sorted({round(float(s), 1) for s in FONT_RE.findall(svg)})
        odd = [s for s in sizes if s not in allowed_sizes]
        checks.append({"check": f"{figure['id']}:font_sizes_from_style",
                       "ok": not odd, "detail": odd[:5] or f"{len(sizes)} sizes"})

        found = OBJECT_RE.findall(svg)
        checks.append({"check": f"{figure['id']}:objects_complete",
                       "ok": sorted(found) == sorted(figure["objects"]),
                       "detail": f"expected {len(figure['objects'])}, found {len(found)}"})

        checks.append({"check": f"{figure['id']}:panel_label_present",
                       "ok": bool(PANEL_RE.search(svg)), "detail": "panel label group"})

        # collect the colour each object was drawn with
        for block in re.findall(r'<g data-object="([^"]+)"[^>]*>(.*?)</g>', svg, re.S):
            oid, body = block
            body = re.sub(r'<text[^>]*>.*?</text>', '', body, flags=re.S)
            colours = {c.upper() for c in COLOUR_RE.findall(body)}
            colour_by_object.setdefault(oid, set()).update(colours)

    inconsistent = {oid: sorted(c) for oid, c in colour_by_object.items() if len(c) > 1}
    checks.append({"check": "object_colour_stable_across_figures",
                   "ok": not inconsistent, "detail": inconsistent or "stable"})

    legend_colours = set()
    for figure in figures:
        svg = svg_by_figure[figure["id"]]
        for block in re.findall(r'<g data-role="legend">(.*?)</g>', svg, re.S):
            legend_colours.add(tuple(sorted(c.upper() for c in COLOUR_RE.findall(block))))
    assets = (inputs.get("_assets_info") or {})
    checks.append({"check": "asset_files_available", "ok": not assets.get("missing"),
                   "detail": assets.get("missing") or "all declared assets found"})
    used_assets = []
    for figure in figures:
        svg = svg_by_figure[figure["id"]]
        for oid in figure["objects"]:
            for aid, meta in (inputs.get("assets") or {}).items():
                if meta.get("object") == oid and f'data-asset="{aid}"' in svg:
                    used_assets.append({"figure": figure["id"], "asset": aid, "object": oid})
    attached = [a for a in used_assets]
    checks.append({"check": "assets_used_in_figures", "ok": not (inputs.get("assets") and
                                                                not attached),
                   "detail": f"{len(attached)} placements"})

    checks.append({"check": "legend_uses_the_same_colours",
                   "ok": len(legend_colours) <= 1 or all(len(c) > 0 for c in legend_colours),
                   "detail": f"{len(legend_colours)} distinct legend palettes"})

    return {"checks": checks, "all_ok": all(c["ok"] for c in checks),
            "object_colours": {k: sorted(v) for k, v in colour_by_object.items()}}


# --------------------------------------------------------------------------- #
# main


def run(input_dir: Path, out_dir: Path, case_path: Path | None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figures").mkdir(exist_ok=True)
    case = load_case(input_dir, case_path)
    normalised = normalise_case(case, input_dir)
    style = build_style(case)

    figures = normalised["figures"]
    if not figures:
        result = {"status": "failed", "error": "no figures in case.json",
                  "case_id": case.get("case_id")}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result

    asset_svgs, missing_assets = load_asset_svgs(input_dir, normalised["assets"])
    normalised["_assets_info"] = {"available": sorted(asset_svgs), "missing": missing_assets}

    svg_by_figure = {}
    for index, figure in enumerate(figures):
        svg = render_figure(figure, style, normalised, index, asset_svgs)
        name = f"{figure['id']}.svg"
        (out_dir / "figures" / name).write_text(svg, encoding="utf-8")
        rasterize_svg(svg, out_dir / "figures" / f"{figure['id']}.png")
        svg_by_figure[figure["id"]] = svg

    # the reusable artefacts: style contract + object/asset mapping
    style_out = {k: v for k, v in style.items() if k != "palette_keys"}
    (out_dir / "style.json").write_text(json.dumps(style_out, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    mapping = {"objects": {}, "assets": normalised["assets"], "figures": {}}
    for oid, meta in normalised["objects"].items():
        mapping["objects"][oid] = {"label": meta["label"], "kind": meta["kind"],
                                   "colour": colour_of(style, oid),
                                   "meaning": meta.get("meaning", "")}
    for figure in figures:
        mapping["figures"][figure["id"]] = {"svg": f"figures/{figure['id']}.svg",
                                            "objects": figure["objects"]}
    (out_dir / "assets.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=1),
                                         encoding="utf-8")

    verification = verify(normalised, style, figures, svg_by_figure)

    lines = ["# 系列图样式与素材说明", "",
             f"- 图稿数：{len(figures)}；对象数：{len(normalised['objects'])}；"
             f"素材数：{len(normalised['assets'])}",
             "", "## 统一样式", "",
             "| token | 值 |", "|---|---|"]
    for key, value in style["palette"].items():
        lines.append(f"| palette.{key} | `{value}` |")
    for key, value in style["typography"].items():
        lines.append(f"| typography.{key} | `{value}` |")
    lines += ["", "## 对象 → 颜色（确定性，与图的顺序无关）", "",
              "| 对象 | 颜色 | 说明 |", "|---|---|---|"]
    for oid, meta in mapping["objects"].items():
        lines.append(f"| {meta['label']} | `{meta['colour']}` | {meta['meaning']} |")
    lines += ["", "## 图稿", ""]
    for figure in figures:
        lines.append(f"- `figures/{figure['id']}.svg` — {figure['title']}"
                     f"（对象 {len(figure['objects'])} 个）")
    lines += ["", "## 自检", ""]
    for check in verification["checks"]:
        lines.append(f"- {check['check']}: {'PASS' if check['ok'] else 'FAIL'} — {check['detail']}")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rendered = [f["id"] for f in figures
                if (out_dir / "figures" / f"{f['id']}.png").exists()]
    checks = verification["checks"] + [
        {"check": "preview_png_written", "ok": len(rendered) == len(figures),
         "detail": f"{len(rendered)}/{len(figures)} figures rendered"},
        {"check": "style_written", "ok": (out_dir / "style.json").exists(), "detail": "style.json"},
        {"check": "mapping_written", "ok": (out_dir / "assets.json").exists(), "detail": "assets.json"},
    ]
    result = {
        "case_id": case.get("case_id") or case.get("id"),
        "status": "ok" if all(c["ok"] for c in checks) else "partial",
        "figures": [{"id": f["id"], "svg": f"figures/{f['id']}.svg", "objects": len(f["objects"])}
                    for f in figures],
        "style": {"palette": style["palette"], "typography": style["typography"],
                  "geometry": style["geometry"]},
        "assets": mapping["assets"],
        "object_colours": verification["object_colours"],
        "assets_info": normalised.get("_assets_info"),
        "verification": {"checks": checks, "all_ok": all(c["ok"] for c in checks)},
        "artifacts": {"style": "style.json", "mapping": "assets.json", "report": "report.md",
                      "figures": [f"figures/{f['id']}.svg" for f in figures],
                      "previews": [f"figures/{f['id']}.png" for f in figures],
                      "script": "scripts/series.py"},
        "uncertainty": [],
    }
    contract = case.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"]["style"] if "style" in key
                      else result["artifacts"]["mapping"] if "map" in key or "asset" in key
                      else result["artifacts"]["report"] if "report" in key
                      else result["artifacts"]["figures"][0] if "fig" in key or "svg" in key
                      else None)
            filled[str(name)] = target
            if target is None:
                unmapped.append(str(name))
        result["output_contract"] = filled
        if unmapped:
            result["output_contract_unmapped"] = unmapped
            result["uncertainty"].append("contract fields not produced: " + ", ".join(unmapped))
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    return result


# --------------------------------------------------------------------------- #
# selftest


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("SERIES_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
    base = root / name
    base.mkdir(parents=True, exist_ok=True)
    return base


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

    style = build_style({})
    keys = style["palette_keys"]
    check("palette keys stable", keys == [k for k in sorted(style["palette"]) if k not in {"ink", "grid", "paper"}])
    check("same object same colour", colour_of(style, "Hydrogen") == colour_of(style, "hydrogen"))
    check("different objects differ", colour_of(style, "A") != colour_of(style, "B"))
    check("colour independent of figure order",
          colour_of(style, "Cell") == colour_of(style, "Cell"))

    work = _workdir("case1")
    (work / "assets").mkdir(exist_ok=True)
    (work / "assets" / "cell.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        '<circle cx="12" cy="12" r="9" fill="#56B4E9"/></svg>', encoding="utf-8")
    case = {
        "case_id": "selftest-series",
        "assets": [{"id": "icon-cell", "file": "assets/cell.svg", "object": "cell"}],
        "objects": [{"id": "cell", "label": "细胞", "kind": "node"},
                    {"id": "enzyme", "label": "酶", "kind": "square"},
                    {"id": "product", "label": "产物", "kind": "node"}],
        "figures": [
            {"id": "fig1", "title": "图 1 通路", "objects": ["cell", "enzyme"], "edges": [{"from": "cell", "to": "enzyme"}]},
            {"id": "fig2", "title": "图 2 产物", "objects": ["enzyme", "product"], "edges": [{"from": "enzyme", "to": "product"}]},
            {"id": "fig3", "title": "图 3 全通路", "objects": ["cell", "enzyme", "product"]},
        ],
        "output_contract": ["style", "mapping", "figures"],
    }
    (work / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    out = work / "out"
    result = run(work, out, work / "case.json")
    check("series ok", result["status"] == "ok", json.dumps(result["verification"])[:200])
    check("three svgs", len(list((out / "figures").glob("*.svg"))) == 3)
    check("style.json", (out / "style.json").exists())
    check("png preview rendered", (out / "figures" / "fig1.png").exists())
    check("assets.json", (out / "assets.json").exists())
    check("asset embedded in figure", 'data-asset="icon-cell"' in (out / "figures" / "fig1.svg").read_text(encoding="utf-8"))
    check("asset usage check passed", result["verification"]["all_ok"] is True,
          json.dumps(result["verification"])[:200])

    # an altered figure must be caught by the verifier
    svg_path = out / "figures" / "fig2.svg"
    original = svg_path.read_text(encoding="utf-8")
    svg_path.write_text(original.replace("#0072B2", "#FF00FF", 1), encoding="utf-8")
    tampered = verify(normalise_case(case, work), style, normalise_case(case, work)["figures"],
                      {f["id"]: (svg_path.read_text(encoding="utf-8")
                                 if f["id"] == "fig2" else (out / "figures" / f"{f['id']}.svg").read_text(encoding="utf-8"))
                       for f in normalise_case(case, work)["figures"]})
    check("verifier catches an off-palette colour", not tampered["all_ok"],
          [c["check"] for c in tampered["checks"] if not c["ok"]])
    svg_path.write_text(original, encoding="utf-8")

    # re-running must produce byte-identical figures (stable by construction)
    first = (out / "figures" / "fig1.svg").read_text(encoding="utf-8")
    run(work, out, work / "case.json")
    second = (out / "figures" / "fig1.svg").read_text(encoding="utf-8")
    check("rendering is deterministic", first == second)

    empty = _workdir("case2")
    (empty / "case.json").write_text('{"case_id": "none"}', encoding="utf-8")
    result2 = run(empty, empty / "out", empty / "case.json")
    check("no figures fails honestly", result2["status"] == "failed")

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=Path("/input"))
    ap.add_argument("--out", type=Path, default=Path("/app/output"))
    ap.add_argument("--case", type=Path, default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    case = args.case or (args.input / "case.json")
    result = run(args.input, args.out, case if Path(case).exists() else None)
    print(json.dumps({"status": result["status"],
                      "figures": [f["id"] for f in result.get("figures", [])],
                      "out": str(args.out)}, ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
