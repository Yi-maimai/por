# 异常处置手册

顺序：**先看 `segments.json` 的 `quality` → 再抽实体 → 最后连关系。** 抽不准的实体不要进图，连不上的关系不要画线。

## 0. 开跑先看

```bash
python scripts/segment.py --input paper.pdf --out work
# quality.verdict / counts.by_type / 抽 2 段对回原文
```

`unusable` 就别建图了：实体名会连字面都对不上。

## 1. 实体抽不准

**现象**：`entity_not_in_text`。

**原因**：你把常识里的概念写进了图谱（"attention mechanism" 而原文没这个词），或者实体在别的段。

**处置**：把 `canonical` 换成原文的字面，或改引到真正出现它的段。**不要**为了通过检查去改原文段号。

## 2. 关系只有共现，没有证据句

**现象**：`edge_does_not_mention_source` / `edge_does_not_mention_target`。

**判断**：这是最容易发生的一类"编关系"。两段话里各出现一次不等于有关系。

**处置**（按优先级）：
1. 找到**同时提到两端**的句子 → 用它当证据；
2. 找不到 → **不建边**，把这对实体写进 `open_questions`，注明"原文未在同句中建立关系"；
3. 确实需要弱关系 → `evidence_strength: "co-mentioned"` 并降低使用强度，但仍应避免进图。

## 3. 同一对象的两种写法

**现象**：`duplicate_entity`（规范名相同）或看图时发现两个节点其实是一回事。

**处置**：合成一个实体，其他写法进 `aliases`，写 `merge_basis`（依据哪句原文判断同一）。**缩写要小心**：`aliases` 里的缩写若在别处指别的东西，不要放。

## 4. 同缩写两种展开

**现象**：`alias_collision`。

**处置**：拆成两个实体，各自只保留属于自己的别名；在 `merge_basis` 或 `open_questions` 写明"该缩写在本篇指 A，不指 B"。**错误合并比重复节点更难修**，宁可留两个节点。

## 5. 关系需要条件却没写

**现象**：`relation_condition_missing`（`outperforms` / `causes` / `requires` / `compared_with` / `improves_over` / `contradicts`）。

**处置**：写清在什么数据、什么指标、什么设置下成立。`outperforms` 没有指标就是无效断言。

## 6. 实体在图表里

**现象**：正文找不到该实体名，只在图/表里。

**处置**：引题注段（`type=caption` 或 `table_header`），并在 `open_questions` 注明"证据为图注，数值需人工核对"。**不要**凭图估数造实体。

## 7. 查询查不到

**现象**：某个查询的结果为空。

**处置**：在 `note` 里写清**为什么**——"原文没有该对比"、"该关系未被建立"、"结论依赖图表"——三种原因对应三种不同的后续动作。空查询**必须**有说明，这是题面要求的"无法确定的关系"。

## 8. GraphML 打不开

**现象**：`graphml_parse_error` / `graphml_dangling_edge`。

**处置**：通常是手改了 JSON 却没重新导出。**永远用 `build_kg.py` 重新生成**，不要手写 GraphML。

## 9. 增量更新（加一篇新论文）

1. 新论文单独跑一次，得到自己的 `paper-kg.json`；
2. 与旧图合并时，**保留旧的 id**（id 由规范名哈希，规范名不变则 id 不变）；
3. 三类处置分别记录：**新增**（新节点/新边）、**合并**（同规范名 → 已有节点）、**冲突**（同一对实体在不同论文里关系相反 → 两条边都保留，各带证据，不要删）；
4. 合并后重跑检查器。

## 10. 交付前最后一遍

```bash
python scripts/selftest.py          # 30 项，含 21 个"必须拒收"的反向用例
```

再按 `SKILL.md` 的自查清单逐条过。检查器报的每一类问题，要么修掉，要么写进 `uncertainty`／`needs_human`——不能不提。
