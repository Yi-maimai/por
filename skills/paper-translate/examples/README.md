# 示例（示意，不是正式案例结果）

本目录不放"标准译文"。示例分两部分：**自检用例**（验证检查器真的会报错）和**端到端演示记录**（一段 6 段的真实片段）。

## 1. 自检怎么跑

```bash
python scripts/selftest.py
# 21/21 checks passed
```

自检的重点是**反向用例**——一个永远判过的检查器等于没有检查，所以专门喂了 6 种错译，必须全部被抓到：

```
PASS  checker rejects: missing segment
PASS  checker rejects: number lost
PASS  checker rejects: citation lost
PASS  checker rejects: negation lost
PASS  checker rejects: glossary not applied
PASS  checker rejects: empty target
PASS  duplicate translation id detected
```

另有正向用例（一段正确的译文必须通过）、术语抽取（缩写与展开式）、题注判定（`Figure 3.` 是题注、`Table 1 shows` 不是）、参考文献切分。

## 2. 端到端演示（**示例**）

用 ResNet 论文的 6 段（标题、摘要标题、摘要正文、章节标题、图注、参考文献），术语表 6 条：

```bash
python scripts/segment.py --input resnet.pdf --out work
python scripts/glossary.py --segments work/segments.json          # 填好 term_zh
python scripts/render.py --segments work/segments.json --scaffold work/translation.jsonl
# 逐段填译文
python scripts/render.py --segments work/segments.json \
    --translation work/translation.jsonl --glossary work/glossary.csv --out out
```

输出：

```json
{"status": "ok", "segments": 6, "translated": 6, "checks": "passed",
 "issues": {}, "glossary_pass": true}
```

`out/bilingual.md` 节选（**示例**）：

```markdown
**s0001**（标题 · 第 1 页）

- 原文：Deep Residual Learning for Image Recognition
- 译文：用于图像识别的深度残差学习
- 译注：residual learning 按术语表锁定为"残差学习"

**s0011**（图表题注 · 第 1 页）

- 原文：Figure 1. Training error (left) and test error (right) on CIFAR-10 with
        20-layer and 56-layer "plain" networks. The deeper network has higher training
        error, and thus test error. Similar phenomena on ImageNet is presented in Fig. 4.
- 译文：图 1. CIFAR-10 上 20 层与 56 层"plain"网络的训练误差（左）与测试误差（右）。
        更深的网络训练误差更高，因而测试误差也更高。ImageNet 上呈现了类似现象，见图 4。
- 译注：plain 加引号保留；Fig. 4 译为"图 4"并保留编号
```

## 3. 一次真实的拦截记录（**示例**）

**32 段的真实翻译**（ResNet 第 1–2 页，9,361 字符）第一次跑检查时被拦下 6 处：

```json
{"status": "failed",
 "issues": {"number_order_changed": 3, "glossary_not_applied": 2,
            "length_ratio": 1, "qualifier_maybe_lost": 1, "unit_lost": 1}}
```

逐条核对后分成两类：

| 类型 | 具体问题 | 处置 |
|-|-|-|
| **译文的真错**（4 处） | 图注漏掉 `Fig. 4` 编号；"152 层 / 深 8 倍"的数字位置被写反；`SGD` 没给中文全称；`should` 的"本应"语气丢失 | 改译文 |
| **检查器的误报**（2 类） | `2015` 年份与 `[41]` 引用编号被当成必须保序的量；`e.g.` 里的 `g` 被当成单位"克" | 改规则：年份/引用/数据集名（`CIFAR-10`）不计入数量顺序；单字母单位移除 |

修完之后 `status=ok`、`glossary.pass=true`、覆盖率 1.0。

这段记录留着，是因为它同时说明两件事：**检查器能抓真错**，也**会误报，需要人来判**。把误报也写进文档，比声称"检查全对"更可信。

## 4. 换成自己的论文

1. `segment.py` 切段，检查 `counts.by_type`（`body` 不应为 0）；
2. `glossary.py` 生成候选，人工填 `term_zh`（这一步决定术语一致性）；
3. `render.py --scaffold` 出空译文骨架，逐段填；
4. `render.py` 正式渲染，按 `issues_by_kind` 修到 `passed`；
5. `needs_human` 里的段，在 `notes` 写清为什么拿不准。
