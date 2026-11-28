# 字段说明与失败处置

## 1. `pool.json`（文献池）

```json
{"entries": [
  {"id": "he2016", "title": "Deep residual learning for image recognition",
   "authors": ["He K"], "year": "2016", "venue": "CVPR", "must_cite": true,
   "finding": "residual networks reach 3.57% top-5 error",
   "limitation": "does not explain why 1000-layer models degrade"}
]}
```

| 字段 | 必填 | 说明 |
|-|-|-|
| `id` | 是 | 正文引用用的键 |
| `title` | 是 | 与 `finding`/`limitation`/`venue`/第一作者一起构成**匹配文本**，用于主题匹配 |
| `must_cite` | 否 | 为真时，未被引用即 `must_cite_missing`（硬失败） |
| `finding` / `limitation` | 建议填 | 相关工作比较时要用到；也是缩写匹配（VGG、Highway）能对上的关键 |

> 缩写（VGG、ResNet）与全称标题往往没有共同词，所以匹配用的是**整条记录**而不是标题。这是本项目里唯一需要池侧配合的设计。

## 2. `intro.json`（**由 Agent 填写**）

| 字段 | 说明 |
|-|-|
| `paper.title` | 论文标题（渲染用） |
| `fact_base.sections/figures/results/tables` | 本文的事实底稿；贡献的 `maps_to` 与数字都要能在这里找到 |
| `paragraphs[].role` | `background` / `problem` / `related` / `gap` / `contributions` / `roadmap` |
| `paragraphs[].sentences[]` | `{text, claim_type, citations[], result?}` |
| `groups[]` | `{theme, papers[], comparison}`；`comparison` 必须写出比较维度与取舍 |
| `contributions[]` | `{text, maps_to{section/figure/result/table}}` |

`claim_type`：

| 值 | 含义 | 是否必须有引用 |
|-|-|-|
| `prior-work` | 转述他人工作 | 是 |
| `background-fact` | 领域事实 | 是 |
| `limitation` | 他人工作的局限 | 是 |
| `author-judgment` | 作者判断（空白、权衡） | 否，但所在段必须至少引一条 |
| `own-result` | 本文结果 | 否，但要有 `result` 或含 "our" |

## 3. `checks.json`

| 键 | 含义 | 严重度 |
|-|-|-|
| `cliche_opening` | 空转开篇 | 硬失败 |
| `gap_missing` | 没有空白段 | 硬失败 |
| `gap_without_marker` | 空白段没有"然而/尚未/局限"类标记 | 硬失败 |
| `gap_without_citation` | 空白段不引任何文献 | 硬失败 |
| `related_not_grouped` | 相关工作没有分组 | 硬失败 |
| `group_without_comparison` | 组内没有比较陈述 | 硬失败 |
| `group_paper_not_in_pool` | 组里引用了池外文献 | 硬失败 |
| `claim_without_evidence` | 论断无引用也无本文证据 | 硬失败 |
| `citation_not_in_pool` | 引用了池外文献 | 硬失败 |
| `contribution_not_mapped` | 贡献没有 `maps_to` | 硬失败 |
| `contribution_target_unknown` | `maps_to` 里的位置在 `fact_base` 找不到 | 硬失败 |
| `contribution_number_not_in_facts` | 贡献里的数字本文没有 | 硬失败 |
| `must_cite_missing` | 必引文献没被引用 | 硬失败 |
| `contributions_missing` | 没有贡献段 | 硬失败 |
| `role_unknown` / `claim_type_unknown` | 角色/论断类型不在词表 | 硬失败 |
| `background_without_citation` | 背景句无引用 | 提示 |
| `unmarked_strong_claim` | 强断言未标为作者判断 | 提示 |
| `group_too_small` | 组内少于 2 篇 | 提示 |
| `group_uncompared` | 比较陈述里没有比较/局限标记 | 提示 |
| `group_without_limitation` | 比较里没提前人局限 | 提示 |
| `laundry_list` | 句子只是罗列文献 | 提示 |
| `weak_topical_match` | 句子与被引文献主题词重叠低（空白段豁免） | 提示 |

## 4. 失败处置手册

### `cliche_opening`
删掉整句，直接从**具体问题**开始：谁在什么任务上做到了什么，卡在哪。开篇不需要"重要性"。

### `gap_without_marker` / `gap_without_citation`
空白必须写成"前人做了什么（有引用）→ 但做不到什么（然而/尚未）"。缺前者是凭空断言，缺后者是文献综述没有结论。

### `related_not_grouped` / `group_without_comparison`
把相关工作按**问题设定、方法路线、数据与评价**分成 2–3 组，每组写一句"它们之间的差别是什么、代价在哪里"。按时间顺序罗列不算分组。

### `laundry_list`
"Zhang et al. proposed A [3]. Li et al. proposed B [7]." 这种句子没有比较。合并成一句带对比的陈述。

### `claim_without_evidence`
两种处置：要么补引用，要么改成 `author-judgment`（如果是你的判断）。**不要为了过检查去贴一条不相关的引用**——那会变成 `weak_topical_match`。

### `contribution_target_unknown`
贡献写了 `Fig. 2` 但事实底稿里没有 `Fig. 2`。要么改贡献，要么补事实底稿（确认图号）。

### `must_cite_missing`
池里标了必须引的文献没引。要么补进相关的段落，要么在结果说明里写清为什么没引（例如主题不相关，那就该把它从 `must_cite` 里去掉）。

### 池不够用
明确写在 `needs_human` 里："池内缺 X 主题文献，相关工作无法支撑该组"。**不要编一条池外引用**——`citation_not_in_pool` 会拦，而且这是最不可接受的错误。

### 交付前
```bash
python scripts/selftest.py      # 29 项
```
再按 `SKILL.md` 自查清单逐条过。
