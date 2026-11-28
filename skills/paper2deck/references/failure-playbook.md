# 异常处置手册

按"看到什么 → 怎么判断 → 怎么处置 → 结果里怎么写"组织。原则只有一条：**能修就修并记录，不能修就照实标降级，绝不编造。**

## 1. 抽取阶段

### 1.1 扫描件 / 无文本层

**看到**：`paper.json` 的 `stats.needs_manual_text = true`，或 `extracted_text_chars` 只有几百字，页面里全是图。

**判断**：`pdftotext` 能跑但出不了字 → 图片型 PDF；`pdfimages` 有大量位图同理。

**处置**：
1. 先试 OCR（环境里通常有 `ocr-tool`）：对每页做文字识别，产出 `.md`，把题注与图例保留下来；
2. 以 `.md` 作为 `--input` 重跑 `paper_ingest.py`；
3. 仍不可读时，只做"能证实的部分"——用 `page:N` 指向整页并留空 `quote`（校验器给 `quote_missing` 警告），页面文字只写题注里确实存在的信息。

**结果里写**：`uncertainty: ["PDF 无文本层，正文经 OCR 得到，行内公式与上标可能丢失"]`，`status: partial`。

### 1.2 只有 pypdf / pdftotext，裁不出图

**看到**：`stats.has_figure_images = false`，`build.json` 里 `figure_placeholder`。

**处置**：接受占位框（虚线框内写明 `【图待补】Figure 1 · 原文 p.4`）。**不要把表格里的数字画成柱状图**——那是重绘数据，评审会判为"把示意图当实验数据"。

**结果里写**：`changes` 记每个占位页；`uncertainty` 记"配图需人工替换"。

### 1.3 公式是图片

**看到**：抽取文本里公式位置是空白或乱码 `□□`。

**处置**：公式不作为 `quote`；在页面上只写"方法依赖式 (3) 的损失函数"这类**指向**，把展开留给讲稿；或在 `evidence` 里用 `page:N` 并注明"公式为图片，未转录"。

**禁止**：凭印象重写公式并当作原文。

### 1.4 PDF 加密

**看到**：`paper_ingest.py` 返回 `failed`，后端错误含 `encrypted` / `password`。

**处置**：向案例提供方索取未加密版本；不要尝试破解。若案例给了密码，用 `qpdf --decrypt` 或 `pymupdf` 的 `doc.authenticate()` 先解密再抽取，并在 `changes` 记录。

### 1.5 题注识别不到

**看到**：`units_found` 明显少于论文里的图表数（拿目录页/正文引用数对一下）。

**处置**：题注写法特殊（`Fig. 3:`, `图 3-1`, `Extended Data Fig. 2`）时，在 plan 里手写 `{"unit": "page:7", "page": 7, "quote": "图 3-1 …"}`，追溯粒度到页仍然成立；或先给 `paper_ingest.py` 的 `CAPTION_RE` 增加一条模式。

## 2. 校验阶段

### 2.1 `quote_not_verbatim`

**判断**：先看是不是抽取把连字符、上下标、双栏顺序弄乱了（对比 `paper.json` 该页原文）。

**处置**：
- 抽取问题 → 缩短引用到不含坏字符的连续片段（≥8 字），或改用 `page:N`；
- 真改写过 → 改回原文，或明确降级为页码级追溯。

**禁止**：为了过校验把 `quote` 改成一句"看起来像原文"的话。

### 2.2 `number_not_in_source`

**判断**：常见三种——换算（`12.5%` → `0.125`）、四舍五入（`1.108` → `1.11`）、单位改写（`us` → `μs` 但原图是 `ns`）。

**处置**：一律照抄原文数值与单位；确需换算时，页面写原文值，换算放讲稿并注明"由原文 X 换算"。

### 2.3 `notes_repeat`

**处置**：备注改写为"承接 → 强调 → 讲法 → 预判提问"四段式，见 `deck-plan-schema.md`。

### 2.4 页数超限（`slide_count`）

**处置顺序**：合并相邻支撑结果页 → 把方法细节页并入方法总览 → 结论页与机制页合并。**最后才动限制页与主结果页**，因为主线靠它们立住。

## 3. 排版阶段

### 3.1 模板占位符不足

**看到**：`build.json` 里 `body_as_textbox`，或预览里正文跑到页面边缘。

**处置**：确认模板确实没有正文占位符后，脚本用安全边距内的文本框兜底；需要严格套版时，让模板提供方补一个 `Content` 版式，或在 plan 里减少要点数量。

### 3.2 正文溢出

**看到**：`bullets_moved_to_notes`，或 `body_overflow_at_floor`。

**处置**：前者是自动降级（可接受）；后者说明连一条要点都放不下——把 `claim` 改短、把要点压到 15 字内，或改 `layout` 为 `section` 单独起一页。

### 3.3 字体缺失

**看到**：`render.json` 的 `fonts.missing`。

**处置**：把 `theme.font` 换成机器上有的字体（Linux 常见 `Noto Sans CJK SC`、`Source Han Sans`；Windows 常见 `Microsoft YaHei`、`思源黑体`）。模板模式遵循模板主题字体，此时应安装字体而不是改主题，否则等于覆盖单位版式。

**结果里写**：`uncertainty: ["本机缺字体 X，查看端可能替换，版式可能位移"]`。

### 3.4 图片变形 / 缩成一条

**判断**：`_picture_fit` 等比缩放，若图框过扁（横幅图放进方框）会留白而不是裁切。

**处置**：改 `layout`（竖图用 `figure` 页的右侧栏，宽图改用通栏 `visual`），或把图注说明移入讲稿腾出空间。

## 4. 渲染阶段

### 4.1 没有 soffice

**处置**：`status` 不写 `ok`；`uncertainty` 写明"未完成真实渲染"；给出人工路径（PowerPoint/WPS 导出 PDF 后逐页看）。**不要**用"应当没问题"替代。

### 4.2 渲染出来是空白页

**判断**：PDF 页数对但内容空 → 转换器丢字体/丢文本框。

**处置**：换转换器（LibreOffice 版本差异），或改用"标题+正文占位符"路径（模板模式）；仍失败则在 `uncertainty` 记录并交付 pptx。

### 4.3 页数与 plan 不一致

**处置**：`verify` 会报 `slide count != plan`。通常是模板 `deck` 模式保留了多余示例页——改 `--template-mode layouts`，或手工删除模板示例页。

## 5. 提交阶段

| 现象 | 处置 |
|-|-|
| `trace validate` 报轨迹无效 | 传**本次**真实会话日志；DSH/Claude/Codex 之外的框架导出 `{role, content}` JSONL，不要手写 |
| 材料缺失 | 核对 `SKILL.md`、`scripts/`、`references/`、`examples/` 是否都在 `--outputs` 目录 |
| 超过资源限制（50 个文本文件 / 单文件 500KB / 总量 2MB） | 精简示例与日志，不删 `SKILL.md` 与主脚本 |
| 提交失败 | 保留材料与完整报错，记下 `X-Request-ID` |
