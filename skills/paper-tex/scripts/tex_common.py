"""LaTeX source analysis without a TeX installation.

A reviewer needs two things from a LaTeX check: an error located at file:line, and
confidence that the source really compiles. Without an engine the second cannot be
proven, so this module does the first properly and the caller reports honestly what
was and was not verified.

The tokenizer matters more than the checks: comments and verbatim bodies must be
removed before counting braces, or every `% }` comment reports a false error.
"""
from __future__ import annotations

import re
from pathlib import Path

# command -> package that provides it (only the ones that actually break a build)
COMMAND_PACKAGES = {
    "includegraphics": "graphicx", "toprule": "booktabs", "midrule": "booktabs",
    "bottomrule": "booktabs", "cmidrule": "booktabs", "multirow": "multirow",
    "multicolumn": None, "SI": "siunitx", "si": "siunitx", "num": "siunitx",
    "url": "hyperref", "href": "hyperref", "autoref": "hyperref", "textcolor": "xcolor",
    "color": "xcolor", "cellcolor": "colortbl", "mathbb": "amssymb", "bm": "bm",
    "subfloat": "subfig", "subfigure": "subcaption", "algorithmic": "algorithmicx",
    "State": "algorithmicx", "lstinputlisting": "listings", "tikzpicture": "tikz",
    "adjustbox": "adjustbox", "makecell": "makecell", "thead": "makecell",
}
MATH_ENVS = {"equation", "equation*", "align", "align*", "gather", "gather*",
             "eqnarray", "eqnarray*", "multline", "multline*", "split", "cases",
             "matrix", "pmatrix", "bmatrix", "vmatrix", "array"}
VERBATIM_ENVS = {"verbatim", "verbatim*", "lstlisting", "minted", "filecontents"}
REF_COMMANDS = ("ref", "eqref", "autoref", "cref", "Cref", "pageref")
CITE_COMMANDS = ("cite", "citep", "citet", "parencite", "textcite", "autocite",
                 "nocite", "footcite")
TEMPLATE_ITEMS = {
    "documentclass": r"\\documentclass",
    "title": r"\\title\s*\{",
    "author": r"\\author\s*\{",
    "maketitle": r"\\maketitle",
    "abstract": r"\\begin\{abstract\}",
    "bibliography": r"\\(bibliography|printbibliography)\b",
}
SPECIALS = "&%#_"


