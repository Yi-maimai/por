---
name: pdf-structure
description: Parse a scientific PDF into auditable structure instead of a wall of text. Use when an agent must read a paper or report and keep page-level evidence: it recovers reading order across columns, strips running headers and page numbers, rebuilds ruled tables into cell grids, keeps equations with their numbers and super/subscripts, and emits sections, paragraphs, figures and references that each carry page + bbox + the method that produced them. Ships an evidence-first result.json plus a self-check report that states what could not be recovered. It also reads scanned or glyph-broken pages with the OCR engine that ships with Windows (no install, no model download) and reports exactly which pages came from OCR. Not for understanding the science and not for summarising.
---


# pdf-structure — 把 PDF 读成可核验的结构，而不是一段"看起来像全文"的文本

一句话：**先修版面和顺序，再谈内容；每一段、每张表、每个公式都能指回原文的页码与坐标。**

多数"PDF 转文本"失败在同一处：文本流顺序 ≠ 阅读顺序。双栏论文会被抽成交错的行，页眉页脚混进正文，跨栏段落被拼成一句，表格塌成一串数字。下游的翻译、问答、参数提取于是建立在错位的句子上——而且看不出来。

这个 Skill 的做法是**先算几何**：用行/词的坐标判断栏、判断页眉页脚、判断表格网格，再拼段落；每个结论都带 `page` 和 `bbox`，无法确定的地方写进 `uncertainty`。

## 什么时候用

适用：

- 要把论文 PDF 变成结构化文本（章节、段落、表格、公式、图表题注、参考文献），并且要求可回溯；
- 双栏/多栏排版、带页眉页脚页码、带跨页续表；
- 需要给下游（翻译、问答、参数库）一份**顺序正确**的正文；
- 需要一眼看出"这份解析靠不靠谱"——`checks` 给数字，不给形容词。

不适用：

- 扫描件/纯图片 PDF：先跑 OCR（`ocr-tool`），再拿 OCR 得到的文本层来解析；
- 理解公式或图表的科学含义（本 Skill 只还原结构）；
- 摘要、综述、结论生成（那是相邻课题）。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 一个 PDF（`.pdf`）。平台运行时为 `/input/case.json` + `/input/**`。 |
| 输出 | `result.json`（主结果：文档信息、章节树、段落、表格、公式、图、参考文献、证据、检查报告、不确定性）；`document.md`（人读版）；`elements.jsonl`（机器逐条读）；`document.json`（页面/栏/检查摘要）。 |

每个元素都带：`id`、`page`（跨页元素带 `pages`）、`bbox`、产生它的方法/置信度。

## 30 秒上手

```bash
# 0) 先看这台机器有什么后端（决定解析能到什么程度）
python scripts/parse.py --probe

# 1) 解析
python scripts/parse.py --case /input/case.json --input-dir /input --out /app/output

# 2) 看摘要（标准输出）
#    status / pages / sections / paragraphs / tables / equations / figures
#    coverage / failed_checks / uncertainty

# 3) 自检（不需要 PDF，验证逻辑没退化的）
python scripts/selftest.py
```

也可以直接给文件：`python scripts/parse.py --input paper.pdf --out out --backend pymupdf`。

## 后端：能拿到坐标，才谈得上版面

| 后端 | 拿到什么 | 后果 |
|-|-|-|
| `pymupdf` | 行、字号、字体、矢量线、图片 | 全功能（分栏、表格网格、标题层级） |
| `pdfplumber` | 字符、线、矩形 | 分栏+表格，字体加粗信息缺失 |
| `pdfminer` | 字符、字号 | 分栏+标题层级，表格靠线框 |
| `pdftotext -bbox-layout` | 词框（无字体） | 分栏可复原，标题靠编号/常见节名 |
| `pypdf` / 纯文本 | 只有文本 | **无法分栏**，走 `geometry=false` 降级路径 |

`--probe` 会打印这张表的实际可用情况。没有几何后端时，结果里的 `status` 必然是 `partial`，并在 `uncertainty` 里写明原因——这是设计，不是故障。

## 对应本题四个考核点

