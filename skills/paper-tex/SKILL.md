---
name: paper-tex
description: "用于把已有的 LaTeX 稿件或内容材料修成能编译、可编辑、可交付的稿子：定位并修好编译错误、交叉引用与文献问题、表格与公式排版、模板适配，交付 .tex 工程 + 逐条修改记录 + 可查看预览。当任务涉及 .tex 源文件、编译报错、\\cite/\\ref、书目、期刊/会议模板、或需要把 markdown/docx 内容组装成 LaTeX 时调用。不用于与 LaTeX 无关的纯文字润色或数据分析。"
---

## 1. 用途与触发条件

把一份 **LaTeX 稿件**（可能已经存在、也可能只有内容材料）处理成能编译、可编辑、可交付的稿子。核心价值在**编译闭环**：每条报错定位到 `文件:行号`、给出根因与修法、改完再编译，直到退出码 0 或如实说明卡在哪。

## 2. 先判输入形态（第一步，不许跳过）

先 `ls /input` 看清楚，再走对应路径：

| 输入形态 | 判断依据 | 走哪条路 |
|---|---|---|
| 已存在的 `.tex` 工程 | 有 `.tex` / `.bib` / 模板文件 | **修复模式**（第 3 节） |
| 内容材料（`.md` / `.docx` / 纯文本） | 无可编译的 `.tex` | **生成模式**（第 4 节） |
| 结构化内容 json | `paper.json` 之类 | 生成模式的快捷路径 |

判错形态是本技能最主要的失败原因：**已有 `.tex` 却被当成"从零生成"，会丢掉作者的原有结构**。

## 3. 修复模式（`.tex` 已存在时走这条）

### 步骤 0 · 立刻落盘骨架

```bash
mkdir -p /app/output && cp -r /input/*.tex /app/output/ 2>/dev/null
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

### 步骤 1 · 编译一次，拿到真实报错

```bash
cd /app/output && latexmk -pdf -interaction=nonstopmode main.tex 2>&1 | tail -40
```

没有 `latexmk` 就依次试 `pdflatex` / `xelatex` / `lualatex`；都没有就试 `latex-compiler`。**一次都没编译就改代码，等于猜。**

### 步骤 2 · 解析日志，定位到 文件:行号

从 `.log` 里抓：`! LaTeX Error`、`Undefined control sequence`、`File ... not found`、`Missing $`、`Runaway argument`、`Citation ... undefined`、`Reference ... undefined`。

每条记成：`{文件, 行号, 类别, 根因, 修法}`。

### 步骤 3 · 最小修改

只改出错的那一处，不重排全文。改完立刻再编译，**一次只改一类问题**（宏包 → 编码 → 公式 → 表格 → 引用），避免引入新错。

### 步骤 4 · 静态检查（编译通过也要做）

工作目录里若有本技能的 `scripts/check_tex.py`，跑一遍可拿到 `文件:行号` 级的清单：

```bash
python scripts/check_tex.py --root /app/output
```

覆盖：`\ref` 无 `\label`、`\label` 未被引用、`\cite` 无条目、`\toprule` 缺 `booktabs`、正文 `% & # _` 未转义、`%` 吞掉正文。

### 步骤 5 · 交付

交付修改后的 `.tex` 工程（可编辑）、`result.json`、`checks.json`（逐条问题）、以及编译产物或预览。

## 4. 生成模式（只有内容材料时走这条）

一条命令把材料组装成完整工程：

```bash
python scripts/build_tex.py --manuscript /input/material.md --out /app/output --compile auto
```

转换规则写在 `SKILL.md` 与源码注释里：`##` 标题 → `\section`；`Abstract`/`摘要` → `abstract` 环境；正文 `% & # _` 自动转义（行内公式不转义）；`[key]` → `refs.bib` 占位条目。**每条替代写法都在源码注释里注明**，方便作者复核。

组装完仍要走第 3 节步骤 1–4（编译 → 定位 → 最小修改 → 静态检查）。

## 5. result.json 的三条铁律

| 铁律 | 要求 |
|---|---|
| 契约 | 逐字段回填 `case.json` 的 `output_contract`，键名一个不多一个不少；拿不到填 `null` 并在 `uncertainty` 说明 |
| 早落盘 | 读完输入先写 `status:"partial"` 骨架，每完成一步更新一次 |
| 如实 | `status` 只能 `ok`/`partial`/`failed`；`partial` 要写清缺什么、卡在哪 |

