---
name: paper-refs
description: "管理学术稿件的参考文献与引用：正文引用与文献表双向对账、重复条目归并、编号重排、四种样式导出（GB/T 7714/APA/IEEE/BibTeX）。用于引用核对、文献表整理、投稿前格式统一。不用于翻译或写作任务。"
---

## 1. 用途与触发条件

把稿件的正文引用与文献表**双向对上**：每个 `[n]` 都要有条目，每条都要被引用；顺带做去重归并、编号重排与样式导出。当任务涉及参考文献整理、引用核对、投稿前格式统一时调用。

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

本技能交付：`references.<style>.md`（按目标样式排好的文献表）、`references.bib`、`references.ris`、`citation_map.csv`（正文引用 → 条目映射），以及 `result.json`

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

### 步骤 1 · 读输入，先分清两样东西

读 `/input/task.md` 与 `/input/case.json`，然后在材料里找出**两样独立的东西**：

1. **文献表**：通常在以「References / 参考文献」开头的段落之后，一条一个编号；
2. **正文引用**：`[12]`、`(Zhang et al., 2019)`、`Fig. 3` 这类标记。

如果材料是结构化的 `refs.json`（含 `entries` 与 `in_text`），直接用。

### 步骤 2 · 切分文献表条目（机器可做）

按编号切分，注意三种难点：跨行续接、跨页续表、条目内出现句号。
**切不准的地方标 `split_confidence: medium`**，不要硬标 high。

### 步骤 3 · 双向匹配（机器做，这是核心）

- 正文 → 表：每个 `[n]` 找到对应条目，写 `in_text[].resolved_key`；找不到记 `null` 并计入 `dangling`。
- 表 → 正文：每条是否被引用；没被引用的计入 `uncited`。

### 步骤 4 · 去重归并（Agent 定、机器核）

判据只认两类：**同 DOI** 或 **同题名+年份**。满足才合并，并写 `merges[].reason`；
"看起来像"不算。合并后保留一条，其余记入 `merged_from`。

### 步骤 5 · 重排编号并导出

按正文首次出现顺序重排 `[n]`，同步更新 `citation_map.csv`，然后导出四种格式。

### 步骤 6 · 交付

跑 `python scripts/build_refs.py --refs <材料或 refs.json> --out /app/output --style <样式>`；
回填 `output_contract`，写 `self-check.md`（对账结果、悬空引用、未引用条目、切分不确定项）。

## 6. 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "style": "gbt7714 | apa | ieee | vancouver",
  "source": {"entries_in_list": 0, "citations_in_text": 0},
  "summary": {"duplicates": 0, "merged": 0, "dangling": 0, "uncited": 0},
  "entries": [{"key": "[1]", "position": 1, "authors": "string|null", "year": "1994|null",
               "title": "string|null", "venue": "string|null", "doi": "string|null",
               "split_confidence": "high|medium", "merged_from": [3]}],
  "in_text": [{"marker": "[3]", "page": 2, "resolved_key": "[3]|null"}],
  "merges": [{"entries": [3, 7], "reason": "same DOI"}],
  "verification": {"see": "第 7 节"},
  "uncertainty": ["切分不确定的条目、无法解析的 DOI"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `entries[].text` | 保留逐字原文，格式化版本另存 |
| `in_text[].resolved_key` | 找不到就 `null`，并计入 `summary.dangling` |
| `merges[].reason` | 只能是 `same DOI` / `same title+year` |
| `summary` 四个计数 | 必须与 `entries`/`in_text`/`merges` 自洽 |

## 7. 逐项核验表（写进 `verification`，每项带 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 正文→表 | 每个 `[n]` 是否有条目 | `pass` / `dangling` |
| 表→正文 | 每条是否被引用 | `pass` / `uncited` |
| 编号连续 | 有无跳号/重号 | `pass` / `gap` / `duplicate` |
| 去重 | 有无同 DOI 或同题名+年 | `pass` / `duplicates_found` |
| 字段完整 | 作者/年/题名/出处 | `complete` / `partial_fields` |
| 样式合规 | 输出是否符合目标样式 | `pass` / `deviates` |

## 8. 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 文献表跨页续行 | 条目以数字结尾且下段无新编号 | 合并为一条，标 `medium` | `partial` |
| 正文引用缺条目 | `[n]` 无对应 | 保留 `[n]` 并计入 `dangling`，不虚构条目 | `partial` |
| 条目缺字段 | 无作者/无年份 | 留 `null`，样式输出用 `[s.n.]` 占位 | `partial` |
| 样式冲突 | 案例要求与默认不同 | 以 `case.json` 为准，写进 `uncertainty` | `ok` |

## 9. 自查清单（交付前逐条过）

- [ ] 正文每个 `[n]` 都能找到条目（或明确标 `dangling`）
- [ ] 每条文献都被引用（或明确标 `uncited`）
- [ ] 合并都有可复核的判据（DOI / 题名+年）
- [ ] 编号连续、无重号
- [ ] 四种格式导出完整
- [ ] `output_contract` 字段齐全

## 10. 随附脚本（可选加速器，不是必需品）

以本技能目录为根（运行时即 `/skills/weekly-skill`）。**能跑就跑，跑不起来按第 5 节自己做。**

| 路径 | 用途 | 缺失/失败时 |
|---|---|---|
| `scripts/extract_refs.py` | 从稿件里抽出文献表与正文引用 | 自己抽，但保留原文 |
| `scripts/build_refs.py` | 对账 + 去重 + 导出 | 自己按步骤 3–5 做 |
| `scripts/selftest.py` | 30 项自检 | 不影响交付 |

## 11. 诚实性

- 材料不足、互相冲突、需人工确认处明确标注，不硬编、不假装成功。
- 无法完整交付时先保存诚实的部分结果，再增量改进。
- 不伪造缺失的软件状态、不编造数据或基准分数。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
