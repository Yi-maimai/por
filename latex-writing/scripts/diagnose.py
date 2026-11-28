#!/usr/bin/env python3
"""diagnose.py — parse a LaTeX build log into a structured, actionable list.

Usage:
    diagnose.py <build.log> [--json] [--json-file OUT]

Output (human): one block per issue, each with a file:line guess, category,
the raw message, and a hint. Exit code 0 always unless the log cannot be read;
errors are reported as data, not as a script failure, because the script's job
is to enumerate them.

The parser understands three common TeX error formats:
  * `-file-line-error` format:      ./main.tex:12: Undefined control sequence.
  * classic error banner:           ! Undefined control sequence.  (followed by `l.12 ...`)
  * package/LaTeX warnings:         LaTeX Warning: Reference ... undefined.
"""
import json
import re
import sys

CATEGORIES = {
    "undefined-control": re.compile(r"(Undefined control sequence)", re.I),
    "undefined-ref": re.compile(r"(Reference .*undefined|Citation .*undefined|There were undefined references)", re.I),
    "missing-file": re.compile(r"(File .*not found|LaTeX Error: File|Package .*not found|! I can't find file)", re.I),
    "math-env": re.compile(r"(Missing \\$ inserted|Missing . inserted|Display math should end with|Extra .*, or forgotten)", re.I),
    "group-brace": re.compile(r"(Missing . inserted|Extra .|Too many .'s|Runaway argument|Paragraph ended before)", re.I),
    "env-mismatch": re.compile(r"(\\begin\{.*\} on input line .* ended by \\end|\\end\{.*\} on input line .* was ended by \\begin|Environment .* undefined|Missing \\end\{)", re.I),
    "option": re.compile(r"(option .*unknown|Unknown option|Package .* Error:.*option)", re.I),
    "command-def": re.compile(r"(already defined|Command .* undefined|Control sequence .* undefined)", re.I),
    "float-table": re.compile(r"(Too many unprocessed floats|Float too large|\\caption outside float|Not in outer par mode|Misplaced \\noalign|Extra alignment tab)", re.I),
    "capacity": re.compile(r"(capacity exceeded|Dimension too large|Number too big)", re.I),
    "encoding-font": re.compile(r"(Unicode character .* not set up|Font .* not found|! Font .*=.* not loadable|The font size command)", re.I),
}

def classify(msg):
    for name, rx in CATEGORIES.items():
        if rx.search(msg):
            return name
    return "other"

def parse(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError as e:
        print(f"diagnose.py: cannot read {path}: {e}", file=sys.stderr)
        return None

    issues = []
    # 1) -file-line-error lines:  ./file.tex:12: message
    fl_pat = re.compile(r"^(?:\./|\.\\|)([^\s:]+):(\d+):\s*(.*)$")
    for i, ln in enumerate(lines):
        m = fl_pat.match(ln.strip())
        if m and not ln.lstrip().startswith("("):
            fname, lno, msg = m.group(1), m.group(2), m.group(3)
            # avoid false positives on '(file.tex' progress lines
            if msg.startswith(("LaTeX Warning", "Package", "Class")):
                continue
            issues.append({"line": int(lno), "file": fname, "category": classify(msg), "kind": "error", "msg": msg.strip()})

    # 2) classic ! banner + following l.NNN context
    bang_pat = re.compile(r"^!\s*(.*)$")
    lctx_pat = re.compile(r"^l\.(\d+)\s*(.*)$")
    for i, ln in enumerate(lines):
        m = bang_pat.match(ln.rstrip("\n"))
        if not m:
            continue
        msg = m.group(1).strip()
        lno = None
        ctx = ""
        for j in range(i + 1, min(i + 4, len(lines))):
            c = lines[j].rstrip("\n")
            cm = lctx_pat.match(c)
            if cm:
                lno = int(cm.group(1))
                ctx = cm.group(2).strip()
                break
        issues.append({"line": lno, "file": "", "category": classify(msg), "kind": "error", "msg": msg + (" | context: " + ctx if ctx else "")})

    # 3) warnings (LaTeX / Package / Class) and overfull/underfull boxes
    warn_pat = re.compile(r"^(LaTeX|Package|Class)\s+(\S+)\s+Warning:\s*(.*)$")
    box_pat = re.compile(r"^(Overfull|Underfull) \\hbox\b.*at lines? (\d+)--(\d+)$")
    for ln in lines:
        s = ln.rstrip("\n")
        w = warn_pat.match(s)
        if w:
            issues.append({"line": None, "file": "", "category": classify(w.group(3)), "kind": "warning", "msg": s.strip()})
            continue
        b = box_pat.match(s)
        if b:
            issues.append({"line": int(b.group(2)), "file": "", "category": "overfull" if b.group(1) == "Overfull" else "underfull", "kind": "warning", "msg": s.strip()})

    # 4) undefined citations / references (counted once from the summary lines)
    undef = re.compile(r"(Citation|Reference)\s+([^ ]+)\s+.*undefined", re.I)
    seen = set()
    for ln in lines:
        m = undef.search(ln)
        if m:
            key = (m.group(1), m.group(2))
            if key in seen:
                continue
            seen.add(key)
            issues.append({"line": None, "file": "", "category": "undefined-ref", "kind": "warning", "msg": ln.strip()})

    return issues

def render(issues):
    errors = [x for x in issues if x["kind"] == "error"]
    warnings = [x for x in issues if x["kind"] == "warning"]
    print(f"diagnose.py: {len(errors)} errors, {len(warnings)} warnings")
    for x in errors:
        loc = f"{x['file']}:{x['line']}" if x.get("file") else (f"line {x['line']}" if x.get("line") else "line ?")
        print(f"[error] {loc} | {x['category']} | {x['msg']}")
    for x in warnings:
        loc = f"{x['file']}:{x['line']}" if x.get("file") else (f"line {x['line']}" if x.get("line") else "line ?")
        print(f"[warning] {loc} | {x['category']} | {x['msg']}")
    if not issues:
        print("diagnose.py: no errors or warnings detected")

def main():
    args = [a for a in sys.argv[1:]]
    if not args:
        print(__doc__)
        sys.exit(0)
    path = args[0]
    issues = parse(path)
    if issues is None:
        sys.exit(2)
    if "--json" in args:
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    elif "--json-file" in args:
        out = args[args.index("--json-file") + 1]
        with open(out, "w", encoding="utf-8") as f:
            json.dump(issues, f, ensure_ascii=False, indent=2)
        print(f"diagnose.py: wrote {out}")
    else:
        render(issues)

if __name__ == "__main__":
    main()
