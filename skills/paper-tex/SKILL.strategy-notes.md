---
name: paper-tex
description: Assemble and verify a LaTeX manuscript. Use when an agent must produce a compilable project (main file, sections, bib, figures, build record) and locate LaTeX problems at file:line instead of "there was an error": unbalanced braces, mismatched environments, odd math delimiters, undefined \ref/\cite, duplicate labels, packages that are used but never loaded, unescaped specials, a % that silently comments out a sentence, missing figure files, missing template items, and too few compile rounds. If a TeX engine is installed it really compiles and parses the log; if not, it says so and refuses to claim the document compiles. Not for typesetting design and not for writing the prose.
---


# paper-tex — 报错要报到行，没编译过就说没编译过

一句话：**每个问题都带 `文件:行号`；能不能编译，要么真编译，要么如实说"未验证"。**

LaTeX 最耗时的不是写，是"报错了，但不知道错在哪"。这个 Skill 把静态检查做到 `file:line` 粒度，并且在**没有 TeX 引擎的机器上也不假装编译成功**——这一条比多查几个语法错误更重要。

## 什么时候用

适用：

- 把结构化内容（标题、作者、摘要、章节、图、表、公式、文献）组装成可编译工程；
- 投稿前查 `\ref`/`\cite`/宏包/特殊字符/图文件；
- 需要定位到行号的错误报告；
- 需要一份可复现记录（引擎、版本、命令、轮次）。

不适用：

- 版式设计（它不判断好不好看）；
- 正文写作（用同系列的写作类 Skill）；
- 没有引擎时声称"编译通过"。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | `paper.json`（结构化内容）**或**一个已有 LaTeX 工程目录 |
| 输出 | `main.tex`、`sections/*.tex`、`refs.bib`、`build.json`、`figures/`、`report.md`、`checks.json`、`result.json` |

## 30 秒上手

```bash
python scripts/build_tex.py  --paper work/paper.json --out /app/output
python scripts/check_tex.py  --root /app/output --compile auto
python scripts/selftest.py        # 33 项自检
```

`--compile auto`：有引擎就真编译并解析日志；没有就只做静态检查，并在报告里写明"编译未验证"。

## 查什么（都带 file:line）

| 类别 | 检查 | 为什么值得查 |
|-|-|-|
| 结构 | `unbalanced_braces` / `environment_mismatch` / `unbalanced_math` | 最常见的三类硬错误 |
| 交叉引用 | `undefined_reference` / `duplicate_label` / `unused_label` | 空 `??`、编号错乱 |
| 参考文献 | `undefined_citation` / `uncited_bib_entry` | 缺条目、多余条目 |
| 宏包 | `missing_package` | 用 `\toprule` 却忘了 `booktabs`，报错指向无关行 |
| 特殊字符 | `unescaped_special`（`& # _`） | 文本模式下的硬错误 |
| 静默丢字 | `comment_swallows_text` | **`3.57%` 会把后面半句注释掉**：编译通过，句子没了 |
| 图 | `missing_figure` | 编译到最后才发现图不在 |
| 模板 | `template_item_missing` | 缺 `\maketitle`/abstract 等必填项 |
| 复现 | `repro_missing` / `repro_field_missing` / `insufficient_rounds` | 交叉引用至少两遍编译，缺记录就无法复现 |
| 真编译 | `compile_error` | 引擎存在时解析日志，取 `文件:行号` |

## 为什么专门查 `%`

`Accuracy is 3.57% on the test split` 在 LaTeX 里会变成 `Accuracy is 3.57`——**编译不报错**，但半句话没了。这是最难发现的一类错误，所以本 Skill 把它列成硬失败，并报告"吞掉了多少个字符"。

它的连累效应也很典型：被注释掉的 `\ref{...}` 会让对应 `\label` 变成"未使用"，于是报告里出现 `unused_label`——顺着这条线索能找回真正的原因。

## 编译与未验证

