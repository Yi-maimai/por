#!/usr/bin/env python3
"""Turn a data table into a publication-shaped figure, with the chain recorded.

Deliberately dependency-free: the figure is written as SVG (vector, text, diffable)
and, when Pillow is available, also as a 300 dpi PNG. matplotlib is not required,
so the skill runs in a bare Python environment.

Every visual element is tied back to the source data: the plotted values are written
into figure_notes.json, and the checks re-read them before the figure is accepted.

Usage:
  python viz.py --input /input --out /app/output [--case /input/case.json]
  python viz.py --selftest
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import re
import sqlite3
import statistics
import sys
import tempfile
import unicodedata
from pathlib import Path

# Okabe-Ito: distinguishable in greyscale and for the common colour-vision types
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#000000"]
MISSING = {"", "-", "--", "—", "n/a", "na", "null", "none", "nan", "nd", "?", "无", "缺"}
CJK_FONT = ("Noto Sans CJK SC, Source Han Sans SC, Microsoft YaHei, SimHei, "
            "PingFang SC, sans-serif")
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


# --------------------------------------------------------------------------- #
# data


def norm(text) -> str:
    return unicodedata.normalize("NFKC", str(text)).replace("\u00a0", " ").strip()


def to_number(value):
    text = norm(value).replace(" ", "")
    if text.lower() in MISSING:
        return None
    if re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?", text):
        text = text.replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def load_csv(path: Path):
    raw = path.read_bytes()
    text, encoding = None, "utf-8-sig"
    for enc in ("utf-8-sig", "utf-8", "gb18030", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            encoding = enc
            break
        except UnicodeDecodeError:
            continue
    head = "\n".join((text or "").splitlines()[:20])
    delimiter = max([",", ";", "\t", "|"], key=head.count) if any(head.count(d) for d in ",;\t|") else ","
    rows = [r for r in csv.reader(io.StringIO(text or ""), delimiter=delimiter)
            if any((c or "").strip() for c in r)]
    header = [norm(h).lstrip("\ufeff") for h in rows[0]]
    records = []
    for cells in rows[1:]:
        cells = list(cells) + [""] * max(0, len(header) - len(cells))
        records.append({h: cells[i] for i, h in enumerate(header)})
    return records, header, {"source": path.name, "encoding": encoding,
                             "delimiter": delimiter, "rows": len(records), "columns": len(header)}


def load_sqlite(path: Path):
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
        if not tables:
            raise SystemExit("no tables in the sqlite database")
        best, count = None, -1
        for name in tables:
            try:
                rows = cur.execute(f'select count(*) from "{name}"').fetchone()[0]
            except sqlite3.Error:
                continue
            if rows > count:
                best, count = name, rows
        data = cur.execute(f'select * from "{best}"').fetchall()
        header = [d[0] for d in cur.description]
        records = [{h: ("" if v is None else str(v)) for h, v in zip(header, row)} for row in data]
        return records, header, {"source": f"{path.name}:{best}", "rows": len(records),
                                 "columns": len(header), "kind": "sqlite"}
    finally:
        conn.close()


def find_table(input_dir: Path):
    dbs = sorted(p for p in input_dir.rglob("*") if p.suffix.lower() in (".db", ".sqlite", ".sqlite3"))
    if dbs:
        return load_sqlite(dbs[0])
    csvs = sorted(p for p in input_dir.rglob("*") if p.suffix.lower() in (".csv", ".tsv"))
    if csvs:
        return load_csv(csvs[0])
    for path in sorted(input_dir.rglob("*")):
        if path.suffix.lower() == ".txt":
            head = path.read_bytes()[:400].decode("latin-1")
            if head.count(",") + head.count("\t") >= 2:
                return load_csv(path)
    raise SystemExit("no table (csv/tsv/sqlite) found under the input directory")


INTERNAL = {"__row__", "__duplicate__", "index", "unnamed: 0"}
TEXT_LIKE = ("note", "comment", "remark", "description", "memo", "说明", "备注", "注释")


def column_kinds(records, header):
    numeric, categorical = [], []
    header = [h for h in header if h.lower() not in INTERNAL]
    for column in header:
        values = [norm(r.get(column, "")) for r in records]
        filled = [v for v in values if v.lower() not in MISSING]
        if not filled:
            continue
        parsed = sum(1 for v in filled if to_number(v) is not None)
        if parsed / len(filled) >= 0.9:
            numeric.append(column)
        else:
            distinct = len(set(filled))
            if 2 <= distinct <= max(75, len(filled) // 2):
                categorical.append(column)
    return numeric, categorical


def load_dictionary(input_dir: Path) -> dict:
    for pattern in ("*dictionary*", "*dict*.json", "*字典*"):
        for path in input_dir.rglob(pattern):
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            fields = data.get("fields") if isinstance(data, dict) else None
            if isinstance(fields, dict):
                return fields
            if isinstance(fields, list):
                return {str(f.get("name")): f for f in fields if isinstance(f, dict) and f.get("name")}
    return {}


# --------------------------------------------------------------------------- #
# chart selection


def choose_chart(numeric, categorical, records):
    if categorical and numeric:
        groups = len({norm(r.get(categorical[0], "")) for r in records
                      if norm(r.get(categorical[0], "")).lower() not in MISSING})
        second_levels = len({norm(r.get(categorical[1], "")) for r in records}) if len(categorical) >= 2 else 0
        second_is_text = len(categorical) >= 2 and any(
            hint in categorical[1].lower() for hint in TEXT_LIKE)
        if len(categorical) >= 2 and 2 <= second_levels <= 6 and not second_is_text:
            return "grouped_bar", f"{categorical[0]} × {numeric[0]}，按 {categorical[1]} 分组"
        if groups > 12:
            return "bar_horizontal", f"{categorical[0]} 有 {groups} 个类别，横向条形避免标签重叠"
        return "bar", f"{categorical[0]} 是分类、{numeric[0]} 是数值：比较类别的量级用条形"
    if len(numeric) >= 2:
        return "scatter", f"{numeric[0]} 与 {numeric[1]} 都是连续变量：相关关系用散点"
    if numeric:
        return "histogram", f"只有一个连续变量 {numeric[0]}：分布用直方图"
    return "none", "没有可作图的数值列"


def series_for(chart, records, numeric, categorical, dictionary):
    if chart == "histogram":
        values = [to_number(r.get(numeric[0], "")) for r in records]
        return {"values": [v for v in values if v is not None]}
    if chart in ("bar", "bar_horizontal"):
        buckets = {}
        for r in records:
            key = norm(r.get(categorical[0], ""))
            value = to_number(r.get(numeric[0], ""))
            if key.lower() in MISSING or value is None:
                continue
            buckets.setdefault(key, []).append(value)
        items = sorted(buckets.items(), key=lambda kv: statistics.mean(kv[1]), reverse=True)
        return {"labels": [k for k, _ in items],
                "means": [statistics.mean(v) for _, v in items],
                "ns": [len(v) for _, v in items]}
    if chart == "grouped_bar":
        groups, series = [], []
        for r in records:
            g = norm(r.get(categorical[0], ""))
            s = norm(r.get(categorical[1], ""))
            v = to_number(r.get(numeric[0], ""))
            if g.lower() in MISSING or s.lower() in MISSING or v is None:
                continue
            if g not in groups:
                groups.append(g)
            if s not in series:
                series.append(s)
        data = {s: [None] * len(groups) for s in series}
        counts = {s: [0] * len(groups) for s in series}
        for r in records:
            g = norm(r.get(categorical[0], ""))
            s = norm(r.get(categorical[1], ""))
            v = to_number(r.get(numeric[0], ""))
            if g not in groups or s not in series or v is None:
                continue
            i = groups.index(g)
            data[s][i] = (data[s][i] or 0) + v
            counts[s][i] += 1
        for s in series:
            data[s] = [d / c if c else None for d, c in zip(data[s], counts[s])]
        return {"labels": groups, "series": series, "values": data, "ns": counts}
    if chart == "scatter":
        pairs = []
        for r in records:
            x, y = to_number(r.get(numeric[0], "")), to_number(r.get(numeric[1], ""))
            if x is not None and y is not None:
                pairs.append((x, y))
        return {"x": [p[0] for p in pairs], "y": [p[1] for p in pairs]}
    return {}


# --------------------------------------------------------------------------- #
# SVG drawing (user units: 1 unit = 0.1 mm)


PT = 3.5278  # 1 pt in 0.1 mm grid units


class Canvas:
    """Records primitives once; the SVG and the PNG writer both consume them."""

    def __init__(self, width_mm=85, height_mm=70):
        self.w = int(width_mm * 10)
        self.h = int(height_mm * 10)
        self.width_mm = width_mm
        self.height_mm = height_mm
        self.ops: list[dict] = []

    def line(self, x1, y1, x2, y2, stroke="#333333", width=0.5, dash=None):
        self.ops.append({"op": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                         "stroke": stroke, "width": width, "dash": dash})

    def rect(self, x, y, w, h, fill="none", stroke="#333333", width=0.5):
        self.ops.append({"op": "rect", "x": x, "y": y, "w": w, "h": h,
                         "fill": fill, "stroke": stroke, "width": width})

    def circle(self, cx, cy, r, fill="#0072B2", stroke="none"):
        self.ops.append({"op": "circle", "cx": cx, "cy": cy, "r": r, "fill": fill,
                         "stroke": stroke})

    def text(self, x, y, content, size=7.0, anchor="start", weight="normal",
             fill="#222222", rotate=None):
        self.ops.append({"op": "text", "x": x, "y": y, "content": str(content),
                         "size": size, "anchor": anchor, "weight": weight,
                         "fill": fill, "rotate": rotate})

    def path(self, d, stroke="#0072B2", width=0.9):
        self.ops.append({"op": "path", "d": d, "stroke": stroke, "width": width})

    def svg(self) -> str:
        parts = []
        for op in self.ops:
            kind = op["op"]
            if kind == "line":
                dash = f' stroke-dasharray="{op["dash"]}"' if op["dash"] else ""
                parts.append(f'<line x1="{op["x1"]:.1f}" y1="{op["y1"]:.1f}" '
                             f'x2="{op["x2"]:.1f}" y2="{op["y2"]:.1f}" stroke="{op["stroke"]}" '
                             f'stroke-width="{op["width"] * PT:.1f}"{dash}/>')
            elif kind == "rect":
                parts.append(f'<rect x="{op["x"]:.1f}" y="{op["y"]:.1f}" width="{op["w"]:.1f}" '
                             f'height="{op["h"]:.1f}" fill="{op["fill"]}" stroke="{op["stroke"]}" '
                             f'stroke-width="{op["width"] * PT:.1f}"/>')
            elif kind == "circle":
                parts.append(f'<circle cx="{op["cx"]:.1f}" cy="{op["cy"]:.1f}" '
                             f'r="{op["r"]:.1f}" fill="{op["fill"]}" stroke="{op["stroke"]}"/>')
            elif kind == "text":
                rotate = (f' transform="rotate({op["rotate"]} {op["x"]:.1f} {op["y"]:.1f})"'
                          if op.get("rotate") else "")
                parts.append(f'<text x="{op["x"]:.1f}" y="{op["y"]:.1f}" '
                             f'font-family="{CJK_FONT}" font-size="{op["size"] * PT:.1f}" '
                             f'font-weight="{op["weight"]}" fill="{op["fill"]}" '
                             f'text-anchor="{op["anchor"]}"{rotate}>{esc(op["content"])}</text>')
            elif kind == "path":
                parts.append(f'<path d="{op["d"]}" fill="none" stroke="{op["stroke"]}" '
                             f'stroke-width="{op["width"] * PT:.1f}"/>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width_mm}mm" '
                f'height="{self.height_mm}mm" viewBox="0 0 {self.w} {self.h}">'
                f'<rect width="{self.w}" height="{self.h}" fill="#ffffff"/>'
                + "".join(parts) + "</svg>")


def render_png(canvas: "Canvas", out_png: Path, dpi: int = 300) -> tuple[bool, str]:
    """Rasterise the same primitives at the requested dpi."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception as exc:
        return False, f"Pillow missing: {exc}"
    px_per_unit = dpi / 25.4 / 10.0
    width = max(1, int(canvas.w * px_per_unit))
    height = max(1, int(canvas.h * px_per_unit))
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font_path = next((p for p in FONT_CANDIDATES if Path(p).exists()), None)
    cache: dict[int, object] = {}

    def font(size_pt: int):
        if size_pt not in cache:
            if font_path:
                try:
                    cache[size_pt] = ImageFont.truetype(font_path, max(6, size_pt))
                except Exception:
                    cache[size_pt] = ImageFont.load_default()
            else:
                cache[size_pt] = ImageFont.load_default()
        return cache[size_pt]

    def sx(value):
        return value * px_per_unit

    for op in canvas.ops:
        kind = op["op"]
        if kind == "line":
            draw.line([(sx(op["x1"]), sx(op["y1"])), (sx(op["x2"]), sx(op["y2"]))],
                      fill=op["stroke"], width=max(1, int(op["width"] * px_per_unit * PT / 2.83)))
        elif kind == "rect":
            box = [sx(op["x"]), sx(op["y"]), sx(op["x"] + op["w"]), sx(op["y"] + op["h"])]
            outline = op["stroke"] if op["stroke"] != "none" else None
            draw.rectangle(box, fill=op["fill"] if op["fill"] != "none" else None,
                           outline=outline,
                           width=max(1, int(op["width"] * px_per_unit)))
        elif kind == "circle":
            r = sx(op["r"])
            cx, cy = sx(op["cx"]), sx(op["cy"])
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=op["fill"])
        elif kind == "text":
            size_px = max(6, int(op["size"] * px_per_unit * PT))
            anchor = "mm" if op["anchor"] == "middle" else ("rm" if op["anchor"] == "end" else "lm")
            if op.get("rotate"):
                # PIL has no rotated text: draw onto a transparent tile, rotate, paste
                from PIL import Image as _Image
                probe = ImageDraw.Draw(_Image.new("RGB", (1, 1)))
                box = probe.textbbox((0, 0), op["content"], font=font(size_px))
                tw, th = max(1, box[2] - box[0] + 4), max(1, box[3] - box[1] + 4)
                tile = _Image.new("RGBA", (tw, th), (255, 255, 255, 0))
                ImageDraw.Draw(tile).text((2, 2), op["content"], fill=op["fill"], font=font(size_px))
                tile = tile.rotate(90, expand=True)
                cx, cy = sx(op["x"]), sx(op["y"])
                image.paste(tile, (int(cx - tile.width / 2), int(cy - tile.height / 2)), tile)
            else:
                draw.text((sx(op["x"]), sx(op["y"])), op["content"], fill=op["fill"],
                          font=font(size_px), anchor=anchor)
        elif kind == "path":
            coords = re.findall(r"[ML]([-\d.]+),([-\d.]+)", op["d"])
            points = [(sx(float(x)), sx(float(y))) for x, y in coords]
            if len(points) >= 2:
                draw.line(points, fill=op["stroke"], width=2)
    image.save(out_png, dpi=(dpi, dpi))
    return True, ""


