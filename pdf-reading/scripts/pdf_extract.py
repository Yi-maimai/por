#!/usr/bin/env python3
"""pdf_extract.py — extract PDF text in multiple modes and reconstruct reading order.

Usage:
    pdf_extract.py <input.pdf> --outdir DIR [--pages 1-5,7]

Produces under DIR:
  - layout.txt      : pdftotext -layout output (position-preserving)
  - bbox.html       : pdftotext -bbox output (word coordinates)
  - words.json      : parsed words with (page, x, y, w, h, text)
  - blocks.json     : per-page lines (columns + spanning) and reading order
  - reading.txt     : reconstructed reading order (top spanning -> left col -> right col)

Reading-order model (heuristic, to be verified against page renders):
  * detect a column gutter from the largest gap in word-start x
  * assign each word to left/right column by its start x
  * group words into lines within each column
  * merge a left+right line pair at the same y with a small gap into a spanning line
    (centered title / abstract / author block)
  * emit: spanning lines above the body -> left column -> right column ->
          spanning lines inside/below the body
"""
import argparse
import html.parser
import json
import os
import subprocess
import sys


def run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", ""
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:  # pragma: no cover
        return 1, "", str(e)


class BBoxParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.pages = []
        self.cur = None
        self.cur_word = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "page":
            self.cur = {"page": len(self.pages) + 1,
                        "width": float(a.get("width", 0)),
                        "height": float(a.get("height", 0)),
                        "words": []}
            self.pages.append(self.cur)
        elif tag == "word" and self.cur is not None:
            x0, y0 = float(a.get("xmin", 0)), float(a.get("ymin", 0))
            x1, y1 = float(a.get("xmax", 0)), float(a.get("ymax", 0))
            self.cur_word = {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "text": ""}

    def handle_data(self, data):
        if self.cur_word is not None:
            self.cur_word["text"] += data

    def handle_endtag(self, tag):
        if tag == "word" and self.cur is not None and self.cur_word is not None:
            if self.cur_word["text"].strip():
                self.cur["words"].append(self.cur_word)
            self.cur_word = None


def column_boundary(page):
    words = page["words"]
    if len(words) < 6:
        return None
    xs = sorted(w["x"] for w in words)
    lo, hi = xs[0], xs[-1]
    span = hi - lo
    if span <= 0:
        return None
    mid_lo, mid_hi = lo + 0.15 * span, lo + 0.85 * span
    best_gap, best_split = 0.0, None
    for i in range(len(xs) - 1):
        a, b = xs[i], xs[i + 1]
        mid = (a + b) / 2
        if mid_lo <= mid <= mid_hi and (b - a) > best_gap:
            best_gap = b - a
            best_split = (a + b) / 2
    return best_split if best_gap >= 10.0 else None


