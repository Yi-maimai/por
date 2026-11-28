# 最小调用示例（示意，非正式用例结果）

本示例演示一次"建文献库快照 → 去重 → 一致性检查 → 交付"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 一份稿件 `manuscript.md`（顺序编码制）＋ 一份文献库 `bibliography.json`。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) 去重归并（合并 DOI/题名一致的重复条目）
python3 /skills/weekly-skill/scripts/dedupe.py --bib /app/work/bibliography.json --out /app/work/deduped.json

# 2) 正文引用 ↔ 文献列表双向一致性 + 编号连续性
python3 /skills/weekly-skill/scripts/cite_check.py --text /app/work/manuscript.md \
  --bib /app/work/bibliography.json --style numeric --out /app/work/cite_check.json
```

## 示意输出

`dedupe.py`：

```
summary: input_entries=45 output_entries=42 merges=3
merges: [{basis: "doi", kept_id: "ref12", merged_id: "ref30", ...}]
```

`cite_check.py`：

```
in_text_markers=41 bibliography_entries=42 uncited_entries=[7] numbering_gaps=[]
```

## 预期产物

- `deduped.json`：去重后的文献表 + 合并依据。
- `cite_check.json`：正文 ↔ 列表一致性报告。
- 整理后的稿件 + 同步文献表 + `result.json`。
