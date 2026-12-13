# 统计分析报告 · measurement.csv

- 数据：32 行 × 4 列（csv），数值列 2 个，分类列 2 个
- 分析目标：outcome = `baseline_value`，group = `group`

## 描述统计

| 字段 | n | 缺失 | 均值 | 标准差 | 中位数 | IQR | 偏度 | 异常(IQR) |
|---|---|---|---|---|---|---|---|---|
| response_id | 32 | 0 | 8.5 | 4.683533 | 8.5 | 7.5 | 0.0 | 0 |
| baseline_value | 31 | 1 | 11.109677 | 1.090674 | 11.6 | 2.0 | -0.0999 | 0 |

## 假设检验与统计检验

- welch_t（two groups）：p = 6.448e-17；依据：both groups pass the normality check
- 假设检查 normality: 通过（control: p=0.704928, treated: p=0.978036）
- 假设检查 variance_homogeneity: 通过（p=0.593688）

## 效应量与区间

- {"outcome": "baseline_value", "group": "group", "effect": "cohens_d", "d": -6.5737, "hedges_g": -6.4022, "ci95": [-8.3552, -4.7922], "pooled_sd": 0.313309}

## 解读

- welch_t: p = 6.448e-17，达到 0.05 显著性水平。
-   均值差 -2.06，95% CI [-2.292, -1.828]
- 效应量 Cohen's d = -6.5737（大效应），Hedges' g = -6.4022，95% CI [-8.3552, -4.7922]。
- 统计显著不等于实际重要：请结合效应量与区间宽度判断是否写进报告。

## 自检

- sample_sizes_not_larger_than_rows: PASS — rows=32
- p_values_in_range: PASS — 
- ci_contains_estimate: PASS — 
- n_matches_recount: PASS — [(32, 32), (31, 31)]
