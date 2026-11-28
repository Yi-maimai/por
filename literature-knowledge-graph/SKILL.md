---
name: literature-knowledge-graph
description: 用于从科研论文构建可查询、可回溯的文献知识图谱。当任务涉及实体识别（研究者/材料/方法/任务/指标/结论）、关系抽取、跨篇实体对齐与别名归一、来源绑定、图谱导出与关系查询、增量更新，或需要把一批论文转成带证据的节点与边时调用。按"读输入→建段落索引→抽实体→对齐归一→抽关系绑证据→图谱查询→增量合并→结构化导出"的流程执行，坚持"抽得准、连得对、对得齐、查得到回得去"四条标准。不用于与知识图谱构建无关的翻译、问答或纯文本分析任务。
---

# 文献知识图谱构建

把一批论文构建成"实体真实、关系有据、对齐正确、可查询可回溯"的知识图谱。任何情况下先读完本条规则再动手，尤其不要凭文件名或领域标签臆断材料内容。

## 1. 四条硬标准（验收依据）

- **抽得准**：实体对应论文里真实出现的科研对象（研究者、材料、方法、任务、指标、结论），不靠模型常识补全概念。
- **连得对**：关系类型、方向与适用条件与原文一致；不把共现、综述转述、推测当成直接证据。
- **对得齐**：别名、缩写、大小写、同名冲突正确处理；不产生重复节点，也不把不同对象错误合并。
- **查得到、回得去**：图谱能回答真实查询；每个节点与每条边都能回到论文的具体位置与原文片段。

## 2. 运行环境与输入约定

固定路径（以运行时实际挂载为准，不存在则回退到 `pwd` 下同名目录）：

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、实体/关系类型范围、`output_contract`、材料清单 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录 |
| `/app/output` | 交付目录：`result.json` + 图谱文件 + 查询结果 + 校验报告 |

**本课题的输入是结构化文本，不是 PDF**。材料通常包含：

- `corpus-manifest.json`：各论文的 DOI、作者、来源哈希、许可证。
- `material.json`：两篇正文段落的汇总索引。
- `primary-material.json`：第一篇论文正文段落。
- `secondary-material.json`：新增的第二篇论文正文段落。
- `secondary-publisher.xml`：供核对公式/上下标（正文内公式已被线性化）。

**铁律（本课题专用）**：

1. 位置用**材料的 `paragraph_id`（JATS 段落 ID）**，不是 PDF 页码；不要自建"第 1 页"冒充原 PDF 页码。
2. 根 DOI/title/authors 属于第一篇，**不得套到第二篇**；每篇用独立 `source_id`。
3. 只存在同篇的多种文件格式（JSON + Markdown + XML）不算跨篇证据；跨篇对齐必须来自两篇论文的实际内容。
4. 相同通用方法/材料术语 ≠ 两篇使用了相同物理样品、模型实例、数据集或实验条件；不得把不同论文的条件、样本、数值结果合成一个结论。
5. 不提供图像像素、补充附件、底层临床/实验数据；不推断其中数值。
6. 未报告与源内冲突明确保留，不补造。

## 2.5 先明确要交付什么（最重要）

本技能要交付的是**图谱文件（nodes + edges + queries，每条带 source_id + paragraph_id + 短引）+ 段落索引 + 校验报告 + `result.json`**。`result.json` 两条铁律：

1. **逐字段回填 `case.json` 的 `output_contract`**——字段名以契约为准，不自造；每个字段都要有值。
2. **早落盘、增量补全**：读完输入先写 `result.json` 骨架（`case_id` + `status:"partial"`），每完成一步更新一次。

## 3. 标准流程（七步）

### 步骤 0 · 读取输入

读 `task.md`（目标主题、实体/关系类型、查询要求、验收标准）与 `case.json`（`case_id`、`output_contract`、材料清单）。矛盾以 `task.md` 为准并写入 `uncertainty`。

### 步骤 1 · 建段落索引

读取 `material.json` / `primary-material.json` / `secondary-material.json`，建立统一的 `{source_id, paragraph_id, text}` 段落索引。每篇论文一个独立 `source_id`（对应 `corpus-manifest.json` 的条目）。用脚本：

```bash
python3 scripts/build_index.py /app/work --out /app/work/paragraphs.json
```

### 步骤 2 · 抽实体（抽得准）

- 实体类型：研究者（researcher）、材料（material）、方法（method）、任务（task）、指标（metric）、结论（conclusion）。
- 每个实体保留：规范名、别名列表、原文表述、出现位置（source_id + paragraph_id + 短引）。
- 只抽论文中真实出现的对象；不补全"常识应该有"的概念。
- 区分作者自述与他文转述；转述标注 `reported_by`。

### 步骤 3 · 对齐归一（对得齐）

- 别名/缩写/大小写/全称简称归一到同一实体（如 "BERT" ↔ "Bidirectional Encoder Representations from Transformers"），合并给出依据。
- **不强迫合并**：同名但明显不同对象（不同论文的不同样品/模型/数据集）保持不同节点，写 `not_same_as` 依据。
- 通用术语（"深度学习""PCR"）不代表同一物理实例；只有证据表明是同一对象才合并。

