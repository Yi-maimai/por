# 字段说明

三个文件：**段表**（原文侧事实）→ **kg-input.json**（Agent 抽的实体/关系/查询）→ **paper-kg.json / result.json**（图谱与结果）。

## 1. `segments.json`（`segment.py`）

与同系列 Skill 一致。实体的证据只能引用 `body` / `caption` / `table_header` 类型的段。

## 2. `kg-input.json`（**由 Agent 填写**）

```json
{
  "paper": {"title": "…", "authors": ["…"], "year": "2016", "venue": "CVPR"},
  "entities": [
    {"canonical": "…", "type": "method", "aliases": ["…"],
     "evidence_segment": "s0003", "page": 1, "quote": "…",
     "merge_basis": "合并别名的依据（有 aliases 时必填）",
     "standalone_reason": "孤立节点的理由（不连边时填）"}
  ],
  "relations": [
    {"source": "实体规范名", "relation": "uses", "target": "实体规范名",
     "conditions": "…", "evidence_strength": "direct",
     "evidence_segment": "s0003", "page": 1, "quote": "…"}
  ],
  "queries": [
    {"id": "q1", "text": "问题原文", "result_edges": ["源|关系|目标"],
     "result_nodes": ["实体名"], "note": "查不到时的说明"}
  ]
}
```

| 字段 | 必填 | 规则 |
|-|-|-|
| `canonical` | 是 | 原文出现的写法；与 `aliases` 至少一个须出现在所引 segment 中 |
| `type` | 是 | 见 `references/entity-relation-schema.md` 的 10 类 |
| `aliases` | 否 | 同一对象的不同写法；有则必须写 `merge_basis` |
| `evidence_segment` / `page` | 是 | 段号与页码须一致 |
| `quote` | 否 | 建议填，便于人工复核 |
| `source` / `target` | 是 | 实体规范名（构建时解析成 id） |
| `relation` | 是 | 12 个关系之一 |
| `conditions` | 条件性 | `outperforms` / `causes` / `requires` / `compared_with` / `improves_over` / `contradicts` 必填 |
| `evidence_strength` | 是 | `direct` / `inferred` / `co-mentioned` |
| `quote` | 是 | 必须逐字出现在所引 segment 里，**且同时提到两端** |
| `queries[].result_edges` | 建议 | `源|关系|目标` 或边 id |
| `queries[].note` | 条件性 | 结果为空时必填 |

## 3. `paper-kg.json`

| 字段 | 说明 |
|-|-|
| `paper` | 标题、作者、年份、venue、sha256（锁定版本） |
| `nodes[]` | `id`（`e_` + 规范名哈希）、`type`、`canonical`、`aliases`、`evidence_segment`、`quote`、`page`、`merge_basis`、`standalone_reason` |
| `edges[]` | `id`（`r_` + 源|关系|目标 哈希）、`source`、`target`、`relation`、`conditions`、`evidence_strength`、`evidence_segment`、`quote`、`page` |
| `queries[]` | `id`、`text`、解析后的 `result_edges` / `result_nodes`、`note` |
| `graphml` | 同一张图的 GraphML 文本（供图工具直接读） |
| `resolution_problems[]` | 名字解析失败清单（空表示全部解析成功） |

**id 稳定性**：节点 id 由规范名哈希、边 id 由 `源|关系|目标` 哈希生成。新增论文时只要规范名不变，id 不变——这是增量更新的基础。

## 4. `paper-kg.graphml`

标准 GraphML：`<node>` 带 `entity_type` / `canonical` / `aliases` / `evidence_segment` / `page`；`<edge>` 带 `relation` / `evidence_strength` / `conditions` / `quote`；图默认有向。

检查器会**解析回来**核对：边两端的 id 必须存在，节点数必须与 JSON 一致。

## 5. `result.json`

| 字段 | 说明 |
|-|-|
| `case_id` | 平台案例 id（有 `case.json` 时回填） |
| `status` | `ok` / `partial` / `failed` |
| `nodes` / `edges` / `queries` | 图谱正文 |
| `resolution_problems` | 未解析的引用 |
| `checks` | 完整检查报告 |
| `quality` / `uncertainty` / `changes` | 继承自段表 |
| `artifacts` | json / graphml / nodes_csv / edges_csv / markdown / segments |

## 6. `checks`

| 键 | 含义 | 严重度 |
|-|-|-|
| `entity_not_in_text` | 实体名不在所引原文段 | 硬失败 |
| `entity_type_invalid` | 类型不在词表 | 硬失败 |
| `entity_without_evidence` / `entity_segment_unknown` | 没有证据 / 段号不存在 | 硬失败 |
| `edge_source_unknown` / `edge_target_unknown` | 端点不存在 | 硬失败 |
| `relation_not_in_schema` | 关系不在词表 | 硬失败 |
| `edge_quote_not_verbatim` | 引文不是原文 | 硬失败 |
| `edge_does_not_mention_source/target` | 引文没同时提到两端（共现冒充关系） | 硬失败 |
| `duplicate_entity` / `alias_collision` | 重复节点 / 别名冲突 | 硬失败 |
| `self_loop` | 自环 | 硬失败 |
| `graphml_parse_error` / `graphml_dangling_edge` | 导出不可用 | 硬失败 |
| `relationship_condition_missing`（`relation_condition_missing`） | 需要条件的关系没写条件 | 提示 |
| `edge_without_quote` | 边没有引文 | 提示 |
| `orphan_nodes` | 孤立节点且无理由 | 提示 |
| `merge_without_basis` | 合并别名没写依据 | 提示 |
| `too_few_queries` | 查询少于 3 个 | 提示 |
| `query_result_unknown` | 查询结果引用了不存在的元素 | 提示 |
| `empty_query_without_explanation` | 空结果没解释 | 提示 |
| `duplicate_edge` | 重复边 | 提示 |
