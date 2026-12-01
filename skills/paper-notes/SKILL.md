---
name: paper-notes
description: "把一篇论文读成结构化笔记：按章节归档，每条论断挂逐字原文与页码，并附量化结果表、概念表、局限与可复用要点。用于文献总结、阅读笔记、论文速读、组会汇报准备。不用于翻译或写作任务。"
---

## 1. 用途与触发条件

把一篇论文读成**可核对**的结构化笔记：论文卡片、按节归档的要点、每条论断的逐字证据、量化结果表、概念表、局限与开放问题。当任务涉及文献总结、阅读笔记、论文速读时调用。

## 2. 运行环境与路径约定

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、`output_contract`、材料清单与约束 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录，中间产物放这里 |
| `/app/output` | 交付目录：`result.json` + 本技能的主产物 |

路径以实际挂载为准，不存在时回退到当前目录下同名目录。**先 `ls` 看清输入，再动手。**

**铁律：读实际文件，不凭标签臆断。** 不新增材料外事实，不依据错误的领域标签补造数据。

## 3. 交付物与 result.json 的三条铁律

本技能交付：`notes.md`（按节归档的笔记正文）、`notes.csv`（逐条论断表）、`self-check.md`（自检摘要），以及 `result.json`

**铁律一：逐字段回填 `case.json` 的 `output_contract`。** 键名以契约为准，一个不多一个不少；拿不到就填 `null` 并在 `uncertainty` 里说明原因。

**铁律二：早落盘、增量补全。** 读完输入立刻写出骨架，之后每完成一步更新一次。任何时刻被打断，`/app/output` 里都要有能读的结果。

**铁律三：状态如实。** `status` 只能是 `ok` / `partial` / `failed`；`partial` 必须写清缺什么、为什么、可人工接管的位置。

## 4. 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

## 5. 标准流程

### 步骤 1 · 读输入，判断材料形态

读 `/input/task.md` 与 `/input/case.json`：`case_id`、`output_contract`、材料文件。先 `ls /input` 确认是 PDF、markdown 还是 docx。

### 步骤 2 · 切段（机器做）

优先用随附脚本（它会把 PDF 切成带 `id`/`page`/`section_id` 的段落）：

```bash
python scripts/segment.py --input <材料> --out /app/work/segments.json
```

脚本跑不起来就自己切：按标题分节，按段切分，每段给 `id`（`s0001`…）、`page`、`section_id`、`text`。
**切完先数一下段数与章节数**，写进 `result.json` 的 `stats`。

### 步骤 3 · 写笔记（Agent 做，这一步是核心）

产出 `notes.json`，六块内容：

1. `paper_card`：title / authors / year / venue / field / research_question / data / method / findings / limitations；缺的写 `null` 并记 `uncertainty`。
2. `blocks`：按章节分组，每组给 `block_id`、`section_id`、`heading`、`page`、`segment_ids`、以及该节的要点 `fields`。
3. `claims`：每条 `id`、`kind`（finding/method/problem/data/generalization）、`section_id`、`confidence`、`text`、`evidence[]`。
   **每条论断至少一条证据，`quote` 必须是该段原文的逐字子串，带 `page`。** 找不到原文就删掉这条论断，不要编。
4. `concepts`：术语 + 本篇语境下的定义 + `segment_id`。
5. `limitations`：论文自述的（`reported_in_paper: true`）和你读出的，都要带证据。
6. `open_questions`：论文没回答、但对读者重要的问题。

### 步骤 4 · 渲染并让脚本校验（机器做）

```bash
python scripts/render_notes.py --segments /app/work/segments.json --notes /app/work/notes.json --out /app/output
```

脚本会逐条校验 `quote` 是否真的出现在对应段落里，**对不上的会被拒收**（`evidence_quote_empty` / `evidence_quote_not_found`）。
被拒就回原文改，不要放宽规则。

### 步骤 5 · 补量化内容（Agent 做）

论文里的指标数值单独成表写进 `quant_results`：`metric / value / baseline / condition / page / quote`。
再写 `takeaways`：≥3 条别人做同类研究能直接用的要点。

脚本写的 `result.json` 要**只增不改**地合并这些字段：

```bash
python3 - <<'PY'
import json, pathlib
p = pathlib.Path('/app/output/result.json')
d = json.loads(p.read_text(encoding='utf-8-sig'))
d.setdefault('quant_results', []); d.setdefault('takeaways', []); d.setdefault('uncertainty', [])
p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
PY
```

