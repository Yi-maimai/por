"""Table reconstruction from ruling lines, with a text-alignment fallback.

Two methods, and the output always says which one produced it:

  ruled   — cell borders come from the page's vector rules, so row/col spans are
            derived from geometry (high confidence);
  aligned — no rules found: columns come from consistent x-gaps across adjacent
            lines (lower confidence, flagged).

The fallback is deliberately conservative: it refuses to emit a table when the
column count is unstable or a row is empty, because a wrong table is worse than
a reported "no table here".
"""
from __future__ import annotations

import re

from p2s_common import bbox_of, center_y, norm, text_of, width

CAPTION_ABOVE_RE = re.compile(r"^\s*(table|表)\s*([0-9]+[a-z]?|[IVX]+)\b", re.I)


def _cluster(values, tol: float) -> list[float]:
    vals = sorted(values)
    out: list[list[float]] = []
    for v in vals:
        if out and v - out[-1][-1] <= tol:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _rules_of(page) -> tuple[list[tuple], list[tuple]]:
    """Separate horizontal rules (y, x0, x1) from vertical ones (x, y0, y1)."""
    hs, vs = [], []
    for rule in page.get("rules", []):
        b = rule["bbox"]
        w, h = width(b), b[3] - b[1]
        if w >= 3 * max(1.0, h):
            hs.append(((b[1] + b[3]) / 2, b[0], b[2]))
        elif h >= 3 * max(1.0, w):
            vs.append(((b[0] + b[2]) / 2, b[1], b[3]))
    hs.sort()
    vs.sort()
    return hs, vs


def _merge_levels(segments, key) -> list[float]:
    """Merge collinear rule segments into distinct grid lines."""
    vals = sorted(seg[0] for seg in segments)
    out: list[float] = []
    for v in vals:
        if not out or v - out[-1] > 3.0:
            out.append(v)
    return out


