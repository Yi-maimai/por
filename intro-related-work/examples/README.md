# 最小调用示例（示意，非正式用例结果）

本示例演示一次"定脉络 → 分组文献 → 推导空白 → 写贡献 → 核验"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 本文方法/实验材料 + 他人文献材料（+ 可选文献库 `bibliography.json`）。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) （Agent 定脉络、分组、推导空白、写贡献，产出 /app/work/intro.md）

# 2) 校验四段结构、引用↔文献一致、贡献映射、无引论断
python3 /skills/weekly-skill/scripts/check_intro.py --text /app/work/intro.md \
  --bib /app/work/bibliography.json --out /app/work/check.json
```

## 示意输出

`check_intro.py`：

```
sections: background=true related=true gap=true contributions=true all_present=true
citations: in_text_markers=18 bibliography_entries=18 missing_from_bib=[] uncited_entries=[]
contributions: 3 条
uncited_claims: 0
```

## 预期产物

- `intro.md`：四段成稿。
- `citation_evidence.json`：每条引用 ↔ 来源 ↔ 原文片段。
- `check.json`：结构与引用核验报告。
