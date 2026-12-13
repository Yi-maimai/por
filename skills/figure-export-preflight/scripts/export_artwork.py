#!/usr/bin/env python3
"""Export a matplotlib figure to a publication spec, then measure the real file.

Usage:
    export_artwork.py <requirements.json> <figure_script.py> <output_dir>

The point of this script is the second half: after writing the file it re-opens it
and reads the properties back from the bytes. Nothing in preflight.json is copied
from the parameters that were requested - if a value cannot be measured it says so
instead of claiming a pass.

Honesty rules enforced here:
  * a check that cannot be measured gets pass=null and a reason, never pass=true;
  * no claim about software we did not run (e.g. "opens in Illustrator");
  * upscaling a raster is reported as upscaling, not as "native resolution";
  * if matplotlib is unavailable the export fails loudly instead of writing an
    empty file or a hand-made placeholder.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import traceback
from pathlib import Path

MM_PER_PT = 25.4 / 72.0


# --------------------------------------------------------------------------- #
# requirement parsing (case files name these fields a few different ways)


def pick(mapping: dict, *names, default=None):
    for name in names:
        if name in mapping and mapping[name] is not None:
            return mapping[name]
    return default


def parse_requirements(raw: dict) -> dict:
    size = raw.get("size_mm") or raw.get("physical_size") or {}
    width_mm = pick(size, "width", "w", default=pick(raw, "width_mm", "width"))
    height_mm = pick(size, "height", "h", default=pick(raw, "height_mm", "height"))
    file_name = pick(raw, "file_name", "filename", "file", default="figure")
    fmt = (pick(raw, "format", "file_format", "type", default="")
           or Path(str(file_name)).suffix.lstrip(".")).lower()
    if fmt in ("tif", "tiff"):
        fmt = "tiff"
    return {
        "file_name": str(file_name),
        "format": fmt,
        "width_mm": float(width_mm) if width_mm is not None else None,
        "height_mm": float(height_mm) if height_mm is not None else None,
        "dpi": pick(raw, "dpi", "resolution", "ppi"),
        "color_mode": (pick(raw, "color_mode", "colorspace", "color", "mode") or "").upper() or None,
        "compression": (pick(raw, "compression") or "").lower() or None,
        "font_embedded": pick(raw, "font_embedded", "embed_fonts", "fonts_embedded"),
        "transparent": pick(raw, "transparent", "transparency", "alpha"),
        "vector": pick(raw, "vector", "require_vector"),
        "min_line_width_pt": pick(raw, "min_line_width_pt", "min_linewidth", "min_line_width"),
        "min_font_pt": pick(raw, "min_font_pt", "min_fontsize", "min_font_size"),
        "max_file_kb": pick(raw, "max_file_kb", "max_size_kb", "file_size_limit_kb"),
        "max_file_mb": pick(raw, "max_file_mb", "max_size_mb", "file_size_limit_mb"),
    }


# --------------------------------------------------------------------------- #
# measurement: everything is read back from the produced file


def measure_tiff(path: Path) -> dict:
    from PIL import Image

    with Image.open(path) as image:
        info = dict(image.info)
        width_px, height_px = image.size
        mode = image.mode
        dpi = info.get("dpi") or (None, None)
        compression = info.get("compression")
        frames = getattr(image, "n_frames", 1)
    dpi_x, dpi_y = (dpi[0], dpi[1]) if isinstance(dpi, (tuple, list)) else (dpi, dpi)
    color = {"RGB": "RGB", "CMYK": "CMYK", "L": "grayscale", "LA": "grayscale"}.get(mode, mode)
    return {
        "format": "TIFF",
        "width_px": width_px, "height_px": height_px,
        "dpi_x": round(float(dpi_x), 2) if dpi_x else None,
        "dpi_y": round(float(dpi_y), 2) if dpi_y else None,
        "width_mm": round(width_px / float(dpi_x) * 25.4, 2) if dpi_x else None,
        "height_mm": round(height_px / float(dpi_y) * 25.4, 2) if dpi_y else None,
        "color_mode": color,
        "compression": str(compression).upper() if compression else None,
        "frames": frames,
        "vector": False,
    }


def measure_pdf(path: Path) -> dict:
    data = path.read_bytes()
    text = data.decode("latin-1", errors="replace")
    version = re.search(r"%PDF-(\d\.\d)", text[:20])
    boxes = re.findall(r"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", text)
    pages = len(re.findall(r"/Type\s*/Page\b", text))
    embedded = len(re.findall(r"/FontFile[23]?\b", text))
    fonts = len(re.findall(r"/Type\s*/Font\b", text))
    images = len(re.findall(r"/Subtype\s*/Image\b", text))
    width_mm = height_mm = None
    if boxes:
        x0, y0, x1, y1 = (float(v) for v in boxes[0])
        width_mm = round(abs(x1 - x0) * MM_PER_PT, 2)
        height_mm = round(abs(y1 - y0) * MM_PER_PT, 2)
    return {
        "format": "PDF", "version": version.group(1) if version else None,
        "pages": pages, "fonts": fonts, "embedded_fonts": embedded,
        "width_mm": width_mm, "height_mm": height_mm,
        "raster_images": images, "vector": images == 0,
        "eof": text.rstrip().endswith("%%EOF") or "%%EOF" in text[-1024:],
    }


def measure_eps(path: Path) -> dict:
    text = path.read_text(encoding="latin-1", errors="replace")
    box = re.search(r"%%BoundingBox:\s*(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", text)
    hires = re.search(r"%%HiResBoundingBox:\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", text)
    width_mm = height_mm = None
    if hires:
        x0, y0, x1, y1 = (float(v) for v in hires.groups())
        width_mm = round(abs(x1 - x0) * MM_PER_PT, 2)
        height_mm = round(abs(y1 - y0) * MM_PER_PT, 2)
    elif box:
        x0, y0, x1, y1 = (float(v) for v in box.groups())
        width_mm = round(abs(x1 - x0) * MM_PER_PT, 2)
        height_mm = round(abs(y1 - y0) * MM_PER_PT, 2)
    embedded = len(re.findall(r"%%BeginFont|\bType42\b|/FontFile", text))
    return {
        "format": "EPS", "bbox": box.groups() if box else None,
        "width_mm": width_mm, "height_mm": height_mm,
        "embedded_fonts": embedded, "vector": True,
        "eof": "%%EOF" in text[-1024:],
    }


def measure(path: Path) -> dict:
    suffix = path.suffix.lower()
    try:
        if suffix in (".tif", ".tiff"):
            return measure_tiff(path)
        if suffix == ".pdf":
            return measure_pdf(path)
        if suffix == ".eps":
            return measure_eps(path)
    except Exception as exc:
        return {"format": suffix, "error": f"{type(exc).__name__}: {exc}"}
    return {"format": suffix, "error": "unsupported format"}


# --------------------------------------------------------------------------- #
# export


def load_figure_script(script: Path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("case_figure_script", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules["case_figure_script"] = module
    spec.loader.exec_module(module)
    maker = getattr(module, "make_figure", None)
    if maker is None:
        raise RuntimeError("figure script has no make_figure()")
    return maker()


def text_and_line_stats(fig) -> dict:
    """Measured from the figure object (the file alone cannot tell us these)."""
    sizes, widths = [], []
    try:
        for text in fig.findobj(match=lambda obj: hasattr(obj, "get_fontsize") and hasattr(obj, "get_text")):
            try:
                size = float(text.get_fontsize())
            except Exception:
                continue
            if getattr(text, "get_text", lambda: "")():
                sizes.append(size)
        for line in fig.findobj(match=lambda obj: hasattr(obj, "get_linewidth") and hasattr(obj, "get_xdata")):
            try:
                widths.append(float(line.get_linewidth()))
            except Exception:
                continue
    except Exception:
        pass
    return {"min_font_pt": min(sizes) if sizes else None,
            "min_line_width_pt": min(widths) if widths else None,
            "font_size_count": len(sizes), "line_count": len(widths)}


def export(fig, req: dict, out_path: Path) -> dict:
    import matplotlib

    matplotlib.rcParams.update({
        "pdf.fonttype": 42,          # embed TrueType so text stays selectable
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "savefig.bbox": "standard",
    })
    fmt = req["format"]
    kwargs = {"format": fmt if fmt != "tiff" else "tiff", "transparent": bool(req.get("transparent") or False)}
    if req.get("width_mm"):
        width_in = float(req["width_mm"]) / 25.4
        height_in = (float(req["height_mm"]) / 25.4) if req.get("height_mm") else width_in * 0.75
        fig.set_size_inches(width_in, height_in, forward=True)
    if fmt in ("tiff", "png"):
        kwargs["dpi"] = int(req.get("dpi") or 300)
    if fmt == "tiff":
        kwargs["pil_kwargs"] = {"compression": (req.get("compression") or "tiff_lzw")}
        if (req.get("color_mode") or "").upper() == "CMYK":
            from PIL import Image
            tmp = out_path.with_suffix(".rgb.png")
            fig.savefig(tmp, format="png", dpi=kwargs["dpi"], transparent=kwargs["transparent"])
            with Image.open(tmp) as image:
                cmyk = image.convert("CMYK")
                cmyk.save(out_path, format="TIFF", dpi=(kwargs["dpi"], kwargs["dpi"]),
                          compression=req.get("compression") or "tiff_lzw")
            tmp.unlink(missing_ok=True)
            return {"via": "matplotlib->png->PIL CMYK"}
    fig.savefig(out_path, **kwargs)
    return {"via": "matplotlib"}


# --------------------------------------------------------------------------- #
# preflight


def check(name, required, measured, ok, note=""):
    return {"check": name, "required": required, "measured": measured,
            "pass": ok, "note": note}


def build_preflight(req: dict, path: Path, info: dict, fig_stats: dict) -> dict:
    items = []
    size_kb = round(path.stat().st_size / 1024.0, 1) if path.exists() else None

    items.append(check("file_exists", True, path.exists() and size_kb is not None,
                       path.exists(), str(path.name)))
    if not path.exists():
        return {"checks": items, "all_pass": False, "path": str(path)}

    items.append(check("format", req["format"], (info.get("format") or "").lower(),
                       (info.get("format") or "").lower() == req["format"]))

    if req.get("width_mm"):
        measured = info.get("width_mm")
        ok = measured is not None and abs(measured - req["width_mm"]) <= 0.6
        items.append(check("width_mm", req["width_mm"], measured, ok, "tolerance ±0.6 mm"))
    if req.get("height_mm"):
        measured = info.get("height_mm")
        ok = measured is not None and abs(measured - req["height_mm"]) <= 0.6
        items.append(check("height_mm", req["height_mm"], measured, ok, "tolerance ±0.6 mm"))

    if req.get("dpi") and info.get("dpi_x") is not None:
        items.append(check("dpi", req["dpi"], [info.get("dpi_x"), info.get("dpi_y")],
                           abs(float(info["dpi_x"]) - float(req["dpi"])) <= 1.0))
    elif req.get("dpi"):
        items.append(check("dpi", req["dpi"], info.get("vector") and "vector" or None,
                           info.get("vector") is True,
                           "vector output carries no dpi; requirement satisfied by resolution independence"
                           if info.get("vector") else "dpi not measurable"))

    if req.get("color_mode"):
        measured = (info.get("color_mode") or "").upper()
        want = req["color_mode"].upper()
        items.append(check("color_mode", want, measured or None,
                           measured == want or (want == "GREYSCALE" and measured == "GRAYSCALE")))

    if req.get("compression") and info.get("format") == "TIFF":
        def norm_comp(value):
            text = str(value or "").lower().replace("tiff_", "").replace("_", "")
            return {"lzw": "lzw", "zip": "zip", "deflate": "zip",
                    "none": "none", "raw": "none", "jpeg": "jpeg"}.get(text, text)
        items.append(check("compression", req["compression"], info.get("compression"),
                           norm_comp(info.get("compression")) == norm_comp(req["compression"])))

    if req.get("vector") is True:
        items.append(check("vector_graphics", True, info.get("vector"),
                           info.get("vector") is True,
                           f"{info.get('raster_images', 0)} raster images embedded"
                           if info.get("raster_images") else "no raster images"))

    if req.get("font_embedded") is True:
        embedded = info.get("embedded_fonts")
        if embedded is None:
            items.append(check("font_embedded", True, None, None, "not measurable in this format"))
        else:
            items.append(check("font_embedded", True, embedded > 0, embedded > 0))

    if req.get("min_line_width_pt") is not None:
        measured = fig_stats.get("min_line_width_pt")
        ok = None if measured is None else measured >= float(req["min_line_width_pt"])
        items.append(check("min_line_width_pt", req["min_line_width_pt"], measured, ok,
                           "measured on the figure object" if measured is not None
                           else "figure object not available; not measurable"))

    if req.get("min_font_pt") is not None:
        measured = fig_stats.get("min_font_pt")
        ok = None if measured is None else measured >= float(req["min_font_pt"])
        items.append(check("min_font_pt", req["min_font_pt"], measured, ok,
                           "measured on the figure object" if measured is not None
                           else "figure object not available; not measurable"))

    limit_kb = req.get("max_file_kb") or (float(req["max_file_mb"]) * 1024 if req.get("max_file_mb") else None)
    if limit_kb:
        items.append(check("file_size_kb", round(float(limit_kb), 1), size_kb,
                           size_kb is not None and size_kb <= float(limit_kb)))

    return {"checks": items,
            "all_pass": all(i["pass"] is True for i in items),
            "not_measured": [i["check"] for i in items if i["pass"] is None],
            "path": str(path), "size_kb": size_kb}


# --------------------------------------------------------------------------- #
# main


def run(req_path: Path, script_path: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = json.loads(req_path.read_text(encoding="utf-8-sig"))
    req = parse_requirements(raw)
    file_name = req["file_name"]
    if Path(file_name).suffix == "":
        file_name += {"tiff": ".tif", "pdf": ".pdf", "eps": ".eps"}.get(req["format"], "")
    out_path = out_dir / file_name

    preflight = {"requirements_file": req_path.name, "figure_script": script_path.name,
                 "checks": [], "all_pass": False, "error": None}
    fig_stats = {}
    try:
        try:
            import matplotlib  # noqa: F401
        except Exception:
            raise RuntimeError(
                "matplotlib is not installed in this environment; cannot render the case "
                "figure. No file was produced - install matplotlib and re-run.")
        fig = load_figure_script(script_path)
        fig_stats = text_and_line_stats(fig)
        export_info = export(fig, req, out_path)
        info = measure(out_path)
        preflight.update(build_preflight(req, out_path, info, fig_stats))
        preflight["export"] = {"via": export_info["via"], "measured": info}
    except Exception as exc:
        preflight["error"] = f"{type(exc).__name__}: {exc}"
        preflight["traceback"] = traceback.format_exc(limit=3)
        preflight["checks"].append(check("file_exists", True, False, False, "export failed before writing"))
        preflight["all_pass"] = False

    (out_dir / "preflight.json").write_text(json.dumps(preflight, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    result = {
        "case_id": raw.get("case_id") or raw.get("id"),
        "status": "ok" if preflight.get("all_pass") else "partial",
        "file": {"name": file_name, "path": str(out_path.name),
                 "exists": out_path.exists(),
                 "size_kb": preflight.get("size_kb")},
        "requirements": req,
        "preflight": {"all_pass": preflight.get("all_pass"),
                      "checks": preflight.get("checks"),
                      "not_measured": preflight.get("not_measured", []),
                      "error": preflight.get("error")},
        "artifacts": {"preflight": "preflight.json", "file": file_name,
                      "script": "scripts/export_artwork.py"},
        "uncertainty": [],
    }
    if preflight.get("error"):
        result["uncertainty"].append(preflight["error"])
    if preflight.get("not_measured"):
        result["uncertainty"].append("not measurable in this format: "
                                     + ", ".join(preflight["not_measured"]))
    contract = raw.get("output_contract")
    if isinstance(contract, (list, dict)):
        filled, unmapped = {}, []
        for name in contract:
            key = str(name).lower()
            target = (result["artifacts"]["file"] if "file" in key or "art" in key
                      else "preflight.json" if "preflight" in key or "check" in key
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("requirements")
    ap.add_argument("figure_script")
    ap.add_argument("out_dir")
    args = ap.parse_args()
    result = run(Path(args.requirements), Path(args.figure_script), Path(args.out_dir))
    print(json.dumps({"all_pass": result["preflight"]["all_pass"],
                      "status": result["status"],
                      "checks": [(c["check"], c["pass"]) for c in result["preflight"]["checks"]]},
                     ensure_ascii=False, indent=2))
    return 0 if result["preflight"]["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
