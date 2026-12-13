# 图件说明 · cleaned.csv

![图 1](figures/figure1.svg)

**图 1. value 按 group 的分布；数据来源 cleaned.csv（20 行）。**

## 为什么选这个图型

- group 是分类、value 是数值：比较类别的量级用条形
- 备选与不选的理由：饼图不适合这张表（类别多于 3 个或需要比较精确数值）；时间序列图不适用（没有时间字段）。

## 编码与标注

- 位置/长度：bar height from zero
- 颜色：series (Okabe-Ito)（色盲与灰度均可辨）
- 轴标目：x = `group`，y = `value`
- 误差线：none (no replicate data supplied)
- 样本量：已在图上标注（共 19 个数据点）

## 导出规格

- 矢量：`figure1.svg`（SVG，可无损缩放）
- 位图：`figure1.png`（300 dpi）
- 画布：85 mm × 82 mm（单栏宽度）
- 字体：Noto Sans CJK SC, Source Han Sans SC, Microsoft YaHei, SimHei, PingFang SC, sans-serif

## 自检

- axis_labels_present: PASS — x=group y=value
- unit_declared: FAIL — no unit declared in the dictionary; recorded in uncertainty instead of invented
- bar_baseline_zero: PASS — bars start at zero by construction
- colour_blind_safe_palette: PASS — Okabe-Ito palette
- n_annotated: PASS — 19 points plotted
- vector_output: PASS — SVG written (scalable, text-based)
- raster_300dpi: PASS — PNG at 300 dpi
- figure_width_mm: PASS — 85 mm
- rows_plotted_le_input: PASS — points=19 rows=20