## 6. 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "mode": "repair | generate",
  "document": {"title": "string", "documentclass": "article", "sections": 0,
               "bibliography_entries": 0, "figures": 0},
  "compile": {"engine": "latexmk|pdflatex|xelatex|lualatex|tectonic|latex-compiler|none",
              "version": "string|null", "rounds": 0, "exit_code": 0,
              "verified": false, "pdf": "main.pdf|null"},
  "fixes": [{"file": "sections/02.tex", "line": 17, "kind": "undefined_control_sequence",
             "root_cause": "string", "change": "具体改了什么", "recompiled": true}],
  "issues": [{"file": "main.tex", "line": 31,
              "kind": "undefined_reference|unused_label|missing_package|unescaped_special|comment_swallows_text|template_item_missing",
              "severity": "hard|soft", "fix": "改法"}],
  "verification": {"see": "第 7 节"},
  "repro": {"build_json": "build.json", "command": "latexmk -pdf main.tex"},
  "preview": {"path": "preview.png", "kind": "compiled-pdf|source-render"},
  "uncertainty": ["未验证/缺引擎/缺宏包"],
  "changes": ["对原著做的结构性改动，逐条写"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `fixes[].line` | 必须有行号；给不出就降级为文件级并注明 |
| `fixes[].recompiled` | 改完是否重新编译过，`false` 不许写成"已修复" |
| `compile.verified` | 只有真跑过引擎且退出码 0 才为 `true` |
| `preview.kind` | 无引擎时必须 `source-render`，不许冒充编译产物 |

## 7. 逐项核验表（`verification` 里逐条给 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 编译 | 引擎退出码 | `pass` / `failed` / `not_run` |
| 交叉引用 | `\ref` ↔ `\label` 双向 | `pass` / `undefined` / `unused` |
| 文献 | `\cite` key ↔ `.bib` | `pass` / `missing_entry` / `uncited` |
| 宏包 | 命令 ↔ 是否加载 | `pass` / `missing` |
| 特殊字符 | 正文 `% & # _` | `pass` / `unescaped` |
| `%` 吞行 | 行尾 `%` 后是否有正文 | `pass` / `swallowed` |
| 预览 | 是否有可查看图像 | `pass` / `source_only` |
| 原结构保持 | 章节顺序与标题是否被改动 | `pass` / `changed` |

## 8. 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 无 TeX 引擎 | 全引擎探测失败 | 交付源码 + 静态检查 + 源码近似预览，`verified:false` | `partial` |
| 缺宏包 | 日志 `File ... not found` | 换等价最小宏包集（`booktabs`→`\hline`），写进 `changes` | `partial` |
| 模板为专有类 | `.cls` 缺失 | 用 `article` 兜底并记录缺口，不伪造模板已适配 | `partial` |
| 编译死循环 | 同一错误改 3 次仍复现 | 停手，输出该错误的定位与已试方案 | `partial` |
| 材料与声称不符 | 实际内容与 task.md 描述不一致 | 以实际文件为准，冲突写进 `uncertainty` | `ok` |

## 9. 自查清单（交付前逐条过）

- [ ] 输入形态判断对了（修复 vs 生成）
- [ ] 至少编译过一次；`compile.verified` 与事实一致
- [ ] 每条修改都有 `文件:行号` 与根因
- [ ] `\ref`/`\cite` 双向无误
- [ ] 交付的是可编辑 `.tex`，不是截图
- [ ] `output_contract` 字段齐全

## 10. 随附脚本（可选加速器）

| 路径 | 用途 | 缺失/失败时 |
|---|---|---|
| `scripts/build_tex.py` | 生成模式：材料 → 工程 → 检查 → 预览 | 按第 4 节手工组装 |
| `scripts/check_tex.py` | 静态检查，输出 `文件:行号` | 手工过第 3 节步骤 4 的检查项 |
| `scripts/selftest.py` | 33 项自检 | 不影响交付 |

## 11. 诚实性

- 没编译过就是没编译过，不写"已验证"。
- 改动原稿结构要写明，不许静默重排。
- 材料缺失、冲突、需人工确认处明确标注。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
