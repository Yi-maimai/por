# 对照实验：paper.md

同一篇论文、同一台机器、同一次运行；两臂只差在有没有这套流水线。

| 指标 | 无 Skill | 加载本 Skill | 差值 |
|-|-|-|-|
| 页数 | 8 | 8 | +0 |
| 带证据的页 | 0 | 8 | +8 |
| 证据链接数 | 0 | 8 | +8 |
| 带讲稿备注的页 | 0 | 8 | +8 |
| 渲染预览数 | 0 | 8 | +8 |

- 计划校验：baseline 无此项；skill = 通过
- 耗时：baseline 0.0 s / skill 5.18 s
- 页面标题示例：baseline ['层状钙钛矿太阳能电池的界面钝化与载流子寿命：一项模拟研究', '摘要', '1 Introduction']
　　　　　　　　skill ['层状钙钛矿太阳能电池的界面钝化与载流子寿命：一项模拟研究', '为什么还要研究厚度', '模型与扫描范围']

## 这个对照不证明什么

- it does not judge whether the slides are well argued; that needs a reader
- the baseline plan is naive by construction, so slide count alone favours the skill
- evidence links and previews are structural capabilities the baseline lacks entirely, so those deltas are not an accuracy measure