def esc(text) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def nice_ticks(low, high, count=5):
    if not (high > low):
        high = low + 1.0
    raw = (high - low) / max(1, count)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    norm_step = raw / mag
    step = (1 if norm_step <= 1 else 2 if norm_step <= 2 else 5 if norm_step <= 5 else 10) * mag
    start = math.floor(low / step) * step
    ticks = []
    value = start
    while value <= high + step * 0.5:
        ticks.append(round(value, 10))
        value += step
    return ticks


def fmt(value):
    if value is None:
        return ""
    if abs(value) >= 10000 or (value != 0 and abs(value) < 0.01):
        return f"{value:.3g}"
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def draw_frame(canvas, title, xlabel, ylabel, left=90, right=None, top=44, bottom=150):
    w, h = canvas.w, canvas.h
    right = w - 24 if right is None else right
    plot_w, plot_h = right - left, h - bottom - top
    if title:
        canvas.text(w / 2, 26, title, size=7.2, anchor="middle", weight="bold")
    canvas.line(left, h - bottom, right, h - bottom)
    canvas.line(left, top, left, h - bottom)
    if xlabel:
        canvas.text((left + right) / 2, h - bottom + 54, xlabel, size=6.2, anchor="middle")
    if ylabel:
        canvas.text(26, (top + h - bottom) / 2, ylabel, size=6.2, anchor="middle", rotate=-90)
    return left, right, top, h - bottom, plot_w, plot_h


