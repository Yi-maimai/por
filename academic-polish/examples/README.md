# 最小调用示例（示意，非正式用例结果）

本示例演示一次"读底稿 → 术语统一 → 逐句润色 → 保真校验 → 修改清单"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 一段学术摘要 `draft.txt`（英文学术语域润色）。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) （Agent 读底稿、定语域、建术语表 glossary.json、逐句最小编辑产出 polished.txt 与 changes.json）

# 2) 保真校验：数字/单位/引用/图表指向/否定/限定是否保持
python3 /skills/weekly-skill/scripts/check_preservation.py --orig /app/work/draft.txt \
  --polished /app/work/polished.txt --out /app/work/check.json
```

## 示意输出

`check_preservation.py`（示意）：

```
numbers: src_count=8 missing=[]
citations: src_count=3 missing=[]
fig_table_refs: src_count=2 missing=[]
negation: src_count=2 missing=[]
qualifiers: src_count=5 missing=[]
```

## 示意修改清单（changes.json 片段）

```json
[
  {"before": "a lot of parameters", "after": "many parameters", "type": "用词", "reason": "口语化 → 学术书面语"},
  {"before": "we believe the model is good", "after": "the results indicate the model performs well", "type": "语域", "reason": "去掉主观化与模糊评价"}
]
```

## 预期产物

- `polished.txt`：润色后完整文本（可编辑）。
- `changes.json`：逐句修改清单（原文/改文/类型/理由）。
- `glossary.json`：锁定的术语表。
- `check.json`：保真校验报告。
