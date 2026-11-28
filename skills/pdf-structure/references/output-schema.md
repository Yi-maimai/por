# `result.json` 字段说明

所有元素都遵循同一原则：**能定位、能复核、能标明不确定**。

## 顶层

| 字段 | 类型 | 说明 |
|-|-|-|
| `case_id` | string | 平台案例 id；有 `case.json` 时从其 `id`/`case_id` 回填 |
| `status` | `ok` \| `partial` \| `failed` | `partial` 必须伴随 `uncertainty` |
| `document` | object | 文档级信息，见下 |
| `sections` | array | 章节树 |
| `paragraphs` | array | 正文段落 |
| `tables` | array | 表格 |
| `equations` | array | 公式行 |
| `figures` | array | 图与题注 |
| `references` | array | 参考文献条目 |
| `headers_footers` | array | 识别出的页眉页脚（保留，不静默删） |
| `removed_lines` | array | 实际被剔除的行（前 200 条，含页码与 bbox） |
| `checks` | object | 自检报告，见下 |
| `backend_attempts` | array | 每个后端的结果：`used`/`unavailable`/`failed`/`empty` + 原因 |
| `uncertainty` | string[] | 做不了/不确定的事，逐条 |
| `changes` | string[] | 做过的降级动作 |
| `artifacts` | object | `markdown` / `elements` / `pages` 文件名 |
| `output_contract` | object | 当 `case.json` 声明了 `output_contract` 时按字段名回填 |

## `document`

| 字段 | 说明 |
|-|-|
| `path`, `sha256` | 输入文件与其哈希（可复核"解析的是哪一版"） |
| `pages` | 页数 |
| `backend` | 实际使用的后端 |
| `geometry` | 是否有行坐标。`false` 时分栏结论不成立 |
| `page_size` | 首页宽高（点） |
| `title` | `{text, page, bbox, source, confidence}`；来源写明"最大字号"这类依据 |
| `authors` | `[{text, page, bbox, confidence, reason}]` |
| `abstract` | `{text, page, bbox, section_id, confidence}` |
| `body_font_size` | 正文字号估计（标题检测的基线） |
| `columns_detected` | 每页识别出的栏数，如 `[1, 2, 2, 2]` |

## `sections[]`

```json
{"id": "sec3", "title": "2.1 Sample preparation", "canonical": "Sample preparation",
 "role": "section", "number": "2.1", "level": 2, "page": 4, "bbox": [56, 210, 540, 228],
 "para_start": 12, "para_end": 18, "confidence": 0.82,
 "signals": ["numbering:2.1", "size+20%", "short"]}
```

- `level`：编号深度优先；无编号时按字号排名分档。
- `confidence`：多信号打分（常见节名 0.55 / 编号 0.35 / 字号 +0.35 / 短行 +0.15，多行与句末标点扣分）。
- `signals`：**为什么**判成标题，评审可据此复核。

## `paragraphs[]`

```json
{"id": "p0014", "section_id": "sec3", "kind": "body", "page": 4, "pages": [4, 5],
 "bbox": [56, 230, 288, 412], "col": 0, "continues_from_prev": true,
 "text": "We prepared samples in a nitrogen glovebox ..."}
```

- `col`：栏序号；`-1` 表示跨栏。
- `continues_from_prev`：跨栏/跨页续接（上一段没有句末标点）。
- 断词已重接（`informa-` + `tion` → `information`）；中文直接拼接不加空格。

## `tables[]`

```json
{"id": "tab1", "page": 5, "pages": [5, 6], "bbox": [56, 300, 540, 420],
 "rows": 6, "cols": 4, "method": "ruled", "confidence": "high",
 "caption": {"text": "Table 1. Measured values.", "page": 5, "bbox": [...], "label": "table1"},
 "cells": [[{"text": "Sample", "bbox": [...], "rowspan": 1, "colspan": 1, "empty": false}, ...]],
 "markdown": "| Sample | Value |\n|---|---|..."}
```

- `method`：`caption-anchored`（以 "Table N." 表题为锚，区域内的行列重建，最可信）/ `ruled`（双向线框）/ `ruled-rows`（只有横线）/ `aligned`（纯列对齐推断）。
- `confidence`：`high` / `medium` / `low`；`low` 表示存在空单元格或列数不齐；`rule_support` 记录该区域内命中的横线数量。
- 跨页续表会合并，`pages` 列出涉及页，`merged_from` 记录被并入的页。
- `rowspan/colspan` 目前恒为 1（已知限制）。

## `equations[]`

```json
{"id": "eq003", "number": "7", "page": 6, "bbox": [98, 402, 500, 418],
 "raw": "E = mc2 (7)", "markdown": "E = mc<sup>2</sup> (7)",
 "scripts": [{"text": "2", "script": "sup", "size": 7.0, "bbox": [...]}],
 "confidence": "high"}
```

- `raw` 逐字保留，`markdown` 是上/下标还原版；两者都留，便于核对。
- `confidence` 降为 `medium` 的条件：字号差异不足以判定上下标。

## `figures[]`

```json
{"id": "fig001", "label": "figure 1", "number": "1", "page": 3,
 "caption": "Figure 1. Voltage grows with thickness.",
 "caption_bbox": [...], "image_bbox": [56, 180, 540, 420]}
```

只做**题注定位**，不解释图像内容。

## `checks`

| 检查 | 内容 | 通过条件 |
|-|-|-|
| `coverage` | `chars_in_pdf_text_layer` / `chars_accounted` / `chars_in_furniture` / `coverage_ratio` | ≥ 0.98 |
| `reading_order` | `violations`：同一栏内 y 倒退的次数 + 例子 | 0 |
| `columns` | `suspected_single_column_pages`：行首 x 分成两簇（沟槽几乎无行跨越）却按单栏读的页 | 空 |
| `furniture_leak` | `leaked[]`：页眉文字出现在正文里 | 空 |
| `tables` | `problems[]`：过小、空行、列不齐、无文字 | 空 |
| `duplicates` | 长段落重复（常见于跨页重叠抽取） | 空 |
| `sections` | 无标题、页码不单调、层级跳级 | 空 |
| `text_health` | `replacement_ratio`（� 占比）、`control_ratio` | < 1% / < 0.5% |
| `geometry` | 是否有坐标 | 有则通过；无则 `pass` 置 `null` 并说明 |
| `equations` | 编号连续性 `sequence_gaps` | 无缺口 |

`status` 的推导：失败项 0 → `passed`；≤2 项失败 → `partial`；更多 → `failed`。
顶层 `result.status` 另加一条：几何缺失即 `partial`（因为分栏结论不成立）。
