---
name: paper-nanopub
description: Turn a paper's conclusions into validated nanopublications. Use when an agent must break a paper into atomic assertions that can each be checked independently, bind every assertion to a verbatim evidence span with page and segment id, and export machine-readable TriG (assertion / provenance / publication-info graphs) plus JSON, CSV and markdown. The builder refuses unknown predicates and the checker re-parses the TriG with rdflib, so "it is valid" is a fact rather than a claim. Not for summarising, not for translation, and not for scanned papers without an OCR text layer.
---


# paper-nanopub — 一条断言一件事实，拆不动就说明还没读懂

一句话：**先把一段结论拆成可独立判断真假的断言，再为每条断言找到最小证据，最后序列化成能被程序直接读的结构。**

文献里"我们提出 X 并在 Y 上取得 Z"是一段话，不是一个知识单元。把整段塞进一个 `assertion` 字段，下游既无法核对也无法比较。这个 Skill 把段落拆成**主语—谓词—宾语**的断言，谓词来自受控词表，每条断言带自己的证据片段与页码，输出**四图结构的 TriG**，并且**用 rdflib 解析回来验证**。

## 什么时候用

适用：

- 把论文的关键结论变成**可机器读取**的断言集合（Nanopublication / 知识图谱入库）；
- 需要**断言粒度**：一条断言一个可证伪的事实，而不是一段摘要；
- 需要**证据绑定**：每条断言指向原文的最小片段与页码；
- 需要**来源链路**：断言 → 证据 → 论文 → 作者/年份/版本。

不适用：

