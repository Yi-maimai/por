# 最小调用示例（示意，非正式用例结果）

本示例演示一次"建索引 → 抽实体关系 → 校验 → 导出"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 两篇论文的结构化文本：`corpus-manifest.json`、`material.json`、`primary-material.json`、`secondary-material.json`。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) 建统一段落索引
python3 /skills/weekly-skill/scripts/build_index.py /app/work --out /app/work/paragraphs.json

# 2) （Agent 抽实体、对齐归一、抽关系绑证据、执行查询，产出 /app/work/graph.json）

# 3) 校验图谱结构与证据绑定
python3 /skills/weekly-skill/scripts/validate_graph.py --graph /app/work/graph.json --out /app/work/validate.json
```

## 示意输出

`build_index.py`：

```
paragraphs=86
```

`validate_graph.py`（示意）：

```
summary: nodes=20 edges=25 queries=3  nodes_ok=20 edges_ok=24
```

## 示意 graph.json（片段）

```json
{
  "nodes": [
    {"id": "e1", "type": "method", "name": "BERT", "aliases": ["Bidirectional Encoder Representations from Transformers"],
     "sources": [{"source_id": "primary", "paragraph_id": "S1.p3", "quote": "We use BERT (Bidirectional Encoder Representations from Transformers)..."}]}
  ],
  "edges": [
    {"id": "r1", "source": "e1", "target": "e2", "type": "evaluated_on",
     "evidence": [{"source_id": "primary", "paragraph_id": "S4.p2", "quote": "BERT is evaluated on GLUE."}],
     "strength": "direct"}
  ],
  "queries": [
    {"query": "哪些方法在哪些任务上被评估？", "result": ["r1"], "evidence": [{"source_id": "primary", "paragraph_id": "S4.p2", "quote": "..."}]}
  ]
}
```

## 预期产物

- `paragraphs.json`：统一段落索引。
- `graph.json`：nodes + edges + queries（每个节点/边带 source_id + paragraph_id + 短引）。
- `validate.json`：结构与证据校验报告。
