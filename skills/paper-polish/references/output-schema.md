# 字段说明与失败处置

## 1. `units.json`（`ingest.py`）

| 字段 | 说明 |
|-|-|
| `source` | 文件路径、后缀、sha256（锁定版本） |
| `paragraphs[]` | `{id, kind(prose|heading), page, text}` |
| `units[]` | 句子级单元：`{id, paragraph, index, kind, page, text, lint[], readability{}}` |
| `stats` | 段落数、单元数、prose 单元数、lint 总数与分布、词数 |

单元 id 形如 `p003s002` = 第 3 段第 2 句。**所有修改都按 id 定位**，不按行号。

## 2. `edits.json`（**由 Agent 填写**）

| 字段 | 必填 | 规则 |
|-|-|-|
| `register` | 是 | `journal` / `thesis` / `grant` / `response` / `abstract` |
| `terminology` | 否 | `[{preferred, variants[]}]`，声明后检查器会拦下变体漂移 |
| `edits[].id` | 是 | 必须存在于 `units.json`；同一 id 只能出现一次 |
| `edits[].original` | 是 | 与单元原文逐字一致（只容忍空白差异） |
| `edits[].revised` | 是 | 改后文本，不能与原句完全相同 |
| `edits[].types` | 是 | `references/edit-types.md` 的封闭词表 |
| `edits[].reason` | 是 | ≥ 8 字符，且不能是 `better`/`improved clarity` 这类空话 |
| `edits[].risk` | 是 | `low` / `medium` / `high` |

## 3. `checks.json` / `result.json`

```json
{"status": "passed", "register": "journal", "edits": 7, "coverage": 0.78,
 "lint_before": 10, "lint_after": 0, "lint_fixed": 10,
 "issues_by_kind": {}, "needs_human": [], "verdicts": [...]}
```

`verdicts[]` 逐条给出每个单元改前/改后的 lint 种类、词数变化、命中的问题——这是"这条改得对不对"的直接依据。

| 键 | 含义 | 严重度 |
|-|-|-|
| `number_changed` / `citation_changed` / `crossref_changed` / `author_year_changed` | 数字、引用、图表编号被改动 | 硬失败 |
| `hedge_weakened` / `claim_strengthened` / `negation_lost` | 结论被改强/改弱、否定丢失 | 硬失败 |
| `acronym_undefined` | 引入了未定义的缩写 | 硬失败 |
| `new_lint_introduced` | 改后出现了新的机械问题 | 硬失败 |
| `register_mismatch` | 改后语域下降（缩写、口语、感叹号） | 硬失败 |
| `term_variant` | 使用了未声明偏好写法之外的变体 | 硬失败 |
| `original_not_verbatim` / `edit_without_original` / `edit_without_revision` | 修改记录本身不可核 | 硬失败 |
| `edit_type_missing` / `edit_type_unknown` / `reason_too_short` / `reason_generic` | 修改不可审计 | 硬失败 |
| `duplicate_edit` / `edit_unit_unknown` / `register_unknown` | 记录结构错误 | 硬失败 |
| `issue_not_fixed` | 原问题仍在 | 软提示 |
| `gratuitous_edit` | 原文没问题、也没变短 | 软提示 |
| `length_out_of_range` | 改动幅度超出 0.6–1.5 倍 | 软提示 |
| `edit_changes_nothing` | 改后与原文一致 | 软提示 |
| `risk_missing` | 没标风险等级 | 软提示 |
| `term_inconsistency` | 全篇与本次修改用了不同的连字符/合写形式 | 软提示 |

## 4. 失败处置手册

### 数字/引用被拦
说明你改了不该改的东西。**不要改检查器**，回到原文核对：是不是把 `84.2%` 写成了 `84.20%`（等价但不同字符串）？是不是把 `[12, 13]` 合并成了 `[12–13]`（引用语义变化）？等价改动也要保留原字符串。

### `hedge_weakened`
`may/suggest/appear/likely/approximately` 等被删掉了。两句都可能是好英语，但一句强一句弱——**这是作者的判断，不是润色者的**。要么恢复限定词，要么把改动记进 `needs_human` 交给作者。

### `claim_strengthened`
出现了 `prove/demonstrate/always/never/clearly` 等绝对化表达。同理，不能替作者加强结论。

### `gratuitous_edit`
原文没有机械问题，改完也没变短。这通常说明你在"换个说法"。处置：撤回该条修改；或补上真实的理由（例如原文有指代不清，但 lint 抓不到）。

### `issue_not_fixed`
原文的问题还在。常见于只改了前半句：`It is important to note that ... , and we can't ...` 只删了引导句，缩写还在。

### `register_mismatch`
改后出现了 `can't`/`a lot of`/`!`。检查是不是为了让句子"自然"而降低了语域。

### 术语冲突
`dataset` vs `data set` 这类：先看全篇用哪个，再决定统一方向；不要逐句各改各的。

### 中文稿件
本版 lint 只覆盖英文。中文稿只做：术语统一（`terminology`）、冗余删除、以及结构校验。所有 lint 结果按提示对待，写进 `uncertainty`。

### 交付前
```bash
python scripts/selftest.py      # 33 项，含 19 个"必须拒收"的反向用例
```
再按 `SKILL.md` 自查清单过一遍。任何一条软提示，要么修掉，要么在 `result.json` 的说明里写清为什么保留。