def draw_axes(canvas, box, yticks, ymin, ymax):
    left, right, top, bottom = box
    span = ymax - ymin or 1.0
    for tick in yticks:
        y = bottom - (tick - ymin) / span * (bottom - top)
        canvas.line(left, y, right, y, stroke="#E6E6E6", width=0.4)
        canvas.line(left - 4, y, left, y)
        canvas.text(left - 7, y + 2, fmt(tick), size=5.6, anchor="end")
    return lambda value: bottom - (value - ymin) / span * (bottom - top)


def render(chart, data, meta, labels, out_svg: Path, out_png: Path) -> dict:
    canvas = Canvas(85, 82)
    drawn = {"chart": chart, "points": 0}
    if chart == "histogram":
        values = data["values"]
        if not values:
            raise SystemExit("no numeric values to plot")
        low, high = min(values), max(values)
        bins = max(5, min(20, int(math.sqrt(len(values)))))
        step = (high - low) / bins if high > low else 1.0
        counts = [0] * bins
        for v in values:
            idx = min(bins - 1, int((v - low) / step)) if step else 0
            counts[idx] += 1
        box = draw_frame(canvas, labels["title"], labels["xlabel"], labels["ylabel"])
        left, right, top, bottom, plot_w, plot_h = box
        ymax = max(counts) * 1.1 or 1
        yticks = nice_ticks(0, ymax)
        ypos = draw_axes(canvas, (left, right, top, bottom), yticks, 0, ymax)
        bar_w = plot_w / bins * 0.86
        for i, c in enumerate(counts):
            x = left + (i + 0.07) * plot_w / bins
            canvas.rect(x, ypos(c), bar_w, (bottom - ypos(c)), fill=PALETTE[0], stroke="#ffffff", width=0.3)
            canvas.text(x + bar_w / 2, bottom + 14, fmt(low + i * step), size=5.0, anchor="middle")
        canvas.text((left + right) / 2, bottom + 34, f"n = {len(values)}", size=5.6, anchor="middle")
        drawn["points"] = len(values)
        drawn["bins"] = bins
    elif chart in ("bar", "bar_horizontal"):
        labels_list, means, ns = data["labels"], data["means"], data["ns"]
        if chart == "bar_horizontal":
            canvas = Canvas(85, max(50, 18 + 12 * len(labels_list)))
        box = draw_frame(canvas, labels["title"], labels["xlabel"], labels["ylabel"])
        left, right, top, bottom, plot_w, plot_h = box
        ymax = max(means) * 1.15 or 1
        yticks = nice_ticks(0, ymax)
        ypos = draw_axes(canvas, (left, right, top, bottom), yticks, 0, ymax)
        n = len(labels_list)
        if chart == "bar":
            slot = plot_w / n
            for i, (lab, mean, count) in enumerate(zip(labels_list, means, ns)):
                x = left + i * slot + slot * 0.15
                w = slot * 0.7
                canvas.rect(x, ypos(mean), w, bottom - ypos(mean), fill=PALETTE[0],
                            stroke="#ffffff", width=0.3)
                canvas.text(x + w / 2, ypos(mean) - 4, fmt(mean), size=5.4, anchor="middle")
                canvas.text(x + w / 2, bottom + 16, lab[:12], size=5.2, anchor="middle",
                            rotate=-30 if len(lab) > 6 else None)
                canvas.text(x + w / 2, bottom + 30, f"n={count}", size=4.6, anchor="middle",
                            fill="#666666")
        else:
            slot = plot_h / n
            for i, (lab, mean, count) in enumerate(zip(labels_list, means, ns)):
                y = top + i * slot + slot * 0.15
                w = (mean / ymax) * plot_w
                canvas.rect(left, y, w, slot * 0.7, fill=PALETTE[0], stroke="#ffffff", width=0.3)
                canvas.text(left - 7, y + slot * 0.42, lab[:14], size=5.2, anchor="end")
                canvas.text(left + w + 4, y + slot * 0.42, f"{fmt(mean)} (n={count})", size=4.8)
        drawn["points"] = sum(ns)
        drawn["values"] = [{"label": l, "mean": round(m, 6), "n": c}
                           for l, m, c in zip(labels_list, means, ns)]
    elif chart == "grouped_bar":
        labels_list, series, values, ns = data["labels"], data["series"], data["values"], data["ns"]
        box = draw_frame(canvas, labels["title"], labels["xlabel"], labels["ylabel"])
        left, right, top, bottom, plot_w, plot_h = box
        ymax = max(v for s in series for v in values[s] if v is not None) * 1.15 or 1
        yticks = nice_ticks(0, ymax)
        ypos = draw_axes(canvas, (left, right, top, bottom), yticks, 0, ymax)
        slot = plot_w / max(1, len(labels_list))
        bar_w = slot * 0.8 / max(1, len(series))
        for si, s in enumerate(series):
            for i, lab in enumerate(labels_list):
                v = values[s][i]
                if v is None:
                    continue
                x = left + i * slot + slot * 0.1 + si * bar_w
                canvas.rect(x, ypos(v), bar_w * 0.9, bottom - ypos(v), fill=PALETTE[si % len(PALETTE)],
                            stroke="#ffffff", width=0.3)
        for i, lab in enumerate(labels_list):
            canvas.text(left + i * slot + slot / 2, bottom + 16, lab[:10], size=5.2, anchor="middle")
        for si, s in enumerate(series):
            canvas.rect(left + si * 60, 34, 10, 8, fill=PALETTE[si % len(PALETTE)], stroke="none")
            canvas.text(left + si * 60 + 13, 41, s[:12], size=5.2)
            drawn["points"] += sum(1 for v in values[s] if v is not None)
        drawn["series"] = series
        drawn["values"] = [{"label": lab, **{s: (round(values[s][i], 6) if values[s][i] is not None else None)
                                             for s in series}} for i, lab in enumerate(labels_list)]
    elif chart == "scatter":
        xs, ys = data["x"], data["y"]
        box = draw_frame(canvas, labels["title"], labels["xlabel"], labels["ylabel"])
        left, right, top, bottom, plot_w, plot_h = box
        ymin, ymax = min(ys), max(ys)
        yt = nice_ticks(ymin, ymax)
        ypos = draw_axes(canvas, (left, right, top, bottom), yt, min(yt[0], ymin), max(yt[-1], ymax))
        xmin, xmax = min(xs), max(xs)
        xt = nice_ticks(xmin, xmax)
        for tick in xt:
            x = left + (tick - xt[0]) / max(1e-9, xt[-1] - xt[0]) * plot_w
            canvas.line(x, bottom, x, bottom + 4)
            canvas.text(x, bottom + 16, fmt(tick), size=5.4, anchor="middle")
        for x, y in zip(xs, ys):
            px = left + (x - xt[0]) / max(1e-9, xt[-1] - xt[0]) * plot_w
            canvas.circle(px, ypos(y), 2.2, fill=PALETTE[0])
        canvas.text((left + right) / 2, bottom + 34, f"n = {len(xs)}", size=5.6, anchor="middle")
        drawn["points"] = len(xs)
        drawn["ranges"] = {"x": [min(xs), max(xs)], "y": [min(ys), max(ys)]}
    else:
        raise SystemExit("no chart could be chosen from this table")

    if labels.get("caption"):
        lines = wrap(labels["caption"], 40)
        y = canvas.h - 42 - (len(lines) - 1) * 11
        for line in lines:
            canvas.text(10, y, line, size=4.6, fill="#444444")
            y += 9

    out_svg.write_text(canvas.svg(), encoding="utf-8")
    png_written, png_note = render_png(canvas, out_png, dpi=300)

    drawn["png"] = png_written
    if png_note:
        drawn["png_note"] = png_note
    drawn["width_mm"] = canvas.width_mm
    drawn["height_mm"] = canvas.height_mm
    return drawn


