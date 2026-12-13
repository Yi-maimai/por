---
name: scientific-figure-builder
description: "把一张科研数据表做成可投稿的图件：按数据结构与分析目的选图型，决定编码映射，生成带轴标目/单位/图例/样本量的 SVG（矢量）与 300 dpi PNG，并附可复跑的绘图代码、图注与逐元素自检。用于论文插图、报告图件、数据可视化出图。不用于统计建模、图像后期美化与论文写作。"
---

## 1. 用途与触发条件

数据表 → 图件，且**图上的每个元素都能回溯到源数据**。

适用：分类比较、分布、相关、时间趋势、分组对比的出图与导出。
不适用：统计建模、假设检验、图像美化、论文写作。

**四条原则**（题面点名）：

1. **图型由数据结构决定**，不是由喜好决定；选错（如无序分类用饼图、时间序列用并列柱）比重画更糟；
2. **轴、单位、图例、样本量必须齐**，误差线要写清是 SD / SEM / CI；
3. **配色在灰度与色觉障碍下可辨**（本 Skill 固定用 Okabe-Ito 调色板）；
4. **导出即可用**：矢量优先，位图 ≥300 dpi，画布按单栏宽（85 mm）。

## 2. 路径与环境

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id` 与 `output_contract` |
| `/input/task.md` | 任务说明与验收标准 |
| `/input/` 其他 | 数据表（CSV/TSV）或 SQLite；可选数据字典（含单位） |
| `/app/output` | 交付目录（`figures/` 下放图） |

## 3. 交付物与三条铁律

| 产物 | 内容 |
|---|---|
| `figures/figure1.svg` | **矢量图**（文本可 diff，可无损缩放） |
| `figures/figure1.png` | **300 dpi 位图**（Pillow 可用时） |
| `figure_notes.json` | 图型与理由、编码映射、轴与单位、导出规格、**绘制数值** |
| `report.md` | 图注 + 选型理由 + 自检结果 |
| `result.json` | `case_id`、字段类型、图件信息、自检、`output_contract` |

1. **契约**：逐字段回填 `output_contract`；拿不到填 `null` 并写进 `uncertainty`。
2. **早落盘**：先写 `{case_id, status:"partial"}` 骨架。
3. **如实**：没有误差列就不画误差线、没做检验就不标显著性、单位不明就不编。

## 4. 步骤 0 · 立刻落盘

```bash
mkdir -p /app/output/figures /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

## 5. 标准流程

### 步骤 1 · 读输入，分清字段类型

读 `task.md` 与 `case.json`，`ls /input` 看有没有数据字典（单位）。判定每列是**数值**、**分类**还是**时间**——这一步决定图型。

### 步骤 2 · 出图（一条命令）

```bash
python scripts/viz.py --input /input --out /app/output --case /input/case.json
```

脚本按以下规则自动选型：

| 数据结构 | 图型 | 理由 |
|---|---|---|
| 分类 + 数值 | 条形图（类别 >12 时横向） | 比较量级，长度编码最准确 |
| 分类 × 分类 + 数值 | 分组条形 | 同时看两个维度 |
| 两个连续变量 | 散点图 | 相关关系 |
| 单个连续变量 | 直方图 | 分布形态 |

**不推荐且不生成**：饼图（角度难比较）、3D（透视失真）、双 Y 轴（易误导）。

### 步骤 3 · 核对图上的每个元素

打开 `figure_notes.json`，逐项确认：

- 轴标目是否与字段名一致，单位是否来自字典（没有就留空并写进 `uncertainty`）；
- 条形图是否从 0 起（`y_zero_baseline: true`）；
- 样本量是否标注（图上 `n=` 与 `values[].n` 一致）；
- 误差线：`annotations.error_bars` 为 `none` 时**图上不应出现误差线**；
- 显著性标记：没做检验就不许出现星号。

### 步骤 4 · 交付

确认 `verification.checks` 全 PASS（轴标目、单位、零基线、色盲配色、样本量、矢量、300dpi、画布宽度、点数不超过行数）；否则按 FAIL 项修正后重跑。回填 `output_contract`，更新 `status`。

## 6. 输出字段（平铺）

| 字段 | 含义 |
|---|---|
| `case_id` / `status` | 标识与状态 |
| `dataset` | 来源、编码、分隔符、行列数 |
| `fields` | 数值列、分类列 |
| `figure` | 图型、理由、svg/png 文件名、绘制点数 |
| `verification.checks[]` | 9 项元素级自检 |
| `artifacts` | 各产物路径 |
| `uncertainty[]` | 未画误差线/未标显著性/单位不明等原因 |

## 7. 检查项（发现问题记 warning，不阻断）

| 检查 | 发现问题时 |
|---|---|
| 轴标目缺失 | 补上再出图 |
| 单位缺失 | 记入 `uncertainty`，不编造单位 |
| 类别过多（>12） | 自动转横向条形 |
| 字体缺失 | PNG 用默认字体并注明；SVG 不受影响 |
| 点数与行数不符（异常聚合） | 记 warning 并说明聚合方式 |

## 8. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 无可作图的数值列 | 明确 `failed`，列出表头 | `failed` |
| SQLite 无表 | 报错，不编数据 | `failed` |
| 中文列名/值 | 用 CJK 字体族渲染，PNG 找不到字体时注明 | `ok`/`partial` |
| 缺 Pillow | 只交付 SVG（矢量，仍可用），注明未生成位图 | `partial` |
| 类别极多 | 横向条形或只画 Top-N 并说明 | `partial` |

## 9. 随附脚本

| 路径 | 用途 | 跑不起来时 |
|---|---|---|
| `scripts/viz.py` | 读取 → 选型 → 绘制（SVG+PNG）→ 自检 | 按第 5 节手工出图，仍要交自检 |
| `scripts/selftest.py` | 14 项自检（含图型选择与产物存在性） | 可跳过，但要注明 |

## 10. 诚实性

- 不画没有数据支撑的误差线、显著性标记与趋势线。
- 单位、样本量、聚合方式（均值/中位数）全部写明。
- 配色与字号选择写进 `figure_notes.json`，便于他人复用。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
