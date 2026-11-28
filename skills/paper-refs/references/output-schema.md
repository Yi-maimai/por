# 字段说明与失败处置

## 1. `refs.json`（`extract_refs.py`）

| 字段 | 说明 |
|-|-|
| `source` | 稿路径、后缀、sha256 |
| `structure` | 参考文献标题所在块、正文段落数、文献块数 |
| `sentences[]` | `{id, text, citations[]}`，id 形如 `b003s002`（第 3 块第 2 句） |
| `in_text[]` | 展平后的每条引用：`{sentence, form, raw, numbers|author, year, start, end}` |
| `entries[]` | 每条文献：`{position, declared_index, raw, type, year, authors, title, venue, volume, issue, pages, doi, url, evidence{}}` |
| `summary` | 引用数、条目数、正文编号集合、著者—年份集合 |

## 2. `checks.json`

```json
{"status": "failed", "style": "vancouver", "entries": 5, "citations": 5,
 "issues_by_kind": {"duplicate_entry": 1, "weak_topical_match": 3},
 "needs_human": [...], "soft": [...], "duplicate_groups": [...]}
```

| 键 | 含义 | 严重度 |
|-|-|-|
| `citation_in_heading` | 引用出现在标题里 | 硬失败 |
| `number_gap` | 正文编号断号（如缺 2） | 硬失败 |
| `number_without_entry` | 引用了超过条目总数的编号 | 硬失败 |
| `duplicate_entry` | 判定为重复的条目（附理由） | 硬失败 |
| `missing_field` | 条目缺该类型必填字段 | 硬失败 |
| `invalid_doi` | DOI 不符合 `10.xxxx/...` | 硬失败 |
| `year_implausible` | 年份不在 1800–2100 | 硬失败 |
| `mixed_citation_style` | 同时用顺序编码与著者—年份 | 硬失败 |
| `citation_in_caption` | 引用出现在图注/表注 | 提示 |
| `citation_only_at_paragraph_end` | 长段落只有末句挂引用 | 提示 |
| `entry_never_cited` | 条目从未被引用 | 提示 |
| `entry_number_mismatch` | 条目的声明编号 ≠ 它在列表中的位置 | 提示 |
| `out_of_order` | 顺序编码制下首次出现顺序不是递增 | 提示 |
| `mixed_superscript_style` | `[n]` 与上标混用 | 提示 |
| `possible_false_merge` | 同作者同年、标题相近但**不合并** | 提示 |
| `weak_topical_match` | 正文句子与被引文献主题词重叠 < 0.12 | 提示 |
| `style_violation` | 渲染结果不符合所选样式规则 | 提示 |

## 3. `result.json`

| 字段 | 说明 |
|-|-|
| `case_id` | 平台案例 id（有 `case.json` 时回填） |
| `status` | `ok` / `partial` / `failed` |
| `style` | 输出样式 |
| `summary` | 引用/条目统计 |
| `entries` / `in_text` | 解析后的文献与正文引用 |
| `merges` | `[{entries: [1,4], reason: "same DOI (...)"}]` |
| `checks` | 完整检查报告 |
| `artifacts` | 列表 / BibTeX / RIS / 引用对照表 |

## 4. `citation_map.csv`

一行一条引用：句子 id、句子原文、引用原文、形式、解析到的条目位置、主题重叠度。**这是"挂得对"的人工复核入口**——按这张表逐行看，就能判断引用是否挂在了真正需要来源的那句话上。

## 5. 失败处置

### `number_gap`
正文缺号。两种可能：删条目时忘了重编号，或手写编号错位。处置：按首次出现顺序重编号，并同步文献表（本 Skill **不自动重编号**，因为这会改动正文文字；它只报告）。

### `entry_never_cited`
条目没被引用。不要直接删——可能是正文里引用写成了著者—年份、或在图表注里。先看 `citation_map.csv` 有没有漏识别。

### `duplicate_entry`
按 `merges[].reason` 判断是否真重复。同 DOI 基本可以直接合并；仅标题相似的要人工确认题名是否其实是"预印本/正式版"关系。

### `possible_false_merge`
**不要合并**。同作者同年的不同论文很常见（会议版与期刊扩展版、同一课题的两篇）。这条是提示"看起来像，但不是"。

### `weak_topical_match`
引用主题与句子内容对不上。可能是引错条目，也可能是句子表述太泛。处置：人工读一遍；若确属引错，改引用而不是改 `checks.json`。

### `missing_field`
条目缺字段。**不要编造**。缺卷期页就留空，在 `uncertainty` 或 `needs_human` 里说明。

### 找不到参考文献表
`structure.reference_heading_block` 为 null。处置：确认标题是否写成 `参考文献`/`References`/`Bibliography`；若是图片或扫描，先 OCR。

### 交付前
```bash
python scripts/selftest.py      # 30 项，含 11 个"必须拒收"与 2 个"不能误报"
```
再按 `SKILL.md` 自查清单过一遍。
