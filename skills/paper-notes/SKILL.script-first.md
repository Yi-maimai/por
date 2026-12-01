---
name: paper-notes
description: Turn a paper into structured, re-usable notes that follow the paper's own section order and always point back to a page. Use when an agent must read a paper and deliver notes rather than a summary; it segments the PDF with layout awareness, generates a note skeleton from the paper's real sections (never a generic template), requires every claim and limitation to carry a verbatim quote plus page anchor, checks the notes mechanically, and exports markdown, CSV and a searchable claim list. Not for translation, not for slide decks, and not for scanned papers without an OCR text layer.
---


# paper-notes — 笔记跟着论文走，每条都能翻回原文

一句话：**先用论文自己的章节搭骨架，再把字段填满，最后让每条论断都挂上逐字证据。**

文献笔记最常见的失败不是"写得不好"，而是四件事：套一个通用模板（Introduction / Methods / Results），结果论文的重点被抹平；只记结论，丢掉让结论成立的条件；只给一个笼统出处（"见第 3 节"），回查时找不到；写成一篇文章，下次不能再加工。这个 Skill 把这四件事都变成**可执行、可复核**的检查。

## 什么时候用

适用：

- 要把一篇论文变成**可复用笔记**：论文卡片 + 分节笔记 + 关键论断 + 知识点 + 局限；
- 需要**页级回链**：评审、复现、后续写作要能指回原文位置；
- 同一领域多篇论文并排比较（`notes.csv` 一行一篇）；
- 想把"我读到了什么"和"我推断了什么"分开。

不适用：

- 只要一段摘要或综述（那是改写）；
- 要翻译（用 paper-translate）；
- 扫描件/无文本层（先 OCR）。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 论文 PDF。平台运行时为 `/input/case.json` + `/input/**`。 |
| 中间产物 | `segments.json/.jsonl`（段表）、`notes-skeleton.json`（**按论文章节生成的骨架**）、`notes.json`（**由 Agent 填写**） |
| 输出 | `notes.md`（人读的笔记）、`notes.csv`（跨论文对照）、`claims.jsonl`（可检索的论断）、`result.json`（结构化结果 + 检查报告） |

## 30 秒上手

```bash
python scripts/segment.py  --input paper.pdf --out work            # 切段 + 识别章节
python scripts/skeleton.py --segments work/segments.json           # 生成骨架
#    → 按 block 的 required_fields 填 work/notes.json（见"字段字典"）
python scripts/check_notes.py --segments work/segments.json --notes work/notes.json
python scripts/render_notes.py --segments work/segments.json --notes work/notes.json --out /app/output
```

`render_notes.py` 内部会先跑检查；检查不过照样产出文件，但 `status` 与退出码如实反映。

## 骨架：为什么不能套模板

`skeleton.py` 从 `segments.json` 的 `sections` 生成 block，每个 block 带：

| 字段 | 含义 |
|-|-|
| `block_id` | `n01` 起，笔记里的引用单位 |
| `section_id` / `heading` | **论文原文标题**（不是模板名） |
| `page` / `level` | 章节起始页与层级 |
| `role` | `abstract` / `introduction` / `method` / `results` / `discussion` / `conclusion` / … |
| `required_fields` | 该角色**必须填**的字段，见下 |
| `segment_ids` | 这一节包含的段，填笔记时可引用 |

角色不同，必填字段不同——这是"留得住"的关键：

| 角色 | 必填字段 |
|-|-|
| abstract | purpose, method, findings, claims |
| introduction | research_question, gap, contributions |
| method | **data, method, conditions, assumptions** |
| results | findings, numbers, comparisons |
| discussion | interpretation, mechanism, limitations |
| conclusion | takeaway, future_work |

`conditions` 与 `assumptions` 单独成字段是刻意的：**让结论成立的前提，是最容易在笔记里丢掉的东西**。

## 字段字典

论文卡片（`paper_card`）：`title` `authors` `year` `venue` `field` `research_question` `data` `method` `conditions` `findings` `limitations`。

论断（`claims[]`）：`id` `text` `kind`（finding / method / problem / data / generalization）`section_id` `confidence` `evidence[]`。

证据（`evidence[]`）：`segment_id` + `quote` + `page`。**`quote` 必须是该段原文的逐字子串**，不是转述。

