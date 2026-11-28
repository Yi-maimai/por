---
name: paper-tex
description: "把内容组装成**能编译、可编辑、可复现**的 LaTeX 文稿：`main.tex` + 分节文件 + `refs.bib` + 构建记录，并做静态检查（未定义引用、未用标签、缺宏包、未转义特殊字符、`%` 吞行）。当任务涉及 `.tex` 源文件、公式排版、表格浮动体、`\cite`/`\ref`、模板适配、编译报错定位时调用。不用于与 LaTeX 无关的纯文字润色或数据分析。"
---

## 1. 用途与触发条件

把内容组装成**能编译、可编辑、可复现**的 LaTeX 文稿：`main.tex` + 分节文件 + `refs.bib` + 构建记录，并做静态检查（未定义引用、未用标签、缺宏包、未转义特殊字符、`%` 吞行）。当任务涉及 `.tex` 源文件、公式排版、表格浮动体、`\cite`/`\ref`、模板适配、编译报错定位时调用。不用于与 LaTeX 无关的纯文字润色或数据分析。

## 2. 运行环境与路径约定

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、`output_contract`、材料清单与约束 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录，中间产物放这里 |
| `/app/output` | 交付目录：`result.json` + 本技能的主产物 |

路径以运行时实际挂载为准；不存在时回退到当前目录下的同名目录。先 `ls` 确认，再动手。

**铁律：读实际文件，不凭标签臆断。** 底稿的事实、数字、术语以读到的内容为准；不新增材料外的事实，不依据错误的领域标签补造数据。

## 3. 交付物与 result.json 的三条铁律

