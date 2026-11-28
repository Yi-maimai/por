# `deck-plan.json` 字段说明

方案文件是本 Skill 的**唯一内容来源**：pptx 里出现的字，都来自这里；脚本不补写、不改写。
校验器 `validate_plan.py` 只接受符合本说明的文件。

## 顶层

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| `case_id` | string | 建议 | 与案例一致；缺省时由 `run_pipeline.py` 从 case 文件回填 |
| `paper` | object | 建议 | 见下；至少给 `title` |
| `narrative` | object | 可选 | `thesis`（全篇一句话）与 `arc`（页序骨架），只作记录与自检 |
| `limits` | object | 可选 | 覆盖默认阈值，见"阈值" |
| `theme` | object | 可选 | `{"font": "Microsoft YaHei"}`；模板模式下字体由模板决定，此字段仅在无模板时生效 |
| `slides` | array | 必填 | 页级方案，顺序即页序 |

## `paper`

| 字段 | 说明 |
|-|-|
| `title` | 论文标题，逐字；封面页需能对上（校验器会比对首页） |
| `authors` | 数组，取前 6 位即可 |
| `venue` | 期刊/会议/年份 |
| `short_cite` | 页脚用的短引，如 `Zhang et al., 2026`；为空则页脚只显示证据 |

## `slides[]`

| 字段 | 类型 | 必填 | 规则 |
|-|-|-|-|
| `id` | string | 必填 | 全篇唯一，如 `s1` |
| `layout` | enum | 必填 | `title` \| `section` \| `content` \| `figure` \| `table` |
| `title` | string | 必填 | 页面标题，≤30 宽字符；问句或名词短语，**不是主张的复读** |
| `claim` | string | 必填 | 本页唯一主张，≤46 宽字符；必须能被论文反驳 |
| `bullets` | string[] | 必填 | 1–4 条，每条 ≤42 宽字符；短语，可用 `**强调**` 标注重点 |
| `evidence` | object[] | 必填 | 1–3 条，见下 |
| `visual` | object | 条件 | `figure`/`table` 页必填：`{"type","unit","label"}`；可选 `image` 覆盖抽出的裁剪图 |
| `notes` | object | 必填 | 见下 |

### `evidence[]`

```json
{"unit": "fig:1", "page": 4, "quote": "原文逐字片段", "external": "可选：说明来自案例外部材料"}
```

| 字段 | 规则 |
|-|-|
| `unit` | `fig:N` / `tab:N` / `sec:N`（来自 `paper.json` 的 `units`/`sections`）或 `page:N`（整页兜底） |
| `page` | 与 `unit` 的页码一致；脚本以 `paper.json` 为准做二次核对 |
| `quote` | **逐字**摘自该页；空格、全半角、连字符差异被容忍，同义改写不被容忍。留空时校验器只给警告 `quote_missing`（仅页码级追溯） |
| `external` | 只有材料确实来自案例外（如导师口头补充）才用；会在报告里标 `evidence_external` |

### `notes`

| 字段 | 说明 |
|-|-|
| `transition` | 从上一页怎么接过来，一句 |
| `emphasis` | 本页最想让听众记住的点 |
| `delivery` | 讲法提示（停顿、指图顺序、时间） |
| `qa[]` | 预判提问：`{"q","a","evidence"}`；`evidence` 填 unit id，便于追问时翻回原文 |

备注正文合计需 ≥40 宽字符，且与"标题+主张+要点"的词重合率 ≤60%（否则报 `notes_repeat`）。

## 阈值

默认值见 `validate_plan.py` 的 `DEFAULT_LIMITS`，可在 plan 的 `limits` 里覆盖：

| 键 | 默认 | 含义 |
|-|-|-|
| `max_slides` | 14 | 页数上限；案例给了 `max_slides` 时以案例为准 |
| `min_slides` | 6 | 少于它通常意味着主线没展开 |
| `max_claim_chars` | 46 | 主张宽度（CJK=1，拉丁=0.55） |
| `max_bullets` / `min_bullets` | 4 / 1 | 单页要点数 |
| `max_bullet_chars` | 42 | 单条要点宽度 |
| `max_title_chars` | 30 | 标题宽度 |
| `notes_min_chars` | 40 | 备注下限 |
| `notes_repeat_ratio` | 0.6 | 备注与页面文字的允许重合率 |
| `max_units_per_slide` | 3 | 单页证据条数上限 |

## 页序模板（按论文主线，不按段落）

| 页型 | 作用 | 常见错误 |
|-|-|-|
| `title` 封面 | 标题、作者、单位、场合 | 把摘要塞进封面 |
| `content` 问题 | 研究缺口，一句话说清"为什么还要做" | 抄 introduction 前三段 |
| `content` 方法 | 做法与关键设置（数据、参数、范围） | 把公式原样贴图 |
| `figure` 主结果 | 一图一主张，读数带单位 | 图注与正文编号错位 |
| `table` 支撑结果 | 表格只留关键行列，其余进备注 | 整表照搬导致字太小 |
| `content` 机制/对比 | 与基线、消融或已有工作的差别 | 把他人结果说成本文结果 |
| `content` 限制 | 主动交出边界 | 只写"未来工作"不写限制 |
| `content` 结论 | 一句可复述的带走句 | 重复结果页 |

## 与模板的配合

- 模板模式下列表项的 `layout` 只影响**挑哪个版式**（封面对 `Title Slide`，其余对 `Title and Content`），不影响内容。
- 模板没有独立"主张行"占位符时，`claim` 会作为正文第一段加粗前置——这会让主张与要点同框，属于已知降级，报告里记 `template_claim_in_body`。
- 模板自带示例页：`--template-mode layouts` 丢弃，`--template-mode deck` 保留并按页序填充前 N 页。
