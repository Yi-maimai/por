# 示例（示意，不是正式案例结果）

`example-input/paper.md` 是**自造**的示例论文：一段关于"界面钝化层厚度 → 载流子寿命 / 开路电压"的模拟研究。数据、作者、机构均为虚构，只用来验证 Skill 能端到端跑通。

`example-plan.json` 是这份论文的 8 页方案，可以作为写自己方案的参照。

## 跑一遍

```bash
python scripts/run_pipeline.py \
  --case examples/example-input/case.json \
  --input-dir examples/example-input \
  --workdir /tmp/p2d/work --out /tmp/p2d/out \
  --plan examples/example-plan.json
```

## 示意输出（节选，**示例**）

```
case_id : example-001
status  : ok | partial        # 无 LibreOffice 时是 partial，并在 uncertainty 写明
slides  : 8
artifacts:
  deck         /tmp/p2d/out/deck.pptx
  pdf          /tmp/p2d/out/preview/deck.pdf
  preview_dir  /tmp/p2d/out/preview
  evidence-map /tmp/p2d/out/evidence-map.md
```

页级证据表（`evidence-map.md` 的开头）：

| 页 | 主张 | 证据 | 原文字段 |
|-|-|-|-|
| 1 | 层状钙钛矿太阳能电池的界面钝化与载流子寿命：一项模拟研究 | page:1 p.1 | 一项模拟研究 |
| 2 | 界面钝化与寿命之间缺少定量关系 | sec:1 p.1 | 但厚度与寿命之间的定量关系仍不清楚 |
| 4 | 开路电压随厚度单调上升至 1.11 V | fig:1 p.1 | 如图 1 所示，钝化层厚度增加时开路电压单调上升，在 12 nm 处达到 1.11 V。 |

演示页的版式（无模板时的内置网格）：

```
┌──────────────────────────────────────────────────────────┐
│ 主结果：电压随厚度上升                                   │  28pt 粗体
│ ──────────────────────────────────────────────────────── │  细分隔线
│ 开路电压随厚度单调上升至 1.11 V                           │  17pt 主色（本页唯一主张）
│                                                          │
│ 12 nm 处达到 1.11 V                    ┌───────────────┐ │  20pt 要点
│ 误差棒为 3 次重复标准差                 │ 【图待补】      │ │
│                                        │ Figure 1·p.1  │ │  虚线占位框（无裁剪图时）
│                                        └───────────────┘ │
│ 示例论文 2026  证据 / Evidence: Fig. 1 (p.1)          4  │  9pt 页脚 + 页码
└──────────────────────────────────────────────────────────┘
```

讲稿（写入 pptx 的备注页）：

```
【承接】进入主证据页：先指图，再读数，最后给判断。
【强调】强调“单调上升”而不是“显著提升”，因为这是模拟结果。
【讲法】读数时说清单位与位置，避免把误差棒当成置信区间。
【可能被问】1.11 V 是实验值吗？
【答】不是，这是示例参数下的模拟结果，原文表述为模拟开路电压。（证据：fig:1）
【证据定位】fig:1 p.1
```

## 换成你自己的论文

1. 放 `paper.pdf` 与（可选）`case.json` 到同一目录；
2. `--scaffold` 生成骨架，按 `references/deck-plan-schema.md` 逐页填写；
3. 跑 `run_pipeline.py`，若校验报错，照着 `errors[].check` 改 plan（见 `references/failure-playbook.md`）。
