# 字段说明

三个文件：**段表**（原文侧事实）→ **claims.json**（Agent 写的断言）→ **nanopubs.trig / result.json**（机器可读产物）。

## 1. `segments.json`（`segment.py`）

与同系列 Skill 一致：`source` / `sections[]` / `segments[]`（`id, type, page, bbox, section_id, source, glyph_damage`）/ `quality` / `counts` / `uncertainty` / `changes`。

断言的证据只能引用 `type` 为 `body` / `caption` / `table_header` 的段。

## 2. `claims.json`（**由 Agent 填写**）

```json
{
  "paper": {"title": "...", "authors": ["..."], "year": "2016", "venue": "CVPR",
            "doi": "...", "sha256": "（可省略，segment.py 已带出）"},
  "agent": {"name": "paper-nanopub skill", "uri": "...", "generated_at": "…Z"},
  "claims": [
    {"id": "c001",
     "subject": "…", "predicate": "achieves", "object": "…",
     "claim_type": "empirical", "conditions": "…", "confidence": "high",
     "evidence": [{"segment_id": "s0003", "quote": "…", "page": 1}]}
  ]
}
```

| 字段 | 必填 | 规则 |
|-|-|-|
| `id` | 是 | 唯一；重复断言会被构建阶段拒收 |
| `subject` / `object` | 是 | **原文字面**，检查器要求出现在证据段或引文里（忽略大小写与空白） |
| `predicate` | 是 | 必须属于 `references/predicate-vocabulary.md` 的 10 个词 |
| `claim_type` | 是 | `empirical` / `method` / `comparison` / `definition` / `limitation` / `background` |
| `conditions` | 是 | `empirical` / `comparison` 必填；写成立范围，不是备注 |
| `confidence` | 否 | `high` / `medium` / `low`，默认 `high` |
| `evidence[]` | 是 | 每条含 `segment_id` + 逐字 `quote` + `page`；可多条 |

构建阶段的拒绝项（`result.status = failed`）：`missing_subject` / `missing_object` / `unknown_predicate` / `unknown_claim_type` / `missing_evidence` / `empty_quote` / `missing_segment_id` / `duplicate_assertion`。

## 3. `nanopubs.trig`

每条断言一个 nanopublication，四个命名图：`<uri>Head`、`<uri>assertion`、`<uri>provenance`、`<uri>pubinfo`。

| 图 | 关键三元组 |
|-|-|
| Head | `<uri> np:hasAssertion/hasProvenance/hasPublicationInfo` 三个链接 |
| assertion | `<uri>#claim a pcn:Claim`；`pcn:subject / predicate / object / claimType / conditions` |
| provenance | `prov:wasDerivedFrom` 指向证据；证据节点带 `pcn:quote / page / segment`、`prov:wasQuotedFrom` 指论文；论文节点带 `dct:title / pcn:authors / pcn:year / pcn:sourceSha256` |
| pubinfo | `prov:generatedAtTime`、`pav:createdBy`、`pcn:claimId`、`pcn:creator`、`pcn:confidence` |

URI 形如 `https://w3id.org/paper-claim-notes/np/<sha16>`；`<sha16>` 是"主谓宾 + 证据"的 SHA-256 前 16 位。**确定性，但不是 Trusty URI。**

## 4. `result.json`

| 字段 | 说明 |
|-|-|
| `case_id` | 平台案例 id（有 `case.json` 时回填） |
| `status` | `ok` / `partial` / `failed` |
| `paper` | 标题、作者、年份、DOI、sha256 |
| `claims` | Agent 写的断言原文 |
| `nanopubs[]` | 每条断言对应的 URI + 主谓宾 + 条件 + 证据（不含 RDF 细节） |
| `checks` | 完整检查报告（见下） |
| `quality` / `uncertainty` / `changes` | 继承自段表 |
| `artifacts` | `nanopubs.trig` / `nanopubs.json` / `claims.csv` / `nanopubs.md` / `segments.json` |

## 5. `checks`

```json
{"status": "passed", "nanopubs": 7, "issues_by_kind": {}, "needs_human": []}
```

| 键 | 含义 | 严重度 |
|-|-|-|
| `trig_parse_error` | TriG 解析不回来 | 硬失败 |
| `missing_graph` / `head_link_missing` | 四图或 head 链接缺失 | 硬失败 |
| `predicate_not_in_vocabulary` / `predicate_not_single` | 谓词不在词表 / 一条断言多个谓词 | 硬失败 |
| `quote_not_verbatim` / `evidence_segment_unknown` / `evidence_page_mismatch` | 证据不成立 | 硬失败 |
| `evidence_missing` / `subject_missing` / `object_missing` | 断言不完整 | 硬失败 |
| `paper_node_missing` | 来源链断（没有论文节点） | 硬失败 |
| `claim_compound` / `claim_multiple_sentences` / `claim_too_wide` | 断言不够细 | 提示（但通常应改） |
| `conditions_missing` | 实证类断言缺条件 | 提示 |
| `evidence_does_not_cover_subject/object` | 证据没覆盖主宾 | 提示（说明主宾是概括） |
| `pubinfo_field_missing` / `provenance_field_missing` | 元数据缺项 | 提示 |
| `duplicate_assertion` | 重复断言（构建阶段） | 硬失败 |
