---
name: paper-to-academic-deck
description: "把一篇论文变成可放映、可编辑、可核验的学术 PPT：先抽主线（问题—方法—证据—结论），再一页一个主张地排页，每页挂上论文里的图/表/节定位，写出不重复页面文字的讲解备注，用给定模板的母版版式生成 pptx，并核对页数、数字与出处。用于组会/答辩/会议汇报的从论文到幻灯片。不用于论文精读结论生成、图形美化与写作润色。"
---

## 1. 用途与触发条件

论文是连续叙述，PPT 是页级表达。**这不是"把段落切成行"，而是一次结构重写。**

适用：从一篇论文/研究材料做汇报幻灯片（组会、答辩、会议）。
不适用：替读者得出论文没有的结论、美化图形、润色写作。

**三条不能破的底线**（题面点名）：

1. **页面上的每个数字都必须是论文里逐字出现的**——搬运中改写数值/单位是最严重的失分；
2. **每页必须挂证据**：图号、表号或节名，讲第三页时引用的图必须真的存在；
3. **模板不能覆盖**：用给定模板的母版与版式，不另起文本框、不改标题页脚配色。

## 2. 输入

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id`、`slide_count`/`max_slides`、`title`、受众与时长、`output_contract` |
| `/input/*.pptx` | **给定的可编辑模板**（母版/版式） |
| `/input/*.pdf` 或 `*.md` | 论文原文 |

## 3. 标准流程

### 步骤 1 · 读论文，抽主线

脚本按标题切节（Markdown 标题或 "1. 引言" 这类编号行），每节取**带数字或结论动词**的句子作为候选主张。
主线顺序固定：问题 → 方法 → 结果 → 限制。**不按段落顺序搬运。**

### 步骤 2 · 排页：一页一个主张

| 页 | 内容 |
|---|---|
| 1 | 标题页：论文题目 + 汇报场景 |
| 2..n | 每页一个主张作标题，2–3 条支撑要点作正文，**要点不与标题重复** |

页数上限由 `slide_count` 决定；超出就按"每节最多 2 页"压缩，而不是删节。

### 步骤 3 · 生成 PPTX（用模板，不新建版式）

```bash
python scripts/deck.py --input /input --out /app/output --case /input/case.json
```

- 打开模板 → 复用其版式（标题页 / 标题和内容）；
- 只往**占位符**里写东西，不新增文本框，母版与页脚因此保持不变；
- 每页写入讲解备注：说明这页要讲什么、过渡到哪、被追问时补什么证据，**不复述页面文字**。

### 步骤 4 · 核对

| 检查 | 说明 |
|---|---|
| `numbers_verbatim_from_paper` | 页面数字逐个回查原文，找不到就拒绝 |
| `body_slides_carry_evidence` | 除标题页外每页必须有证据 id |
| `evidence_ids_resolve` | 证据 id 必须能在证据表里找到 |
| `notes_not_repeating_bullets` | 备注不能是页面文字的复读 |
| `bullets_not_repeat_title` | 正文不能等于标题 |
| `slide_count_within_limit` | 不超页数 |
| `deck_saved` | pptx 真的写出 |
| `preview_rendered` | 有 LibreOffice 出 PDF；没有就按计划渲染 PNG 并**标注非 pptx 渲染** |

### 步骤 5 · 交付

`deck.pptx` + `plan.json`（页级结构）+ `evidence_map.csv`（页 → 证据 → 出处）+ `result.json`。
若某项没过，写进 `uncertainty`，不要静默通过。

## 4. 输出字段

| 字段 | 含义 |
|---|---|
| `paper` | 文件名、字符数、节数 |
| `deck` | pptx 名、页数、模板名、可用版式、每页报告（版式/占位符/警告） |
| `evidence[]` | 证据 id → 章节 → 原文引用 |
| `checks[]` / `verification` | 逐项检查与总判定 |
| `preview` | 预览类型（pdf / plan-rendered）与文件 |
| `artifacts` | 各产物路径 |
| `uncertainty[]` | 未做/做不好的部分 |

## 5. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 论文无法取文本（扫描版 PDF） | 明确失败，不编内容 | `failed` |
| 没有模板 | 用 python-pptx 默认版式，并在 `uncertainty` 说明 | `partial` |
| 无 LibreOffice | 用计划渲染预览并标注 `plan-rendered` | `partial` |
| 页数超限 | 按每节 2 页压缩，不删结论 | `partial` |
| 版式缺占位符 | 记录 `warnings`，不偷偷加文本框 | `partial` |
| 正文可能溢出 | 记录警告，提示改短或换双栏版式 | `partial` |

## 6. 随附文件

| 路径 | 用途 |
|---|---|
| `scripts/deck.py` | 读论文 → 排页 → 生成 pptx → 校验 → 预览 |
| `scripts/selftest.py` | 10 项自检（含"编造数字必须被拒""无证据页必须被拒"） |
| `references/deck-plan-schema.md` | `plan.json` 字段与复用方式 |

## 7. 诚实性

- 数字逐字回查，找不到就拒绝，不"四舍五入"凑；
- 备注写"怎么讲"，不写"再念一遍";
- 预览不是 pptx 渲染时就标注 `plan-rendered`，不冒充；
- 模板没给就说明用的默认版式。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
