# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 29/29 checks passed
```

**15 项"必须拒收"**：

```
PASS  checker rejects: a cliché opening
PASS  checker rejects: a gap with no marker
PASS  checker rejects: a gap with no citation
PASS  checker rejects: no gap paragraph at all
PASS  checker rejects: related work without groups
PASS  checker rejects: a group with one paper
PASS  checker rejects: a group with no comparison
PASS  checker rejects: a group citing outside the pool
PASS  checker rejects: a claim with no evidence
PASS  checker rejects: an unmarked strong claim
PASS  checker rejects: a citation invented
PASS  checker rejects: a contribution without a mapping
PASS  checker rejects: a contribution pointing at nothing
PASS  checker rejects: a contribution with a number the paper lacks
PASS  checker rejects: a must-cite paper left out
PASS  checker rejects: no contributions section
```

**4 项"不能误报"**：

```
PASS  an acronym reference matches its full record
PASS  a gap claim is exempt from lexical matching
PASS  citations render in pool order
PASS  coverage marks must-cite entries
```

## 2. 真实运行记录（**示例**）

ResNet 引言：5 段（背景 / 问题 / 相关工作 / 空白 / 贡献），2 个主题分组，3 条贡献。

```bash
python scripts/build_intro.py --intro intro.json --pool pool.json --out out
```

```json
{"status": "ok", "paragraphs": 5, "groups": 2, "contributions": 3,
 "coverage": 1.0, "issues": {}}
```

`introduction.md` 节选（**示例**）：

```markdown
VGG showed that stacking 16 to 19 layers improves ImageNet accuracy over the 8-layer baseline of that period [3].

VGG accuracy saturates beyond 19 layers even though the deeper models remain under-parameterised [3]. Batch normalisation accelerates convergence but does not remove the increase in training error observed at large depth [5].

Work on shortcut connections attacks the same obstruction from a different angle: Highway networks add gated paths so that information can bypass a block, whereas residual learning uses parameter-free identity paths [1,4].

Neither line of work explains why training error grows with depth once normalisation is in place, and neither reports a network that is both deeper and easier to optimise than its shallower counterpart [3,4]. Residual learning closes that gap by making the identity map the default behaviour of a block, so added depth cannot degrade training error in principle [1].
```

注意最后一段：空白句标为 `author-judgment`、但**引了两条文献**说明"前人做到哪、做不到哪"——这正是 `说得实` 想要的形态。

## 3. 检查器两次误报（**示例**）

| 报出的问题 | 真相 | 改了什么 |
|-|-|-|
| `weak_topical_match` ×5 | 句中写的是 **VGG / Highway**，标题是 "Very deep convolutional networks" / "Highway networks"，词汇几乎不重叠 | **改检查器**：匹配用整条记录（标题 + finding + limitation + venue + 第一作者），而不是只比标题 |
| `weak_topical_match` ×2（空白句） | 空白句天然不与被引文献共享措辞——它说的是"前人没做到什么" | **改检查器**：`gap` 段与 `author-judgment` 句豁免主题匹配，并在文档里写明理由 |

两次都是检查器的误报。**误报必须修**，否则使用者会学会忽略它。

## 4. 换成自己的稿子

1. 先把文献池准备好（`id` + `title` + `finding` + `limitation`），标出 `must_cite`；
2. 背景从**具体问题**写起，不要"广泛关注"；
3. 相关工作分 2–3 组，每组一句比较（维度 + 取舍 + 前人做不到什么）；
4. 空白写成"前人做到哪（引用）→ 然而做不到什么（判断）"；
5. 贡献逐条写，每条 `maps_to` 到章节/图/结果；
6. `build_intro.py` 跑到 `passed`，再按 `claims.csv` 抽 3 句回原文核对。
