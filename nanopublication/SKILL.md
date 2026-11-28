---
name: nanopublication
description: 用于从科研论文中抽取、拆分并绑定证据的可机器读取知识断言（Nanopublication）。当任务涉及把论文结论拆成可独立判断真假的断言、为断言绑定最小证据片段与原文位置、记录来源元数据（论文/作者/年份/版本/DOI）、受控关系类型、去重与质量检查，或导出可被下游程序直接解析的结构化知识时调用。按"读输入→抽取原文→定位结论→拆断言→绑证据→补来源→质量校验→结构化导出"的流程执行，坚持"拆得细、对得上、追得回、读得懂"四条标准。不用于与知识断言抽取无关的翻译、问答或纯文本分析任务。
---

# Nanopublication 知识断言抽取

把论文中的关键结论拆成"每条可独立判断真假、绑定最小证据、可回原文、可机器解析"的 Nanopublication。任何情况下先读完本条规则再动手，尤其不要凭文件名或领域标签臆断论文内容。

## 1. 四条硬标准（验收依据）

- **拆得细**：一段结论拆成若干条各自可判断真假的断言，不把整段话塞进一个字段；保留条件与限定范围。
- **对得上**：每条断言绑定真正支撑它的最小证据片段，且片段原文位置可指出。
- **追得回**：断言、证据、论文、作者、年份、版本之间的链路完整，他人能据此回到原文。
- **读得懂**：导出结构符合约定字段与序列化形态，下游程序可直接解析，不需人工清洗。

## 2. 运行环境与路径约定

固定路径（以运行时实际挂载为准，不存在则回退到 `pwd` 下同名目录）：

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、抽取范围、`output_contract`、材料清单 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录：原文抽取、断言草稿、中间结果 |
| `/app/output` | 交付目录：`result.json` + nanopublication JSON + 校验报告 |

可用工具：`pdf-text-tool`（`pdftotext`）、`pdf-render-tool`（`pdftoppm`）、`ocr-tool`（`tesseract`）、`scientific-python`（`python3`）。缺哪个如实标注，不臆造。

**铁律：读实际文件，不凭标签臆断。** 断言、证据、来源都以实际读到的论文内容为准；不依据错误的领域标签补造数据；找不到支撑证据的断言如实标注"无直接证据"，不编造引用位置。

## 2.5 先明确要交付什么（最重要）

本技能要交付的是**结构化断言列表（每条含 subject/predicate/object + 证据 + 来源元数据）+ 校验报告 + `result.json`**。`result.json` 两条铁律：

1. **逐字段回填 `case.json` 的 `output_contract`**——字段名以契约为准，不自造；每个字段都要有值。
2. **早落盘、增量补全**：读完输入先写 `result.json` 骨架（`case_id` + `status:"partial"`），每完成一步更新一次。

## 3. 标准流程（七步）

### 步骤 0 · 读取输入

1. 读 `/input/task.md`：抄录抽取范围（全文/摘要/结论/某章节）、目标断言数量或类型、输出格式要求、验收标准。
2. 读 `/input/case.json`：记下 `case_id`；找到 `output_contract`（`result.json` 必须逐字段回填）；列出材料清单。
3. 两者矛盾以 `task.md` 为准，矛盾写进 `uncertainty`。

### 步骤 1 · 抽取原文

```bash
python3 scripts/extract_text.py /app/work/paper.pdf --out /app/work/src.txt
```

有文字层用 `pdftotext`；扫描页走 OCR。保留页标记 `[pN]`，供证据定位。

### 步骤 2 · 定位候选结论

从摘要、结论、各节"Results/Discussion"定位陈述性句子（包含主张、因果、比较、数量关系的句子）。标记候选句的页码与段落。

### 步骤 3 · 拆断言（拆得细）

- 复合句按并列、因果、让步拆成单条断言；每条只含一个主体、一个关系、一个对象。
- 保留条件与限定范围（如"在 X 条件下""对 Y 物种""体外实验中"）写入 `conditions`，不把限定丢掉。
- 每条断言写成 `subject — predicate — object` 三元结构；关系类型用受控词表（见 `references/relation-vocab.md`）。
- 主体（subject）写明确所指对象，不用"it/this"等代词；指代先还原。

### 步骤 4 · 绑证据（对得上）

- 为每条断言找**最小充分证据片段**：足以支撑该断言的原文引文，不是整段也不是断章取义。
- 记录证据原文位置：`{page, section, quote}`；跨页/跨栏证据标出。
- 区分 `evidence_type`：`direct`（原文直接陈述）vs `inferred`（从原文推断）。
- 找不到直接证据 → `evidence_type: inferred` 或 `missing`，并写进 `uncertainty`，不编造位置。

### 步骤 5 · 补来源（追得回）

每条断言补来源元数据：

```json
"provenance": {
  "paper_title": "…", "authors": ["…"], "year": 2024,
  "doi": "…", "version": "…", "source_file": "paper.pdf",
  "source_id": "…"
}
```

DOI/版本/作者/年份只写实际读到的内容，读不到就留空并标注，不猜。

