#!/usr/bin/env python3
"""Checks for export_artwork.py.

The measurements are tested against files whose properties are known in advance
(a TIFF written at 300 dpi, a PDF whose MediaBox we author, an EPS whose bounding
box we author). If the reader disagrees with what we wrote, the test fails.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import export_artwork as E  # noqa: E402

passed = failed = 0


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}  {detail}")


def workdir(name: str) -> Path:
    root = Path(os.environ.get("EXPORT_SELFTEST_DIR", str(Path(tempfile.gettempdir()))))
    base = root / name
    base.mkdir(parents=True, exist_ok=True)
    for item in base.glob("*"):
        if item.is_file():
            item.unlink()
    return base


def make_tiff(path: Path, px=(1000, 750), dpi=300, mode="RGB", compression="tiff_lzw"):
    from PIL import Image
    image = Image.new(mode, px, "white")
    image.save(path, format="TIFF", dpi=(dpi, dpi), compression=compression)
    return path


def make_pdf(path: Path, width_pt=240.94, height_pt=170.08, font_embedded=True):
    """240.94 pt = 85 mm, 170.08 pt = 60 mm."""
    font_obj = ("/FontFile2 6 0 R" if font_embedded else "")
    content = (
        "%PDF-1.4\n"
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        f"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 {width_pt} {height_pt}] "
        "/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >> endobj\n"
        "5 0 obj << /Type /Font /Subtype /TrueType /BaseFont /Arial "
        f"{font_obj} >> endobj\n"
        "trailer << /Root 1 0 R >>\n%%EOF\n")
    path.write_text(content, encoding="latin-1")
    return path


def make_eps(path: Path, width_pt=240.94, height_pt=170.08, embedded=True):
    body = "%!PS-Adobe-3.0 EPSF-3.0\n"
    body += f"%%BoundingBox: 0 0 {int(width_pt)} {int(height_pt)}\n"
    body += f"%%HiResBoundingBox: 0 0 {width_pt} {height_pt}\n"
    if embedded:
        body += "%%BeginFont: Arial\n%%EndFont\n"
    body += "showpage\n%%EOF\n"
    path.write_text(body, encoding="latin-1")
    return path


def main() -> int:
    work = workdir("files")

    # TIFF: 1000 px at 300 dpi = 84.67 mm
    tif = make_tiff(work / "a.tif")
    info = E.measure_tiff(tif)
    check("tiff width px", info["width_px"] == 1000, str(info))
    check("tiff dpi read back", info["dpi_x"] == 300.0, str(info.get("dpi_x")))
    check("tiff physical size", abs(info["width_mm"] - 84.67) < 0.05, str(info.get("width_mm")))
    check("tiff color mode", info["color_mode"] == "RGB", str(info.get("color_mode")))
    check("tiff compression", "LZW" in (info["compression"] or ""), str(info.get("compression")))
    check("tiff not vector", info["vector"] is False)

    cmyk = make_tiff(work / "c.tif", mode="CMYK")
    check("tiff cmyk detected", E.measure_tiff(cmyk)["color_mode"] == "CMYK")

    # PDF: MediaBox authored as 85 x 60 mm
    pdf = make_pdf(work / "a.pdf")
    pinfo = E.measure_pdf(pdf)
    check("pdf pages", pinfo["pages"] == 1, str(pinfo))
    check("pdf width mm", abs(pinfo["width_mm"] - 85.0) < 0.2, str(pinfo.get("width_mm")))
    check("pdf height mm", abs(pinfo["height_mm"] - 60.0) < 0.2, str(pinfo.get("height_mm")))
    check("pdf embedded font", pinfo["embedded_fonts"] >= 1, str(pinfo))
    check("pdf vector", pinfo["vector"] is True)
    check("pdf eof", pinfo["eof"] is True)

    no_font = make_pdf(work / "nofont.pdf", font_embedded=False)
    check("pdf missing font detected", E.measure_pdf(no_font)["embedded_fonts"] == 0)

    # EPS
    eps = make_eps(work / "a.eps")
    einfo = E.measure_eps(eps)
    check("eps width mm", abs(einfo["width_mm"] - 85.0) < 0.2, str(einfo.get("width_mm")))
    check("eps embedded font", einfo["embedded_fonts"] >= 1, str(einfo))

    # preflight: a passing case
    req = {"file_name": "a.tif", "format": "tiff", "size_mm": {"width": 84.67, "height": 63.5},
           "dpi": 300, "color_mode": "RGB", "compression": "lzw", "max_file_kb": 5000}
    req = E.parse_requirements(req)
    pre = E.build_preflight(req, tif, E.measure_tiff(tif),
                            {"min_font_pt": 8, "min_line_width_pt": 0.8})
    check("preflight all pass", pre["all_pass"] is True,
          [(c["check"], c["pass"], c["measured"]) for c in pre["checks"] if not c["pass"]])
    check("preflight records required and measured",
          all("required" in c and "measured" in c and "pass" in c for c in pre["checks"]))

    # preflight: a wrong size must fail, not be smoothed over
    req2 = E.parse_requirements({"file_name": "a.tif", "format": "tiff",
                                 "size_mm": {"width": 120, "height": 63.5}, "dpi": 300})
    pre2 = E.build_preflight(req2, tif, E.measure_tiff(tif), {})
    check("wrong width fails", pre2["all_pass"] is False)
    check("failed item names the width",
          any(c["check"] == "width_mm" and c["pass"] is False for c in pre2["checks"]))

    # preflight: an unmeasurable property is null, never true
    req3 = E.parse_requirements({"file_name": "a.pdf", "format": "pdf", "min_font_pt": 7})
    pre3 = E.build_preflight(req3, pdf, E.measure_pdf(pdf), {})
    font_items = [c for c in pre3["checks"] if c["check"] == "min_font_pt"]
    check("unmeasurable font size is null", font_items and font_items[0]["pass"] is None,
          str(font_items))

    # honest failure when the renderer is absent
    missing = workdir("missing")
    (missing / "fig.py").write_text(
        "def make_figure():\n    return None\n", encoding="utf-8")
    (missing / "req.json").write_text(json.dumps(
        {"file_name": "x.tif", "format": "tiff"}), encoding="utf-8")
    try:
        import matplotlib  # noqa: F401
        has_mpl = True
    except Exception:
        has_mpl = False
    out = missing / "out"
    result = E.run(missing / "req.json", missing / "fig.py", out)
    if has_mpl:
        check("run reaches export when matplotlib exists", "export" in result["preflight"],
              str(result["preflight"].get("error")))
    else:
        check("missing matplotlib fails loudly",
              result["preflight"]["all_pass"] is False
              and "matplotlib" in (result["preflight"].get("error") or ""),
              str(result["preflight"].get("error")))
        check("no file is written on failure", not list(out.glob("*.tif")))
    check("preflight.json is written even on failure", (out / "preflight.json").exists())
    check("result.json marks the partial state", result["status"] == "partial")

    print(f"\n{passed}/{passed + failed} checks passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