def build_lines(page, split):
    words = [dict(w) for w in page["words"]]
    for w in words:
        w["col"] = 0 if (split is None or w["x"] < split) else 1

    heights = sorted([w["h"] for w in words if w["h"] > 0] or [10])
    tol = max(3.0, heights[len(heights) // 2] * 0.5)

    col_lines = {0: [], 1: []}
    for w in sorted(words, key=lambda x: (x["col"], x["y"], x["x"])):
        placed = False
        for ln in col_lines[w["col"]]:
            if abs(ln["y"] - w["y"]) <= tol:
                ln["words"].append(w)
                placed = True
                break
        if not placed:
            col_lines[w["col"]].append({"y": w["y"], "words": [w]})

    def mk(ln, col):
        ws = sorted(ln["words"], key=lambda x: x["x"])
        return {"page": page["page"], "col": col, "y": ln["y"],
                "left": min(x["x"] for x in ws),
                "right": max(x["x"] + x["w"] for x in ws),
                "text": " ".join(x["text"] for x in ws)}

    left = [mk(ln, 0) for ln in col_lines[0]]
    right = [mk(ln, 1) for ln in col_lines[1]]

    spanning = []
    unmerged_left = []
    used_right = set()
    for l in left:
        found = None
        for i, r in enumerate(right):
            if i in used_right:
                continue
            if abs(r["y"] - l["y"]) <= tol and (r["left"] - l["right"]) < 12.0:
                found = (i, r)
                break
        if found is not None:
            i, r = found
            used_right.add(i)
            spanning.append({"page": page["page"], "col": -1, "y": l["y"],
                             "left": l["left"], "right": r["right"],
                             "text": (l["text"] + " " + r["text"]).strip()})
        else:
            unmerged_left.append(l)
    unmerged_right = [r for i, r in enumerate(right) if i not in used_right]
    return spanning, unmerged_left, unmerged_right


def reading_order(spanning, left, right):
    body = left + right
    body_top = min([l["y"] for l in body], default=None)
    body_bottom = max([l["y"] for l in body], default=None)
    top_span = [l for l in spanning if body_top is None or l["y"] < body_top]
    bottom_span = [l for l in spanning if body_top is not None and l["y"] > body_bottom]
    mid_span = [l for l in spanning if body_top is not None and body_top <= l["y"] <= body_bottom]

    def by_y(seq):
        return sorted(seq, key=lambda x: x["y"])

    order = by_y(top_span) + by_y(left) + by_y(right) + by_y(mid_span) + by_y(bottom_span)
    for i, l in enumerate(order):
        l["order"] = i
        l["role"] = "spanning" if l["col"] == -1 else ("left" if l["col"] == 0 else "right")
    return order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--pages", default=None, help="e.g. 1-3,5")
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    pdf = os.path.abspath(args.pdf)
    outdir = os.path.abspath(args.outdir)

    page_args = []
    if args.pages:
        parts = args.pages.split(",")
        start = parts[0].split("-")[0]
        end = parts[-1].split("-")[-1]
        page_args = ["-f", start, "-l", end]

    rc, layout, _ = run(["pdftotext"] + page_args + ["-layout", pdf, "-"])
    layout_path = os.path.join(outdir, "layout.txt")
    with open(layout_path, "w", encoding="utf-8") as f:
        f.write(layout)

    rc, bbox, _ = run(["pdftotext"] + page_args + ["-bbox", pdf, "-"])
    bbox_path = os.path.join(outdir, "bbox.html")
    with open(bbox_path, "w", encoding="utf-8") as f:
        f.write(bbox)

    parser = BBoxParser()
    parser.feed(bbox)

    words = []
    blocks = []
    reading_lines = []
    for pg in parser.pages:
        for w in pg["words"]:
            words.append({"page": pg["page"], "x": w["x"], "y": w["y"],
                          "w": w["w"], "h": w["h"], "text": w["text"]})
        split = column_boundary(pg)
        spanning, left, right = build_lines(pg, split)
        order = reading_order(spanning, left, right)
        blocks.append({"page": pg["page"], "width": pg["width"], "height": pg["height"],
                       "column_boundary": split,
                       "lines": order,
                       "stats": {"n_spanning": len(spanning), "n_left": len(left),
                                 "n_right": len(right)}})
        reading_lines.extend(order)

    with open(os.path.join(outdir, "words.json"), "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False, indent=2)
    with open(os.path.join(outdir, "blocks.json"), "w", encoding="utf-8") as f:
        json.dump(blocks, f, ensure_ascii=False, indent=2)

    parts = []
    cur_page = None
    for l in reading_lines:
        if l["page"] != cur_page:
            cur_page = l["page"]
            parts.append(f"\n===== PAGE {cur_page} =====\n")
        parts.append(f"[p{l['page']} {l['role']}] {l['text']}")
    with open(os.path.join(outdir, "reading.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(parts))

    summary = {
        "layout": "layout.txt", "bbox": "bbox.html", "words": "words.json",
        "blocks": "blocks.json", "reading": "reading.txt",
        "pages": len(parser.pages), "total_words": len(words),
    }
    with open(os.path.join(outdir, "extract.summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nwrote outputs under {outdir}", file=sys.stderr)


if __name__ == "__main__":
    main()
