---
name: literature-translation
description: 用于科研文献（论文/综述/报告）的术语一致、段落完整、关系准确、可核验翻译。当任务涉及文献全文或段落的翻译、术语表构建与锁定、长文分段续译、双语段落对照、译文核验与修改，或需要把原文译成另一种语言并逐段回指原文证据时调用。按"读输入→抽取原文→建术语表→分段→带上下文逐段翻译→核验→双语对照交付"执行，坚持"术语稳、段落全、关系准、可核验"。不用于与文献翻译无关的写作、问答或纯文本润色任务。
---

# 文献翻译

把一篇真实科研文献翻译成"可回到原文、可核验"的完整译文。任何情况下先读实际文件，不凭文件名或标签臆断内容。

## 0. 先明确要交付什么（最重要）

读 `/input/case.json`（记下 `case_id` 与 `output_contract`）+ `/input/task.md`（源/目标语言、翻译范围、输出格式、验收点）。**要交付的是指定范围全部段落的完整双语对照译文 + 术语表 + 核验清单 + result.json。**

`result.json` 两条铁律：

1. **逐字段回填 `case.json` 的 `output_contract`**——字段名以契约为准，不自造；每个字段都要有值。
2. **早落盘、增量补全**：读完输入先写 `result.json` 骨架（`case_id` + `status:"partial"`），每完成一步更新一次。

## 1. 四条硬标准

- **术语稳**：同一术语在标题、摘要、正文、图注、结论中始终同一译名；术语表被真正执行。
- **段落全**：长文跨页、跨栏、跨章节不漏段、不重复、不错位；段号与原文一一对应。
- **关系准**：指代、否定、限定、因果/让步、数字单位、公式与文献编号与原文一致。
- **可核验**：每段译文指回原文具体段落与句子，说明译法依据；译不准处明确标注。

## 2. 流程

1. **抽取原文**：`python3 scripts/extract_text.py /app/work/paper.pdf --out /app/work/src.txt`。有文字层用 `pdftotext`，扫描页走 OCR；保留标题/摘要/正文/图题/表头/公式编号/文献标记/脚注，剔除页眉页脚；保留页标记 `[pN]`。
2. **建并锁定术语表**：`python3 scripts/glossary.py /app/work/src.txt --out /app/work/glossary.json`，逐条锁定译名；这是执行契约，逐段翻译时源术语一律用锁定译名。
3. **分段**：按语义边界（标题/段落/公式/表格/图注各成段），段号与原文一一对应；跨页/跨栏/跨章节段落合并并标 `续接 p.N→p.M`。
4. **逐段译出完整译文**（核心）：每段带上上一段末句、本节标题、锁定术语表；产出完整双语对照，非样例非大意。
5. **核验**：`python3 scripts/verify.py --src /app/work/src.txt --trans /app/work/bilingual.md --glossary /app/work/glossary.json --out /app/work/verify.json`，逐条改到段数一致、数字/引用/术语无缺失。
6. **交付**：`bilingual.md` + `glossary.json` + `verify.json` + `src.txt` + 关键页 PNG + `result.json`。

## 3. 术语一致性细则

- 术语表用 JSON：`{"source_term": {"target": "译名", "domain": "领域", "locked": true}}`。
- 同一源术语（含大小写/单复数变体）→ 同一 `target`；全篇执行，不含混。
- 缩略语首次出现给全称 + 括注缩略语；之后只用锁定形式。
- 译名不确定的术语：先入表标 `locked: false` + `note`，译文中统一用一个临时译名并标注，不临时改口。

## 4. 长文分段细则

- 分段优先语义边界：标题、段落、公式、表格、图注、参考文献条目。
- 跨页/跨栏段落合并，标注续接；不把一个段落拆成两段，也不把相邻两段拼成一段。
- 段号与原文一致；译文每段回指原文页码/栏位/段号。

## 5. 译文核验细则

| 检查项 | 判定 |
|---|---|
| 术语一致 | 同源术语 → 同一译名；无多译/漏译 |
| 数字/单位 | 数值、量级、单位不变；千分位/小数点按目标语言惯例但值不变 |
| 公式 | 公式内容与编号保留；符号不改 |
| 图表编号 | Fig./Table n 与原文一致 |
| 文献引用 | `[n]`/`[n,m]` 保留，对应关系不变 |
| 否定/限定/因果/让步 | 语义关系不翻转、不丢失 |
| 指代 | 代词回指对象与原文一致（必要时还原为所指对象） |

## 6. 双语对照格式

```markdown
## [段 1]（原文 p.2 左栏第 1 段）
**原文**：...
**译文**：...
**译法依据**：术语 X → Y（glossary#12）；"it" 还原为前文 "the model"。
```

数字、单位、公式、图表编号、文献标记 `[n]` 保持原样；否定/限定/因果/让步逐处保真。

## 7. result.json 输出契约

见第 0 节两条铁律。兜底字段（`assets/result.template.json`）：`case_id`、`status`、`artifacts{bilingual,glossary,verification,source_text}`、`translation{source_lang,target_lang,scope,paragraphs,terms_locked}`、`result{summary,deliverables,verification}`、`evidence_map`、`uncertainty`、`limitations`。

`status` 仅当全范围译完且核验通过才写 `success`。

## 8. 交付前自检

- [ ] 全范围译完，段号与原文一一对应，无漏段/重段
- [ ] 术语表全篇锁定执行，无多译/漏译
- [ ] 数字/单位/公式/图表编号/文献引用与原文一致
- [ ] 否定/限定/因果/让步/指代不翻转不丢失
- [ ] 每段译文回指原文页码/栏位/段号，译法依据可查
- [ ] `result.json` 含 `case_id` 且回填 `output_contract` 全部字段
- [ ] 译不准/未译项已明确标注

## 9. 诚实性

原文残缺、文字层缺失、扫描模糊、公式/表格为图片、参考文献无法解析、语言混杂 → 分别标注处置。无法完整翻译时先交付诚实部分结果，再增量补全。不伪造数据、不编造基准分数。

## 10. 随附脚本与资源

以本技能目录为根（运行时即 `/skills/weekly-skill`）：

| 路径 | 用途 |
|---|---|
| `scripts/extract_text.py` | 抽取原文文本（含页标记），检测扫描页 |
| `scripts/glossary.py` | 抽取候选术语生成术语表模板 |
| `scripts/verify.py` | 核验数字/单位/引用/段落/术语一致 |
| `references/bilingual-alignment.md` | 双语段落对齐格式与译法依据 |
| `references/glossary-format.md` | 术语表格式与锁定规则 |
| `assets/result.template.json` | result.json 兜底模板 |

脚本一律从本 `SKILL.md` 所在目录解析相对路径；失败时读输出定位原因，不静默继续。
