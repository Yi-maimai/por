# 图谱字段字典与实体/关系类型词表

## 顶层结构

`graph.json`：

```json
{
  "nodes": [ ... ],
  "edges": [ ... ],
  "queries": [ ... ]
}
```

## nodes 条目

| 字段 | 必填 | 类型 | 说明 |
|---|---|---|---|
| `id` | 是 | string | 稳定节点标识 |
| `type` | 是 | string | 实体类型（见下词表） |
| `name` | 是 | string | 规范名 |
| `aliases` | 否 | string[] | 别名/缩写/全称 |
| `sources` | 是 | object[] | `{source_id, paragraph_id, quote}` |
| `reported_by` | 否 | string | 作者自述/他文转述 |

实体类型词表：`researcher`（研究者）、`material`（材料）、`method`（方法）、`task`（任务）、`metric`（指标）、`conclusion`（结论）。

## edges 条目

| 字段 | 必填 | 类型 | 说明 |
|---|---|---|---|
| `id` | 是 | string | 稳定边标识 |
| `source` | 是 | string | 起始节点 id |
| `target` | 是 | string | 目标节点 id |
| `type` | 是 | string | 关系类型（见下词表） |
| `conditions` | 否 | string | 适用条件 |
| `evidence` | 是 | object[] | `{source_id, paragraph_id, quote}` |
| `strength` | 是 | string | `direct` \| `inferred` |

关系类型词表：`uses`（使用）、`compares`（比较）、`outperforms`（优于）、`supports`（支持）、`contradicts`（矛盾）、`applied_to`（应用于）、`measured_by`（由…度量）、`evaluated_on`（在…上评估）、`produces`（产生）、`consists_of`（由…组成）、`derived_from`（源自）、`equivalent_to`（等价于）、`associated_with`（关联）、`improves`（改进）、`reduces`（降低）。

## queries 条目

| 字段 | 必填 | 说明 |
|---|---|---|
| `query` | 是 | 自然语言查询 |
| `result` | 是 | 命中的节点/边列表 |
| `evidence` | 是 | 支撑证据（source_id + paragraph_id + 短引） |

## 证据绑定约定

- 每个实质节点/边用独立 `source_id` + `paragraph_id` + 原文短引定位。
- 位置是 JATS `paragraph_id`，不是 PDF 页码。
- `strength` 区分直接证据（`direct`）与推断（`inferred`）。
