# 字段说明

四个文件构成一条链：**段表 → 骨架 → 笔记 → 结果**。每个环节都能单独复核。

## 1. `segments.json` / `segments.jsonl`（`segment.py`）

| 字段 | 说明 |
|-|-|
| `status` / `quality` | `quality.verdict` 为 `ok` / `degraded` / `unusable`；`unusable` 时不要继续记笔记，先 OCR |
| `source` | `{path, sha256, pages, backend, geometry, body_font_size}` |
| `sections[]` | `{id, title, canonical, role, number, level, page, confidence, signals}` |
| `segments[]` | `{id, type, page, pages, bbox, section, section_id, source, glyph_damage, n_lines}` |
| `counts.by_type` | 各类型数量，用于快速体检 |
| `removed_lines` / `headers_footers` | 被剔除的页眉页脚（保留证据，不静默删） |
| `changes` / `uncertainty` | 做过的降级动作 / 做不了的事 |

段类型：`title` `heading` `abstract_heading` `body` `caption` `table_header` `reference` `formula` `front_matter` `figure_text` `link` `toc_entry`。

## 2. `notes-skeleton.json`（`skeleton.py`）

| 字段 | 说明 |
|-|-|
| `blocks[]` | 每个 block 对应论文一个真实章节 |
| `block.block_id` | `n01` 起，笔记里引用它的单位 |
| `block.section_id` / `heading` | 章节 id 与**原文标题** |
| `block.required_fields` | 该角色必须填的字段 |
| `block.segment_ids` | 这一节可引用的段 |
| `paper_card` | 11 个卡片字段的空白模板 |
| `unanchored_sections` | 解析到但没能锚定的章节（要人工看，不要编） |
| `instructions` | 填写约定（给 Agent 看的三条硬规则） |

## 3. `notes.json`（**由 Agent 填写**）

```json
{
  "paper_card": {"title": "...", "research_question": "...", "data": "...",
                 "method": "...", "conditions": "...", "findings": "...",
                 "limitations": "..."},
  "blocks": [{"block_id": "n02", "section_id": "sec2",
              "heading": "2. Deep Residual Learning",
              "fields": {"data": "...", "method": "...", "conditions": "...",
                         "assumptions": "..."},
              "evidence": [{"segment_id": "s0046", "quote": "Let us consider H(x) ...",
                            "page": 3}]}],
  "claims": [{"id": "c001", "text": "...", "kind": "finding",
              "section_id": "sec2", "confidence": "high",
              "evidence": [{"segment_id": "s0003", "quote": "...", "page": 1}]}],
  "concepts": [{"term": "residual function", "definition": "...",
                "segment_id": "s0047", "kind": "concept"}],
  "limitations": [{"text": "...", "reported_in_paper": true,
                   "evidence": [{"segment_id": "s0217", "quote": "...", "page": 8}]}],
  "open_questions": ["..."]
}
```

规则：

- `heading` 必须与 `section_id` 对应的论文标题一致（不改写、不翻译）。
- `quote` 必须是 `segment_id` 原文的**逐字子串**（空格差异容忍，同义改写不容忍）。
- `page` 必须等于该段的页码。
- `text` 里出现的数字必须能在其证据里找到。
- 论文没写的字段填 `not reported`，并在 `open_questions` 里记一条。

## 4. `result.json`（`render_notes.py`）

| 字段 | 说明 |
|-|-|
| `case_id` | 平台案例 id（有 `case.json` 时回填） |
| `status` | `ok` / `partial` / `failed`，与 `checks.status` 同源 |
| `document` | 原文路径、sha256、页数、后端、是否有坐标 |
| `paper_card` / `blocks` / `claims` / `concepts` / `limitations` / `open_questions` | 笔记正文 |
| `checks` | 完整检查报告（见下） |
| `quality` / `uncertainty` / `changes` | 继承自段表 |
| `artifacts` | `notes.md` / `notes.csv` / `claims.jsonl` / `segments.json` |

## `checks`

```json
{"status": "passed",
 "structure": {"blocks": 13, "paper_body_sections": 13, "coverage": 1.0, "issues": []},
 "fields":    {"issues": []},
 "evidence":  {"issues": []},
 "reuse":     {"issues": []},
 "issues_by_kind": {},
 "needs_human": []}
```

| 键 | 含义 | 严重度 |
|-|-|-|
| `evidence_quote_not_verbatim` | 引文不是该段原文的逐字子串 | 硬失败 |
| `evidence_segment_unknown` / `evidence_missing` | 证据指向不存在的段 / 没有证据 | 硬失败 |
| `claim_number_not_in_evidence` | 论断里的数字在证据里找不到 | 硬失败 |
| `block_without_section` / `heading_not_from_paper` | 笔记挂了不存在的节 / 改写了标题 | 硬失败 |
| `limitation_without_evidence` | 局限没有来源 | 硬失败 |
| `generic_template` | 笔记标题是通用模板而非论文章节 | 硬失败 |
| `sections_not_noted` | 有正文节没被记录 | 提示 |
| `block_field_empty` / `card_field_empty` | 必填字段为空 | 提示 |
| `duplicate_claim_ids` / `duplicate_claims` / `no_concepts` | 编号冲突 / 论断重复 / 没有知识点 | 提示 |