本技能交付 ``main.tex` + `sections/*.tex` + `refs.bib` + `build.json` + `checks.json`（有引擎时另加编译产物与预览）`，以及：

| 文件 | 内容 |
|---|---|
| `result.json` | 结构化结果：`case_id`、主结果、证据定位、`status`、`uncertainty`、变更记录 |
| `checks.json` | 每条问题的 `文件:行号`、类别、严重度 |
| `build.json` | 引擎、版本、编译轮数与退出码 |
| `preview.png` | 供评审查看的页面预览（无引擎时为源码近似渲染，会明确标注） |

**铁律一：逐字段回填 `case.json` 的 `output_contract`。** 字段名以契约为准，不自造字段；契约里有的字段必须有值，确实拿不到就填 `null` 并在 `uncertainty` 里说明原因。

**铁律二：早落盘、增量补全。** 读完输入立刻写出 `result.json` 骨架（`case_id` + `status:"partial"`），之后每完成一步就更新一次。**任何时刻进程被杀、预算耗尽，`/app/output` 里都要有一份能读的结果。**

**铁律三：状态如实。** `status` 只能是 `ok` / `partial` / `failed`；`partial` 必须在 `uncertainty` 里写清缺什么、为什么、可人工接管的位置。

## 3bis 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "document": {"title": "string", "documentclass": "article",
               "sections": 0, "bibliography_entries": 0, "figures": 0},
  "compile": {"engine": "latexmk|pdflatex|xelatex|lualatex|tectonic|none",
              "version": "string|null", "rounds": 0, "exit_code": 0,
              "verified": false, "pdf": "main.pdf|null"},
  "issues": [{"kind": "undefined_reference|unused_label|missing_package|unescaped_special|comment_swallows_text|template_item_missing",
              "file": "sections/02.tex", "line": 17,
              "detail": "具体到可定位", "severity": "hard|soft", "fix": "改法"}],
  "verification": {"see": "3ter"},
  "repro": {"build_json": "build.json", "command": "latexmk -pdf main.tex"},
  "preview": {"path": "preview.png", "kind": "compiled-pdf|source-render"},
  "uncertainty": ["未验证/缺引擎/缺宏包"],
  "changes": ["为通过编译做的改动，逐条写"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

**字段级硬规则**

| 字段 | 规则 |
|---|---|
| `issues[].line` | 必须有行号；给不出行号就降级写 `file` 级并注明 |
| `compile.verified` | 只有真跑过引擎且退出码 0 才为 `true` |
| `preview.kind` | 无引擎时必须是 `source-render`，不许冒充编译产物 |
| `verification` | 每条检查项都要有 status |

## 3ter 逐项核验表

| 核验项 | 怎么核 | status |
|---|---|---|
| 编译 | 引擎退出码 | `pass` / `failed` / `not_run` |
| 交叉引用 | `\ref` ↔ `\label` 双向 | `pass` / `undefined` / `unused` |
| 文献 | `\cite` key ↔ `.bib` 条目 | `pass` / `missing_entry` / `uncited` |
| 宏包 | 命令 ↔ 是否加载 | `pass` / `missing` |
| 特殊字符 | 正文 `% & # _` 是否转义 | `pass` / `unescaped` |
| `%` 吞行 | 行尾 `%` 后是否有正文 | `pass` / `swallowed` |
| 预览 | 是否有可查看图像 | `pass` / `source_only` |

## 3quater 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 无 TeX 引擎 | 全引擎探测失败 | 交付源码 + 静态检查 + 源码近似预览，`verified:false` | `partial` |
| 缺宏包 | 编译日志报 `File ... not found` | 换等价最小宏包集（`booktabs`→`\hline`），写进 `changes` | `partial` |
| 编译报错 | 退出码非 0 | 解析 `.log` 定位 `文件:行号`，先交付能编译的部分 | `partial` |
| 材料是 markdown | 后缀判定 | 转成结构化内容，替代规则写进源码注释 | `ok` |
| 模板不适配 | 模板要求与本工程不一致 | 列出缺口，不伪造"已适配" | `partial` |

## 4. 标准流程

### 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output/sections
cat > /app/output/main.tex <<'TEX'
\documentclass{article}
\begin{document}
% TODO: fill sections
\end{document}
TEX
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

### 步骤 1 · 读材料，定结构

读 `/input/task.md`、`/input/case.json` 与材料文件，确定：目标模板（期刊/会议/学位论文/通用）、章节划分、图表数量、参考文献来源。

### 步骤 2 · 组装工程

`main.tex` 放导言区与 `\input{sections/...}`；正文按章节拆到 `sections/*.tex`；文献写 `refs.bib`。每个文件都保持可编辑——不要生成一堆无法追溯的宏。

### 步骤 3 · 静态检查

逐项检查并在 `checks.json` 里给出 `文件:行号`：`\ref` 是否有对应 `\label`、`\label` 是否被引用、`\cite` 的 key 是否在 `.bib` 里、`\toprule` 等命令所需宏包是否加载、正文里的 `% & # _` 是否转义、`%` 是否吞掉了正文。

### 步骤 4 · 编译（有引擎才做）

`latexmk` → `pdflatex` → `xelatex` → `lualatex` → `tectonic`，逐个试。成功则记录轮数、退出码、PDF 路径；失败则解析 `.log` 定位到 `文件:行号` 写进 `checks.json`，`compile_verified: false`。

### 步骤 5 · 交付

补 `build.json`、`preview.png`（有 PDF 就转图；没有引擎就渲染源码近似图并标注"不是编译产物"），回填 `output_contract`。

## 5. 异常与降级（必须继续，不许中止）

| 情况 | 处置 |
|---|---|
| 没有 TeX 引擎 | 源码 + 静态检查 + 近似预览照常交付；`compile_verified: false`，在 `uncertainty` 写明未验证编译 |
| 缺宏包 | 记录缺失宏包名与受影响文件，改成等价的最小宏包集合（如 `booktabs` 缺失时用 `\hline`），并在变更记录里说明 |
| 材料是 `.docx`/`.md` | 先转成结构化内容再组装；转换规则的每条替代写法都写进源码注释 |
| 模板要求无法满足 | 保留现状 + 列出缺口，不要伪造模板已经适配 |

通用原则：

- 缺少某个库或工具 → **在 `uncertainty` 里写明是哪个、影响哪一节**，然后用剩下的手段继续，不要抛异常退出。
- 输入损坏 / 只有图片 / 编码异常 → 记录已尝试的每一种手段，输出能拿到的部分。
- 时间或预算将尽 → 先把已有结果落盘成 `status:"partial"`，再考虑继续。

## 6. 自查清单（交付前逐条过）

- [ ] `main.tex` 能被 `\documentclass` 起始的引擎接受（有引擎时实测）
- [ ] 每条 `\ref` 有 `\label`，每条 `\cite` 有 `.bib` 条目
- [ ] 正文里的 `% & # _` 已转义
- [ ] 生成物全部是可编辑源文件，不是图片
- [ ] `checks.json` 的每条问题都带 `文件:行号`
- [ ] `compile_verified` 是真实值

## 7. 随附脚本（可选加速器，不是必需品）

以本技能目录为根（运行时即 `/skills/weekly-skill`）。**这些脚本是加速手段：能跑就跑，跑不起来就按第 4、5 节用 Agent 自己的能力完成。**没有任何脚本是"不跑就不算交付"的前置条件。

| 路径 | 用途 | 缺失/失败时 |
|---|---|---|
| `scripts/build_tex.py --manuscript` | 一条命令：markdown → 结构 → 工程 → 检查 → 预览 | 跑不起来就按第 4 节手工组装，不影响交付 |
| `scripts/check_tex.py` | 静态检查，输出 `文件:行号` | 可跳过，但要手工过一遍第 3 步的检查项 |
| `scripts/selftest.py` | 33 项自检 | 不影响交付 |

## 8. 诚实性

- 材料不足、互相冲突、需要人工确认的地方，明确标注，不硬编、不假装成功。
- 无法完整交付时，先保存诚实的部分结果（已完成的段落 + 已定位的问题清单），再增量改进。
- 不伪造缺失的软件状态、不编造数据或基准分数。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
