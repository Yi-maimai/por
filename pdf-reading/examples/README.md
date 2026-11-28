# 最小调用示例（示意，非正式用例结果）

本示例演示一次"盘点 → 抽取 → 重建阅读顺序"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 一个 PDF 文献：`paper.pdf`（假设为双栏、有文字层的科研论文）。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) 盘点 PDF：页数、每页文本量、扫描页判定
python3 /skills/weekly-skill/scripts/pdf_inspect.py /app/work/paper.pdf --out /app/work/paper.inspect.json

# 2) 抽取：layout.txt + words.json + blocks.json + 重建阅读顺序 reading.txt
python3 /skills/weekly-skill/scripts/pdf_extract.py /app/work/paper.pdf --outdir /app/work/out

# 3) 若存在扫描页，走 OCR
bash /skills/weekly-skill/scripts/pdf_ocr.sh /app/work/paper.pdf --outdir /app/work/ocr --dpi 300 --lang eng
```

## 示意输出

`pdf_inspect.py`：

```
pages=8  page_size=A4  has_text_layer=true  scanned_pages=[]
per_page: 第1页 2100字 born-digital … 第8页 1850字 born-digital
```

`pdf_extract.py`（`reading.txt` 片段）：

```
===== PAGE 1 =====
[spanning] Title of the Paper
[spanning] Author One, Author Two, Affiliations
[spanning] Abstract: …（摘要通栏）
[left] 1. Introduction …（左栏第 1 节）
[left] …（左栏正文）
[right] 2. Methods …（右栏第 2 节）
[right] …（右栏正文）
```

## 预期产物

- `out/layout.txt`：位置保持的原始文本。
- `out/words.json`：逐词坐标（核验依据）。
- `out/blocks.json`：分栏、通栏与阅读顺序。
- `out/reading.txt`：重建阅读顺序后的正文。
- 关键页 `pdftoppm -png` 预览，用于目测核验。
