# 清洗任务书（示例）

1. 统一 `lead_conc` 到 mg/L；`<x` 记为 below_detection，`ND` 记为未检测。
2. `-999`、`n/a`、空白一律记为缺失，**不得填补**。
3. 按 `sample_id` 去重（忽略大小写与空格），保留首条。
4. `ph` 超 [0,14] 记为异常，只标不删。
5. 输出 `cleaned.csv`、`issues.csv`、`changes.csv`、`quality_report.md`、`result.json`。
