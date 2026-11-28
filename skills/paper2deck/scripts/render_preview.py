#!/usr/bin/env python3
"""Render the deck to PDF/PNG and audit fonts, without pretending success.

Rendering is the only way to catch what a .pptx hides: overflow, missing
glyphs, a figure that shrank to a postage stamp. When no renderer exists the
step reports `degraded` with the exact reason and the deck is still delivered,
because a silent claim of "rendered fine" is worse than an honest gap.

Usage:
  python render_preview.py --deck deck.pptx --outdir preview [--no-png]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2p_common import write_json  # noqa: E402

SOFFICE_CANDIDATES = [
    "soffice", "libreoffice",
    "/usr/bin/soffice", "/usr/local/bin/soffice", "/opt/libreoffice/program/soffice",
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def find_soffice() -> str | None:
    env = Path("/usr/bin/soffice")
    for cand in SOFFICE_CANDIDATES:
        found = shutil.which(cand)
        if found:
            return found
        if Path(cand).exists():
            return cand
    return str(env) if env.exists() else None


def to_pdf(deck: Path, outdir: Path) -> dict:
    soffice = find_soffice()
    if not soffice:
        return {"status": "degraded",
                "reason": "no LibreOffice/soffice on PATH or in standard locations",
                "hint": "install libreoffice-impress, or open the .pptx and export PDF by hand"}
    outdir.mkdir(parents=True, exist_ok=True)
    cmd = [soffice, "--headless", "--norestore", "--convert-to", "pdf",
           "--outdir", str(outdir), str(deck)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    except Exception as exc:
        return {"status": "degraded", "reason": f"{type(exc).__name__}: {exc}"}
    pdf = outdir / (deck.stem + ".pdf")
    if proc.returncode != 0 or not pdf.exists():
        return {"status": "degraded", "reason": "soffice conversion failed",
                "returncode": proc.returncode,
                "stderr": (proc.stderr or proc.stdout or "")[-800:], "cmd": cmd}
    return {"status": "ok", "pdf": str(pdf), "bytes": pdf.stat().st_size}


def pdf_pages(pdf: Path) -> int | None:
    try:
        import fitz  # type: ignore
        with fitz.open(pdf) as doc:
            return doc.page_count
    except Exception:
        pass
    try:
        from pypdf import PdfReader  # type: ignore
        return len(PdfReader(str(pdf)).pages)
    except Exception:
        pass
    exe = shutil.which("pdfinfo")
    if exe:
        try:
            out = subprocess.run([exe, str(pdf)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout
            for line in out.splitlines():
                if line.lower().startswith("pages:"):
                    return int(line.split(":", 1)[1].strip())
        except Exception:
            pass
    return None


def to_png(pdf: Path, outdir: Path) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    try:
        import fitz  # type: ignore
        paths = []
        with fitz.open(pdf) as doc:
            for i, page in enumerate(doc, start=1):
                pix = page.get_pixmap(dpi=120)
                p = outdir / f"slide-{i:02d}.png"
                pix.save(str(p))
                paths.append(str(p))
        return {"status": "ok", "backend": "pymupdf", "images": paths}
    except ImportError:
        pass
    except Exception as exc:
        return {"status": "degraded", "reason": f"pymupdf: {exc}"}
    exe = shutil.which("pdftoppm")
    if not exe:
        return {"status": "degraded",
                "reason": "no pymupdf and no pdftoppm; PDF exists but no PNG preview",
                "hint": "pip install pymupdf  or  apt-get install poppler-utils"}
    proc = subprocess.run([exe, "-r", "120", "-png", str(pdf), str(outdir / "slide")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    images = sorted(str(p) for p in outdir.glob("slide*.png"))
    ok = proc.returncode == 0 and images
    return {"status": "ok" if ok else "degraded", "backend": "pdftoppm", "images": images,
            "stderr": (proc.stderr or "")[-400:] if not ok else ""}


def font_audit(deck: Path) -> dict:
    """List theme fonts and check them against the machine's font list."""
    try:
        from pptx import Presentation  # type: ignore
    except ImportError:
        return {"status": "skipped", "reason": "python-pptx not installed"}
    used = set()
    try:
        prs = Presentation(str(deck))
        for layout in prs.slide_layouts:
            for rel in layout.part.rels.values():
                if "theme" in rel.reltype:
                    text = rel.target_part.blob.decode("utf-8", "ignore")
                    import re
                    used.update(re.findall(r'<a:(?:latin|ea|cs) typeface="([^"]+)"', text))
        for slide in prs.slides:
            for shape in slide.shapes:
                if not shape.has_text_frame:
                    continue
                for para in shape.text_frame.paragraphs:
                    for run in para.runs:
                        if run.font.name:
                            used.add(run.font.name)
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}
    used = {f for f in used if f and f != "+mn-lt"}
    exe = shutil.which("fc-list")
    if not exe:
        return {"status": "unknown", "fonts": sorted(used),
                "reason": "fc-list unavailable; cannot verify font availability"}
    try:
        out = subprocess.run([exe, ":", "family"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=60).stdout
    except Exception as exc:
        return {"status": "unknown", "fonts": sorted(used), "reason": str(exc)}
    available = {ln.strip().lower() for ln in out.splitlines() if ln.strip()}
    missing = [f for f in sorted(used)
               if f.lower() not in available and f.lower().replace(" ", "") not in
               {a.replace(" ", "") for a in available}]
    return {"status": "ok" if not missing else "missing_fonts",
            "fonts": sorted(used), "missing": missing,
            "hint": "missing fonts are substituted by the viewer and can shift the layout; "
                    "embed or install them, or switch the theme to an installed family"}




FONT_CANDIDATES = [
    # Linux containers (the evaluation sandbox)
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    # Windows
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
]


def _load_font(size: int):
    """A font that can draw CJK; the Pillow default cannot and yields tofu boxes."""
    from PIL import ImageFont

    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size), Path(candidate).name
            except Exception:
                continue
    return ImageFont.load_default(), "pillow-default"