class Source:
    """One .tex file with comments and verbatim bodies masked but line numbers kept."""

    def __init__(self, path: Path, text: str):
        self.path = Path(path)
        self.raw = text
        self.lines = text.splitlines()
        self.clean_lines = [self._strip_comment(line) for line in self.lines]
        self.clean = "\n".join(self.clean_lines)
        self.code = self._mask_verbatim(self.clean)

    @staticmethod
    def _strip_comment(line: str) -> str:
        out, escaped = [], False
        for char in line:
            if char == "\\" and not escaped:
                escaped = True
                out.append(char)
                continue
            if char == "%" and not escaped:
                break
            escaped = False
            out.append(char)
        return "".join(out)

    def _mask_verbatim(self, text: str) -> str:
        for env in VERBATIM_ENVS:
            text = re.sub(rf"\\begin\{{{re.escape(env)}\}}.*?\\end\{{{re.escape(env)}\}}",
                          lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
        return text

    @property
    def masked_lines(self) -> list[str]:
        """Comment-stripped and verbatim-masked lines, for brace and math counting."""
        return self.code.splitlines()

    def line_of(self, position: int) -> int:
        return self.clean.count("\n", 0, position) + 1

    def find(self, pattern: str, flags: int = 0):
        for match in re.finditer(pattern, self.code, flags):
            yield match, self.line_of(match.start())


def load_sources(root: Path) -> list[Source]:
    files = sorted(p for p in Path(root).rglob("*.tex") if p.is_file())
    return [Source(p, p.read_text(encoding="utf-8", errors="replace")) for p in files]


def load_bib_keys(root: Path) -> dict:
    """key -> (file, line) for every entry in every .bib under the project."""
    keys: dict[str, tuple[str, int]] = {}
    for path in sorted(Path(root).rglob("*.bib")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", text):
            line = text.count("\n", 0, match.start()) + 1
            keys.setdefault(match.group(1), (str(path.name), line))
    return keys


def brace_balance(source: Source) -> list[dict]:
    """Unbalanced braces, reported at the line where the nesting goes wrong."""
    problems = []
    depth = 0
    for index, line in enumerate(source.masked_lines, start=1):
        for char in line:
            if char == "{" and not line.endswith("\\{"):
                depth += 1
            elif char == "}":
                depth -= 1
                if depth < 0:
                    problems.append({"line": index, "detail": "closing brace without opener"})
                    depth = 0
    if depth > 0:
        problems.append({"line": len(source.masked_lines),
                         "detail": f"{depth} unclosed brace(s) at end of file"})
    return problems


def environment_balance(source: Source) -> list[dict]:
    stack: list[tuple[str, int]] = []
    problems = []
    for match, line in source.find(r"\\(begin|end)\s*\{([^}]+)\}"):
        kind, name = match.group(1), match.group(2).strip()
        if kind == "begin":
            stack.append((name, line))
            continue
        if not stack:
            problems.append({"line": line, "detail": f"\\end{{{name}}} without \\begin"})
            continue
        open_name, open_line = stack.pop()
        if open_name != name:
            problems.append({"line": line,
                             "detail": f"\\end{{{name}}} closes \\begin{{{open_name}}} "
                                       f"opened at line {open_line}"})
    for name, line in stack:
        problems.append({"line": line, "detail": f"\\begin{{{name}}} never closed"})
    return problems


def math_balance(source: Source) -> list[dict]:
    """Dollar pairs and \\[ \\] pairs outside math environments."""
    problems = []
    for index, line in enumerate(source.masked_lines, start=1):
        dollars = len(re.findall(r"(?<!\\)\$", line))
        if dollars % 2:
            problems.append({"line": index, "detail": "odd number of $ on this line"})
    opens = len(re.findall(r"\\\[", source.code))
    closes = len(re.findall(r"\\\]", source.code))
    if opens != closes:
        problems.append({"line": len(source.masked_lines),
                         "detail": f"{opens} \\[ but {closes} \\]"})
    return problems


def labels(source: Source) -> dict[str, int]:
    return {match.group(1).strip(): line
            for match, line in source.find(r"\\label\s*\{([^}]+)\}")}



def label_list(source: Source) -> list[tuple[str, int]]:
    """Every label as (key, line); a dict would hide duplicates in one file."""
    return [(match.group(1).strip(), line)
            for match, line in source.find(r"\\label\s*\{([^}]+)\}")]


def refs(source: Source) -> list[tuple[str, int, str]]:
    out = []
    pattern = r"\\(" + "|".join(REF_COMMANDS) + r")\*?\s*\{([^}]+)\}"
    for match, line in source.find(pattern):
        for key in match.group(2).split(","):
            key = key.strip()
            if key:
                out.append((key, line, match.group(1)))
    return out


def cites(source: Source) -> list[tuple[str, int]]:
    out = []
    pattern = r"\\(" + "|".join(CITE_COMMANDS) + r")\*?\s*(?:\[[^\]]*\])*\s*\{([^}]+)\}"
    for match, line in source.find(pattern):
        for key in match.group(2).split(","):
            key = key.strip()
            if key:
                out.append((key, line))
    return out


def used_commands(source: Source) -> dict[str, int]:
    found = {}
    for match, line in source.find(r"\\([A-Za-z]+)"):
        found.setdefault(match.group(1), line)
    return found


def loaded_packages(source: Source) -> set[str]:
    packages = set()
    for match, _ in source.find(r"\\usepackage\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"):
        for name in match.group(1).split(","):
            packages.add(name.strip())
    for match, _ in source.find(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"):
        packages.add("class:" + match.group(1).strip())
    return packages


def includegraphics(source: Source) -> list[tuple[str, int]]:
    out = []
    for match, line in source.find(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"):
        out.append((match.group(1).strip(), line))
    return out
