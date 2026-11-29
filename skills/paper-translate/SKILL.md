---
name: paper-translate
description: Translate a scientific paper into a reviewable bilingual document. Use when an agent must turn a PDF paper into Chinese (or another language) while keeping terminology locked, paragraphs aligned one-to-one with the source, and numbers, citations, formulas and cross-references intact. It segments the paper with layout awareness (columns, headers, captions, references), forces a glossary file through every segment, verifies the translation mechanically, and emits a bilingual document plus a list of passages a human must confirm. Not for summarising, not for rewriting, and not for scanned papers without an OCR text layer.
---


# paper-translate — 术语锁定、段段对得上、译不准的地方明确标出

一句话：**先把论文切成可核对的段，再用术语表强行约束译名，最后用机器检查把漏译、改数、丢引用找出来。**

翻译科研文献的失败很少是"句子不通"，而是四件事：同一个术语在不同段落换了译名；跨页跨栏漏了一段或重复一段；数字、单位、引用编号被"顺手"改掉；读者无法判断哪一句该信、哪一句要回去看原文。这个 Skill 把四件事都变成**可执行、可复核**的检查。

## 什么时候用

适用：

- 把一篇论文（或其明确段落区间）翻成中文，并要求**双语对照 + 段号可回查**；
- 有领域术语表，或需要从原文自动抽取并锁定术语；
- 审稿/汇报场景：要能指出"这一段译自第 4 页第 2 段，术语依据是术语表第 7 条"；
- 需要把"译不准"的地方交给人，而不是含糊带过。

不适用：

- 只需摘要或大意（这是改写，不是翻译）；
- 扫描件/无文本层（先 OCR，再进来）；
- 需要重新排版或重绘图表的场景。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 论文 PDF；可选：已有术语表 `glossary.csv`；可选：只翻某几节的约束。平台运行时为 `/input/case.json` + `/input/**`。 |
| 中间产物 | `segments.json/.jsonl`（段表）、`glossary.csv`（术语表）、`translation.jsonl`（**由 Agent 填写**的译文） |
| 输出 | `bilingual.html`（自包含左右对照页，双击即看，问题段高亮）、`bilingual.md`（原文/译文对照，带段号与页码）、`translation.md`（纯译文）、`bilingual.csv`（逐段表，便于校对）、`result.json`（结构化结果 + 检查报告 + 需人工确认清单） |

## 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

`output_contract` 的字段名以 `case.json` 为准；契约里有的字段必须有值，拿不到填 `null` 并写进 `uncertainty`。

