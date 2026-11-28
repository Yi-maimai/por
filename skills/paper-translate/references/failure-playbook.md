# 异常处置手册

顺序：**先定位，再处置，最后写进结果。** 不要用"看起来没问题"替代检查结果。

## 0. 每次开跑先看三件事

```bash
python scripts/segment.py --input paper.pdf --out work
# 1) status 与 uncertainty
# 2) counts.by_type：body/caption/heading/reference 是否为 0
# 3) 抽 3 段把 page/bbox 对回原文
```

`counts.by_type` 是最快的体检：`body` 为 0 说明版面解析失败；`reference` 为 0 说明没找到参考文献标题；`caption` 为 0 说明题注格式特殊。

## 1. 抽不到文字（扫描件）

**现象**：`status=failed`，`uncertainty` 提到 pages 带图片、无文本层。

**处置**：先 OCR（`ocr-tool`）出文本层，把 OCR 结果当输入重新切段。OCR 的错字会进入译文，**必须在 `uncertainty` 里写明"原文经 OCR"**。

**禁止**：凭图猜正文。

## 2. 没有几何后端（`geometry=false`）

**现象**：`uncertainty` 说明无坐标。

**后果**：分栏顺序不可信，跨栏段落会被拼错——译文会读起来"跳跃"。

**处置**：装 `pymupdf`；装不上就只翻单栏文档，并在 `uncertainty` 写明"分栏未处理"。

## 3. 段落边界不对

**现象**：译文里两段被合成一段，或一段被拆成两段。

**判断**：看 `continues_from_prev` 与 `bbox` 高度。异常高的 bbox 往往是跨栏合并失败。

**处置**：这属于上游切段问题。**不要**在译文里用换行去"手工修"，那会破坏 `id` 与原文的对应。正确做法是调整 `layout.group_paragraphs` 的阈值后重切，或在 `translation.jsonl` 里保持一段一条并加 `notes` 说明。

## 4. 术语表没起作用

**现象**：`glossary.pass=false`，或 `terms_checked` 为 0。

**判断**：
- `terms_checked=0` → 术语表里没有 `term_zh`，等于没填；
- 某条 `coverage` 很低 → 该术语在多数段没被使用（多半被同义词替换）。

**处置**：回去把该段译名改成术语表口径；若认为术语表本身错了，改表并重跑，不要特例。

## 5. 硬失败（`number_lost` / `citation_lost` / `negation_lost`）

**现象**：`checks.status=failed`，`needs_human` 指到具体段与 token。

**处置**：
1. 打开该段原文与译文；
2. 确认是漏译、改写还是格式差异（`1,000` 与 `1000` 视为相同，`3.57%` 与 `3.6%` 不视为相同）；
3. 修译文，重跑。

**禁止**：为了过检查而把数字硬塞回去却不核对原文——那等于制造假证据。

## 6. 表格是图片 / 表头抓错

**现象**：`table_header` 的 `source` 是一句话，或者表格数量为 0。

**处置**：表头抓错时该段应删掉（脚本已按"单元格短、≥2 列"过滤），并在 `changes` 记"表体未译"。表体是图片时，只译题注，`uncertainty` 写"表 N 为图片"。

## 7. 原文语言混杂

**现象**：中英混排、或引用块是英文。

**处置**：按段判断。目标语言段正常译；非目标语言的段（引文、代码、公式）保留原文并在 `notes` 标注。不要把英文引文"顺手翻译"成中文——那会改变引文。

## 8. 参考文献切不干净

**现象**：`reference` 段特别长（数百字符，含多条文献）。

**处置**：`segment.py` 已按 `[n]` / `n.` 标记再切分；若某期刊格式特殊（无编号、纯作者-年份），保持整段原文，`changes` 记"参考文献未逐条切分"。**不要**把参考文献翻成中文。

## 9. 双语文件排版乱

**现象**：`bilingual.md` 里段落顺序跳。

**判断**：段表按 `(page, y)` 排序；跨栏阅读顺序由 `layout.order_page` 决定。顺序跳通常是栏判定错误。

**处置**：回第 2 节处理栏问题，不要在渲染层排序。

## 10. 交付前最后一遍

```bash
python scripts/selftest.py         # 21 项，含 6 个反向用例
```

然后按 `SKILL.md` 的自查清单逐条过。检查器报的每一类问题，要么修掉，要么写进 `uncertainty`——不能不提。