- 要写综述或摘要（那是改写）；
- 要翻译（用 paper-translate）、要做笔记（用 paper-notes）；
- 扫描件/无文本层（先 OCR）。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 论文 PDF；中间产物 `segments.json`；**由 Agent 填写**的 `claims.json` |
| 输出 | `nanopubs.trig`（四图 TriG，每断言一条 nanopublication）、`nanopubs.json`、`claims.csv`、`nanopubs.md`、`result.json` |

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
  "nanos": [{"id": "np1",
             "assertion": {"subject": "string", "predicate": "受控谓词", "object": "string",
                           "negated": false, "conditions": "string|null"},
             "evidence": {"snippet": "逐字原文", "page": 3, "paragraph": "p012"},
             "provenance": {"paper": "string", "authors": ["..."], "year": 2024,
                            "doi": "string|null", "version": "string|null"},
             "confidence": "high|medium|low",
             "duplicate_of": "np3|null"}],
  "agents": [{"name": "string", "role": "extractor|verifier"}],
  "verification": {"see": "下一节"},
  "uncertainty": ["推断类断言、证据不足的项"],
  "changes": ["合并/去重了哪些断言"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `assertion` | 一条只表达一个关系；出现"和/以及"要拆成两条 |
| `evidence.snippet` | 逐字原文；空字符串等于无据，不许提交 |
| `predicate` | 只能用技能内词表里的受控谓词，不许自造 |
| `provenance` | 至少要有 paper + year；缺了写 `null` 并进 `uncertainty` |
| `duplicate_of` | 判定为重复的必须指向保留的那条 id |

## 逐项核验表（`verification` 里逐条给 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 断言原子性 | 是否含并列结构 | `atomic` / `compound` |
| 证据存在 | snippet 是否能在原文找到 | `pass` / `not_found` |
| 谓词受控 | 是否在词表内 | `pass` / `uncontrolled` |
| 来源完整 | paper/year 是否齐全 | `complete` / `incomplete` |
| 去重 | 是否有语义重复 | `pass` / `duplicated` |
| 序列化合法 | TriG 能否被 rdflib 回读 | `pass` / `invalid` |

## 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 原文没明说 | 只能推断 | 不写这条断言，或写进 `uncertainty` 标 `low` | `partial` |
| 一条句子含多个关系 | 出现并列连词 | 拆成多条，共享同一段证据 | `ok` |
| 谓词超出词表 | 找不到对应 | 用最接近的受控谓词 + `notes` 说明 | `partial` |
| 序列化失败 | rdflib 解析报错 | 修到能回读为止；仍失败则交付 json 并标 `invalid` | `partial` |

## 30 秒上手

```bash
python scripts/segment.py --input paper.pdf --out work
# 按 references/predicate-vocabulary.md 写 work/claims.json（一条断言一条记录）
python scripts/build_nanopubs.py --claims work/claims.json --segments work/segments.json --out /app/output
python scripts/selftest.py        # 22 项自检，不需要 PDF
```

`build_nanopubs.py` 会先做输入校验（谓词、主宾、证据是否齐），再生成 TriG，再**调用检查器把 TriG 解析回来验证**，最后才写 `result.json`。

## 断言怎么写

```json
{"id": "c001",
 "subject": "residual nets",
 "predicate": "achieves",
 "object": "a depth of up to 152 layers",
 "claim_type": "empirical",
 "conditions": "在 ImageNet 分类任务上，残差结构而非 plain 结构",
 "confidence": "high",
 "evidence": [{"segment_id": "s0003",
               "quote": "residual nets with a depth of up to 152 layers",
               "page": 1}]}
```

四条硬规则：

1. **主宾必须是原文里出现过的字面**：检查器要求 `subject`/`object` 的字面（忽略大小写与空白）出现在证据段或引文中。把 `object` 写成自己的概括（"object localization" 而原文是 "localize the objects"）会被判 `evidence_does_not_cover_object`。
2. **谓词来自受控词表**：见 `references/predicate-vocabulary.md`，不认识的谓词直接拒绝，不允许自由发挥。
3. **条件单独写**：`conditions` 不是备注，是这条断言成立的范围；`empirical` / `comparison` 类必须写。
4. **一条断言一个主谓宾**：主宾里出现"和/以及/and"这类并列，检查器判 `claim_compound`——那是两条断言，拆开。

## 四图结构（TriG）

每条断言生成一个 nanopublication：

```
<uri>Head        { <uri> np:hasAssertion <uri>#assertion ;
                        np:hasProvenance … ; np:hasPublicationInfo … }
<uri>assertion   { <uri>#claim a pcn:Claim ;
                        pcn:subject "…" ; pcn:predicate pcn:achieves ;
                        pcn:object "…" ; pcn:claimType pcn:empirical ;
                        pcn:conditions "…" }
<uri>provenance  { <uri>#claim prov:wasDerivedFrom <uri>#evidence ;
                        <uri>#evidence a pcn:Evidence ; pcn:quote "…" ;
                        pcn:page 1 ; pcn:segment "s0003" ;
                        prov:wasQuotedFrom <paper> .
                        <paper> a pcn:Paper ; dct:title "…" ; pcn:authors "…" ;
                                pcn:year "…" ; pcn:sourceSha256 "…" }
<uri>pubinfo     { <uri> prov:generatedAtTime "…" ; pav:createdBy <agent> ;
                        pcn:claimId "c001" ; pcn:creator "…" ; pcn:confidence pcn:high }
```

命名空间：`np:`（nanopub schema）、`prov:`、`pav:`、`dct:`、`xsd:`，以及本 Skill 的 `pcn:`（`https://w3id.org/paper-claim-notes/ns/`）。

**关于 id**：nanopub URI 由"主谓宾 + 证据"的 SHA-256 前缀生成，因此同一条断言重复运行得到同一个 URI。这**不是** Trusty URI（那需要 RDF 规范化），文档里如实这么写。

## 检查项（对应四个考核点）

| 考核点 | 机器检查 | 含义 |
|-|-|-|
| **读得懂** | `trig_parse_error` / `missing_graph` / `head_link_missing` / `predicate_not_in_vocabulary` / `pubinfo_field_missing` / `provenance_field_missing` | TriG 解析不回来说明导出不可用；四图或 head 链接缺失、元数据缺项都不算合格 |
| **拆得细** | `claim_too_wide` / `claim_compound` / `claim_multiple_sentences` / `predicate_not_single` / `conditions_missing` / `claim_type_invalid` | 断言太宽、含并列、含多句、缺条件——都是"还没拆成一条可判断真假的断言" |
| **对得上** | `quote_not_verbatim` / `evidence_segment_unknown` / `evidence_page_mismatch` / `evidence_does_not_cover_subject` / `evidence_does_not_cover_object` | 引文不是原文、页码不对、证据没覆盖主宾（说明证据不支持这条断言） |
| **追得回** | `paper_node_missing` / `provenance_field_missing` / `pubinfo_field_missing` | 断言→证据→论文→作者/年份链路断开 |

`status`：任一硬失败 → `failed`；只有提示类 → `partial`；全清 → `passed`。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 扫描件/无文本层 | 先 OCR，再切段 | `uncertainty: 需 OCR` |
| 段落太长，拆不出单句断言 | 只提交能拆干净的部分；其余列进 `open_questions` | `status=partial` 并说明舍弃了什么 |
| 结论依赖图表而证据在图中 | 引用题注段，并标注"证据为图注，数值需人工核对" | `notes` 或 `open_questions` |
| 断言与证据冲突（原文说下降，断言说上升） | 不要改断言去凑证据；回原文 | 冲突项列入 `needs_human` |
| 原文无法访问/权限受限 | 明确失败，不要用记忆补 | `status=failed` + 原因 |
| 谓词词表不够用 | 在词表里加一条并写清方向与定义，再重跑 | `changes` 记录新增谓词 |

**永远不要**：把概括当成宾语、把多句塞进一条断言、用没在原文出现的实体做主语、为凑齐字段编造页码。

## 限制（如实）

- 不生成理解：**拆解与判断由 Agent 完成**，脚本负责结构与证据的机械核验。
- 谓词词表是封闭的 10 个关系；词表外的关系要么拆成两条，要么先扩词表（有文档、有方向）。
- 表格只把题注/表头当作可引用证据，表体数值需人工核对。
- 不生成 Trusty URI（需要 RDF 规范化），只生成确定性内容 id。
- 扫描件不处理（交给 OCR）。

## 自查清单（交付前）

- [ ] `checks.status` 为 `passed`，或每类失败都写进 `uncertainty`
- [ ] 每条断言的主宾字面都能在证据段里找到
- [ ] 每条断言的 `conditions` 写清成立范围
- [ ] 没有断言同时讲两件事（无并列、无多句）
- [ ] `prov:wasQuotedFrom` 指向的论文节点带标题、作者、年份
- [ ] 抽 3 条断言，按 `page` 回原文核对
- [ ] `nanopubs.trig` 能被 `rdflib` 重新解析（检查器已自动做）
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
