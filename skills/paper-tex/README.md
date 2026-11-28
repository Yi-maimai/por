# paper-tex

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**组装可编译的 LaTeX 工程，把每个问题定位到 `文件:行号`；没有引擎就如实说"编译未验证"。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| "编译报错了" | 不给行号，作者要自己二分查找 | 每条问题都带 `file:line` |
| `3.57%` 没转义 | **编译通过，半句话消失** | `comment_swallows_text`，并报告吞掉多少字符 |
| 用了 `\toprule` 忘加载 `booktabs` | 报错指向无关的行 | `missing_package` 直接指出缺哪个包、在哪一行用 |
| 目录里少了 `\ref` 目标 | 输出 `??`，编号错乱 | `undefined_reference` / `duplicate_label` |
| 只编译一遍 | 交叉引用全是问号 | `insufficient_rounds`（有 `\ref`/`\cite` 时要求 ≥2） |
| 没装 TeX 却说"编译通过" | 交付物打不开 | `compile.verified=false` + 明确说明 |

## 安装

Python ≥ 3.9。可选：`pip install pymupdf`（生成占位图 PDF 用）；TeX 引擎可选（有则真编译）。

## 快速开始

```bash
python scripts/build_tex.py --paper work/paper.json --out out
python scripts/check_tex.py --root out --compile auto
python scripts/selftest.py            # 33 项自检
```

产出：

| 文件 | 用途 |
|-|-|
| `main.tex` | 主文件：导言区、标题、摘要、`\input` 各章节 |
| `sections/*.tex` | 一章一文件，可直接继续编辑 |
| `refs.bib` | 由结构化文献生成 |
| `build.json` | 引擎、版本、命令、轮次、宏包清单 |
| `report.md` | 人读报告：问题表 + 文件结构 + 编译状态 |
| `checks.json` | 完整检查报告 |
| `result.json` | 平台读的结构化结果 |

## 目录

```
SKILL.md                     技能本体：查什么、为什么查 %、编译与未验证、限制
README.md                    本文件
scripts/
  tex_common.py              去注释、屏蔽 verbatim、括号/环境/数学/标签/引用/宏包提取
  check_tex.py               静态检查 + （有引擎时）真编译与日志解析
  build_tex.py               结构化内容 → 完整工程 → 调用检查器 → result.json
  selftest.py                33 项自检（13 个拒收 + 3 个防误报）
references/
  output-schema.md           字段全表 + 失败处置手册
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **33/33 通过**。13 个拒收用例各查两件事：问题被识别 + **报告里带位置**。
- 3 个防误报用例：注释里的 `}` 不算括号错、verbatim 里的 `{ } &` 不算、`tabular` 里的 `&` 不算、`$...$` 与 `\[...\]` 里的 `_` 不算。
- **真实运行**：ResNet 结构化内容 → 4 个 `.tex` + `.bib` + `build.json` → 检查 `status=ok`；`compile.verified=false`（本机无引擎），报告里写明原因。
- 过程中检查器抓到一个**真 bug**：示例正文写了 `3.57% top-5`，`%` 把后面半句注释掉了——表现为"两个 label 未使用"。修的是正文（改成 `\%`），并把这类错误做成常驻检查。

## 没有验证到的部分

- **本机没有 TeX 引擎**，所以"编译通过"这件事**没有被验证过**；真编译代码路径（调用引擎、解析日志）只在引擎存在时才执行，本机未跑通。
- 静态检查抓不住宏展开、字体缺失、宏包冲突、页数超限。
- `build_tex.py` 生成的图是占位 PDF，投稿前必须替换。
- 不检查 overfull box、不评价版式。

## 设计取舍

1. **行号是一等公民**：没有位置的报错等于没报。自检里每条拒绝用例都同时断言"识别到了"和"给了位置"。
2. **`%` 吞字单独成条**：它编译通过但丢内容，是最危险的一类，所以列为硬失败。
3. **不假装编译**：`compile.verified` 与 `status` 分开——静态全绿不等于能编译。
4. **工程化而非片段**：交付的是主文件+子文件+bib+build 记录，不是一段粘贴不进去的代码。
5. **占位图要明说**：为了让 `\includegraphics` 能过检查而生成的图，在文档里标注为占位符。

## 许可

MIT。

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
