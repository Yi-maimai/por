# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 21/21 checks passed
```

21 项里有 **10 项是"必须拒收"的反向用例**——一个只会放行的检查器等于没有检查：

```
PASS  checker rejects: quote not verbatim
PASS  checker rejects: evidence points at an unknown segment
PASS  checker rejects: claim has no evidence
PASS  checker rejects: claim number not in evidence
PASS  checker rejects: block invented a section
PASS  checker rejects: heading renamed away from the paper
PASS  checker rejects: limitation without evidence
PASS  checker rejects: card field left empty
PASS  checker rejects: generic template headings
PASS  checker rejects: duplicate claim ids
```

正向用例包括：完整笔记必须通过、骨架必须保留论文原标题、method 类必须要求 `conditions`。

## 2. 真实运行记录（**示例**）

ResNet（CVPR 2016，12 页）：

```bash
python scripts/segment.py  --input resnet.pdf --out work
python scripts/skeleton.py --segments work/segments.json
# 填 work/notes.json（13 个 block、5 条论断、4 个知识点、2 条局限）
python scripts/check_notes.py  --segments work/segments.json --notes work/notes.json
python scripts/render_notes.py --segments work/segments.json --notes work/notes.json --out out
```

结果：

```json
{"status": "ok", "blocks": 13, "claims": 5, "coverage": 1.0, "issues": {}}
```

骨架与论文的 13 个正文节一一对应，包括 `3.1. Residual Learning`、`4.2. CIFAR-10 and Analysis`、`A. Object Detection Baselines` 这些**论文自己的**小节名——不是 "Methods / Results"。

`notes.md` 节选（**示例**）：

```markdown
> 章节对齐：13/13 个正文节 · 检查状态：**passed**

| 字段 | 内容 |
|-|-|
| 数据 | ImageNet 2012（1000 类）、CIFAR-10、PASCAL VOC、MS COCO |
| 成立条件 | 配合归一化初始化与 BatchNorm；极深网络需在 34 层以上才有明显收益 |

## 3.2. Identity Mapping by Shortcuts
> 第 3 页 · 块 `n05` · 覆盖 11 段 · 角色 section
- **目的**：给出残差块的实现形式 y = F(x, {Wi}) + x
- **要点**：恒等捷径不增加参数与计算量；维度不匹配时用投影捷径
- 依据：`s0053`（第 3 页）　> We adopt residual learning to every few stacked layers.

| 编号 | 论断 | 证据 |
|-|-|-|
| c001 | 残差网络可加深到 152 层，其集成在 ImageNet 上取得 3.57% 的 top-5 错误率 | `s0003`（第 1 页）；`s0165`（第 7 页） |
```

## 3. 检查器抓到的两处真错（**示例**）

第一次跑这份笔记时，检查器拦了两条：

| 报出的问题 | 我的原文 | 真相 |
|-|-|-|
| `claim_number_not_in_evidence: 128` | 写"约 128 万训练图像" | 原文是 `1.28 million`，证据里没有"128" |
| `evidence_page_mismatch` | 证据标第 1 页 | 该句在第 4 页 |

两处都是**笔记的错**，不是检查器的误报；改的是笔记。这段记录留着，说明"可核验"不是口号。

## 4. 换成自己的论文

1. `segment.py` 先看 `quality.verdict`——`unusable` 就别往下做；
2. `skeleton.py` 出骨架，确认 block 数与论文目录大体一致；
3. 按 `required_fields` 填字段，**先填 conditions 再填 findings**；
4. 每条论断写一句、挂一条逐字引文；
5. `check_notes.py` 修到 `passed`；
6. `open_questions` 写下这次没解决的事——那是下一篇阅读的入口。