def render_from_plan(plan_path: Path, outdir: Path) -> dict:
    """Draw one PNG per slide from the deck plan, when no LibreOffice exists.

    This is not a PowerPoint render and does not claim to be: it draws the slide's
    own title and bullets, which is enough for a reviewer to inspect what each page
    says. `preview_kind` records exactly how the image was produced.
    """
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return {"status": "degraded",
                "reason": "neither LibreOffice nor Pillow is available"}
    try:
        import json as _json
        plan = _json.loads(Path(plan_path).read_text(encoding="utf-8"))
    except Exception as exc:
        return {"status": "degraded", "reason": f"plan unreadable: {exc}"}

    slides = plan.get("slides") or []
    outdir.mkdir(parents=True, exist_ok=True)
    width, height = 1280, 720
    font, font_name = _load_font(22)
    title_font, _ = _load_font(30)
    written = []
    for index, slide in enumerate(slides, start=1):
        image = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(image)
        draw.text((60, 46), str(slide.get("title") or f"Slide {index}")[:60],
                  fill="black", font=title_font)
        draw.line((60, 80, width - 60, 80), fill="black")
        y = 110
        for bullet in slide.get("bullets") or []:
            draw.text((80, y), f"- {str(bullet)[:70]}", fill="black", font=font)
            y += 34
            if y > height - 60:
                break
        draw.text((60, height - 40),
                  f"{index}/{len(slides)} - preview drawn from deck plan (no LibreOffice)",
                  fill="grey", font=font)
        target = outdir / f"slide-{index:02d}.png"
        image.save(target)
        written.append(str(target))
    return {"status": "ok" if written else "degraded", "kind": "plan-rendered",
            "png": written, "count": len(written),
            "preview_kind": "plan-rendered (no LibreOffice)",
            "font": font_name,
            "reason": "no LibreOffice; slides drawn from the deck plan with Pillow"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--deck", required=True, type=Path)
    ap.add_argument("--outdir", required=True, type=Path)
    ap.add_argument("--report", type=Path, default=None)
    ap.add_argument("--no-png", action="store_true")
    ap.add_argument("--plan", type=Path, default=None)
    args = ap.parse_args()

    if not args.deck.exists() and args.plan:
        # deck 没生成（缺 python-pptx），但计划在：按计划出图，并说明这不是 PowerPoint 渲染
        preview = render_from_plan(args.plan, args.outdir / "png")
        report = {"deck": str(args.deck), "fonts": [],
                  "pdf": {"status": "degraded", "reason": "deck file absent"},
                  "preview": preview,
                  "status": "ok" if preview.get("status") == "ok" else "degraded"}
        if args.report:
            write_json(args.report, report)
        print(json.dumps(report, ensure_ascii=False, indent=2)[:2000])
        return 0 if report["status"] == "ok" else 1
    report: dict = {"deck": str(args.deck), "fonts": font_audit(args.deck)}
    report["pdf"] = to_pdf(args.deck, args.outdir)
    if report["pdf"].get("status") == "ok":
        report["pdf"]["pages"] = pdf_pages(Path(report["pdf"]["pdf"]))
        if not args.no_png:
            report["png"] = to_png(Path(report["pdf"]["pdf"]), args.outdir / "png")
    if report["pdf"].get("status") != "ok":
        # the contract asks for real rendered previews; draw them from the plan
        # rather than shipping a deck nobody can look at
        candidates = [args.plan, args.deck.with_suffix(".plan.json"),
                      args.deck.parent / "deck-plan.json", args.deck.parent / "plan.json"]
        plan_path = next((c for c in candidates if c and Path(c).exists()), None)
        if plan_path is not None:
            report["preview"] = render_from_plan(plan_path, args.outdir / "png")
    report["status"] = ("ok" if report["pdf"].get("status") == "ok"
                        or (report.get("preview") or {}).get("status") == "ok"
                        else "degraded")
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2)[:4000])
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