## 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "counts": {"segments": 0, "translated": 0, "skipped": 0},
  "glossary": [{"term_en": "string", "term_zh": "string", "category": "method|material|quantity|org|other",
                "occurrences": 0, "first_seen": "p001", "source": "auto_extract|user_provided"}],
  "segments": [{"id": "p001s001", "page": 3, "source": "原句逐字", "target": "译文",
                "status": "translated|kept_original|skipped",
                "notes": ["译法决策，例如术语按表锁定"]}],
  "verification": {"see": "下一节"},
  "uncertainty": ["未译/拿不准的段落"],
  "changes": ["术语归一、合并等处理"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `segments[].source` | 原文逐字，不许顺手改 |
| `segments[].target` | 译文；`status` 不为 `translated` 时必须写原因 |
| `glossary[].term_zh` | 同一条术语全篇只能有一个译名 |
| `counts` | 数字必须与 `segments` 长度自洽 |

## 逐项核验表（`verification` 里逐条给 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 数字与单位 | 原文与译文中的数字串逐一比对 | `pass` / `warning` / `fail` |
| 公式与编号 | `Eq. (n)` ↔ `式(n)` | `pass` / `missing` / `mismatch` |
| 文献引用 | `[n]` 是否原样保留 | `pass` / `missing` / `wrong_number` |
| 图表指向 | `Figure n` ↔ `图 n` | `pass` / `missing` / `wrong_number` |
| 否定与条件 | `does not` / `unless` 是否保留 | `pass` / `negation_lost` / `condition_missing` |
| 术语一致 | 同一术语是否只有一种译名 | `pass` / `inconsistent` |
| 段落完整 | 是否有段被漏译或合并 | `pass` / `merged` / `dropped` |

每条写成 `{"item": ..., "original": ..., "translated": ..., "status": ..., "note": ...}`；非 `pass` 的项必须进 `uncertainty`。

## 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 术语有多种译法 | 同词多次出现且译名不同 | 锁定首见译名，变体进 `glossary[].variants` | `ok` |
| 段落超长 | 单段 > 800 词 | 按句切分翻译，保留 `para_id` 对应 | `ok` |
| 扫描件无文字层 | 字符数≈0 | 走 OCR；失败则列出页码并标注未译 | `partial` |
| 公式为图片 | 无可提取文本 | 保留原图位置并用 `[公式:N 未转写]` 占位 | `partial` |
| 预算将尽 | 请求数接近上限 | 先落盘已译段落，`status:"partial"` | `partial` |

## 30 秒上手

```bash
python scripts/segment.py --input paper.pdf --out work          # 切段
python scripts/glossary.py --segments work/segments.json        # 抽术语候选
#    → 人工/Agent 填好 glossary.csv 的 term_zh 列（这一步是术语一致性的前提）
python scripts/render.py --segments work/segments.json --scaffold work/translation.jsonl
#    → 逐段填写 translation.jsonl（见下方"翻译规则"）
python scripts/render.py --segments work/segments.json \
    --translation work/translation.jsonl --glossary work/glossary.csv --out /app/output
```

最后一条命令会先跑检查，再产出四个文件；检查不过会以非零退出并打印问题分类。

## 段表：为什么先切段

`segment.py` 复用已验证的版面引擎（7 篇真实论文实测）：去页眉页脚、按几何判栏、恢复阅读顺序、跨页跨栏合并段落。每个段带：

| 字段 | 含义 |
|-|-|
| `id` | `s0001` 起，**与原文一一对应**，译文里必须原样使用 |
| `type` | `title` / `heading` / `abstract_heading` / `body` / `caption` / `table_header` / `reference` / `formula` / `front_matter` / `figure_text` |
| `page` / `bbox` | 回查原文的位置 |
| `section` | 所属章节，供译者理解上下文与指代 |
| `source` | 原文，**只读** |

不翻译的类型：`front_matter`（作者/单位/邮箱/arXiv 戳）、`figure_text`（坐标轴与图例文字）、`reference`（保留原文）、`formula`（保留原样）。它们仍在段表里，因此"没漏"，但不产生译文。

## 翻译规则（Agent 必须遵守）

1. **一段一条**：`translation.jsonl` 每行的 `id` 与段表一一对应；不合并、不拆分、不遗漏。
2. **术语照抄术语表**：`glossary.csv` 里 `term_zh` 非空且 `do_not_translate` 不为 `yes` 的，凡原文出现该词，译文必须出现该译名。禁止同义替换。
3. **不许改数**：数字、百分比、小数位、单位按原文；`8×` 可以写"8 倍"，但 `3.57%` 不能写成 `3.6%`。
4. **引用与交叉引用保留**：`[41]`、`(Smith et al., 2020)`、`Fig. 4`/`Table 2` 的**编号**必须在译文里出现（`Fig. 4` 可译作"图 4"，编号不变）。
5. **公式原文照抄**：`formula` 段直接复制 `source`，不改写、不重排。
6. **不软化也不强化**：`may` / `could` / `only` / `except` / `not` 的语气与否定必须保留。
7. **译不准就标**：在 `notes` 里写清"为什么拿不准"，`confidence` 填 `low`，不要用含糊措辞掩盖。
8. **中文排版**：全角标点；中文与拉丁字母/数字之间留一个空格；专有名词首次出现可加原文括注。

`translation.jsonl` 的每行：

```json
{"id": "s0005", "target": "译文……", "notes": "译法依据或存疑点", "confidence": "high|medium|low"}
```

## 检查项（对应四个考核点）

| 考核点 | 机器检查 | 不通过时的典型原因 |
|-|-|-|
| **段落全** | `coverage`：每段恰好一条译文、无重复 id、无空译 | 漏段、id 写错、合并了两段 |
| **术语稳** | `glossary`：术语表每条的锁定译名是否在该出现的每一段都出现 | 同义词替换、只译了标题没管正文 |
| **关系准** | `number_lost` / `number_order_changed` / `unit_lost` / `citation_lost` / `crossref_number_lost` / `negation_lost` / `qualifier_maybe_lost` | 改数、把"152 层 / 深 8 倍"写反、丢单位、丢 `[41]`、把"不显著"译成"显著" |
| **可核验** | 每段带 `page`/`bbox`；问题清单指到段与 token；`notes` 记录译法依据 | 只给整篇译文，无法定位 |

附加检查：`not_translated`（正文段仍是英文）、`latin_run_left`（夹着未译长句）、`halfwidth_punctuation`（中文里混半角标点）、`length_ratio`（长度异常，多半是漏译或自行扩写）。

## 结果怎么读

`result.json` 里：

- `status`：`ok` / `partial` / `failed`——与 `checks.status` 同源，`failed` 一定有具体原因；
- `segments[]`：每段的 `source` / `target` / `page` / `bbox` / `notes`；
- `checks.issues_by_kind`：按类聚合的问题计数；
- `checks.needs_human`：需要人工确认的段（含页码、问题类型、涉及 token）；
- `glossary`：本次使用的术语表快照，便于复核"译名依据"。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 无文本层/扫描件 | 先 OCR 出文本层再切段 | `uncertainty: 需 OCR`，`status=partial` |
| 术语表为空/未填 `term_zh` | 术语检查会跳过该条，等于没有约束 | `uncertainty` 明确"术语表未填，术语一致性未验证" |
| 术语表与原文冲突（同词两义） | 在术语表加 `note` 说明按语境取义，或拆成两条更精确的条目 | `notes` 记录取舍 |
| 表格是图片 | 只译题注，表体标注"图片表格，未译" | `uncertainty` 记页码 |
| 参考文献无法逐条切分 | 整段保留原文 | `changes` 记"参考文献未切分" |
| 原文语言混杂（中英混排） | 按段判断，非目标语言的段可保留原文并标 `confidence=low` | `notes` 写明 |
| 译文触发 `not_translated` | 多半是真漏译：回去补，不要放宽规则 | 修完重跑，不靠改检查过关 |

**永远不要**：为了过检查把数字改回去而不看原文、用同义词绕过术语表、把"不确定"写成确定、把整段略过当成"摘要"。

## 限制（如实）

- 不生成译文：**翻译由 Agent 完成**，脚本负责切段、约束与核验。这是刻意的分工——机器检查能证明"没漏没改"，但不能替译者理解领域。
- 术语抽取是启发式（缩写+展开、重复名词短语），不认识的术语需要人工补进 `glossary.csv`。
- 表格只把**表头**作为可译单元；表体单元格目前不逐格翻译（跨行跨列结构不可靠）。
- 图内文字按 `figure_text` 排除，不翻译。
- 扫描件不处理（交给 OCR）。
- 双语输出是 Markdown/CSV，不生成带排版的 Word/PDF。

## 自查清单（交付前）

- [ ] `checks.status` 是 `passed`，或每个 `failed` 都有对应 `uncertainty`
- [ ] `coverage.coverage_ratio` = 1.0，`missing` 为空
- [ ] `glossary.pass` 为真，`terms_checked` 与术语表条目数量级相符
- [ ] `issues_by_kind` 里没有 `number_lost` / `citation_lost` / `negation_lost`
- [ ] 抽 3 段，把 `page`/`bbox` 对回原文，确认段落边界没有挪位
- [ ] `needs_human` 里的段，`notes` 都写了具体原因
- [ ] 术语表随提交一起给出，别人能复现同一译名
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
