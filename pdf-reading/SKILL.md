---
name: pdf-reading
description: 用于科研 PDF 文献的解析、结构提取、阅读顺序修正、表格/公式/章节识别与扫描件 OCR。当任务涉及 PDF 文字提取、多栏/双栏阅读顺序、表格结构还原、章节层级识别、公式与特殊字符保真、扫描版 PDF 文字识别，或需要把 PDF 解析成可核验的结构化结果（Markdown/JSON）时调用。按"盘点 PDF→选策略→抽取→重建阅读顺序→拆结构→回原文核验→结构化交付"执行，坚持"提得全、排得对、拆得清、核得回"。不用于与 PDF 解析无关的纯文本分析、数值计算或 LaTeX 排版任务。
---

# PDF 文献解析

把一份科研 PDF 解析成"可继续处理、可回到原文"的完整结构化结果。任何情况下先读实际文件，不凭文件名或标签臆断内容。图表与公式按**结构元素**识别（编号、上下标、行列、图题），不要求理解科学含义。

## 0. 先明确要交付什么（最重要）

读 `/input/case.json`（记下 `case_id` 与 `output_contract`）+ `/input/task.md`（任务目标、目标产物格式、验收点）。**要交付的是完整 PDF 的结构化解析结果（正文 + 阅读顺序 + 章节 + 表格 + 公式 + 图表，逐块带页码定位）+ result.json。**

`result.json` 两条铁律：

1. **逐字段回填 `case.json` 的 `output_contract`**——字段名以契约为准，不自造；每个字段都要有值。
2. **早落盘、增量补全**：读完输入先写 `result.json` 骨架（`case_id` + `status:"partial"`），每完成一步更新一次。

## 1. 四条硬标准

- **提得全**：正文、图题、脚注、参考文献逐字提取，不漏行丢段，页眉页脚剔除。
- **排得对**：双栏/多栏、跨栏、跨页按原版面顺序输出，不串栏错行、不把相邻段落拼成一句。
- **拆得清**：章节层级、表格行列与合并单元格、公式上下标与希腊字母还原成可继续处理的结构。
- **核得回**：每段文字、每张表格指回原文页码与区块；读不出的如实标注，不靠猜补齐。

## 2. 流程

1. **盘点**：`python3 scripts/pdf_inspect.py /app/work/paper.pdf --out /app/work/paper.inspect.json`，得页数/文本量/有无文字层/生产者，逐页打 `born-digital` 或 `scanned` 标签。
2. **抽取**：`python3 scripts/pdf_extract.py /app/work/paper.pdf --outdir /app/work/out`，产出 `layout.txt`、`bbox.json`、`reading.txt`。扫描页先 `pdftoppm -r 300` 渲染再 OCR（`scripts/pdf_ocr.sh`），标 `[OCR]`。
3. **重建阅读顺序**：见第 3 节。
4. **拆分结构**：章节/表格/公式/图表，见第 4–7 节。
5. **回原文核验**：关键页渲染 PNG 逐页对照，每个结构化块带 `{page, block, source}` 定位，读不出写 `uncertainty`。
6. **交付**：`structured.md`（或 `.json`）+ `layout.txt` + `bbox.json` + `reading.txt` + 关键页 PNG + `result.json`。

## 3. 多栏阅读顺序（排得对）

- 依据 `bbox.json`：词按 (页,y) 聚行，行内按 x 排序；通栏元素（标题/摘要/跨栏图表，宽度 > 页宽约 60%）先排；其余按 xMin 聚类出左右栏，左栏自上而下 → 右栏自上而下。
- 跨页续接：上一页末尾无终止标点 + 下一页开头小写/承接词 → 合并，标 `续接 p.N→p.M`。
- 页眉页脚（页号、期刊名、DOI）与边注单独收集，不混入正文。
- 相邻段落不能拼成一句：段间距、首行缩进、终止标点都是分段依据。
- **用渲染图复核可疑页**（`pdftoppm` 出 PNG 目测），不只看坐标。

