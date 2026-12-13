# 数据质量报告 · measurement.csv

- 输入：20 行 × 4 列；编码 utf-8-sig（utf-8-sig decoded cleanly）；分隔符 ','
- 输出：20 行（按主键 group,value,replicate,note 剔除重复 0 行）
- 单元格修复 2 处；缺失 1 个；异常标记 0 个；QC 标记 1 个

## 字段级问题清单

| 字段 | 缺失 | 缺失率 | 数值样本 | 异常 | 缺失类型明细 |
|---|---|---|---|---|---|
| group | 0 | 0.0% | 0 | 0 | — |
| value | 1 | 5.0% | 19 | 0 | not_recorded=1 |
| replicate | 0 | 0.0% | 20 | 0 | — |
| note | 0 | 0.0% | 0 | 0 | — |

## 自检

- missing_counts_match_cleaned_table: PASS — ok
- every_change_has_a_rule: PASS — 2 changes
- no_missing_value_was_imputed: PASS — missing cells stay empty
- flagged_rows_exist: PASS — 1 rows flagged

> 缺失值按题面要求只标记、不填补；本报告所有数字均可在 `cleaned.csv` 与 `issues.csv` 中复算。
