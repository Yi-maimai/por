# 最小调用示例（示意，非正式用例结果）

本示例演示一次"抽取原文 → 拆断言 → 绑证据 → 校验 → 导出"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 一篇科研论文 `paper.pdf`，任务为抽取其结论为可机器读取的 Nanopublication 断言。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) 抽取原文
python3 /skills/weekly-skill/scripts/extract_text.py /app/work/paper.pdf --out /app/work/src.txt

# 2) （Agent 拆断言、绑证据、补来源，产出 /app/work/nanopubs.json）

# 3) 校验结构与质量红线
python3 /skills/weekly-skill/scripts/validate_nanopub.py --np /app/work/nanopubs.json --out /app/work/validate.json
```

## 示意输出（单条记录）

```json
{
  "id": "np-0001",
  "subject": "compound X",
  "predicate": "inhibits",
  "object": "enzyme Y activity",
  "conditions": ["in vitro", "at 10 µM"],
  "assertion": "compound X inhibits enzyme Y activity in vitro at 10 µM.",
  "evidence": [
    {"quote": "Compound X inhibited Y activity by 60% at 10 µM (Fig. 2).",
     "location": {"page": 4, "section": "Results", "table_or_figure": "Fig. 2"},
     "type": "direct"}
  ],
  "provenance": {"paper_title": "Example Study", "authors": ["A. Author"], "year": 2024, "doi": "10.xxxx/yyyy"},
  "confidence": {"level": "high", "basis": "直接实验陈述，Fig.2"}
}
```

`validate_nanopub.py`（示意）：

```
summary: total=20 valid=19 with_issues=1 with_warnings=3
```

## 预期产物

- `src.txt`：带页标记的原文。
- `nanopubs.json`：结构化断言列表（每条含证据与来源）。
- `validate.json`：结构与质量校验报告（待复核清单）。