### 步骤 6 · 写自检摘要并交付

写 `/app/output/self-check.md`：输入规模、论断数、证据齐全情况、量化表条数、未完成项、以及"与无 Skill 直接读论文相比多出什么"。
最后回填 `output_contract`，把 `status` 改成实际状态。

## 6. 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "stats": {"segments": 0, "sections": 0, "claims": 0, "coverage": 0.0},
  "paper_card": {"title": "string", "authors": "string|null", "year": "string|null",
                 "venue": "string|null", "field": "string|null",
                 "research_question": "string", "data": "string", "method": "string",
                 "findings": "string", "limitations": "string"},
  "blocks": [{"block_id": "n01", "section_id": "sec2", "heading": "Abstract",
              "page": 1, "segment_ids": ["s0003"], "fields": {"purpose": "string"}}],
  "claims": [{"id": "c1", "kind": "finding", "section_id": "sec6",
              "confidence": "high|medium|low", "text": "论断",
              "evidence": [{"segment_id": "s0047", "quote": "逐字原文", "page": 3}]}],
  "concepts": [{"term": "string", "definition": "string", "segment_id": "s0001"}],
  "limitations": [{"text": "string", "reported_in_paper": true, "evidence": []}],
  "open_questions": ["string"],
  "quant_results": [{"metric": "top-5 error", "value": "3.57%", "baseline": null,
                     "condition": "ensemble", "page": 2, "quote": "逐字原文"}],
  "takeaways": ["string"],
  "verification": {"see": "第 7 节"},
  "uncertainty": ["string"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `claims[].evidence[].quote` | 必须是该 `segment_id` 原文的逐字子串；空字符串等于无据 |
| `claims[].kind` | 只能是 finding/method/problem/data/generalization |
| `quant_results[].quote` | 同上，且 `page` 要与该段一致 |
| `paper_card` 的 10 个字段 | 缺的写 `null`，不许留空字符串 |
| `stats.claims` | 必须等于 `claims` 长度 |

## 7. 逐项核验表（写进 `verification`，每项带 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 证据逐字 | 每条 `quote` 是否是原文子串 | `pass` / `not_found` |
| 段落完整 | 是否有节被漏掉 | `pass` / `missing_section` |
| 量化表 | 数字是否与原文一致 | `pass` / `mismatch` |
| 页码 | 每条的 `page` 是否与该段一致 | `pass` / `wrong_page` |
| 论断类型 | 是否覆盖 finding/method/problem/data | `pass` / `narrow` |
| 概念定义 | 是否为本篇语境定义 | `pass` / `generic` |

## 8. 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 无文字层（扫描件） | 每页字符数≈0 | 走 OCR；失败则列页码并标未读 | `partial` |
| 段落切分失败 | 无标题结构 | 按段落切，`section_id` 统一 `sec0` 并说明 | `partial` |
| 论文无明确结论 | 找不到 finding 类陈述 | 如实写"材料未给出结论"，不编 | `partial` |
| 时间将尽 | 请求数接近上限 | 先交已完成的节与论断 | `partial` |

## 9. 自查清单（交付前逐条过）

- [ ] `result.json` 有 `case_id`，`output_contract` 每个字段有值或显式 `null`
- [ ] 每条论断都有逐字引文与页码，且脚本校验通过
- [ ] 章节覆盖完整，没有整节漏掉
- [ ] 量化结果表至少 3 条（论文有数值时）
- [ ] `self-check.md` 已写
- [ ] `status` 与实际完成度一致

## 10. 随附脚本（可选加速器，不是必需品）

以本技能目录为根（运行时即 `/skills/weekly-skill`）。**能跑就跑，跑不起来按第 5 节自己做。**

| 路径 | 用途 | 缺失/失败时 |
|---|---|---|
| `scripts/segment.py` | 把论文切成带页码与章节的段落 | 自己按标题/段落切 |
| `scripts/render_notes.py` | 渲染 + 逐字证据校验 | 自己写 notes.md，但也要人工核对引文 |
| `scripts/selftest.py` | 21 项自检 | 不影响交付 |

## 11. 诚实性

- 材料不足、互相冲突、需人工确认处明确标注，不硬编、不假装成功。
- 无法完整交付时先保存诚实的部分结果，再增量改进。
- 不伪造缺失的软件状态、不编造数据或基准分数。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