| 情况 | 报告怎么写 |
|-|-|
| 有引擎且编译成功 | `compile.verified = true`，附引擎名 |
| 有引擎但失败 | `compile_error` + `文件:行号` + 日志尾部 |
| **没有引擎** | `compile.verified = false`，`note` 写明"只做了静态检查，编译未验证" |

`status` 不会因为"没编译"而变成 `ok` 之外的假象：静态全绿时是 `passed`（含义是"没查出问题"），`compile.verified` 单独告诉你"能不能编译"这件事**没有证据**。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 没有 TeX 引擎 | 不假装编译；用 `--compile off` 明确关闭 | `compile.note` 说明 |
| 模板类文件缺失 | `\documentclass` 找不到时直接报"这不是可编译的主文件" | `template_item_missing` |
| 图是占位符 | `build_tex.py` 会生成占位 PDF 以保证可编译；**替换前不要投稿** | `build.json.note` 里写 |
| 多文件工程 | `main.tex` 用 `\input` 引子文件，检查器递归读所有 `.tex` | `files` 数量 |
| 中文排版 | 需要 `ctex` 或 `xeCJK`，并且要用 xelatex；本 Skill 不替你选引擎 | 在 `build.json` 里声明 |
| 编译轮次 | 用 `\ref`/`\cite` 就必须 ≥2 轮（含 bibtex/biber） | `insufficient_rounds` |

**永远不要**：把 PDF 或截图当交付物、声称"编译通过"而没跑过引擎、为了让检查通过而删掉 `\ref`。

## 限制（如实）

- **本机没有 TeX 引擎**：静态检查是主力，真编译只在引擎存在时发生。
- 静态检查无法替代编译：它抓不住宏展开、字体缺失、宏包冲突、页数超限这类只有编译器知道的问题。
- `%` 检查是启发式：数字或字母后紧跟 `%` 且后面还有较长文字时才会报，正常注释不会。
- 不判断版式美观、不检查 overfull box。
- `build_tex.py` 生成的图是占位 PDF，**投稿前必须替换**。

## 自查清单（交付前）

- [ ] `checks.status` 为 `passed`，或每类问题都写进说明
- [ ] 没有任何 `undefined_reference` / `undefined_citation`
- [ ] 没有 `comment_swallows_text`
- [ ] 所有用到的宏包都在导言区
- [ ] `build.json` 有引擎、版本、命令、轮次（≥2）
- [ ] 图不是占位符
- [ ] 有引擎时真编译过一次，并把 `compile.verified` 写进报告

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

## 对照实验

`ABLATION` 与 `results/ablation.json`：同一份含 3 个真缺陷的草稿，两臂产出相同的 `.tex`，差别只在有没有跑检查——baseline 报 0 个问题，本 Skill 报 8 个（含全部 3 个注入缺陷，带文件:行号）。复现：`python scripts/ablation.py`。

## 一步上手（推荐：直接吃原始稿件）

```bash
python scripts/build_tex.py --manuscript /input/manuscript.md --out /app/output --compile auto
```

一条命令完成：markdown → 结构化 `paper.json` → 完整 LaTeX 工程（`main.tex`、`sections/*.tex`、`refs.bib`、`build.json`）→ 静态检查 → `preview.png`。

转换规则（都会写进源码注释，方便复核）：

- `##`–`####` 标题 → `section`，并自动编号与 `\label`；
- `Abstract` / `摘要` 标题 → `\begin{abstract}`；**原文没有摘要时，用首段起头并在源码里注明**"来源无摘要标题，首段作摘要，提交前请替换"；
- 正文里的 `%` `&` `#` `_` 会自动转义（行内公式 `$...$` 不转义）；
- 引用样式 `[key]` → `refs.bib` 占位条目。

已经结构化好的内容仍可用 `--paper paper.json` 直接喂。

**为什么这样设计**：执行预算 64 次请求 / 900 秒；旧流程要求 Agent 先手写 `paper.json`，一步写错就没有产物。

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
