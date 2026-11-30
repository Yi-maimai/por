#!/usr/bin/env python3
"""Prove a package is ready BEFORE spending one of the three shared submissions.

Every failure that cost this round a slot is encoded here as a check:

  * a binary resource inside the skill directory (the resource contract allows
    UTF-8 text only) - this is what likely kept pdf-structure / paper-tex from
    ever being graded;
  * selftest scratch directories left inside the package;
  * a missing or broken SKILL.md (precheck rejected two whole batches for this);
  * a GITHUB_URL.txt that is absent, BOM-prefixed, or points at a dead link;
  * a bundle without a root-level GITHUB_URL.txt, or without outputs/SKILL.md;
  * a stale trace file.

Usage:
  python tools/preflight.py --pkg D:\\DSH\\paper-notes --challenge-id product-arena-06-6d8cf72b
  python tools/preflight.py --all
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(r"D:\DSH")
NODE = r"C:\Users\msy11\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe"
CLI = r"D:\DSH\playground-env\pkg\package\dist\index.js"
TRACE = ROOT / "run" / "trace.jsonl"
TOKEN = ROOT / ".playground" / "token.txt"
TEXT_SUFFIX = {".md", ".py", ".json", ".txt", ".csv", ".yaml", ".yml", ".tex", ".bib",
               ".sh", ".toml", ".cfg", ".ini", ".jsonl", ".trig", ".graphml", ".ris", ".html"}
PACKAGES = {
    "pdf-structure": "product-arena-08-3027d350",
    "paper-translate": "product-arena-01-5a9928c1",
    "paper-notes": "product-arena-06-6d8cf72b",
    "paper-nanopub": "product-arena-09-0e8befd4",
    "paper-kg": "product-arena-10-760d1a0b",
    "paper-polish": "product-arena-02-7051d92d",
    "paper-refs": "product-arena-03-429cc14d",
    "paper-intro": "product-arena-04-4b82ad21",
    "paper-method": "product-arena-05-64faa4a2",
    "paper-tex": "product-arena-07-865de7e4",
}


def check(pkg: Path, checks: list, name: str, ok: bool, detail: str) -> None:
    checks.append({"check": name, "ok": bool(ok), "detail": detail})


def preflight(pkg: Path, challenge_id: str, dry_run: bool = True) -> dict:
    checks: list[dict] = []
    files = [f for f in pkg.rglob("*") if f.is_file()]
    total_kb = sum(f.stat().st_size for f in files) / 1024
    biggest = max((f.stat().st_size for f in files), default=0) / 1024
    binaries = [f for f in files if f.suffix.lower() not in TEXT_SUFFIX
            and "__pycache__" not in f.parts and f.suffix.lower() != ".pyc"]

    check(pkg, checks, "文件数 <= 50", len(files) <= 50, f"{len(files)} 个文件")
    check(pkg, checks, "单文件 <= 500KB", biggest <= 500, f"最大 {biggest:.0f}KB")
    check(pkg, checks, "总量 <= 2MB", total_kb <= 2048, f"{total_kb:.0f}KB")
    check(pkg, checks, "无二进制资源",
          not binaries, ", ".join(f.name for f in binaries[:5]) or "无")

    scratch = [d.name for d in pkg.iterdir() if d.is_dir() and "selftest" in d.name.lower()]
    check(pkg, checks, "无自检临时目录", not scratch, ", ".join(scratch) or "无")

    skill_md = pkg / "SKILL.md"
    front = skill_md.read_text(encoding="utf-8-sig")[:400] if skill_md.exists() else ""
    has_front = bool(re.match(r"^---\s*\nname:\s*\S+\s*\ndescription:\s*\S", front))
    check(pkg, checks, "SKILL.md 与 frontmatter", skill_md.exists() and has_front,
          "有 name/description" if has_front else "缺失或缺字段")

    github = pkg / "GITHUB_URL.txt"
    gtext = github.read_text(encoding="utf-8-sig") if github.exists() else ""
    check(pkg, checks, "GITHUB_URL.txt", bool(gtext.strip()) and not gtext.startswith("\ufeff"),
          gtext.splitlines()[0] if gtext else "缺失")
    if gtext.strip():
        url = gtext.splitlines()[0].strip()
        try:
            import urllib.request

            with urllib.request.urlopen(url, timeout=20) as resp:
                ok = 200 <= resp.status < 400
        except Exception as exc:  # noqa: BLE001 - any failure means a dead link
            ok, url = False, f"{url} ({type(exc).__name__})"
        check(pkg, checks, "GitHub 链接未登录可访问", ok, url)

    selftest = pkg / "scripts" / "selftest.py"
    if selftest.exists():
        proc = subprocess.run([sys.executable, str(selftest)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", cwd=str(pkg))
        tail = [ln for ln in (proc.stdout or "").splitlines() if "checks passed" in ln]
        check(pkg, checks, "自检通过", proc.returncode == 0,
              tail[-1].strip() if tail else (proc.stdout or proc.stderr)[-120:])

    if TRACE.exists():
        import datetime

        age_h = (datetime.datetime.now() - datetime.datetime.fromtimestamp(TRACE.stat().st_mtime))
        check(pkg, checks, "轨迹新鲜 (<12h)", age_h.total_seconds() < 12 * 3600,
              f"{age_h.total_seconds() / 3600:.1f} 小时前")
        env = dict(os.environ)
        env["PLAYGROUND_TOKEN"] = TOKEN.read_text(encoding="utf-8").strip()
        val = subprocess.run([NODE, CLI, "trace", "validate", "--trace", str(TRACE)],
                             capture_output=True, text=True, encoding="utf-8", env=env)
        check(pkg, checks, "轨迹格式有效", '"valid": true' in val.stdout.replace(" ", "")
              or '"valid":true' in val.stdout.replace(" ", ""), (val.stdout or "")[:80])

    if dry_run:
        out = ROOT / "run" / "preflight" / f"{pkg.name}.zip"
        out.parent.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env["PLAYGROUND_TOKEN"] = TOKEN.read_text(encoding="utf-8").strip()
        proc = subprocess.run([sys.executable, str(ROOT / "tools" / "build_arm_bundle.py"),
                               "--challenge-id", challenge_id, "--pkg", str(pkg),
                               "--sample", str(ROOT / "papers" / "resnet-1512.03385.pdf"),
                               "--out", str(out)],
                              capture_output=True, text=True, encoding="utf-8", env=env)
        built = out.exists()
        check(pkg, checks, "dry-run 出包", built, "ok" if built else proc.stderr[-160:])
        if built:
            with zipfile.ZipFile(out) as zf:
                names = zf.namelist()
            check(pkg, checks, "bundle 根级 GITHUB_URL.txt", "GITHUB_URL.txt" in names,
                  "有" if "GITHUB_URL.txt" in names else "缺")
            check(pkg, checks, "outputs/SKILL.md", "outputs/SKILL.md" in names,
                  "有" if "outputs/SKILL.md" in names else "缺")
            skill_files = [n for n in names if n.startswith(f"skills/{pkg.name}/")]
            skill_bins = [n for n in skill_files
                          if Path(n).suffix.lower() not in TEXT_SUFFIX and "__pycache__" not in n]
            check(pkg, checks, "skills/ 下无二进制", not skill_bins,
                  ", ".join(Path(b).name for b in skill_bins[:5]) or f"{len(skill_files)} 个文件")

    passed = sum(1 for c in checks if c["ok"])
    return {"package": pkg.name, "challenge": challenge_id,
            "passed": passed, "total": len(checks),
            "ready": passed == len(checks), "checks": checks}


def show(report: dict) -> None:
    mark = "✅" if report["ready"] else "❌"
    print(f"\n{mark} {report['package']}  ({report['passed']}/{report['total']})")
    for c in report["checks"]:
        if not c["ok"]:
            print(f"   ✗ {c['check']}: {c['detail']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pkg", type=Path)
    ap.add_argument("--challenge-id")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--no-dry-run", action="store_true")
    args = ap.parse_args()

    if args.all:
        reports = [preflight(ROOT / name, cid, dry_run=not args.no_dry_run)
                   for name, cid in PACKAGES.items()]
        for r in reports:
            show(r)
        ready = sum(1 for r in reports if r["ready"])
        print(f"\n就绪: {ready}/{len(reports)} 个包")
        (ROOT / "run" / "preflight-report.json").write_text(
            json.dumps(reports, ensure_ascii=False, indent=1), encoding="utf-8")
        return 0 if ready == len(reports) else 1

    if not args.pkg or not args.challenge_id:
        ap.error("需要 --pkg 与 --challenge-id，或 --all")
    report = preflight(args.pkg, args.challenge_id, dry_run=not args.no_dry_run)
    show(report)
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
