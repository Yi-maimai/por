# 数据质量报告 · measure_lead.csv

- 输入：6 行 × 5 列；编码 utf-8-sig（utf-8-sig decoded cleanly）；分隔符 ','
- 输出：5 行（按主键 sample_id 剔除重复 1 行）
- 单元格修复 3 处；缺失 3 个；异常标记 0 个；QC 标记 4 个

## 字段级问题清单

| 字段 | 缺失 | 缺失率 | 数值样本 | 异常 | 缺失类型明细 |
|---|---|---|---|---|---|
| sample_id | 0 | 0.0% | 0 | 0 | — |
| date | 0 | 0.0% | 0 | 0 | — |
| lead_conc | 2 | 33.3% | 3 | 0 | sentinel=1, below_detection=1, not_tested=1 |
| ph | 1 | 16.7% | 5 | 0 | not_recorded=1 |
| note | 0 | 0.0% | 0 | 0 | — |

## 自检

- missing_counts_match_cleaned_table: PASS — ok
- every_change_has_a_rule: PASS — 3 changes
- no_missing_value_was_imputed: PASS — missing cells stay empty
- flagged_rows_exist: PASS — 4 rows flagged

> 缺失值按题面要求只标记、不填补；本报告所有数字均可在 `cleaned.csv` 与 `issues.csv` 中复算。
