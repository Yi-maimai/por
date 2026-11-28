# 异常处置手册

顺序：**先看 `segments.json` 的 `quality`，再决定要不要往下拆断言。** 拆不动的段落，最好的产出是"拆不动"这个判断加原因。

## 0. 开跑先看三件事

```bash
python scripts/segment.py --input paper.pdf --out work
# 1) quality.verdict：ok / degraded / unusable
# 2) counts.by_type：body 是否为 0
# 3) 抽 2 段把 page/bbox 对回原文
```

`unusable` 就别拆了：文本层坏了，拆出来的断言会连主语都对不上。

## 1. 扫描件 / 文本层损坏

**现象**：`quality.verdict=unusable`，或 `uncertainty` 提到私有区字形、逐字分块。

**处置**：先 OCR，再对 OCR 文本切段。OCR 错字会进入引文，"逐字"这个承诺必须注明是"OCR 逐字"。

## 2. 段落含多个结论

**现象**：一条断言里出现"并且/以及/同时/and"，或主宾里有句号。

**处置**：拆成多条断言，各自绑定**同一段**的不同引文片段。这是本题的核心工作，不是异常——检查器报 `claim_compound` 就是在提醒你还没拆完。

**禁止**：把两条结论压进 `object`（"higher accuracy and lower complexity"）来凑字段。

## 3. 找不到最小证据

**现象**：`evidence_does_not_cover_subject` / `evidence_does_not_cover_object`。

**判断**：不是检查器太严，而是**你的主宾用了原文没出现的说法**。三种处置：

1. 把主宾改成原文的字面表述（推荐）；
2. 换一个真的包含主宾的段；
3. 若原文确实分散在两段，用两条 evidence（检查器支持多条），但每条都要逐字。

## 4. 证据跨图表

**现象**：结论依赖图里的数值，正文没有。

**处置**：引用**题注段**（caption）作为证据，并在 `open_questions` 写明"数值来自图 N，需人工核对"；不要凭图估数写进 `object`。

## 5. 谓词不够用

**现象**：找不到合适的词，想写"表明/说明/支持"。

**判断**：这三类词通常在说"论文报告了什么"或"这支持了某结论"，前者用 `reports`，后者应退回原文找更具体的因果/结构关系。

**处置**：确实需要新谓词时，按 `references/predicate-vocabulary.md` 的格式新增（方向 + 可判定定义），同时改 `np_vocab.py`，并在 `changes` 记录。

## 6. 断言与证据冲突

**现象**：原文说"下降"，你的断言说"上升"；或数值量级差一个数量级。

**处置**：**不要改断言去凑证据，也不要改证据去凑断言**。回原文，确认是读数错误还是理解错误；无法确认时把这条从 `claims.json` 移出，列进 `needs_human`，并在 `uncertainty` 写明。

## 7. 重复断言

**现象**：`duplicate_assertion`（构建阶段）。

**原因**：nanopub id 由主谓宾+证据哈希而来，两条完全相同的断言会塌成同一个图，损失是无声的。所以构建阶段直接拒绝。

**处置**：合并两条、或把差异写进 `conditions`（同一结论在不同条件下的两次观察，应该合并成一条带条件范围的断言）。

## 8. 论文元数据缺失

**现象**：`paper_node_missing` 或 `provenance_field_missing`。

**处置**：`claims.json` 的 `paper` 里补齐 `title/authors/year`；DOI 没有就留空但不要编。`sha256` 由 `segment.py` 自动带出，用于锁定版本。

## 9. 长文与多篇论文

- 长文：只对任务要求的章节区间拆断言；未覆盖的章节写进 `open_questions`。
- 多篇：每篇单独跑一次，各自产出 `nanopubs.trig`；跨论文的合并/去重属于下游工作，本 Skill 不猜。

## 10. 交付前最后一遍

```bash
python scripts/selftest.py         # 22 项，含 12 个"必须拒收"的反向用例
```

再按 `SKILL.md` 的自查清单逐条过。检查器报的每一类问题，要么修掉，要么写进 `uncertainty`／`needs_human`——不能不提。
