# 最小调用示例（示意，非正式用例结果）

本示例演示一次"抽取原文 → 建术语表 → 翻译 → 核验"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 一篇英文科研文献 `paper.pdf`，任务为全文英译中。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) 抽取原文（带页标记）
python3 /skills/weekly-skill/scripts/extract_text.py /app/work/paper.pdf --out /app/work/src.txt

# 2) 建术语表模板（抽取候选术语，人工/模型补齐 target）
python3 /skills/weekly-skill/scripts/glossary.py /app/work/src.txt --out /app/work/glossary.json

# 3) （Agent 逐段翻译，锁定术语表，产出 /app/work/trans.md 双语对齐）

# 4) 译文核验
python3 /skills/weekly-skill/scripts/verify.py --src /app/work/src.txt --trans /app/work/trans.md \
  --glossary /app/work/glossary.json --out /app/work/verify.json
```

## 示意输出

`extract_text.py`：

```
pages=12  scanned_pages=[]
per_page: 第1页 2100字 born-digital … 第12页 1800字 born-digital
```

`glossary.py`：

```
candidate_terms=87
  sequence transduction  x8
  attention mechanism   x12
  self-attention        x9
```

`verify.py`（示意）：

```
numbers: src_count=156 missing_in_trans=0
citations: src_count=41 trans_count=41
glossary: unverified_terms=0 total_locked_terms=87
paragraphs: src_paras=48 trans_paras=48
```

## 预期产物

- `src.txt`：带页标记的原文。
- `glossary.json`：锁定的术语表。
- `trans.md`（或 `bilingual.md`）：段落级双语对齐 + 译法依据。
- `verify.json`：数字/引用/术语/段落核验清单。