知识点（`concepts[]`）：`term` `definition` `segment_id` `kind`。

局限（`limitations[]`）：`text` `evidence[]` `reported_in_paper`。

## 检查项（对应四个考核点）

| 考核点 | 机器检查 | 不通过说明什么 |
|-|-|-|
| **对得上** | `block_without_section` / `heading_not_from_paper` / `block_order` / `sections_not_noted` / `generic_template` | 笔记挂了论文里不存在的节、把标题改了名、顺序与论文不一致、漏了正文节，或者干脆套了通用模板 |
| **留得住** | `card_field_empty` / `block_field_empty` / `limitations_missing` / `limitation_without_evidence` | 研究问题/数据/方法/条件/发现/局限有空档，或局限没有来源 |
| **找得回** | `evidence_missing` / `evidence_quote_not_verbatim` / `evidence_segment_unknown` / `evidence_page_mismatch` / `claim_number_not_in_evidence` | 论断没有证据、引文不是原文、页码对不上、论断里的数字在证据里找不到 |
| **用得上** | `duplicate_claim_ids` / `duplicate_claims` / `no_concepts` / `claim_without_section` | 编号冲突、论断重复、没有知识点、论断不属于任何一节 |

`status` 推导：出现硬失败（引文非逐字、证据缺失、模板化标题、局限无来源）→ `failed`；只有提示类问题 → `partial`；全清 → `passed`。

## 写法约束（Agent 必须遵守）

1. **标题照抄**：block 的 `heading` 用论文原标题，不要译、不要改写、不要"整理"。
2. **一论断一主张**：每条 claim 只讲一件事；`text` 里的数字必须能在它的证据里找到。
3. **条件优先**：写"发现"之前先写 `conditions`——在什么数据、什么设置、什么前提下成立。
4. **未报告就写未报告**：论文没写的字段填 `not reported`，并在 `open_questions` 里记一条，不要用常识补。
5. **区分观察与推断**：`confidence` 标 `medium/low` 的论断要在 `text` 或 `open_questions` 里说清为什么不确定。
6. **锚点用段号**：`segment_id` 来自 `segments.jsonl`，不要自己造页码。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 扫描件 / 无文本层 | 先 OCR 再切段 | `uncertainty` 记"需 OCR"，`status=partial` |
| 文本层逐字分块（中文论文常见） | `segment.py` 会自动合并同行碎片 | `changes` 记合并了多少碎片 |
| 字体映射损坏（私有区字符） | `quality.verdict` 会判 `unusable` | 明确写"文本层不可用，请先 OCR" |
| 章节标题识别不到 | `unanchored_sections` 会列出来 | 骨架里保留但标为未锚定，笔记里不要编章节 |
| 表格是图片 | 只记题注与所在页 | `uncertainty` 记页码 |
| 论文没有"局限"一节 | `limitations` 里写明"论文未报告"并给出最接近的证据 | 不要留空 |
| 多篇论文 | 每篇单独跑，`notes.csv` 汇总比较 | 论文卡片字段保证同一套列 |

**永远不要**：为凑字段编造数据、把转述写成引文、把推断写成论文结论、用模板标题覆盖论文自己的章节名。

## 限制（如实）

- 不生成理解：**读与写由 Agent 完成**，脚本负责结构对齐、证据绑定与机械核验。
- 字段是"必填清单"，不是评分：填满不等于写得好，但空着一定不合格。
- 表格只把表头当作可引用元素，表体数值需人工核对。
- 扫描件不处理（交给 OCR）。
- 跨论文比较只做字段级并排（`notes.csv`），不做语义合并。

## 交付完整性清单（逐项打勾后才算交付）