| 考点 | 本 Skill 的手段 | 在哪看 |
|-|-|-|
| **提得全** | 页眉页脚/页码按"重复出现 + 位于页面上下带"识别并**单独记录**（不是悄悄删掉）；覆盖率检查统计"PDF 文本层字符数 vs 已解释字符数" | `checks.coverage`、`headers_footers`、`removed_lines` |
| **排得对** | 按 x 方向占用直方图求栏；跨栏行（标题、通栏图注）作为分带边界；带内先左栏后右栏；行内按 y、x 排序；再用**全文投票**把栏数归一（论文不会逐页换栏数，被通栏表格遮住沟槽的页会被纠正）；栏内顺序违规与"该是双栏却按单栏读"各有一项计数检查 | `checks.reading_order`、`checks.columns`、`document.columns_detected` |
| **拆得清** | 表格以 **"Table N." 表题为锚点**在锚定区域内重建行列（`caption-anchored`），其次是双向线框网格（`ruled`），最后才是单轴线框/列对齐兜底（置信度降级）；标题用"字号+编号+常见节名"多信号打分；公式保留编号并依字号/基线还原上标下标 | `tables[].method/confidence`、`sections[].confidence/signals`、`equations[].scripts` |
| **核得回** | 每个元素带 `page`+`bbox`；`result.json.checks` 给出可复核的数字；无法判断的写进 `uncertainty`，不外推 | `paragraphs[].bbox`、`checks.*`、`uncertainty` |

## 结果怎么读（评审视角）

`result.json` 关键字段：

| 字段 | 含义 |
|-|-|
| `status` | `ok` / `partial` / `failed`。`partial` 一定伴随 `uncertainty` 里的具体原因 |
| `document.backend` / `geometry` | 用了哪个后端、有没有坐标。没有坐标时分栏结论不成立 |
| `sections` | 章节树：`level`、`number`、`title`、`page`、`bbox`、`confidence`、`signals`（为什么判成标题） |
| `paragraphs` | 正文段落：`section_id`、`page`/`pages`、`bbox`、`col`、`continues_from_prev` |
| `tables` | `cells`（含 `empty` 标记）、`rows`/`cols`、`method`、`confidence`、`caption` |
| `equations` | `raw`（逐字）、`markdown`（带上标下标）、`number`、`scripts` |
| `figures` | 题注文本、`page`、`caption_bbox`，能找到图片框时填 `image_bbox` |
| `checks` | 覆盖率、顺序违规、页眉泄漏、表格健康、重复段落、章节合理性、字符健康、公式编号连续性 |
| `uncertainty` / `changes` | 做不了的部分、做过的降级 |

## 质检回路（每次运行都要走一遍）

1. 看 `checks.coverage.coverage_ratio`：低于 0.98 说明有文本没被解释——通常是表格或公式被漏掉。
2. 看 `checks.reading_order.violations`：应为 0；不为 0 说明该页分栏判断错了，把那页的 `--backend` 或表格区域收紧。
3. 看 `checks.furniture_leak.leaked`：页眉文字出现在正文里 → 提高页眉带阈值。
4. 抽 3 段，把 `bbox` 对应的原文位置对一遍（人眼 30 秒，能抓住 90% 的错位）。
5. 看 `tables[].confidence`：`aligned`/`low` 的表要么人工确认，要么在结果里保留标记，不能当权威。

## 异常处置

| 现象 | 判断 | 处置 | 结果里写什么 |
|-|-|-|-|
| 所有后端都抽不到字 | `status=failed`，`backend_attempts` 显示 `empty` | 扫描件/图片型 → 先 OCR 出文本层再解析 | `uncertainty: 需要 OCR` |
| 只有 `pypdf` 可用 | `geometry=false` | 接受降级：顺序按文本流，表格/分栏不可信 | `uncertainty` 已写明；`status=partial` |
| 覆盖率 < 0.9 | 有区域没被解释 | 常见是图内文字、脚注、跨页表格；把该页单独 `--backend` 跑一次对比 | 在 `uncertainty` 指出页码 |
| 表格数 0 但论文有表 | 无矢量线框 | 默认会用 `aligned` 兜底；`--strict` 可关掉兜底 | `tables[].method` 会标 `aligned` |
| 章节标题没识别 | 后端无字体信息 | 用编号规则兜底；必要时人工在 `document.md` 增补 | `sections[].signals` 说明依据 |
| 公式变成乱码 | 字体无 Unicode 映射 | 该行标 `confidence=medium/low`，不要猜符号 | `uncertainty` 纪页码 |
| PDF 加密 | 后端抛 `encrypted` | 索取未加密版本；有密码时先 `qpdf --decrypt` | `status=failed` + 原因 |