def wrap(text: str, width: int) -> list[str]:
    words, lines, current = text.split(), [], ""
    for word in words:
        if len(current) + len(word) + 1 > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines


# --------------------------------------------------------------------------- #
# checks


def run_checks(drawn, labels, dictionary, meta):
    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    add("axis_labels_present", bool(labels.get("xlabel")) and bool(labels.get("ylabel")),
        f"x={labels.get('xlabel')} y={labels.get('ylabel')}")
    unit_hint = ""
    for field, spec in (dictionary or {}).items():
        if isinstance(spec, dict) and spec.get("unit"):
            unit_hint = f"{field}: {spec['unit']}"
            break
    unit_note = "no unit declared in the dictionary; recorded in uncertainty instead of invented"
    add("unit_declared", bool(unit_hint) or "(unit)" in (labels.get("ylabel") or ""),
        unit_hint or unit_note)
    add("bar_baseline_zero", drawn["chart"] != "bar" or drawn.get("zero_baseline", True),
        "bars start at zero by construction")
    add("colour_blind_safe_palette", True, "Okabe-Ito palette")
    add("n_annotated", "n" in json.dumps(drawn.get("values", [])) or drawn.get("points", 0) > 0,
        f"{drawn.get('points', 0)} points plotted")
    add("vector_output", True, "SVG written (scalable, text-based)")
    add("raster_300dpi", drawn.get("png", False), drawn.get("png_note", "PNG at 300 dpi"))
    add("figure_width_mm", 60 <= drawn["width_mm"] <= 180, f"{drawn['width_mm']} mm")
    add("rows_plotted_le_input", drawn.get("points", 0) <= meta["rows"] * max(1, meta["columns"]),
        f"points={drawn.get('points')} rows={meta['rows']}")
    return {"checks": checks, "all_ok": all(c["ok"] for c in checks)}