## 4. 复杂表格解析（拆得清）

- 先用 `-layout` 文本找表格边界（对齐的列、横线规则线）。
- 跨行跨列/合并单元格：用渲染图核对，输出 Markdown（合并用重复单元格 + 注释）或 JSON（含 rowspan/colspan）。
- 多层表头保留层级，不拍平成一行；跨页续表合并成一张并标 `续表 第N页`。
- 数值与单位逐格核对；不确定格标 `[?]`。

## 5. 章节与版式结构（拆得清）

- 标题/摘要/关键词/各节/参考文献按版面与字号/加粗/编号识别，不只看文本内容。
- 保留多级编号（`1`、`1.1`、`(a)`）与层级，输出 Markdown 标题。
- 参考文献条目逐条切分，作者/年份/标题/期刊字段尽量还原；切分不确定处标注。

## 6. 公式与特殊字符（拆得清）

- 希腊字母、上下标、求和/积分/分数等按结构保留；输出时给原文对照。
- 公式编号 `(n)` 与正文引用 `Eq. (n)` 对齐；编号丢失标 `[公式编号缺失]`。
- `pdftotext` 对数学符号常失真：失真字符标 `[?]` 或用渲染图人工识别，不硬猜。

## 7. 扫描版 PDF 与 OCR（提得全/核得回）

- 先 `pdftotext` 检测文字层；无文字层才走 OCR。
- OCR 前预处理：`pdftoppm -png -r 300`，低分辨率页放大；必要时灰度化/去噪。
- OCR 后校验：数字 vs 字母（0/O、1/l）、单位（μm、Å、°）、上下标；结合上下文与页面图修正，仍不确定标 `[OCR?原文:N]`。
- 覆盖不到的页面/区块如实标注，不算已解析。

## 8. result.json 输出契约

见第 0 节两条铁律。兜底字段（`assets/result.template.json`）：`case_id`、`status`、`artifacts{structured,layout_txt,bbox_json,page_pngs}`、`parse{tool,pages,scanned_pages,engine,log}`、`result{summary,deliverables,verification}`、`evidence_map`、`uncertainty`、`limitations`。

## 9. 交付前自检

- [ ] 正文逐字一致、无漏行漏段、页眉页脚已剔除
- [ ] 双栏/多栏阅读顺序正确，相邻段落未拼接
- [ ] 章节层级、表格行列、公式上下标/希腊字母还原正确或已标注
- [ ] 每个结构化块带页码/区块定位，读不出的已标注
- [ ] 扫描页已 OCR 并后处理校验，覆盖不到的已说明
- [ ] `result.json` 含 `case_id` 且回填 `output_contract` 全部字段
- [ ] 关键页 PNG 已生成，`layout.txt`/`bbox.json` 等证据已保留

## 10. 诚实性

缺 `pdfinfo`/`pdffonts`/`tesseract` 等工具时如实报告并继续；扫描模糊、公式为图片、参考文献无法切分、原文残缺 → 分别标注。读不出的部分标注而不是补造；不伪造数据、不编造基准分数。

## 11. 随附脚本与资源

以本技能目录为根（运行时即 `/skills/weekly-skill`）：

| 路径 | 用途 |
|---|---|
| `scripts/pdf_inspect.py` | 盘点 PDF：页数、文本量、有无文字层、扫描页判定 |
| `scripts/pdf_extract.py` | 抽取：`layout.txt` + `bbox.json` + 重建阅读顺序 `reading.txt` |
| `scripts/pdf_ocr.sh` | 扫描页 OCR：`pdftoppm` 渲染 + `tesseract` |
| `references/layout-order.md` | 多栏阅读顺序判定与跨页续接细则 |
| `references/tables.md` | 复杂表格、合并单元格、跨页续表细则 |
| `assets/result.template.json` | result.json 兜底模板 |

脚本一律从本 `SKILL.md` 所在目录解析相对路径；失败时读输出定位原因，不静默继续。