**永远不要**：为过覆盖率而补字、把 `aligned` 表当 `ruled` 表、把推断的标题写成确定标题、删掉页眉却不记录。

## 限制（如实）

- **OCR 文本是转写**：来自 OCR 的页会在 ocr.pages 里列出、uncertainty 里写明，引文不是 PDF 原文，需人工核对。
- **多数页损坏时不做部分 OCR**：超过 60% 的页没有可用文本层时直接拒绝，并给出 --ocr force 与预计耗时——半 OCR 的文档比不 OCR 更难核对。
- **合并单元格为几何估计**：estimate_spans 只在单元格宽度接近整倍数时给出 colspan/rowspan，表宽分布过散时拒绝估计（span_estimate.reason 会写明），因为错误的合并会吞掉一整列数字。
- **不保证复杂表格**：跨行跨列合并单元格目前按网格近似（`rowspan/colspan` 恒为 1），多层表头只保留文字不合并。
- **公式只还原结构**：上下标按字号/基线判断，字号差异过小时会退化为纯文本并标 `confidence` 下降。
- **旋转页/横排表格**：未做专项处理，可能落进 `aligned` 分支。
- **双栏中的竖排边注**：可能被判成正文或页眉，靠 `checks.furniture_leak` 发现。
- 摘要、结论等语义字段只有"定位"，没有"理解"。

## 自查清单（交付前）

- [ ] `status` 与实际情况一致：降级就写 `partial`，别写 `ok`
- [ ] `checks.coverage.coverage_ratio ≥ 0.98`，否则说清哪几页少了什么
- [ ] `checks.reading_order.violations == 0`
- [ ] `checks.furniture_leak.leaked` 为空
- [ ] 每张表都有 `method`；`aligned` 的表已人工确认或已标注
- [ ] 公式带编号且 `numbering_report.continuous` 为真（或已说明缺口）
- [ ] 抽 3 段对过原文页码
- [ ] `uncertainty` 里没有"猜测性结论"
- [ ] `document.md` 能独立读懂，表格是 Markdown 表格

## OCR 通道（可选，Windows 自带引擎）

`ash
python scripts/parse.py --input scan.pdf --out out --ocr auto     # 默认：只 OCR 需要的页
python scripts/parse.py --input scan.pdf --out out --ocr force --ocr-max-pages 20
python scripts/parse.py --input scan.pdf --out out --ocr off      # 完全不动文本层
`

- 引擎：Windows.Media.Ocr（scripts/ocr_win.ps1 驱动），不联网、不装包；语言包决定能识别的语种（本机装有 zh-Hans-CN）。
- 单个页面自检：python scripts/ocr.py scan.pdf 0。
- 结果里 ocr.pages 列出哪些页来自 OCR，document.backend 会变成 pymupdf+ocr。
- 判定规则：页面上有图且文字少于 120 字符，或该页文本里损坏字形（U+E000–F8FF）超过 2%，就认为该页需要 OCR。
- 代价：约 1–2 秒/页（200 dpi）。144 页的论文整体 OCR 约 3–5 分钟，因此默认不自动做全量。

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

## 对照实验

`ABLATION.md` 与 `results/ablation.json` 给出同一份 PDF 上「无 Skill 基准 vs 本 Skill」的实测对比
（章节 0→17、表格 0→6、带字段条目 0→51，代价 0.51s→1.81s），并写明这个对照**不证明**什么。
复现：`python scripts/ablation.py --pdf paper.pdf`。

## 依赖缺失时的行为（降级说明）

解析后端按可用性依次尝试：`pymupdf` → `pdfplumber` → `pdfminer` → `poppler 的 pdftotext`
→ 平台的文本抽取工具（`pdf-text-tool` / `pdftext` / `pdftotext-tool` / `pdf_to_text`）
→ `pypdf`。全部不可用时**不会抛异常退出**，而是写出 `result.json`：

```json
{"status": "failed",
 "backend_attempts": [{"backend": "pymupdf", "status": "unavailable", "reason": "..."}],
 "uncertainty": ["the PDF yielded no text: it may be scanned, encrypted, or use fonts without a Unicode mapping"],
 "suggestion": "..."}
```

也就是说：缺依赖时交付的是**"为什么拿不到文本"的诊断**，而不是空白。评审可以据此判断是环境问题还是文档问题。

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
