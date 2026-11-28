# 对照实验：bert-1810.04805.pdf

同一份文件、同一台机器、同一次运行；两臂只差在有没有这个 Skill。

| 指标 | 无 Skill（baseline） | 加载本 Skill | 差值 |
|-|-|-|-|
| 章节数 | 0 | 24 | +24 |
| 表格数 | 0 | 3 | +3 |
| 表格单元格数 | 0 | 104 | +104 |
| 参考文献（regex 命中 / 结构化条目） | 0 | 61 | 口径不同，见下 |
| 带字段的条目 | 0 | 57 | +57 |
| 公式数 | 0 | 2 | +2 |
| 图数 | 0 | 5 | +5 |
| 段落数 | 0 | 475 | +475 |

- 阅读顺序：baseline = content-stream order (columns interleaved)；skill = column-aware (bands between spanning lines, then column-major)
- 输出文本覆盖：1.0
- 耗时：baseline 0.51 s / skill 1.71 s

## 这个对照不证明什么

- it does not score correctness against a human gold outline; it counts what each arm produces and how it is structured
- the baseline cannot produce tables or reference fields at all, so those deltas are structural, not a measure of the skill's accuracy
- the baseline reference count is a regex over every [n] in the text, so it also counts in-text citations; the two counts are not the same kind of thing
- timing is wall clock on one machine and will move with hardware
