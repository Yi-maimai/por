# paper2deck

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**把一篇论文变成"讲得清、查得到、改得动"的学术 PPT。**

论文到幻灯片的差别不是排版，是结构重写：论文是连续叙述，幻灯片是页级断言。多数工具在这里失败的方式很一致——把摘要和正文按顺序贴进页面，主线丢了；图号与正文引用错位；数值在搬运中被改写；长句溢出或缩成看不清的字号。`paper2deck` 的顺序相反：**先立主线与证据，再排版**，并且用机器检查守住底线。

## 它和"让模型直接生成 PPT"的区别

| 常见做法 | paper2deck |
|-|-|
| 模型直接吐 pptx，内容无从核对 | 模型只写 `deck-plan.json`（主张+证据指针+讲稿），脚本负责排版 |
| 引用页码靠记忆 | 每条 `quote` 必须**逐字**出现在该页原文，否则拒绝出稿 |
| 数值随手四舍五入 | 页面上的 `数值+单位` 必须能在原文找到，否则拒绝出稿 |
| 备注复读页面文字 | 备注要求"承接/强调/讲法/预判提问"，重合率超 60% 报警 |
| 图抓不到就画个示意图 | 抓不到就留显式占位框"【图待补】Fig. 1 · 原文 p.4" |
| 声称渲染通过 | 真的调 LibreOffice 出 PDF/PNG；调不到就标 `degraded` 并说明原因 |

## 安装

```bash
pip install python-pptx          # 必需
pip install pymupdf              # 强烈建议：PDF 全文 + 图表题注 + 裁图
# 可选：pdfplumber / pypdf / poppler-utils（pdftotext）作为降级后端
# 可选：libreoffice-impress（渲染预览）；pymupdf 或 poppler 的 pdftoppm（PNG）
```

Python ≥ 3.9。无需网络，无需模型 API。

## 快速开始

```bash
# 1) 抽取证据库
python scripts/paper_ingest.py --input paper.pdf --out work/paper.json --figdir work/figures

# 2) 生成方案脚手架，然后按 references/deck-plan-schema.md 填写每页主张
python scripts/run_pipeline.py --case case.json --input-dir . \
    --workdir work --out out --scaffold
$EDITOR work/deck-plan.json

# 3) 校验 → 排版 → 渲染 → result.json
python scripts/run_pipeline.py --case case.json --input-dir . --workdir work --out out

# 自检（自带示例，无需论文）
python scripts/selftest.py
```

有单位模板时加 `--template master.pptx --template-mode layouts`（沿用母版与配色，只写占位符）。

## 目录

```
SKILL.md                      技能本体：何时用、怎么用、异常怎么处置
README.md                     本文件
scripts/
  p2p_common.py               文本归一化与数值抽取（所有校验的唯一口径）
  paper_ingest.py             PDF/文本 → paper.json（页、节、图表题注、裁图）
  validate_plan.py            方案校验：引用逐字、数值可溯、备注不重复、页数上限
  build_deck.py               方案 → pptx（模板模式 / 内置版式 / 文本高度测量）
  render_preview.py           pptx → PDF/PNG + 字体审计（失败照实报）
  run_pipeline.py             端到端编排 + result.json
  selftest.py                 示例自检（21 项断言）
references/
  deck-plan-schema.md         plan 字段全表、阈值、页序模板
  failure-playbook.md         扫描件/公式图/加密 PDF/占位符不足/字体缺失/页数超限
examples/
  example-input/              自造示例论文与案例（非真实研究）
  example-plan.json           示例方案（8 页）
  README.md                   示例说明与示意输出
```

## 已验证到什么程度

`python scripts/selftest.py` 在 Windows + Python 3.12 + python-pptx 1.0.2 上 **21/21 通过**：抽取、校验、8 页排版、pptx 重开、每页备注、结果契约字段齐全。

限制与未覆盖（照实说明）：

- **裁图只在 pymupdf 后端可用**；其它后端留占位框。本机开发环境没有 pymupdf，因此"裁图"路径由代码审查与降级分支保证，未做过真实 PDF 的端到端裁图验证。
- **渲染在无 LibreOffice 的机器上会降级**；开发机的预览是由外部转换器生成的，`render_preview.py` 的 `soffice` 分支未在本机实跑。
- 版式适配是启发式的（按字号测行数），换用陌生模板后**必须看一眼渲染件**。
- 示例论文是自造的，只用于验证链路，不代表真实科研材料上的效果。

## 设计取舍

1. **为什么让 Agent 写 plan 而不是脚本自动切段**：主线判断需要读懂论文，脚本只能做机械校验。把"理解"留给 Agent，把"不许出错"留给脚本，是唯一能同时拿到质量和可核验性的分工。
2. **为什么引用要逐字**：改写的引用无法核对，等于没有证据。要求逐字，才让"这页数据来自 Fig. 3b"变成可执行的断言。
3. **为什么宁可留占位框**：一张编造的示意图会毁掉整份汇报的可信度，一个诚实的空格只会让作者花两分钟补图。
4. **为什么降级也要写进结果**：评审看的是"你说的和做出来的是否一致"。降级并记录，比完美陈述更可信。

## 许可

MIT。

## 对照实验

`ABLATION` 与 `results/ablation.json`：同一篇论文，一路是朴素分块（首行当标题、其余当要点），一路是完整流水线。页数同为 8，但证据映射 0→8、讲稿备注 0→8、渲染预览 0→8。复现：`python scripts/ablation.py`。

## 依赖缺失时的行为（降级说明）

`python-pptx` 是**可选依赖**。没有它时不会在 import 阶段崩掉，而是：

1. `build_deck.py` 返回 `status: partial`，写出 `deck.outline.md`（Markdown 大纲，含每页标题/要点/证据）与 `deck.partial.json`（缺什么、下一步怎么办）；
2. `render_preview.py` 在 deck 文件不存在时**按计划直接出图**，`preview_kind: "plan-rendered (no LibreOffice)"`；
3. `run_pipeline.py` 继续产出证据映射（`evidence_map`）与 `slides`，并把 `status` 标为 `partial`、在 `uncertainty` 里写明"没有生成 .pptx"。

所以缺库时交付的是**大纲 + 证据映射 + 逐页预览图**，而不是"构建失败"。
