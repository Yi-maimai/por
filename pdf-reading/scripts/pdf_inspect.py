#!/usr/bin/env python3
"""pdf_inspect.py — inventory a PDF and classify pages as born-digital vs scanned.

Usage:
    pdf_inspect.py <input.pdf> [--out inspect.json] [--max-pages N]

Reports, in JSON:
  - page count and page size (from pdfinfo when available, else via pdftotext)
  - producer/creator (from pdfinfo when available)
  - per-page text character count (from pdftotext -f N -l N)
  - a per-page verdict: born-digital | scanned (fewer than ~40 non-space chars)
  - embedded fonts (from pdffonts when available)

Missing tools are reported, not fatal: the script degrades to pdftotext only.
"""
import argparse
import json
import subprocess
import sys

SCAN_THRESHOLD = 40  # non-space chars below this => likely no usable text layer


def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", ""
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:  # pragma: no cover
        return 1, "", str(e)


def which(name):
    from shutil import which as _which
    return _which(name)


def page_count_via_pdfinfo(pdf):
    rc, out, _ = run(["pdfinfo", pdf])
    if rc != 0:
        return None, None, None
    info = {}
    for line in out.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            info[k.strip()] = v.strip()
    try:
        pages = int(info.get("Pages", "0"))
    except ValueError:
        pages = None
    size = info.get("Page size", info.get("Page-size", ""))
    return pages, size, info


def count_pages_via_pdftotext(pdf):
    # probe increasing page numbers until pdftotext returns empty/no such page
    pages = 0
    for n in range(1, 10000):
        rc, out, _ = run(["pdftotext", "-f", str(n), "-l", str(n), "-layout", pdf, "-"])
        if rc != 0 or not out.strip():
            break
        pages = n
    return pages or None


def page_text_chars(pdf, page, timeout=120):
    rc, out, _ = run(["pdftotext", "-f", str(page), "-l", str(page), "-layout", pdf, "-"], timeout=timeout)
    if rc != 0:
        return None
    return sum(1 for ch in out if not ch.isspace())


def fonts_via_pdffonts(pdf):
    rc, out, _ = run(["pdffonts", pdf])
    if rc != 0:
        return None
    return [ln for ln in out.splitlines() if ln.strip() and not ln.startswith("name")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-pages", type=int, default=200)
    args = ap.parse_args()

    tools = {t: bool(which(t)) for t in ["pdftotext", "pdftoppm", "pdfinfo", "pdffonts", "tesseract"]}

    pages, size, info = page_count_via_pdfinfo(args.pdf) if tools.get("pdfinfo") else (None, None, None)
    if pages is None:
        pages = count_pages_via_pdftotext(args.pdf)

    per_page = []
    scanned = []
    limit = pages if pages and pages <= args.max_pages else args.max_pages
    for p in range(1, (limit or 0) + 1):
        chars = page_text_chars(args.pdf, p)
        verdict = "scanned" if (chars is None or chars < SCAN_THRESHOLD) else "born-digital"
        if verdict == "scanned":
            scanned.append(p)
        per_page.append({"page": p, "text_chars": chars, "verdict": verdict})

    result = {
        "path": args.pdf,
        "pages": pages,
        "page_size": size,
        "producer": (info or {}).get("Producer", ""),
        "creator": (info or {}).get("Creator", ""),
        "tools": tools,
        "fonts": fonts_via_pdffonts(args.pdf) if tools.get("pdffonts") else None,
        "scanned_pages": scanned,
        "has_text_layer": bool(per_page) and any(x["verdict"] == "born-digital" for x in per_page),
        "per_page": per_page,
    }

    out = args.out or (args.pdf.rsplit(".", 1)[0] + ".inspect.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nwrote {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
