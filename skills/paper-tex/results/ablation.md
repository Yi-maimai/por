# 对照实验：同一份含缺陷的草稿

两臂产出的 `.tex` 完全相同；差别只在于**有没有跑检查**。

| 指标 | 无 Skill（只写出） | 加载本 Skill（写出并检查） |
|-|-|-|
| 注入缺陷数 | 3 | 3 |
| 主动报告的问题 | 0 | 8 |
| 命中注入缺陷 | 0 | 3 |
| 是否给出文件:行号 | 否 | 是 |
| 检查状态 | — | failed |

## 注入的三个缺陷

- `comment_swallows_text` — abstract: unescaped % comments out the rest of the sentence
- `undefined_reference` — Section~\ref{sec:results} has no matching \label
- `missing_package` — \toprule used while booktabs is not loaded

验证这些缺陷是真的：把检查器事后跑在 **baseline 的输出** 上，同样报出：

```json
{"undefined_reference": 1, "unused_label": 2, "uncited_bib_entry": 1, "missing_package": 3, "comment_swallows_text": 1}
```

也就是说 baseline 不是「没缺陷」，是「不看」。

## 这个对照不证明什么

- three defects are a small, hand-picked set; it measures whether the checker notices this class of problem, not how many problems exist in real drafts
- the baseline arm is not judged on taste: it produces the same .tex, it simply does not look for problems
- the preview is drawn from the source because this machine has no TeX engine; it is not the compiled PDF