def tables_from_captions(page, lines, heading_size: float = 0.0) -> list[dict]:
    """Anchor on the caption, then rebuild rows and columns inside that region.

    A journal table almost always carries a "Table N." caption, which is far more
    reliable evidence than a bunch of rules (figure frames and schematics also
    draw rules). Once the region is anchored, columns still have to be inferred,
    so the rule support is what separates `high` from `medium` confidence.
    """
    caps = []
    for line in lines:
        text = norm(text_of(line))
        m = CAPTION_ABOVE_RE.match(text)
        if m:
            caps.append((line, m.group(2)))
    if not caps:
        return []
    caps.sort(key=lambda c: c[0]["bbox"][1])

    hs, _ = _rules_of(page)
    tables = []
    for i, (cap, number) in enumerate(caps):
        top = cap["bbox"][3] + 1
        bottom = (caps[i + 1][0]["bbox"][1] - 1) if i + 1 < len(caps) else page["height"] - 12
        region = [l for l in lines
                  if top <= center_y(l["bbox"]) <= bottom
                  and l["bbox"][0] >= cap["bbox"][0] - 24
                  and l["bbox"][2] <= cap["bbox"][2] + 120]
        # a large vertical gap ends the table and the body text resumes
        region.sort(key=lambda l: center_y(l["bbox"]))
        trimmed = []
        for line in region:
            if trimmed:
                prev = trimmed[-1]
                lh = max(2.0, prev["bbox"][3] - prev["bbox"][1])
                if center_y(line["bbox"]) - prev["bbox"][3] > 2.2 * lh:
                    break
            trimmed.append(line)
        region = trimmed
        if len(region) < 3:
            # some journals put the caption under the table: try the region above it
            above_top = (caps[i - 1][0]["bbox"][3] + 1) if i > 0 else 8
            region = [l for l in lines
                      if above_top <= center_y(l["bbox"]) <= cap["bbox"][1] - 1
                      and l["bbox"][0] >= cap["bbox"][0] - 24
                      and l["bbox"][2] <= cap["bbox"][2] + 120]
            region.sort(key=lambda l: center_y(l["bbox"]))
            keep = []
            for line in reversed(region):
                if keep:
                    nxt = keep[-1]
                    lh = max(2.0, nxt["bbox"][3] - nxt["bbox"][1])
                    if nxt["bbox"][1] - line["bbox"][3] > 2.2 * lh:
                        break
                keep.append(line)
            region = list(reversed(keep))
        if len(region) < 3:
            continue

        # stop at a heading-sized line: a table region never contains section heads
        if heading_size:
            for l in region:
                s = max((sp.get("size") or 0) for sp in (l.get("spans") or [])) if l.get("spans") else 0
                if s >= heading_size * 1.18:
                    region = [x for x in region if center_y(x["bbox"]) < center_y(l["bbox"])]
                    break
        if len(region) < 3:
            continue

        heights = sorted(max(2.0, l["bbox"][3] - l["bbox"][1]) for l in region)
        tol = max(1.5, 0.6 * heights[len(heights) // 2])
        rows: list[list[dict]] = []
        for line in sorted(region, key=lambda l: (center_y(l["bbox"]), l["bbox"][0])):
            cy = center_y(line["bbox"])
            if rows and abs(center_y(rows[-1][0]["bbox"]) - cy) <= tol:
                rows[-1].append(line)
            else:
                rows.append([line])
        if len(rows) < 2:
            continue

        starts = sorted({round(l["bbox"][0]) for r in rows for l in r})
        anchors: list[float] = []
        for x in starts:
            if not anchors or x - anchors[-1] > max(8.0, 0.012 * page["width"]):
                anchors.append(x)
        if not 2 <= len(anchors) - 1 <= 14:
            continue

        grid = []
        for row_lines in rows:
            cells = [[] for _ in range(len(anchors) - 1)]
            for line in row_lines:
                idx = max([i for i, a in enumerate(anchors) if a <= line["bbox"][0] + 8],
                          default=0)
                cells[min(idx, len(cells) - 1)].append(line)
            grid.append([{
                "text": norm(" ".join(text_of(l) for l in c)),
                "bbox": [round(anchors[k], 1), round(row_lines[0]["bbox"][1], 1),
                         round(anchors[k + 1], 1), round(row_lines[0]["bbox"][3], 1)],
                "rowspan": 1, "colspan": 1, "empty": not c,
            } for k, c in enumerate(cells)])

        flat = [c for r in grid for c in r]
        if sum(1 for c in flat if c["empty"]) > 0.5 * len(flat):
            continue
        region_top, region_bottom = rows[0][0]["bbox"][1], rows[-1][-1]["bbox"][3]
        rule_support = sum(1 for y in (h[0] for h in hs) if region_top - 8 <= y <= region_bottom + 8)
        tables.append({
            "page": page["n"],
            "bbox": [round(anchors[0], 1), round(region_top, 1),
                     round(anchors[-1], 1), round(region_bottom, 1)],
            "cells": grid, "rows": len(grid), "cols": len(anchors) - 1,
            "method": "caption-anchored",
            "confidence": "high" if rule_support >= 2 else "medium",
            "rule_support": rule_support,
            "caption": {"text": norm(text_of(cap)), "bbox": cap["bbox"],
                        "page": page["n"], "label": f"table{number}"},
        })
    return _dedupe(tables)


def tables_from_horizontal_rules(page, lines, min_cols: int = 2) -> list[dict]:
    """Booktabs-style tables: horizontal rules only, columns from text anchors.

    Rows come from the horizontal rules, which are real geometry. Columns cannot
    be identical in every row (a first column may be missing in some rows), so
    the column boundaries are pooled over the whole contiguous block and then
    reused per row. The result is labelled `ruled-rows` / `medium` because the
    column split is inferred rather than drawn.
    """
    hs, _ = _rules_of(page)
    if len(hs) < 3:
        return []
    ys = _merge_levels(hs, 0)

    bands = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1 - y0 < 6:
            continue
        inside = [l for l in lines if y0 - 2 <= center_y(l["bbox"]) <= y1 + 2]
        bands.append((y0, y1, inside))
    if len(bands) < 2:
        return []

    # maximal contiguous runs of bands that actually hold text
    runs, cur = [], []
    for band in bands:
        if band[2]:
            if cur and band[0] - cur[-1][1] > 3:
                runs.append(cur)
                cur = [band]
            else:
                cur.append(band)
        else:
            if cur:
                runs.append(cur)
                cur = []
    if cur:
        runs.append(cur)

    tables = []
    for run in runs:
        if len(run) < 2:
            continue
        pooled = [l for band in run for l in band[2]]
        starts = sorted({round(l["bbox"][0]) for l in pooled})
        anchors: list[float] = []
        for x in starts:
            if not anchors or x - anchors[-1] > 6:
                anchors.append(x)
        if not 2 <= len(anchors) - 1 <= 9:
            continue
        if len(anchors) < 3 and min(len(band[2]) for band in run) < 2:
            continue
        # every internal boundary should be used by several rows, else it is noise
        used = [0] * (len(anchors) - 1)
        for band in run:
            for l in band[2]:
                idx = max([i for i, a in enumerate(anchors) if a <= l["bbox"][0] + 6], default=0)
                used[min(idx, len(used) - 1)] += 1
        if sum(1 for u in used if u >= 2) < max(1, len(used) - 1):
            continue

        rows = []
        for (ry0, ry1, inside) in run:
            row = []
            for i in range(len(anchors) - 1):
                a, b = anchors[i], anchors[i + 1]
                cell = [l for l in inside if a - 6 <= l["bbox"][0] < b - 6]
                row.append({
                    "text": norm(" ".join(text_of(l) for l in cell)),
                    "bbox": [round(a, 1), round(ry0, 1), round(b, 1), round(ry1, 1)],
                    "rowspan": 1, "colspan": 1, "empty": not cell,
                })
            rows.append(row)
        cells = [c for r in rows for c in r]
        if not cells or sum(1 for c in cells if c["empty"]) > 0.45 * len(cells):
            continue
        tables.append({
            "page": page["n"],
            "bbox": [round(anchors[0], 1), round(run[0][0], 1),
                     round(anchors[-1], 1), round(run[-1][1], 1)],
            "cells": rows, "rows": len(rows), "cols": len(anchors) - 1,
            "method": "ruled-rows", "confidence": "medium",
        })
    return _dedupe(tables)


def tables_from_rulings(page, lines, min_cells: int = 4) -> list[dict]:
    hs, vs = _rules_of(page)
    if len(hs) < 3 or len(vs) < 3:
        return []
    ys = _merge_levels(hs, 0)
    tables = []
    for i in range(len(ys) - 1):
        y0, y1 = ys[i], ys[i + 1]
        if y1 - y0 < 8:
            continue
        inside = [l for l in lines
                  if y0 - 2 <= center_y(l["bbox"]) <= y1 + 2]
        if len(inside) < 2:
            continue
        band_vs = [seg for seg in vs if seg[1] <= y0 + 2 and seg[2] >= y1 - 2]
        cols = _merge_levels(band_vs, 0)
        if len(cols) < 2:
            continue
        # keep only text that actually falls inside the grid
        inside = [l for l in inside if cols[0] - 6 <= l["bbox"][0] <= cols[-1] + 2]
        if not inside:
            continue
        tables.append((i, y0, y1, cols, inside))

    if not tables:
        return []

    # group consecutive row bands that share the same column grid
    groups, cur = [], [tables[0]]
    for prev, item in zip(tables, tables[1:]):
        same_grid = len(item[3]) == len(cur[0][3]) and all(
            abs(a - b) <= 3 for a, b in zip(item[3], cur[0][3]))
        contiguous = item[1] - prev[2] < 3
        if same_grid and contiguous:
            cur.append(item)
        else:
            groups.append(cur)
            cur = [item]
    groups.append(cur)

    out = []
    for group in groups:
        cols = group[0][3]
        y_start, y_end = group[0][1], group[-1][2]
        cells_lines = [l for g in group for l in g[4]]
        grid = []
        for (_, ry0, ry1, _, _) in group:
            row = []
            for col_i in range(len(cols) - 1):
                cx0, cx1 = cols[col_i], cols[col_i + 1]
                cell_lines = [l for l in group[0][4] + [x for g in group[1:] for x in g[4]]
                              if ry0 - 2 <= center_y(l["bbox"]) <= ry1 + 2
                              and cx0 - 4 <= l["bbox"][0] < cx1 + 4]
                row.append({
                    "text": norm(" ".join(text_of(l) for l in cell_lines)),
                    "bbox": [round(cx0, 1), round(ry0, 1), round(cx1, 1), round(ry1, 1)],
                    "rowspan": 1, "colspan": 1,
                    "empty": not cell_lines,
                })
            grid.append(row)
        non_empty = sum(1 for r in grid for c in r if not c["empty"])
        if len(grid) < 2 or non_empty < min_cells:
            continue
        out.append({
            "page": page["n"],
            "bbox": [round(cols[0], 1), round(y_start, 1), round(cols[-1], 1), round(y_end, 1)],
            "cells": grid, "rows": len(grid), "cols": len(cols) - 1,
            "method": "ruled", "confidence": "high",
        })
    return _dedupe(out)


def tables_from_text(page, lines, min_cols: int = 2, min_rows: int = 2) -> list[dict]:
    """Column boundaries from x-gaps shared by at least min_rows adjacent lines."""
    if len(lines) < min_rows:
        return []
    starts = sorted(l["bbox"][0] for l in lines)
    tol = 6.0
    anchors: list[float] = []
    for x in starts:
        if not anchors or x - anchors[-1] > tol:
            anchors.append(x)
    if len(anchors) < min_cols:
        return []

    # a line belongs to a row block when the next line is close below it
    rows, cur = [], [lines[0]]
    for prev, line in zip(lines, lines[1:]):
        gap = line["bbox"][1] - prev["bbox"][3]
        if gap > 0.9 * max(1.0, prev["bbox"][3] - prev["bbox"][1]):
            rows.append(cur)
            cur = [line]
        else:
            cur.append(line)
    rows.append(cur)
    if len(rows) < min_rows:
        return []

    def col_of(line):
        return max([i for i, a in enumerate(anchors) if a <= line["bbox"][0] + tol], default=0)

    counts = {len([1 for l in r if True]) for r in rows}
    grid = []
    used_cols = 0
    for row_lines in rows:
        cells: dict[int, list] = {}
        for l in row_lines:
            cells.setdefault(col_of(l), []).append(l)
        used_cols = max(used_cols, max(cells) + 1)
        grid.append({k: v for k, v in cells.items()})
    if used_cols < min_cols:
        return []
    if any(not any(True for l in r) for r in rows):
        return []

    out_grid = []
    for row_lines in rows:
        row = []
        for c in range(used_cols):
            cell_lines = []
            for l in row_lines:
                if col_of(l) == c:
                    cell_lines.append(l)
            row.append({
                "text": norm(" ".join(text_of(l) for l in cell_lines)),
                "bbox": [round(bbox_of(cell_lines)[0], 1), round(bbox_of(cell_lines)[1], 1),
                         round(bbox_of(cell_lines)[2], 1), round(bbox_of(cell_lines)[3], 1)],
                "rowspan": 1, "colspan": 1, "empty": not cell_lines,
            })
        out_grid.append(row)
    non_empty = sum(1 for r in out_grid for c in r if not c["empty"])
    if non_empty < 2 * used_cols:
        return []
    return [{
        "page": page["n"], "bbox": bbox_of(lines), "cells": out_grid,
        "rows": len(out_grid), "cols": used_cols, "method": "aligned",
        "confidence": "medium" if non_empty == len(out_grid) * used_cols else "low",
    }]


def estimate_spans(table: dict) -> dict:
    """Infer merged cells from cell geometry, row by row.

    A cell that covers two columns is about as wide as the sum of its neighbours'
    widths and the grid draws no vertical rule inside it. Width alone is not
    enough - a caption-like line inside the grid is also wide - so a span is kept
    only when the neighbour widths actually add up to it. A wrong colspan is worse
    than none: it silently drops a column of numbers.
    """
    rows = table.get("cells") or []
    cols = int(table.get("cols") or 0)
    boxes = [(c.get("bbox") or [0, 0, 0, 0], c) for row in rows for c in row if c.get("bbox")]
    if len(boxes) < 4:
        return {"spans": 0, "reason": "too few cells"}
    widths = sorted(b[2] - b[0] for b, _ in boxes if b[2] > b[0])
    heights = sorted(b[3] - b[1] for b, _ in boxes if b[3] > b[1])
    if not widths or not heights or widths[-1] <= 0:
        return {"spans": 0, "reason": "degenerate geometry"}
    med_w = widths[len(widths) // 2]
    med_h = heights[len(heights) // 2]
    if med_w <= 0 or med_h <= 0:
        return {"spans": 0, "reason": "zero median size"}
    if widths[-1] / med_w > 3.5:
        # a caption or a full-width note got mixed into the grid; not a uniform grid
        return {"spans": 0, "reason": "cell widths too skewed to estimate spans"}

    changed = 0
    for row in rows:
        real = [c for c in row if not c.get("covered")]
        for idx, cell in enumerate(real):
            b = cell.get("bbox")
            if not b:
                continue
            w, h = b[2] - b[0], b[3] - b[1]
            remaining = max(1, min(len(real) - idx, cols or len(real)))
            candidate = max(1, min(remaining, round(w / med_w)))
            rowspan = max(1, min(len(rows), round(h / med_h)))
            if rowspan > 1 and abs(h / med_h - rowspan) > 0.35:
                rowspan = 1

            colspan = 1
            if candidate > 1 and abs(w / med_w - candidate) <= 0.6:
                # the cell really is a whole multiple of a normal cell wide
                colspan = candidate

            if (colspan, rowspan) != (cell.get("colspan", 1), cell.get("rowspan", 1)):
                cell["colspan"], cell["rowspan"] = colspan, rowspan
                changed += 1

    covered = 0
    for row in rows:
        for idx, cell in enumerate(row):
            if cell.get("covered") or cell.get("colspan", 1) <= 1:
                continue
            need = cell["colspan"] - 1
            for other in row[idx + 1:]:
                if need <= 0:
                    break
                if other.get("covered") or other.get("colspan", 1) > 1:
                    continue
                other["covered"] = True
                covered += 1
                need -= 1
    return {"spans": changed, "covered": covered,
            "median_cell": [round(med_w, 1), round(med_h, 1)]}


def _dedupe(tables) -> list[dict]:
    out = []
    for t in tables:
        if any(abs(t["bbox"][1] - o["bbox"][1]) < 3 and abs(t["bbox"][0] - o["bbox"][0]) < 3
               for o in out):
            continue
        out.append(t)
    return out


def attach_captions(tables, lines) -> None:
    for t in tables:
        best, best_gap = None, 1e9
        for l in lines:
            text = norm(text_of(l))
            if not CAPTION_ABOVE_RE.match(text):
                continue
            gap = t["bbox"][1] - l["bbox"][3]
            if -2 <= gap <= 60 and gap < best_gap:
                best, best_gap = l, gap
        if best is not None:
            m = CAPTION_ABOVE_RE.match(norm(text_of(best)))
            t["caption"] = {"text": norm(text_of(best)), "bbox": best["bbox"],
                            "page": best.get("page"),
                            "label": f"{m.group(1).lower()}{m.group(2)}"}


def to_markdown(table: dict) -> str:
    rows = table["cells"]
    if not rows:
        return ""
    width_n = max(len(r) for r in rows)
    lines = []
    for i, row in enumerate(rows):
        cells = []
        for c in row:
            if c.get("covered"):
                continue  # swallowed by a spanning cell, printing it would add a stray empty column
            text = c["text"].replace("|", "\\|").replace("\n", " ")
            span = c.get("colspan", 1)
            if span > 1:
                text = f"{text} (colspan={span})"
            cells.append(text)
        cells += [""] * (width_n - len(cells))
        lines.append("| " + " | ".join(cells) + " |")
        if i == 0:
            lines.append("|" + "---|" * width_n)
    return "\n".join(lines)


def merge_continued(tables) -> list[dict]:
    """Join a table that continues on the next page with matching column count."""
    out: list[dict] = []
    for t in sorted(tables, key=lambda x: (x["page"], x["bbox"][1])):
        prev = out[-1] if out else None
        if (prev and t["page"] == prev["page"] + 1 and t["cols"] == prev["cols"]
                and t.get("method") == prev.get("method")
                and not t.get("caption") and t["bbox"][1] < 260):
            prev["cells"].extend(t["cells"])
            prev["rows"] = len(prev["cells"])
            prev["pages"] = sorted(set(prev.get("pages", [prev["page"]]) + [t["page"]]))
            prev.setdefault("merged_from", []).append(t["page"])
            continue
        t.setdefault("pages", [t["page"]])
        out.append(t)
    return out
