# 字段说明与失败处置

## 1. `paper.json`（结构化内容，`build_tex.py` 的输入）

| 字段 | 必填 | 说明 |
|-|-|-|
| `documentclass` / `class_options` | 是 | 缺省 `article` |
| `packages` | 否 | 缺省 `amsmath, amssymb, graphicx, booktabs, hyperref, xcolor` |
| `title` / `authors` | 是 | `authors[].name` / `.affiliation` |
| `abstract` | 建议 | 缺则 `template_item_missing` |
| `sections[]` | 是 | `title` / `label` / `content`（可含 `\cite`、`\ref`）/ `figures` / `tables` / `equations` |
| `bibliography[]` | 否 | BibTeX 字段：`key/type/author/title/year/booktitle/journal/...` |
| `all_figures[]` | 否 | 需要占位 PDF 的图（`path` + `caption`） |
| `build` | 否 | `engine` / `version` / `rounds` / `command`；缺省自动生成 |

## 2. `build.json`（复现记录）

```json
{"engine": "pdflatex", "version": "TeX Live 2023", "rounds": 3,
 "command": "pdflatex -interaction=nonstopmode main && bibtex main && ...",
 "packages": ["amsmath", "..."]}
```

四个字段缺一即 `repro_field_missing`；有 `\ref`/`\cite` 而 `rounds < 2` 即 `insufficient_rounds`。

## 3. `checks.json`

| 键 | 含义 | 严重度 |
|-|-|-|
| `unbalanced_braces` | 括号不配对 | 硬失败 |
| `environment_mismatch` | `\begin`/`\end` 不匹配（指出各自的开始行） | 硬失败 |
| `unbalanced_math` | `$` 或 `\[ \]` 不成对 | 硬失败 |
| `undefined_reference` | `\ref` 指向不存在的 `\label` | 硬失败 |
| `duplicate_label` | 同一 label 定义两次 | 硬失败 |
| `undefined_citation` | `\cite` 的键不在 `.bib` | 硬失败 |
| `missing_package` | 用了某宏包的命令但没加载它 | 硬失败 |
| `unescaped_special` | 文本模式下 `& # _` 未转义 | 硬失败 |
| `comment_swallows_text` | `%` 吞掉了半句话 | 硬失败 |
| `missing_figure` | `\includegraphics` 指向的文件不存在 | 硬失败 |
| `template_item_missing` | 缺 `\documentclass`/`\title`/`\author`/`\maketitle`/abstract/`\bibliography` | 硬失败 |
| `repro_missing` / `repro_field_missing` / `repro_unreadable` | 没有或残缺的 `build.json` | 硬失败 |
| `insufficient_rounds` | 交叉引用存在但轮次不足 | 硬失败 |
| `compile_error` | 真编译失败（带 `文件:行号`） | 硬失败 |
| `unused_label` | label 从未被引用 | 提示 |
| `uncited_bib_entry` | bib 条目从未被引用 | 提示 |

## 4. 失败处置

### `comment_swallows_text`
把 `%` 写成 `\%`。**这是最容易漏的一类**：编译不报错，只是半句话没了。报告里会给出被吞掉的字符数与行号。

### `missing_package`
按提示在导言区加载对应宏包。注意加载顺序：`hyperref` 通常放最后。

### `undefined_reference` / `undefined_citation`
要么补 `\label`/`.bib` 条目，要么删掉引用。**不要**为了过检查而删 `\ref`——那只是把问题藏起来。

### `environment_mismatch`
报告会同时给出 `\begin` 与 `\end` 的行号，直接看那一对即可。

### `insufficient_rounds`
把 `build.json` 的 `rounds` 改成 ≥2（有 bibtex/biber 时通常 3）；更好的做法是直接用 `latexmk -pdf`。

### `template_item_missing: documentclass`
说明目录里没有主文件（可能只有片段）。需要给出完整可编译的主文件，而不是一章的内容。

### 没有 TeX 引擎
报告里 `compile.verified=false` 且 `note` 说明。**不要把它读成"能编译"**；把 `--compile off` 写进 CI，或在一台有 TeX 的机器上跑一次 `--compile force`。

### 交付前
```bash
python scripts/selftest.py      # 33 项
```
再按 `SKILL.md` 自查清单过一遍。
