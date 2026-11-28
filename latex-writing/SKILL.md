---
name: latex-writing
description: 用于 LaTeX 学术文稿的写作、修订、格式适配、交叉引用与参考文献处理，以及可复现编译。当任务涉及 .tex 源文件、数学公式排版、表格与浮动体、\cite/\ref 与 .bib、期刊/会议/学位论文模板适配、编译报错定位与修复，或需要交付可编辑源码及其渲染 PDF/PNG 预览时调用。按"读实际材料→定位问题→最小修改→多轮编译→逐项校对→结构化交付"执行，坚持"编译得通、改得对、交得可用、复现得了"。不用于与 LaTeX 无关的纯文字润色、纯数据分析或纯绘图任务。
---

# LaTeX 写作与编译

把一次 LaTeX 写作/编译任务收敛为"能编译通过、内容正确、可继续编辑"的交付物。任何情况下先读实际文件，不凭文件名或标签臆断内容。

## 0. 先明确要交付什么（最重要）

读 `/input/case.json`（记下 `case_id` 与 `output_contract`）和 `/input/task.md`（目标文体、任务要求、验收点）。**本技能要交付的是一份可编辑源码（.tex + .bib + 模板/图片）+ 编译出的 PDF + 关键页 PNG，以及 `result.json`。**

`result.json` 两条铁律：

1. **逐字段回填 `case.json` 的 `output_contract`**——字段名以契约为准，不要自造；契约里每个字段都要有值。
2. **早落盘、增量补全**：读完输入先写一个 `result.json` 骨架（`case_id` + `status:"partial"`），之后每完成一步就更新它，不要到最后才写。

若契约缺失，用 `assets/result.template.json` 的字段兜底。

## 1. 四条硬标准

- **编译得通**：编译退出码 0、无致命错误、无 undefined reference/citation。
- **改得对**：公式符号与编号、表格数值与列宽、交叉引用与参考文献、版式与模板必填项，既符合原文意图又符合模板要求。
- **交得可用**：交付可继续编辑、可维护的结构化源码，不是 PDF、截图或无法编译的片段。
- **复现得了**：记录模板版本、宏包与字体、编译命令与轮次，他人可复现同一产物。

## 2. 流程

1. **盘点材料**：列出所有 `.tex`/`.bib`/`.cls`/`.sty`/`.bst`/图片；确认主文件（含 `\documentclass` 的那个）；缺什么记下来。
2. **判断任务类型**：编译修复 / 写作续写 / 改稿校对 / 模板迁移 / 引用文献 / 双语结构化。按对应验收点做。
3. **最小修改**：只改必须改的，保留能保留的；每次改一处记一条 `change_log`（文件、位置、改前、改后、原因）；改前备份。
4. **编译验证**：`bash scripts/compile.sh <main.tex> --outdir build`，配合 `python3 scripts/diagnose.py build/build.log` 逐条修错，改一处重编一次，直到退出码 0。
5. **逐项校对 + 保真差分报告**：编译通过后，用 PDF 文本/渲染图对照公式、表格、引用、版式是否与原文意图一致。然后生成保真报告：

   ```bash
   python3 scripts/fidelity_report.py --before /app/work/backup --after /app/work \
     --log /app/work/build/build.log --pdf /app/work/build/main.pdf --out /app/output/fidelity.json
   ```

   核对 `fidelity.json`：`changes`（before/after 逐行改动）、`compile`（错误/警告/undefined）、`checks`（`??`/`[?]`/Overfull 残留）。**每条改动都要在 `evidence` 里写理由 + 来源（编译日志行 / 原文位置）**，不留"看不出为什么改"的条目。
6. **交付**：源码 + PDF + PNG + `fidelity.json` + `result.json` 放进 `/app/output`。

## 3. 编译与报错定位（编译得通）

编译命令模板（`compile.sh` 已封装，也可手动）：

```bash
pdflatex -interaction=nonstopmode -file-line-error main.tex
bibtex main        # 或 biber main（biblatex 用 biber）
pdflatex -interaction=nonstopmode -file-line-error main.tex
pdflatex -interaction=nonstopmode -file-line-error main.tex
```

引擎选择看源文件实际内容（不凭文件名）：

- 见 `\usepackage{fontspec}`、`xeCJK`、`ctex`、`polyglossia`、`unicode-math` 之一 → `xelatex`。
- 见 `\directlua`、`luatex85` → `lualatex`。
- 其余 → `pdflatex`。

读日志的正确姿势：

