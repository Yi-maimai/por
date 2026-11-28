---
name: paper-kg
description: Build a small, checkable knowledge graph out of one paper. Use when an agent must extract entities (methods, datasets, metrics, results, concepts) and the relations between them, and every node and edge has to trace back to a page and a verbatim sentence. It assigns stable ids, enforces a closed entity/relation schema, refuses relations whose evidence does not name both ends, checks alias merging, requires at least three real queries, and exports JSON, CSV and GraphML that is re-parsed to prove it is valid. Not for summarising, not for translation, and not for scanned papers without an OCR text layer.
---


# paper-kg — 节点和边都要能回到那句原文

一句话：**抽实体、连关系、给每个节点和每条边留下页码与逐字引文，然后让机器验证这张图确实连得上、查得到、回得去。**

文献知识图谱最容易变成"看起来像图的东西"：实体是模型凭常识补的概念，关系是两句话共现就画一条线，别名没处理导致同一对象两个节点，导出个 JSON 却没有一条边能回到原文。这个 Skill 把四件事都变成机器检查。

## 什么时候用

适用：

- 从一篇论文建**小型可核验图谱**（10–50 个节点），用于后续问答、对比、增量更新；
- 需要**关系有证据**：不是"两实体出现在同一段"，而是"这句话同时提到这两个对象"；
- 需要**别名归一**但不想错误合并（同一缩写的两种展开、同名不同物）；
- 需要**能查**：至少要能用图回答几个真问题。

不适用：

- 跨百篇论文的大图谱（本 Skill 单篇设计，只有增量更新的接口约定）；
- 要摘要/翻译/笔记（用同系列其他 Skill）；
- 扫描件（先 OCR）。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 论文 PDF；中间产物 `segments.json`；**由 Agent 填写**的 `kg-input.json`（实体、关系、查询） |
| 输出 | `paper-kg.json`（图谱本体）、`paper-kg.graphml`（可被图工具直接读）、`nodes.csv` / `edges.csv`、`paper-kg.md`、`result.json` |

## 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