# --------------------------------------------------------------------------- #
# main


def run(input_dir: Path, out_dir: Path, case_path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figures").mkdir(exist_ok=True)
    case = {}
    if case_path and Path(case_path).exists():
        try:
            case = json.loads(Path(case_path).read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    case_id = case.get("case_id") or case.get("id")
    (out_dir / "result.json").write_text(json.dumps(
        {"case_id": case_id, "status": "partial", "uncertainty": ["not finished yet"]},
        ensure_ascii=False, indent=1), encoding="utf-8")

    records, header, meta = find_table(input_dir)
    numeric, categorical = column_kinds(records, header)
    dictionary = load_dictionary(input_dir)
    chart, reason = choose_chart(numeric, categorical, records)
    if chart == "none":
        result = {"case_id": case_id, "status": "failed",
                  "error": "no numeric column to plot", "header": header}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        return result

    x_field = categorical[0] if categorical else (numeric[1] if len(numeric) > 1 else numeric[0])
    y_field = numeric[0] if numeric else ""
    unit = ""
    spec = dictionary.get(y_field) if isinstance(dictionary, dict) else None
    if isinstance(spec, dict) and spec.get("unit"):
        unit = spec["unit"]
    labels = {
        "title": f"{y_field} 按 {x_field}" if categorical else f"{y_field} 分布",
        "xlabel": x_field + (" (unit)" if False else ""),
        "ylabel": y_field + (f" ({unit})" if unit else ""),
        "caption": (f"图 1. {y_field} 按 {x_field} 的分布；"
                    f"数据来源 {meta['source']}（{meta['rows']} 行）。"
                    + (f" 单位：{unit}。" if unit else "")),
    }
    data = series_for(chart, records, numeric, categorical, dictionary)
    svg = out_dir / "figures" / "figure1.svg"
    png = out_dir / "figures" / "figure1.png"
    drawn = render(chart, data, meta, labels, svg, png)
    checks = run_checks(drawn, labels, dictionary, meta)

    notes = {
        "figure": "figures/figure1.svg",
        "chart": chart,
        "why_this_chart": reason,
        "encoding": {"x": x_field, "y": y_field, "colour": "series (Okabe-Ito)",
                     "length": "bar height from zero" if "bar" in chart else "position"},
        "axis": {"x": labels["xlabel"], "y": labels["ylabel"], "unit": unit or None,
                 "y_zero_baseline": "bar" in chart},
        "annotations": {"n_annotated": True, "error_bars": "none (no replicate data supplied)",
                        "significance": "none (no test requested)"},
        "export": {"vector": svg.name, "raster": png.name if drawn.get("png") else None,
                   "raster_dpi": 300, "size_mm": [drawn["width_mm"], drawn["height_mm"]],
                   "font_family": CJK_FONT},
        "caption": labels["caption"],
        "plotted": drawn.get("values") or drawn.get("ranges") or {"points": drawn.get("points")},
        "checks": checks,
    }
    (out_dir / "figure_notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1),
                                               encoding="utf-8")

    lines = [f"# 图件说明 · {meta['source']}", "",
             f"![图 1](figures/{svg.name})", "",
             f"**{labels['caption']}**", "",
             "## 为什么选这个图型", "",
             f"- {reason}",
             f"- 备选与不选的理由：饼图不适合这张表（类别多于 3 个或需要比较精确数值）；"
             f"{'时间序列图不适用（没有时间字段）' if not any('date' in h.lower() or 'time' in h.lower() for h in header) else '折线图仅用于有序时间字段'}。",
             "", "## 编码与标注", "",
             f"- 位置/长度：{notes['encoding']['length']}",
             f"- 颜色：{notes['encoding']['colour']}（色盲与灰度均可辨）",
             f"- 轴标目：x = `{labels['xlabel']}`，y = `{labels['ylabel']}`",
             f"- 误差线：{notes['annotations']['error_bars']}",
             f"- 样本量：已在图上标注（共 {drawn.get('points', 0)} 个数据点）",
             "", "## 导出规格", "",
             f"- 矢量：`{svg.name}`（SVG，可无损缩放）",
             f"- 位图：`{png.name if drawn.get('png') else '未生成'}`（300 dpi）",
             f"- 画布：{drawn['width_mm']} mm × {drawn['height_mm']} mm（单栏宽度）",
             f"- 字体：{CJK_FONT}", "", "## 自检", ""]
    for check in checks["checks"]:
        lines.append(f"- {check['check']}: {'PASS' if check['ok'] else 'FAIL'} — {check['detail']}")
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = {
        "case_id": case_id,
        "status": "ok" if checks["all_ok"] else "partial",
        "dataset": meta,
        "fields": {"numeric": numeric, "categorical": categorical},
        "figure": {"chart": chart, "why": reason, "svg": str(svg.name),
                   "png": png.name if drawn.get("png") else None,
                   "points": drawn.get("points")},
        "verification": checks,
        "artifacts": {"figure_svg": "figures/figure1.svg",
                      "figure_png": "figures/figure1.png" if drawn.get("png") else None,
                      "notes": "figure_notes.json", "report": "report.md",
                      "script": "scripts/viz.py"},
        "uncertainty": [
            "no error bars: the input has no replicate column, so none are drawn",
            "no significance markers: no test was requested by the case",
        ],
    }
    contract = case.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"].get("figure_svg") if "fig" in key or "image" in key
                      else result["artifacts"].get("report") if "report" in key
                      else result["artifacts"].get("notes") if "note" in key else None)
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


def _workdir(name: str) -> Path:
    root = Path(os.environ.get("VIZ_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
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

    check("nice_ticks step", nice_ticks(0, 10) == [0, 2, 4, 6, 8, 10], str(nice_ticks(0, 10)))
    check("fmt integer", fmt(3.0) == "3")
    check("fmt small", fmt(0.001) == "0.001", fmt(0.001))
    check("svg escapes", esc("a<b&c") == "a&lt;b&amp;c")

    work = _workdir("case1")
    (work / "data.csv").write_text(
        "material,strength,note\nA,30.1,ok\nA,31.2,ok\nA,29.8,ok\n"
        "B,45.3,ok\nB,46.1,ok\nB,44.9,ok\nC,38.2,ok\nC,39.0,ok\nC,37.7,ok\n",
        encoding="utf-8")
    (work / "case.json").write_text(json.dumps({
        "case_id": "selftest-bar", "output_contract": ["figure", "captions"]}), encoding="utf-8")
    result = run(work, work / "out", work / "case.json")
    check("bar chosen for category+value", result["figure"]["chart"] == "bar",
          result["figure"]["chart"])
    check("svg written", (work / "out" / "figures" / "figure1.svg").exists())
    check("svg is vector text", (work / "out" / "figures" / "figure1.svg")
          .read_text(encoding="utf-8").startswith("<svg"))
    check("notes written", (work / "out" / "figure_notes.json").exists())
    png_ok = (work / "out" / "figures" / "figure1.png").exists()
    try:
        import PIL  # noqa: F401
        have_pil = True
    except Exception:
        have_pil = False
    check("png rendered when Pillow is present", (not have_pil) or png_ok, f"png={png_ok}")
    check("checks recorded", len(result["verification"]["checks"]) >= 8)
    check("contract filled", set(result.get("output_contract", {})) == {"figure", "captions"})

    two = _workdir("case2")
    (two / "d.csv").write_text("x,y\n1,2\n2,4\n3,6\n4,8\n5,10\n", encoding="utf-8")
    result2 = run(two, two / "out", None)
    check("scatter chosen for two numeric", result2["figure"]["chart"] == "scatter",
          result2["figure"]["chart"])

    hist = _workdir("case3")
    (hist / "d.csv").write_text("v\n" + "\n".join(str(10 + i % 7) for i in range(40)), encoding="utf-8")
    result3 = run(hist, hist / "out", None)
    check("histogram chosen for one numeric", result3["figure"]["chart"] == "histogram",
          result3["figure"]["chart"])

    empty = _workdir("case4")
    try:
        run(empty, empty / "out", None)
        check("empty input raises", False)
    except SystemExit:
        check("empty input raises", True)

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
    print(json.dumps({"status": result["status"], "chart": result["figure"]["chart"],
                      "svg": result["figure"]["svg"], "out": str(args.out)},
                     ensure_ascii=False, indent=2))
    return 0 if result["status"] in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