### 步骤 6 · 质量校验（读得懂）

```bash
python3 scripts/validate_nanopub.py --np /app/work/nanopubs.json --out /app/work/validate.json
```

校验四类并输出待复核清单：

1. **结构合法**：JSON 可解析；每条含必填字段（id、断言、关系、证据、来源）。
2. **关系受控**：`predicate` 在受控词表内。
3. **证据对齐**：每条有证据引文 + 位置；区分直接/间接。
4. **质量红线**：断言过宽（复合/多主体）、证据不足、主体混淆、来源缺失、关系方向错误。

校验是**待复核清单**，不是自动判错：逐条核对，能改的改，不能改的写进 `uncertainty`。

### 步骤 7 · 结构化导出

输出机器可读 JSON（字段见 `references/schema.md` 与 `assets/nanopub.template.json`），并写 `result.json`（见第 8 节）。

## 4. 断言拆解细则

- 一条断言一个主语-谓词-宾语；并列主语/宾语拆成多条。
- 因果（A 导致 B）、比较（A 高于 B）、存在（X 存在于 Y）、功能（X 具有 Y 功能）各自用对应关系词。
- 条件/限定（实验条件、物种、剂量、时间窗）写入 `conditions`，不并入断言主体。
- 否定断言保留否定（"不导致""无显著差异"），不把否定翻转成肯定。

## 5. 证据绑定细则

- **最小充分**：引用恰好支撑该断言的最短原文片段，通常 1–2 句；不引用整段。
- **直接 vs 间接**：原文明确陈述为 `direct`；需推理/组合多句为 `inferred`，并在 `confidence.basis` 说明推理依据。
- **跨图表**：证据在表格/图中时，`location` 写 `{page, table_or_figure}`，引文写图表内数值/文字。
- **无证据**：`evidence_type: missing` + `uncertainty` 说明，不编造。

## 6. 来源与去重

- 每条记录来源元数据；同一条断言被多篇论文重复陈述时，可合并为一条但保留多来源。
- 去重：`subject + predicate + object + conditions` 相同的合并；主体同义词（如别名）用 `subject_id` 归一。
- 标识符 `id` 稳定且可回原文；版本/数据集标识符（DOI、数据库 ID）读到的就记，读不到留空。

## 7. result.json 输出契约

`/app/output/result.json` 必须含 `case_id` 并回填 `case.json` 的 `output_contract` 全部字段。默认字段（模板见 `assets/result.template.json`）：

```json
{
  "case_id": "<来自 case.json>",
  "status": "success | partial | failed",
  "artifacts": {
    "nanopubs": "/app/output/nanopubs.json",
    "validation": "/app/output/validate.json",
    "source_text": "/app/output/src.txt"
  },
  "extraction": {
    "assertions": 20, "relations_valid": 20, "evidence_bound": 19,
    "sources": 1, "engine": "agent + schema"
  },
  "result": { "summary": "…", "deliverables": "…", "verification": "…" },
  "uncertainty": ["…"],
  "limitations": ["…"]
}
```

要点：每条断言可逐条复核（回原文）；无法判断/证据不足/来源缺失明确标注；不把推断写成事实。

## 8. 交付前自检清单（逐项打勾）

- [ ] `result.json` 含 `case_id` 且回填 `output_contract` 全部字段
- [ ] 每条断言单一、可判断真假；复合句已拆分，条件/限定已保留
- [ ] 每条断言绑定最小证据片段 + 原文位置，直接/间接已区分
- [ ] 来源元数据（论文/作者/年份/版本/DOI）真实且齐全（读不到的已标注）
- [ ] 关系类型在受控词表内，主体无代词混淆
- [ ] 导出 JSON 可被 `validate_nanopub.py` 通过（或逐条说明 flags）
- [ ] 断言过宽/证据不足/来源缺失/关系方向错误已列入待复核清单
- [ ] 无证据的断言已明确标注，未编造位置

## 9. 诚实性与部分结果

- 原文残缺、文字层缺失、扫描模糊、证据跨图表、断言找不到支撑片段、断言与证据冲突、字段缺失 → 分别标注处置。
- 无法完整抽取时，先交付诚实部分结果（已完成的断言 + 未完成清单 + 局限），再增量补全。
- 不伪造缺失的软件状态或数据，不编造基准分数。

## 10. 随附脚本与资源

以本技能目录为根（运行时即 `/skills/weekly-skill`）：

| 路径 | 用途 |
|---|---|
| `scripts/extract_text.py` | 抽取原文（含页标记），检测扫描页 |
| `scripts/validate_nanopub.py` | 校验 nanopub JSON：结构、受控关系、证据对齐、质量红线 |
| `references/schema.md` | 字段字典与序列化约定 |
| `references/relation-vocab.md` | 断言关系类型受控词表 |
| `assets/nanopub.template.json` | 单条 nanopublication 记录模板 |
| `assets/result.template.json` | result.json 模板 |

脚本一律从技能目录解析相对路径；失败（非零退出）时读输出定位原因，不静默继续。