## 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "paper": {"title": "string", "source": "string"},
  "nodes": [{"id": "n1", "name": "实体名", "type": "method|material|task|metric|conclusion|person",
             "aliases": ["别名"], "page": 3, "paragraph": "p012"}],
  "edges": [{"id": "e1", "subject": "n1", "predicate": "uses|improves|evaluates_on|reports",
             "object": "n2", "evidence_sentence": "逐字原文",
             "page": 4, "paragraph": "p020", "confidence": "high|medium"}],
  "queries": [{"q": "MATCH (m:method) RETURN m.name", "answer": ["..."]}],
  "resolution_problems": [{"ref": "未解析的引用", "reason": "string"}],
  "quality": {"nodes": 0, "edges": 0, "orphan_nodes": 0, "evidence_coverage": 0.0},
  "verification": {"see": "下一节"},
  "uncertainty": ["拿不准的实体归并 / 关系"],
  "changes": ["归并了哪些别名"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `edges[].evidence_sentence` | 必须是逐字原文；空字符串等于无据，不许提交 |
| `edges[].subject` / `object` | 必须能在同一句证据里找到（脚本会校验） |
| `nodes[].aliases` | 只在确有多种写法时填写 |
| `quality.evidence_coverage` | 有证据的边 / 总边数，`null` 比假值好 |

## 逐项核验表（`verification` 里逐条给 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 端点可解析 | 每条边两端是否都能在节点表里找到 | `pass` / `unresolved` |
| 证据同句 | 主语与宾语是否都出现在证据句 | `pass` / `subject_missing` / `object_missing` |
| 别名自洽 | 同一实体是否被合并成一个 id | `pass` / `split` |
| 无孤立节点 | `orphan_nodes == 0` | `pass` / `isolated` |
| 查询可执行 | 示例查询是否能在导出的图上跑通 | `pass` / `not_run` |

## 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 实体名有多种写法 | 大小写/连字符/缩写差异 | 归并到主名，原写法进 `aliases` | `ok` |
| 关系只在图/表里 | 正文未提 | 证据句用题注原文，`confidence: medium` | `partial` |
| 扫描件无文字层 | 字符数≈0 | 走 OCR 通道；失败则列出页码 | `partial` |
| 跨篇对齐 | 多篇材料 | 只做字面归并，不猜语义等价 | `partial` |

## 30 秒上手

```bash
python scripts/segment.py --input paper.pdf --out work
# 写 work/kg-input.json（见下）
python scripts/build_kg.py --input work/kg-input.json --segments work/segments.json --out /app/output
python scripts/selftest.py        # 30 项自检
```

`build_kg.py` 会先把名字解析成 id、导出 GraphML，再**解析回来验证**，最后写 `result.json`。

## 输入怎么写

```json
{
  "paper": {"title": "…", "authors": ["…"], "year": "2016", "venue": "CVPR"},
  "entities": [
    {"canonical": "residual nets", "type": "method",
     "aliases": ["residual networks"],
     "evidence_segment": "s0003", "page": 1,
     "quote": "these residual networks are easier to optimize",
     "merge_basis": "同一段中 nets 与 networks 交替出现，指同一对象"}
  ],
  "relations": [
    {"source": "residual nets", "relation": "uses", "target": "residual learning",
     "evidence_strength": "direct", "evidence_segment": "s0003", "page": 1,
     "quote": "We present a residual learning framework to ease the training of networks"}
  ],
  "queries": [
    {"id": "q1", "text": "哪些方法用到了 residual learning？",
     "result_edges": ["residual nets|uses|residual learning"]},
    {"id": "q4", "text": "1000 层时是否仍优于 plain 网络？", "result_edges": [],
     "note": "原文没有直接对比数值，属于无法确定；不建立边"}
  ]
}
```

关系用**名字**引用实体（`source`/`target`），构建时解析成 id；查询既可以引用边（用 `源|关系|目标` 写法）也可以引用实体名。

## 四条硬规则

1. **实体必须是原文出现过的字面**：`canonical` 或某个 `alias` 必须出现在它引用的 segment 里。凭常识补的"概念"（论文没写）会被判 `entity_not_in_text`。
2. **关系的证据必须同时提到两端**：这是 `连得对` 的核心。引文里只出现一端，说明你看到的是共现而不是关系，判 `edge_does_not_mention_source/target`。
3. **关系类型、方向、条件**：关系必须来自封闭词表（见 `references/entity-relation-schema.md`）；`outperforms` / `causes` / `requires` 这类**必须写 `conditions`**。
4. **至少 3 个查询**，且查询里引用的节点/边必须存在；查不到结果时**必须写 `note` 说明为什么**——"查不到"也是结论。

## 别名与合并

- `aliases` 里的每个写法都会被当作该实体的别名；
- 有 `aliases` 就**必须**写 `merge_basis`（合并依据），否则判 `merge_without_basis`；
- 两个实体共享同一个别名 → `alias_collision`（同缩写两种展开的典型冲突），需要人工拆开或明确指定归属；
- 两个实体 `canonical` 相同 → `duplicate_entity`。

## 检查项（对应四个考核点）

| 考核点 | 机器检查 | 含义 |
|-|-|-|
| **抽得准** | `entity_not_in_text` / `entity_type_invalid` / `entity_without_evidence` / `entity_segment_unknown` / `entity_page_mismatch` / `entity_name_too_short` | 实体不在原文、类型不在词表、没有证据、页码不对 |
| **连得对** | `relation_not_in_schema` / `edge_source_unknown` / `edge_target_unknown` / `edge_quote_not_verbatim` / `edge_does_not_mention_source` / `edge_does_not_mention_target` / `relation_condition_missing` / `self_loop` / `duplicate_edge` | 关系凭感觉、端点不存在、引文不支持、缺条件、自环 |
| **对得齐** | `duplicate_entity` / `alias_collision` / `merge_without_basis` | 重复节点、别名冲突、合并无依据 |
| **查得到** | `too_few_queries` / `query_result_unknown` / `empty_query_without_explanation` / `query_text_missing` | 查询不足三个、结果引用了不存在的元素、空结果没解释 |
| **导出** | `graphml_parse_error` / `graphml_dangling_edge` / `graphml_node_count_mismatch` | 导出的图解析不回来，或边指向不存在的节点 |

另有 `orphan_nodes`：没连任何边、也没写 `standalone_reason` 的节点。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 扫描件/无文本层 | 先 OCR | `uncertainty: 需 OCR` |
| 关系只有共现，找不到同时提到两端的句子 | **不建边**；把这对实体列进 `open_questions` | `status=partial` |
| 同一缩写两种展开 | 拆成两个实体，别名各自归属，`merge_basis` 写清依据 | 冲突项进 `needs_human` |
| 实体在图表里而不在正文 | 引用题注段，并注明"证据为图注，数值需人工核对" | `open_questions` |
| 原文说法与常识冲突 | 以原文为准；冲突写进 `open_questions` | 不要用常识改原文 |
| 新增论文增量更新 | 保留既有 `canonical` 与 id 生成规则（id 由规范名哈希而来），新增/合并/冲突分别记录 | `changes` |
| 关系词表不够用 | 按文档格式扩词表并写清方向与是否需要条件 | `changes` 记录 |

**永远不要**：把没在原文出现的实体画进图、用共现冒充关系、为凑够查询数量编查询、把不同对象合并成同一节点。

## 限制（如实）

- 不生成理解：**读与抽取由 Agent 完成**，脚本负责 schema、id、证据与结构验证。
- 规模：单篇设计；跨论文合并只给了 id 规则（规范名哈希），没有实现增量合并器。
- 实体词表是 10 类、关系词表 12 个；不够用时按文档扩，脚本会拒绝词表外的值。
- 表格只把题注当证据，表体数值需人工核对。
- 扫描件不处理（交给 OCR）。

## 自查清单（交付前）

- [ ] `checks.status` 为 `passed`，或每类失败写进 `uncertainty`
- [ ] 每个实体都能在本段原文里找到它的名字
- [ ] 每条边的引文同时出现两端（这是最容易偷懒的一条）
- [ ] 需要条件的关系都写了 `conditions`
- [ ] 有别名合并的实体都写了 `merge_basis`
- [ ] ≥3 个查询，且至少有一个展示了"查不到"并说明原因
- [ ] `paper-kg.graphml` 能被重新解析（检查器已自动做）
- [ ] 抽 2 个节点和 2 条边，按 `page` 回原文核对
## 扫描件：内置 OCR 通道

segment.py 带一个可选 OCR 步骤（Windows 自带 Windows.Media.Ocr，离线、免安装）：

`ash
python scripts/segment.py --input scan.pdf --out work --ocr auto    # 默认：只处理需要的页
python scripts/segment.py --input scan.pdf --out work --ocr force --ocr-max-pages 20
`

页面有图但几乎无字、或该页文本含坏字形（U+E000–F8FF）、或是整页扫描图时，会被判定需要 OCR。
来自 OCR 的页会在 uncertainty 里列明——**那部分引文是转写，不是 PDF 原文**。
超过 20 页且多数页需要 OCR 时会拒绝部分 OCR，并提示用 --ocr force（约 1–2 秒/页）。

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
