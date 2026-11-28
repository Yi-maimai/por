# paper-polish

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**逐句润色，逐句留证；数字、引用、限定强度一个字都不动。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| 整段重写"更顺" | `may indicate` 变 `indicates`，结论被改强 | `hedge_weakened` / `claim_strengthened` 硬失败 |
| 顺手把 `84.2%` 写成 `84.20%`、`[12, 13]` 合成 `[12–13]` | 数据与引用语义变了 | `number_changed` / `citation_changed` |
| 为了自然加 `can't`、`a lot of` | 语域掉到口语 | `register_mismatch` |
| 逐句各改各的术语 | 全篇 `dataset` / `data set` 混用 | `term_variant` / `term_inconsistency` |
| 只给一个"已润色"的结果 | 没人能判断该不该改 | 每条 edit 带原文、改文、类型、理由、风险 |

## 安装

```bash
pip install python-docx      # 仅 .docx 需要；.md/.txt/.tex 用标准库
pip install pymupdf          # 仅 .pdf 需要
```

Python ≥ 3.9，无网络依赖。

## 快速开始

```bash
python scripts/ingest.py --input manuscript.docx --out work
# 写 work/edits.json
python scripts/build_polish.py --units work/units.json --edits work/edits.json --out out
python scripts/selftest.py            # 33 项自检，不需要稿件
```

产出：

| 文件 | 用途 |
|-|-|
| `polished.md` | 改后全文 |
| `edits.md` | 逐条对照表（原文/改文/类型/理由/风险/检查结果） |
| `edits.csv` | 同样的表，便于统计与并排比较 |
| `checks.json` | 逐单元的 lint 前后与命中问题 |
| `result.json` | 平台读的结构化结果 |

## 目录

```
SKILL.md                     技能本体：四条硬规则、检查项、异常处置、自查清单
README.md                    本文件
scripts/
  pol_common.py              分句、lint 规则表、限定词/绝对词/引用/数字提取
  ingest.py                  .md/.txt/.tex/.docx/.pdf → 句子级单元
  check_edits.py             四类校验：改得对 / 说得像 / 没改坏 / 讲得清
  build_polish.py            应用修改、生成对照表与 result.json
  selftest.py                33 项自检（19 个反向用例 + 3 个防误报用例）
references/
  edit-types.md              20 个修改类型（封闭词表）
  output-schema.md           字段全表 + 失败处置手册
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **33/33 通过**。19 个反向用例覆盖：改数、丢引用、改图表编号、限定词消失、结论改强、否定丢失、新增未定义缩写、引入新语法错、改了个寂寞、无罪改写、语域下降、类型超纲、理由太短/太空、重复 edit、未知单元、未声明文体、篇幅暴涨。
- 3 个防误报用例：`et al` 补句点不算改引用、删逗号前空格算真改动、`can't→cannot` 不算丢限定词。
- **真实运行**：一份带 10 处机械问题的英文稿件（含 `a a`、`87.6% ,`、`et al`、`can't`、`very long`、`a lot of`、`We think`）→ 7 条修改 → `lint 10 → 0`、`status=ok`、`coverage=0.78`（两个本来就干净的句子没被动）。
- 过程中检查器误报 3 次（`edit_changes_nothing`、`hedge_weakened: can`、`author_year_changed`），**三处都是改检查器而不是改稿**——误报会让人忽略检查器。

## 没有验证到的部分

- 没有在平台 3 个固定案例上跑过（看不到案例，也不应自造答案）。
- lint 是启发式：`some`/`many` 有时就该用，被标记不等于必须改；反过来没命中也不代表没问题。
- 只覆盖英文改写规则；中文稿只做术语与结构校验。
- 不接受大幅度重写（0.6–1.5 倍之外会被拦），这是刻意限制。
- PDF 只取文本层，不还原版式。

## 设计取舍

1. **`original` 必须逐字**：否则"改了什么"无法核对，整份报告就失去意义。
2. **限定词与绝对词用词表比对**：这是"没改坏"里最难机器判定的一项，词表虽粗，但能挡住绝大多数"顺手改强"。
3. **没有问题的句子不许改**：`gratuitous_edit` 是软提示不是硬失败，因为它偶尔会误判（原文可能有 lint 抓不到的毛病），但要让作者知道。
4. **理由必须可反驳**："better" 不是理由，"lead-in asserts importance instead of showing it" 才是。
5. **脚本不改文本**：改是 Agent 的判断，机器只负责切分、lint、比对与导出。

## 许可

MIT。

## 一步上手（推荐：直接吃原始稿件）

```bash
python scripts/build_polish.py --manuscript /input/manuscript.md --out /app/output
```

这一条命令会自己切句、跑机械检查、写出：

| 文件 | 内容 |
|-|-|
| `units.json` | 句子级单元 + 每句的机械问题（空转铺垫、`进行了…研究`、模糊限定、绝对化、`被…所`、半角逗号…） |
| `edits.template.json` | **待填的修改表**（每条含 `unit_id` / `before` / `type` / `reason`，`after` 留空） |
| `result.json` | `status: partial` + 检查报告，明确写着"尚未改写任何句子" |

Agent 只需把 `edits.template.json` 里的 `after` 填好，再跑 `--edits`：

```bash
python scripts/build_polish.py --manuscript /input/manuscript.md --edits work/edits.json --out /app/output
```

**为什么这样设计**：执行预算只有 64 次请求 / 900 秒。旧流程要求 Agent 先手写一个符合 schema 的 `units.json`，一步写错就全盘没有产出。现在第一步一定能出结果，后续改写是增量改进。
