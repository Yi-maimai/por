# 统计分析报告 · cleaned.csv

- 数据：20 行 × 5 列（csv），数值列 3 个，分类列 2 个
- 分析目标：outcome = `value`，group = `group`

## 描述统计

| 字段 | n | 缺失 | 均值 | 标准差 | 中位数 | IQR | 偏度 | 异常(IQR) |
|---|---|---|---|---|---|---|---|---|
| __row__ | 20 | 0 | 10.5 | 5.91608 | 10.5 | 9.5 | 0.0 | 0 |
| value | 19 | 1 | 11.147368 | 1.124163 | 10.6 | 2.0 | 0.1304 | 0 |
| replicate | 20 | 0 | 5.5 | 2.946898 | 5.5 | 5.0 | 0.0 | 0 |

## 假设检验与统计检验

- welch_t（two groups）：p = 1.475e-10；依据：both groups pass the normality check
- 假设检查 normality: 通过（control: p=1.0, treated: p=0.678342）
- 假设检查 variance_homogeneity: 通过（p=0.716454）

## 效应量与区间

- {"outcome": "value", "group": "group", "effect": "cohens_d", "d": -6.5678, "hedges_g": -6.2737, "ci95": [-8.8419, -4.2936], "pooled_sd": 0.32059}

## 解读

- welch_t: p = 1.475e-10，达到 0.05 显著性水平。
-   均值差 -2.106，95% CI [-2.42, -1.792]
- 效应量 Cohen's d = -6.5678（大效应），Hedges' g = -6.2737，95% CI [-8.8419, -4.2936]。
- 统计显著不等于实际重要：请结合效应量与区间宽度判断是否写进报告。

## 自检

- sample_sizes_not_larger_than_rows: PASS — rows=20
- p_values_in_range: PASS — 
- ci_contains_estimate: PASS — 
- n_matches_recount: PASS — [(20, 20), (19, 19), (20, 20)]
