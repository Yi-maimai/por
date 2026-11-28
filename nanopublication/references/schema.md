# Nanopublication 字段字典与序列化约定

## 顶层结构

`nanopubs.json` 为 JSON 数组（或 `{"nanopublications": [...]}`），每条记录字段如下：

| 字段 | 必填 | 类型 | 说明 |
|---|---|---|---|
| `id` | 是 | string | 稳定标识符，可回原文 |
| `subject` | 是 | string | 断言主体（明确对象，非代词） |
| `predicate` | 是 | string | 关系类型（受控词表，见 relation-vocab.md） |
| `object` | 是 | string | 断言对象 |
| `conditions` | 否 | string[] | 条件与限定范围（物种/剂量/时间窗/体外等） |
| `assertion` | 否 | string | 整句可读断言（subject-predicate-object 拼合） |
| `evidence` | 是 | object[] | 证据片段列表，见下 |
| `provenance` | 是 | object | 来源元数据，见下 |
| `confidence` | 否 | object | `{level: high|medium|low, basis: ...}` |
| `uncertainty` | 否 | string[] | 不确定/无法判断项 |

## evidence 条目

```json
{"quote": "原文引文", "location": {"page": 3, "section": "Results", "table_or_figure": null}, "type": "direct"}
```

- `quote`：最小充分证据片段（1–2 句）。
- `location`：页码 + 章节 + 图表位置（可空字段但至少要有 page 或 section）。
- `type`：`direct`（直接陈述）| `inferred`（推断）| `missing`（无证据）。

## provenance 条目

```json
{"paper_title": "...", "authors": ["..."], "year": 2024, "doi": "...", "version": "...", "source_file": "paper.pdf", "source_id": "..."}
```

- 只写实际读到的内容；读不到留空并标注，不猜。

## 序列化要求

- 输出必须是合法 JSON，字段名与类型符合本字典。
- 每条记录独立可解析，不依赖人工清洗。
