# 段表与 `result.json` 字段

两个文件是配套的：`segments.json` 是原文侧的事实，`result.json` 是译文侧的结果，靠 `id` 对齐。

## `segments.json`（`segment.py` 产出）

| 字段 | 说明 |
|-|-|
| `status` | `ok` / `failed`（抽不到文字即 failed） |
| `source` | `{path, sha256, pages, backend, geometry, body_font_size}` |
| `title` / `abstract` | 推断的前置信息，带 `confidence`；**不要**把低置信度当事实引用 |
| `segments[]` | 段表，见下 |
| `sections` / `references` / `tables` / `equations` | 结构与元素明细 |
| `removed_lines` / `headers_footers` | 被剔除的页眉页脚与页码（保留证据，不静默删） |
| `changes` | 做过的降级动作（去重、图内文字剔除、栏归一化等） |
| `uncertainty` | 做不了的事（扫描页、无坐标等） |
| `counts.by_type` | 各类型段数，用来核对"该有的都有" |

### `segments[]`

```json
{"id": "s0005", "seq": 5, "type": "body", "page": 1, "pages": [1],
 "bbox": [72.0, 214.3, 288.4, 402.1], "section": "Abstract",
 "section_role": "abstract", "source": "Deeper neural networks are more difficult…",
 "n_lines": 9, "continues_from_prev": false}
```

| `type` | 是否翻译 | 说明 |
|-|-|-|
| `title` | 是 | 论文标题 |
| `heading` / `abstract_heading` / `references_heading` | 是 | 章节标题 |
| `body` | 是 | 正文段落 |
| `caption` | 是 | 图表题注（编号后须有 `.`/`:` 才算题注，否则是正文提及） |
| `table_header` | 是 | 表头，`source` 用 ` | ` 连接单元格 |
| `front_matter` | 否 | 作者/单位/邮箱/arXiv 戳，首页摘要之前 |
| `figure_text` | 否 | 坐标轴、图例等短文本 |
| `reference` | 否 | 参考文献条目，保留原文 |
| `formula` | 否 | 公式行，`source` 即原文，**逐字复制** |
| `toc_entry` | 否 | 目录条目 |

## `translation.jsonl`（Agent 填写）

```json
{"id": "s0005", "target": "更深的神经网络更难训练……", "notes": "8× 译为“8 倍”", "confidence": "high"}
```

- `id` 必须与段表一致；同一 id 出现两次会被判为文件错误。
- `confidence`：`high` / `medium` / `low`；`low` 的段应同时出现在 `needs_human` 里。
- `notes` 是译法依据，评审据此判断"是否说得清"。

## `result.json`（`render.py` 产出）

| 字段 | 说明 |
|-|-|
| `case_id` | 平台案例 id（有 `case.json` 时回填） |
| `status` | `ok` / `partial` / `failed`，与 `checks.status` 同源 |
| `document` | 原文路径、sha256、页数、后端、是否有坐标、标题 |
| `segments[]` | `{id, seq, type, page, bbox, section, source, target, notes, confidence}` |
| `glossary[]` | 本次使用的术语表快照（`term_en` / `term_zh` / `do_not_translate`） |
| `checks` | 完整检查报告，见下 |
| `counts` | 段数、已译数、按类型分布 |
| `uncertainty` / `changes` | 继承自段表，再加上"若干段待人工确认" |
| `artifacts` | `bilingual.md` / `translation.md` / `bilingual.csv` / `segments.json` |

## `checks`

```json
{"status": "passed",
 "coverage": {"segments": 348, "translated": 348, "missing": [],
              "unknown_ids": [], "coverage_ratio": 1.0, "pass": true},
 "glossary": {"terms_checked": 12, "applications": 57, "problems": [], "pass": true},
 "issues_by_kind": {"latin_run_left": 2, "halfwidth_punctuation": 1},
 "segments_with_issues": {"s0031": {"page": 4, "type": "body", "issues": [...]}},
 "needs_human": [...]}
```

`issues_by_kind` 的常见键：

| 键 | 严重度 | 含义 |
|-|-|-|
| `number_lost` / `unit_lost` / `citation_lost` / `crossref_number_lost` / `negation_lost` | 硬失败 | 事实性丢失，必须回原文修 |
| `glossary_not_applied` | 硬失败 | 术语表未执行 |
| `not_translated` / `empty_translation` | 硬失败 | 漏译 |
| `qualifier_maybe_lost` / `length_ratio` / `latin_run_left` / `halfwidth_punctuation` | 提示 | 可能有问题，需人看 |

`status` 推导：覆盖不全或出现硬失败 → `failed`；只有提示类问题或术语有缺口 → `partial`；全清 → `passed`。