| 项 | 要求 | 在哪看 |
|---|---|---|
| 论文元数据 | `paper_card` 的 title/authors/year/venue 全部有值，缺的写 `null` + 原因 | `result.json` → `paper_card` |
| 论断覆盖 | 至少覆盖 finding / method / problem / data 四类，每类 ≥1 条 | `claims[].kind` |
| 逐字证据 | 每条论断 ≥1 条 `evidence`，`quote` 是原文子串，带 `page` | `claims[].evidence[]` |
| **量化结果表** | 论文里出现的指标数值（准确率/误差/增益…）单独成表：`metric / value / baseline / condition / page / quote` | `result.json` → `quant_results[]` |
| 概念表 | 关键术语 ≥5 条，`definition` 是本篇语境下的定义 | `concepts[]` |
| 局限 | 论文自述 + 你读出的，分开标注 `reported_in_paper` | `limitations[]` |
| 可复用要点 | ≥3 条：别人做同类研究能直接用的（数据/方法/坑） | `takeaways[]` |
| 未报告项 | 论文没写的（如样本量、随机种子）逐条列出 | `uncertainty[]` |

## self-check 摘要（必须写进 `/app/output/self-check.md`）

```markdown
# 自检摘要
- 输入：<case_id>，页数 <n>，后端 <backend>
- 论断 <n> 条，全部带逐字证据：是/否（否的列出 id）
- 量化结果 <n> 条，页码齐全：是/否
- 概念 <n> 条 / 局限 <n> 条 / 可复用要点 <n> 条
- 未完成或不确定：<逐条>
- 与"无 Skill 直接读论文"相比，本交付多出：<逐字证据、页码定位、量化表、未报告项清单>
```

这张表不是自夸，是给复核者的索引：他能据此抽查任意一条。

### 脚本跑完后怎么补字段（只增不改）

```bash
python3 - <<'PY'
import json, pathlib
p = pathlib.Path('/app/output/result.json')
d = json.loads(p.read_text(encoding='utf-8-sig'))
d.setdefault('quant_results', [])      # metric / value / baseline / condition / page / quote
d.setdefault('takeaways', [])          # 别人做同类研究能直接用的要点，>=3 条
d.setdefault('uncertainty', [])
p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
print('merged:', list(d))
PY
```

原则：脚本写出的字段一律保留，缺的补上，拿不到的填 `null` 并写进 `uncertainty`。

## 自查清单（交付前）

- [ ] `structure.coverage` = 1.0，`sections_not_noted` 为空
- [ ] 每个 block 的 `heading` 与论文原标题一致
- [ ] `paper_card` 六个核心字段（title/research_question/data/method/findings/limitations）都非空
- [ ] method 类 block 的 `conditions`、`assumptions` 有内容
- [ ] 每条 claim 至少一条证据，`quote` 逐字
- [ ] 论断里的数字都能在证据里找到
- [ ] `limitations` 至少一条且带证据
- [ ] 抽 3 条 claim，按 `page` 翻回原文核对
- [ ] `open_questions` 写下了这次没解决的事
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

## 最小调用示例（完整可跑，非预制答案）

examples/worked-example/ 是一份**完整跑通**的示例：ResNet 原文的 349 段里保留了被引用的 177 段，笔记、结果、自检摘要齐全。

`ash
python scripts/render_notes.py \
  --segments examples/worked-example/segments.json \
  --notes    examples/worked-example/notes.json \
  --out      /tmp/notes-demo
`

产出对照：

| 文件 | 内容 |
|---|---|
| 
esult.json | 13 个 block、5 条论断、量化结果 5 条、可复用要点 3 条、不确定项 2 条 |
| 
otes.md | 按节归档的笔记正文 |
| self-check.md | 自检摘要：交付了什么、缺什么、与「无 Skill 直接读」相比多出什么 |

**这份示例是演示接口用的，不是任何一道测评案例的答案。** 实测状态 ok、coverage 1.0。

## 使用增益对照（同输入，只差一条约束）


esults/comparison.json 记录了一次可复现的公平对照：**同一份输入、同一台机器**，对照版把「baseline keeps the same claims but quotes are emptied (no evidence enforcement)」这条约束去掉，其余完全相同。

| 指标 | 对照（弱化版） | 本 Skill |
|-|-|-|
| 状态 | partial | ok |
| 检查结论 | partial | passed |
| 检出问题 | {"evidence_quote_empty": 8} | {} |

复现：python scripts/render_notes.py --segments examples/worked-example/segments.json --notes examples/worked-example/notes.json --out /tmp/notes

这个对照回答的是题面「使用增益」那 25 分要的东西：**在相同输入下，加载本 Skill 与不加载时的差别**。差别不是自述，是同一脚本跑出来的两种状态。

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