1. 跑到文件末尾统计错误（`!` 开头行、`file:line:` 行）。
2. 每条错误读三行上下文确定根因，不只看第一条。
3. `undefined reference/citation` 属"多轮未收敛"或"键缺失"，与语法错误分开处理。
4. 常见错误分类与修法见 `references/latex-errors.md`。

**编译到结束、收集全部错误，不要停第一条；改一处、编一次、看诊断，直到退出码 0 且错误数 0。**

## 4. 修改正确性（改得对）

- **公式**：多行用 `align`/`gather`/`split`，不用连排 `$$`；编号交给 `\label`/`\eqref`，不手写；单位用 `\mathrm{}`/`siunitx`，变量斜体，上下标层级不写错；定理用 `amsthm` 的 `\newtheorem`。
- **表格**：宽表用 `tabularx`/`longtable`，别一上来就 `\resizebox`；三线表用 `booktabs`；合并用 `\multicolumn`/`\multirow`；标题按模板放上/下方；数值与来源数据逐一核对。
- **引用文献**：`.bib` 条目字段完整；正文 `\cite` 键与 `.bib` 键完全一致；样式排序交给 `natbib`/`biblatex`；`\ref` 的 `\label` 必须存在且唯一。
- **模板适配**：先读 `.cls`/`.sty` 确认必填宏与 `\documentclass` 选项，再迁移正文与文献，不整段复制原 preamble。

## 5. 交付物（交得可用）

- `.tex` 用清晰分层（主文件 + 子文件 + preamble/`.cls`）；`.bib`、模板 `.cls/.sty`、图片随源码交付。
- 每份附渲染 PDF 与关键页 PNG 预览。
- Office/slide/图任务除可编辑文件外还要有真实渲染的 PDF/PNG。

## 6. 可复现构建（复现得了）

在 `result.json` 与 `build.log` 写明：TeX 发行版与版本、引擎、宏包清单、字体、编译命令与轮次、退出码、环境缺口与替代方案。

## 7. result.json 输出契约

见第 0 节两条铁律。兜底字段（`assets/result.template.json`）：

```json
{
  "case_id": "…", "status": "partial",
  "artifacts": {"main_tex": "…", "bib": "…", "pdf": "…", "png_previews": ["…"], "fidelity": "…"},
  "compile": {"engine": "…", "exit_code": 0, "rounds": "…", "errors": 0, "warnings": 0, "log": "…"},
  "result": {"summary": "…", "deliverables": "…", "verification": "…"},
  "fact_source_map": [{"fact": "…", "source": "…", "change": "kept|modified|added", "status": "confirmed|uncertain"}],
  "change_log": [{"file": "…", "before": "…", "after": "…", "why": "…"}],
  "uncertainty": [], "limitations": []
}
```

`status` 仅当编译通过且校对通过才写 `success`；否则 `partial`/`failed` 并写明局限。

## 8. 交付前自检

- [ ] 编译退出码 0、错误 0、无 undefined、无 `??`/`[?]`
- [ ] 公式/表格/引用/版式与材料一致，无补造数值或事实
- [ ] 交付可编辑源码 + PDF/PNG 预览
- [ ] `result.json` 含 `case_id` 且回填 `output_contract` 全部字段
- [ ] `fact_source_map`/`change_log` 完整可回溯
- [ ] 材料缺失/冲突/未确认项已写入 `uncertainty`/`limitations`

## 9. 诚实性

材料不足、冲突、需人工确认处明确标注，不硬编、不假装成功。无法完整交付时先保存诚实部分结果（能编译的部分 + 已定位错误清单），再增量改进。不伪造缺失的软件状态或数据。

## 10. 随附脚本与资源

以本技能目录为根（运行时即 `/skills/weekly-skill`）：

| 路径 | 用途 |
|---|---|
| `scripts/compile.sh` | 自动选引擎/文献工具，多轮编译，退出码 0=成功 |
| `scripts/diagnose.py` | 解析 `.log`，输出"文件:行号 → 类别 → 根因 → 修法" |
| `scripts/fidelity_report.py` | 生成 before/after 保真差分报告（改动 + 编译 + 未解析标记） |
| `references/latex-errors.md` | 常见 LaTeX 错误分类、定位与修法 |
| `references/template-adaptation.md` | 模板迁移与必填项核对 |
| `assets/result.template.json` | result.json 兜底模板 |

脚本一律从本 `SKILL.md` 所在目录解析相对路径；失败时读输出定位原因，不静默继续。
