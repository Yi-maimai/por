#!/usr/bin/env python3
"""Run the parser over a directory of PDFs and report one row per document.

This is the evidence harness: it turns "the skill works" into a table a reviewer
can re-run. Each PDF is parsed in a separate process so one corrupt file cannot
take the run down, and every row records the same checks the single-file path
reports.

Usage:
  python benchmark.py --dir papers --out work/bench [--baseline work/baseline.json]
  python benchmark.py --dir papers --csv bench.csv --md bench.md
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable

COLUMNS = ["file", "status", "pages", "backend", "geometry", "columns",
           "sections", "paragraphs", "tables", "equations", "figures",
           "references", "coverage", "violations", "failed_checks",
           "seconds", "uncertainty"]


def parse_one(pdf: Path, work: Path, backend: str | None) -> dict:
    out = work / pdf.stem
    cmd = [PY, str(HERE / "parse.py"), "--input", str(pdf), "--out", str(out)]
    if backend:
        cmd += ["--backend", backend]
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    elapsed = round(time.time() - t0, 1)
    row = {"file": pdf.name, "status": "error", "seconds": elapsed}
    result_path = out / "result.json"
    if result_path.exists():
        try:
            result = json.loads(result_path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError:
            result = {}
        checks = (result.get("checks") or {}).get("checks") or {}
        doc = result.get("document") or {}
        cols = doc.get("columns_detected") or []
        row.update({
            "status": result.get("status", "?"),
            "pages": doc.get("pages"),
            "backend": doc.get("backend"),
            "geometry": doc.get("geometry"),
            "columns": f"{min(cols)}-{max(cols)}" if cols else "-",
            "sections": len(result.get("sections") or []),
            "paragraphs": len(result.get("paragraphs") or []),
            "tables": len(result.get("tables") or []),
            "equations": len(result.get("equations") or []),
            "figures": len(result.get("figures") or []),
            "references": len(result.get("references") or []),
            "coverage": round((checks.get("coverage") or {}).get("coverage_ratio", 0), 3),
            "violations": (checks.get("reading_order") or {}).get("violations"),
            "failed_checks": ",".join((result.get("checks") or {}).get("failed") or []) or "-",
            "uncertainty": len(result.get("uncertainty") or []),
        })
    else:
        row["error"] = (proc.stderr or proc.stdout or "")[-200:]
    return row


def to_markdown(rows: list[dict]) -> str:
    head = "| " + " | ".join(COLUMNS) + " |"
    sep = "|" + "---|" * len(COLUMNS)
    lines = [head, sep]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")) for c in COLUMNS) + " |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path("bench-out"))
    ap.add_argument("--csv", type=Path, default=None)
    ap.add_argument("--md", type=Path, default=None)
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--baseline", type=Path, default=None,
                    help="previous JSON report to compare against")
    ap.add_argument("--backend", default=None)
    args = ap.parse_args()

    pdfs = sorted(p for p in args.dir.rglob("*.pdf"))
    if not pdfs:
        print(json.dumps({"error": f"no PDFs under {args.dir}"}, ensure_ascii=False))
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for pdf in pdfs:
        row = parse_one(pdf, args.out, args.backend)
        rows.append(row)
        print(f"{row['file'][:42]:<44} {row.get('status','?'):<8} "
              f"cov={row.get('coverage','-'):<6} tab={row.get('tables','-'):<3} "
              f"fail={row.get('failed_checks','-')}", flush=True)

    ok = sum(1 for r in rows if r.get("status") == "ok")
    covs = [r.get("coverage") for r in rows if isinstance(r.get("coverage"), (int, float))]
    summary = {
        "documents": len(rows),
        "ok": ok,
        "partial": sum(1 for r in rows if r.get("status") == "partial"),
        "mean_coverage": round(sum(covs) / len(covs), 4) if covs else None,
        "total_seconds": round(sum(r.get("seconds", 0) for r in rows), 1),
        "rows": rows,
    }

    if args.baseline and args.baseline.exists():
        base = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
        base_rows = {r["file"]: r for r in base.get("rows", [])}
        deltas = []
        for r in rows:
            b = base_rows.get(r["file"])
            if not b:
                deltas.append({"file": r["file"], "change": "new"})
                continue
            d = {k: (b.get(k), r.get(k)) for k in ("status", "tables", "references",
                                                   "sections", "coverage")
                 if b.get(k) != r.get(k)}
            if d:
                deltas.append({"file": r["file"], "changes": d})
        summary["deltas"] = deltas
        for d in deltas:
            print("Δ", json.dumps(d, ensure_ascii=False))
    else:
        deltas = []

    print()
    print(to_markdown(rows))
    print()
    print(f"{ok}/{len(rows)} ok · mean coverage {summary['mean_coverage']} · "
          f"{summary['total_seconds']}s total")

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.csv:
        import csv
        with args.csv.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    if args.md:
        args.md.parent.mkdir(parents=True, exist_ok=True)
        args.md.write_text(to_markdown(rows) + "\n", encoding="utf-8")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