### 步骤 4 · 抽关系绑证据（连得对）

- 关系类型受控（见 `references/schema.md`）：uses、compares、outperforms、supports、contradicts、applied_to、measured_by、evaluated_on 等。
- 每条边绑定最小证据：`{source_id, paragraph_id, quote}` + 证据强度 `direct` / `inferred`。
- 关系方向与适用条件（conditions）与原文一致；共现、转述、推测标注为 `inferred`，不冒充直接证据。

### 步骤 5 · 图谱查询（查得到）

提供至少 3 个真实查询，每个查询给：查询语句、结果子图（命中节点/边）、支撑证据（source_id + paragraph_id + 短引）、无法确定的关系。查询要能真的在图谱上执行，不是展示一张摆设图。

### 步骤 6 · 增量更新（跨篇合并）

新论文加入时：

- 保留既有节点与编号；新增节点/边/合并/冲突分别记录。
- 候选同一概念：给出合并依据；不得合并：写 `conflict` 或 `not_same_as` 并说明。
- 不把不同论文的条件、样本、数值合成一个结论。

### 步骤 7 · 校验与导出

```bash
python3 scripts/validate_graph.py --graph /app/work/graph.json --out /app/work/validate.json
```

导出机器可读图谱（`graph.json`：nodes + edges + queries，字段见 `references/schema.md`），并写 `result.json`（见第 8 节）。

## 4. 实体与关系规则

- 实体名用规范名 + 别名列表；不同写法归一，不因大小写/连字符分裂节点。
- 关系方向明确（A→B），适用条件写入 `conditions`；否定/程度不丢。
- 证据强度：`direct`（原文直接陈述关系）vs `inferred`（需推理/跨句）。
- 同名冲突、无法合并、证据冲突 → 分别标注，不强行消解。

## 5. 跨篇对齐规则

- 两篇论文的同一对象只在有证据时合并；证据是"两处均指向同一物理实体/模型/数据集"。
- 相同方法/材料术语 ≠ 相同实例；不合并，除非有标识符（如数据集名、模型版本、试剂目录号）支撑。
- 同一篇的 JSON+Markdown+XML 是同一来源，不算跨篇证据。

## 6. result.json 输出契约

`/app/output/result.json` 必须含 `case_id` 并回填 `case.json` 的 `output_contract` 全部字段。默认字段（模板见 `assets/result.template.json`）：

```json
{
  "case_id": "<来自 case.json>",
  "status": "success | partial | failed",
  "artifacts": {
    "graph": "/app/output/graph.json",
    "validation": "/app/output/validate.json",
    "paragraphs": "/app/output/paragraphs.json"
  },
  "graph_stats": {
    "nodes": 20, "edges": 25, "queries": 3,
    "merged_entities": 3, "conflicts": 1,
    "engine": "agent + schema"
  },
  "result": { "summary": "…", "deliverables": "…", "verification": "…" },
  "uncertainty": ["…"],
  "limitations": ["…"]
}
```

要点：每个节点/边回到 source_id + paragraph_id + 短引；合并/冲突有依据；无法判断明确标注。

## 7. 交付前自检清单（逐项打勾）

- [ ] `result.json` 含 `case_id` 且回填 `output_contract` 全部字段
- [ ] 实体真实出现在论文中，有 source_id + paragraph_id + 短引
- [ ] 关系类型/方向/条件与原文一致，direct/inferred 已区分
- [ ] 别名归一正确；同名冲突不错误合并；跨篇合并有依据
- [ ] 至少 3 个真实查询，结果 + 证据齐全
- [ ] 增量更新记录新增/合并/冲突
- [ ] 图谱 JSON 通过 `validate_graph.py`（或逐条说明 flags）
- [ ] 未报告/冲突/无法判断已明确标注

## 8. 诚实性与部分结果

- 材料缺失、段落无法解析、实体同名、关系证据冲突、查询无结果 → 分别标注处置。
- 无法完整构建时，先交付诚实部分结果（已完成节点/边 + 缺口清单 + 局限），再增量补全。
- 不伪造缺失的软件状态或数据，不编造基准分数。

## 9. 随附脚本与资源

以本技能目录为根（运行时即 `/skills/weekly-skill`）：

| 路径 | 用途 |
|---|---|
| `scripts/build_index.py` | 从 material JSON 建统一段落索引 |
| `scripts/validate_graph.py` | 校验图谱 nodes/edges/queries 结构与证据绑定 |
| `references/schema.md` | 节点/边字段字典与实体/关系类型词表 |
| `references/alignment.md` | 实体对齐、别名归一、跨篇合并/不合并规则 |
| `assets/graph.template.json` | 图谱文件模板 |
| `assets/result.template.json` | result.json 模板 |

脚本一律从技能目录解析相对路径；失败（非零退出）时读输出定位原因，不静默继续。
