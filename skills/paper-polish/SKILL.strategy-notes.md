---
name: paper-polish
description: Polish academic prose without changing what it claims. Use when an agent must revise a manuscript sentence by sentence and prove the revision is safe: every edit quotes the original verbatim, names its type and gives a reason, while a checker verifies that numbers, citations, cross-references, hedges, absolutes, negations and acronyms survive, that no new mechanical error was introduced, and that the register did not drop. Handles journal, thesis, grant and response-to-reviewer registers over .md, .txt, .tex, .docx and PDF. Not for translation, not for summarising, and not for rewriting without an audit trail.
---


# paper-polish — 能改，但改不坏

一句话：**逐句改，逐句留证；数字、引用、限定强度动一点都不行。**

润色最危险的不是改错语法，而是**顺手把结论改强**：`may indicate` 变成 `indicates`、`suggests` 变成 `proves`、`[12]` 掉了、`84.2%` 变成 `84%`。这些改动读起来更"顺"，但已经把论文变成了另一篇。这个 Skill 把"没改坏"变成机器可查的四类断言，把"改得对"变成可量化的 lint 前后对比。

## 什么时候用

适用：

- 润色一段/一篇学术文本，且需要**逐条修改记录**（原文、改文、类型、理由）；
- 需要证明**没有改动事实**：数字、引用、图表指向、限定词、否定；
- 需要统一**术语与语域**（同一概念的不同写法、口语化表达、绝对化断言）；
- 需要给审稿人/编辑一份**可核对**的修改说明。

不适用：

- 翻译（用 paper-translate）；
- 从零写作（本 Skill 不生成内容，只改已有句子）；
- 大幅度重写（`length_out_of_range` 会拦下 0.6–1.5 倍之外的改动）。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 稿件：`.md` `.txt` `.tex` `.docx` `.pdf` |
| 中间产物 | `units.json`（句子级单元 + 机械问题清单）、`edits.json`（**由 Agent 填写**） |
| 输出 | `polished.md`、`edits.md`（逐条对照表）、`edits.csv`、`checks.json`、`result.json` |

## 30 秒上手

```bash
python scripts/ingest.py --input manuscript.docx --out work
# 按单元 id 写 work/edits.json（见下）
python scripts/build_polish.py --units work/units.json --edits work/edits.json --out /app/output
python scripts/selftest.py        # 33 项自检
```

## edits.json 怎么写

```json
{
  "register": "journal",
  "terminology": [{"preferred": "residual connection", "variants": ["residual Connection"]}],
  "edits": [
    {"id": "p002s002",
     "original": "It is important to note that the results show a a clear improvement over the baseline [12].",
     "revised": "The results show a clear improvement over the baseline [12].",
     "types": ["redundancy", "grammar"],
     "reason": "The lead-in asserts importance instead of showing it, and the article is duplicated.",
     "risk": "low"}
  ]
}
```

四条硬规则：

1. **`original` 必须与单元原文逐字一致**（只允许空白差异）。不一致 → `original_not_verbatim`。
2. **`types` 必须来自封闭词表**（`references/edit-types.md`），不认识的类型直接拒。
3. **`reason` 要能被别人反驳**："better"、"improved clarity" 这类空话会被判 `reason_generic`。
4. **`risk` 标 low/medium/high**：改动了限定强度或量化表述的，必须标 medium 以上。

## 检查项（对应四个考核点）

| 考核点 | 机器检查 | 含义 |
|-|-|-|
| **改得对** | `new_lint_introduced` / `issue_not_fixed` / `gratuitous_edit` | 原文确有机械问题、改后问题确实消失、且没有引入新问题；没有问题的句子不该被改 |
| **说得像** | `register_mismatch` / `term_variant` / `term_inconsistency` / `register_unknown` | 改后不能出现缩写、口语、感叹号；术语不能漂移 |
| **没改坏** | `number_changed` / `citation_changed` / `crossref_changed` / `author_year_changed` / `hedge_weakened` / `claim_strengthened` / `negation_lost` / `acronym_undefined` / `length_out_of_range` | 数字、引用、图表指向、限定词、绝对化、否定、缩写必须原样 |
| **讲得清** | `original_not_verbatim` / `edit_without_revision` / `edit_type_missing` / `edit_type_unknown` / `reason_too_short` / `reason_generic` / `duplicate_edit` / `edit_unit_unknown` / `edit_changes_nothing` | 每条修改都能被第三方复核 |

`status`：任一硬失败 → `failed`；只有软提示（`issue_not_fixed`、`length_out_of_range`、`gratuitous_edit`、`risk_missing`）→ `partial`；全清 → `passed`。

## 机械问题清单（lint）

`pol_common.LINT_RULES` 是封闭列表，改前改后都用它测：

重复词、标点前空格、标点后缺空格、`et al` 缺句点、`in order to`、`due to the fact that`、`it is important to note that`、名词化（`the X of`）、缩写（`can't`）、口语词（`a lot of`/`very`/`huge`）、感叹号、第一人称主观（`I think`/`we think`）、模糊量词（`some`/`many`）、嵌套括号、连字符不一致。

**这套 lint 是"该不该改"的证据**：一个句子没有命中任何规则、改完也没变短，会被判 `gratuitous_edit`——说明这次改写没有理由。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 原文本身有事实错误 | **不改数字**，标记 `needs_human` | 说明"疑为原文错误，需作者确认" |
| 想把 `may` 改成 `shows` | 不做；这是改强结论 | `hedge_weakened` 会被拒 |
| 句子太长需要拆 | 允许，但 `types` 用 `long_sentence`，且拆分后两段都要保留原意 | 拆分的两段各自是一个 edit |
| 术语不统一 | 按 `terminology` 声明统一；未声明的用 `term_inconsistency` 提示 | 冲突项进 `needs_human` |
| 引用了图表但编号可疑 | 不动编号 | `needs_human` 记录原编号 |
| 非英文稿件 | 本版 lint 规则面向英文；中文润色请只做术语与冗余，且把 lint 视为提示 | `uncertainty` 写明 |
| 扫描件 PDF | 先 OCR（同系列 `pdf-structure` 的 `--ocr`） | `uncertainty: 需 OCR` |

**永远不要**：改数字、删引用、把 hedge 改成绝对、把否定改肯定、给没有问题的句子"换个说法"、写一个别人无法判断对错的理由。

## 限制（如实）

- **改由 Agent 完成**：脚本不生成文本，只切分、lint、校验、导出。
- lint 规则是启发式：命中不等于一定错（`some` 有时就该用），不命中不等于没问题。
- `length_out_of_range` 会拦下大幅度重写——这是刻意的，重写不属于"润色"。
- 中文稿件只做结构校验；英文 lint 规则不适用于中文。
- PDF 只取文本层，不还原版式。

## 自查清单（交付前）

- [ ] `checks.status` 为 `passed`（或每类软提示都写进说明）
- [ ] 每条 edit 的 `original` 与原文逐字一致
- [ ] 每条 edit 有类型、理由、风险等级
- [ ] 没有任何数字/引用/图表编号变化
- [ ] `may`/`suggest`/`approximately` 这类限定词数量没有减少
- [ ] lint 数量下降（`lint_before` → `lint_after` 在 `result.json` 里）
- [ ] 抽 3 条 edit，按 id 回原文核对

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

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

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
