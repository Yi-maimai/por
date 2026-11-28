---
name: paper2deck
description: Turn a research paper into an editable academic slide deck that keeps a page-level evidence trail. Use when an agent must present a paper (组会、答辩、会议汇报) as slides: it extracts citable evidence from the PDF, has the agent author a page-by-page plan of one claim per slide, refuses to build until every claim and number is traceable to the source, then renders and exports previews. Not for writing the paper, designing figures, or polishing prose.
---


# paper2deck — 论文 → 可讲、可核验、可编辑的学术 PPT

一句话：**先把论文变成一条能讲的主线，再让每一页都挂得住证据，最后才排版。**

这个 Skill 不替你读论文下结论，也不替你画图。它做的是论文到幻灯片之间那次**结构重写**，并且用机器检查守住底线：页面上出现的每个数字、每条结论，都必须能在论文某一页的原文里找到出处。

## 什么时候用

适用：

- 要把一篇论文（PDF / 已抽取的 md、txt）做成组会、答辩、会议报告用的幻灯片；
- 已经有单位/会议模板（`.pptx` / `.potx`），必须沿用它的母版、配色、页脚；
- 需要交付后仍可逐页编辑的源文件，而不是一堆图片拼的"假 PPT"；
- 需要说清"这页的数据来自 Fig. 3b"这类溯源，评审或导师会追问。

不适用（请换别的 Skill）：

- 让 Agent 直接生成论文结论或做文献综述（这是相邻课题，不是本题）；
- 重画科研图表、美化示意图（本 Skill 只搬运原文图，不重绘数据）；
- 学术写作润色。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 论文原件（`.pdf` 优先，也接受 `.md`/`.txt` 文本层）；可选模板 `.pptx`/`.potx`；可选案例约束（页数上限、听众、时长）。平台运行时为 `/input/case.json` + `/input/**`。 |
| 中间产物 | `paper.json`（页/节/图表题注的证据库）、`deck-plan.json`（**由 Agent 撰写**的页级方案）、`validation.json`。 |
| 输出 | `deck.pptx`（可编辑源文件）、`preview/deck.pdf` 与 `preview/png/slide-NN.png`（真实渲染件）、`evidence-map.md`（页级证据表）、`result.json`（结构化结果，含 `case_id`、`slides`、`sources`、`uncertainty`、`changes`）。 |

工作目录约定：产物写 `/app/work`，最终交付写 `/app/output`；本机运行时用 `--workdir`、`--out` 指定即可。

## 为什么不是"把段落切块"

论文是连续叙述，PPT 是页级断言。两者的差别是：

| 论文 | 幻灯片 |
|-|-|
| 一段话讲三件事 | 一页只讲一个主张（claim） |
| 图在文中被反复引用 | 每页指向唯一一张图/表/节 |
| 数值带上下文 | 数值带单位，且**照抄不改写** |
| 读者自己回翻 | 讲者用备注交代过渡与被问什么 |

所以本 Skill 的核心产物不是 pptx，而是 **`deck-plan.json`**：页序 + 每页的主张 + 短语级要点 + 证据指针 + 讲稿。pptx 只是这份方案的排版结果。

## 工作流

### 0. 检查环境（10 秒）

```bash
python scripts/render_preview.py --help   # 确认脚本可执行
python -c "import pptx; print(pptx.__version__)"   # 需要 python-pptx >= 0.6.21
```

缺 `python-pptx` 时先 `pip install python-pptx`。缺 PDF 后端不影响出 pptx，但只能读 `.md/.txt` 文本层，见"异常处理"。

### 1. 抽取证据库：`paper_ingest.py`

```bash
python scripts/paper_ingest.py --input paper.pdf --out work/paper.json --figdir work/figures
```

产出 `paper.json`：

- `pages[]`：每页原文（引用校验的唯一依据）；
- `sections[]`：`sec:1`… 带页码与标题；
- `units[]`：`fig:1` / `tab:1`… 题注原文、页码、能渲染时还有裁剪出的图片路径；
- `source.sha256`、`source.backend`（用了哪个解析器）、`backend_errors`（哪些不可用）。

后端按信息量降级：`pymupdf`（文本+题注框+可裁图）→ `pdfplumber` → `pypdf` → `pdftotext` → 纯文本。**只有 pymupdf 能裁出图**；其他后端会在配图处留下显式占位框，而不是编造图形。

### 2. 读题、读文，写 `deck-plan.json`（Agent 的核心工作）

先跑一次脚手架，拿到真实的 evidence id，再逐页填：

```bash
python scripts/run_pipeline.py --case /input/case.json --input-dir /input \
    --workdir /app/work --out /app/output --scaffold
# 然后编辑 /app/work/deck-plan.json
```

页序建议（按论文主线，不按段落顺序）：

```
封面 → 问题/缺口 → 方法总览 →（方法细节）→ 主结果（图）→ 支撑结果（表）
     → 机制/对比 →（消融）→ 限制 → 结论
```

每页的结构：

```json
{
  "id": "s4",
  "layout": "figure",
  "title": "主结果：电压随厚度上升",
  "claim": "开路电压随厚度单调上升至 1.11 V",
  "bullets": ["12 nm 处达到 1.11 V", "误差棒为 3 次重复标准差"],
  "evidence": [{"unit": "fig:1", "page": 1,
                "quote": "如图 1 所示，钝化层厚度增加时开路电压单调上升，在 12 nm 处达到 1.11 V。"}],
  "visual": {"type": "figure", "unit": "fig:1", "label": "Figure 1"},
  "notes": {
    "transition": "进入主证据页：先指图，再读数，最后给判断。",
    "emphasis": "强调“单调上升”而不是“显著提升”，因为这是模拟结果。",
    "delivery": "读数时说清单位与位置，避免把误差棒当成置信区间。",
    "qa": [{"q": "1.11 V 是实验值吗？", "a": "不是，这是模拟结果。", "evidence": "fig:1"}]
  }
}
```

写 plan 的四条硬规矩（校验器会拦）：

1. `claim` 是一句可被反驳的话，不是标题的重复；≤ 46 宽字符（中日韩字算 1，拉丁字符算 0.55）。
2. `bullets` 1–4 条，每条 ≤ 42 宽字符；短语，不是句子。
3. `evidence[].quote` **必须逐字来自该页原文**（允许空格/全半角/连字符差异，不允许同义改写）。
4. `notes` 不许复述页面文字：要先写给谁承接、强调什么、被问时怎么答；≥ 40 宽字符。

字段全表见 `references/deck-plan-schema.md`。

### 3. 校验：`validate_plan.py`

```bash
python scripts/validate_plan.py --paper work/paper.json --plan work/deck-plan.json \
    --report work/validation.json --strict
```

它查的不是格式，是**会不会骗人**：

| 检查 | 拦截的失败 |
|-|-|
| `quote_not_verbatim` | 引用被改写、张冠李戴到不存在的句子 |
| `number_not_in_source` | 页面上的数字/单位在原文里没有（`12%` 写成 `12`、`3.2 nm` 写成 `3.2 um`） |
| `evidence_missing` | 指向不存在的 `fig:9`、`sec:7` |
| `visual_missing` | 配图指向不存在的图表单元 |
| `notes_repeat` | 备注只是把页面文字再说一遍 |
| `claim/bullet` 超宽 | 一页塞太多字，投出来看不清 |
| `coverage_*` | 全篇没有引用任何图/表/节，说明主线没落到证据上 |

`--strict` 把警告也当失败。**校验不过就不许出稿**——这是本 Skill 与"直接让模型生成 PPT"最大的区别。

### 4. 排版：`build_deck.py`

```bash
# 有模板：沿用母版、版式、配色、页脚，只写占位符内容
python scripts/build_deck.py --plan work/deck-plan.json --paper work/paper.json \
    --template master.pptx --template-mode layouts --out /app/output/deck.pptx

# 无模板：内置中性学术版式（标题 / 主张行 / 证据要点 / 页脚 + 配图栏）
python scripts/build_deck.py --plan work/deck-plan.json --paper work/paper.json \
    --out /app/output/deck.pptx
```

- **模板模式**：按名称找 `Title Slide` / `Title and Content`（中英文皆可），找不到才按占位符类型兜底；只写内容，不碰母版、主题色、页码规则。模板本身自带示例页时默认丢弃（`--template-mode layouts`）；若模板是一份"起稿 deck"需要在其上续写，用 `--template-mode deck`。
- **文本适配**：按字号逐档测量行数与高度，地板 14pt。放不下时**把细节移到讲稿**并记录 `bullets_moved_to_notes`，不会缩成 9pt 的蚂蚁字。
- **配图**：有裁剪图就等比放入图框；没有就画虚线占位框，写明"【图待补】Figure N · 原文 p.X"，绝不编造图形。
- **页脚**：每页带 `证据 / Evidence: Fig. 1 (p.4)`，与备注里的 `【证据定位】` 对应。
- 保存后立即重开校验：页数、每页有备注、每页有文字。

### 5. 渲染与自检：`render_preview.py`

```bash
python scripts/render_preview.py --deck /app/output/deck.pptx --outdir /app/output/preview
```

`soffice --headless` 转 PDF，再由 `pymupdf` 或 `pdftoppm` 转 PNG，同时做字体审计。

**这一步必须真跑一次再看图**：溢出、缺字、图缩成邮票、页脚被母版吃掉，只有渲染出来才知道。渲染失败就照实记 `degraded` 与原因，不要声称"已渲染通过"。

### 6. 一键跑通与结果：`run_pipeline.py`

```bash
python scripts/run_pipeline.py --case /input/case.json --input-dir /input \
    --workdir /app/work --out /app/output
```

依次执行 1→5，写出 `result.json`：`case_id`、逐页主张与证据、`artifacts`（deck/pdf/preview）、`sources`（含 sha256）、`uncertainty`、`changes`（所有降级与改动）、`checks`（校验/排版/渲染原始报告）。若案例给了 `output_contract` 字段，会按字段名自动填充并保留原始键名。

## 异常处理

| 现象 | 处置 |
|-|-|
| PDF 是扫描件/无文本层（`needs_manual_text`） | 明确写 `uncertainty`：需要 OCR 或人工文本；不要凭题注猜内容。可先用 OCR 工具产出 `.md` 再作为输入。 |
| 只有 `pdftotext`/`pypdf`，无 `pymupdf` | 能出全文与题注，但裁不出图 → 配图位置留占位框，`changes` 里记 `figure_placeholder`。 |
| 题注识别不到（图注写法特殊） | 手工在 plan 里用 `{"unit": "page:5", "page": 5, "quote": "…"}` 指向整页，仍可追溯。 |
| 模板占位符不足（没有正文占位符） | 自动降级为文本框排布并记 `body_as_textbox`；不覆盖母版。 |
| 页数超限 | 校验器按 `limits.max_slides` 报错；**先砍支撑页，不砍限制与结论页**。 |
| 正文放不下 | 移到备注，记 `bullets_moved_to_notes`；`--strict-fit` 可改为直接失败。 |
| 字体缺失 | 渲染报告给出 `missing` 列表；换主题字体或装字体，并把结论写进 `uncertainty`。 |
| `soffice` 不存在 | `preview` 标记 `degraded` 并给出手工导出办法；`result.json.status` 不写 `ok`。 |
| 找不到论文文件 | 明确失败，列出 `inputs.papers`，不猜路径。 |

**永远不要**：编造引用页码、改写数值单位、把示意图说成实验数据、用示例结果冒充正式案例运行、声称跑过没跑过的渲染。

## 最小示例（示意，不是正式案例结果）

仓库自带一份**自造**的示例论文与方案，用于验证链路（内容为示例，非真实研究）：

```bash
python scripts/run_pipeline.py \
  --case examples/example-input/case.json --input-dir examples/example-input \
  --workdir /tmp/p2d-work --out /tmp/p2d-out --plan examples/example-plan.json
```

得到 8 页，其中：封面 1 页、问题 1 页、方法 1 页、图证据 1 页、表证据 1 页、机制 1 页、限制 1 页、结论 1 页；每页带 `证据 / Evidence:` 页脚与讲稿备注。

示意输出（节选，**示例**）：

```
p4  主结果：电压随厚度上升
    claim : 开路电压随厚度单调上升至 1.11 V
    evidence: fig:1 p.1   verbatim ✓
    footer: 示例论文 2026 证据 / Evidence: Fig. 1 (p.1)
```

## 适用范围与限制

- 单篇论文、单次汇报；跨论文综述需要多次运行后人工合并页序。
- 只搬运原文图表：不重绘、不做统计再分析、不改单位。
- 版式适配是启发式的：模板千差万别，**第一次用新模板请看一眼渲染件**。
- 中文/英文混排按 CJK 宽度估算，极端字体（等宽、艺术字）下测量会偏保守。
- 不负责"讲得好不好"：备注给了结构与问答，具体语言风格仍要讲者自己过一遍。

## 自查清单（交付前）

- [ ] `validation.json` 的 `status` 是 `passed`，`errors` 为空；
- [ ] 每页只有一个主张，标题不是主张的复读；
- [ ] 每个数值都能在该页 `quote` 里找到，单位与原图一致；
- [ ] 图/表引用编号与正文一致（Fig. 3 就指 Fig. 3）；
- [ ] 至少有 1 页引用图、1 页引用表/节，主线没有只停在摘要；
- [ ] 每页有讲稿，且不是页面文字的复制；
- [ ] 渲染出的 PDF/PNG 逐页看过：无溢出、无缺字、图不变形；
- [ ] 打开 pptx 能逐页改字，母版/配色未被覆盖；
- [ ] `result.json` 的 `status`/`uncertainty`/`changes` 与事实一致——降级就写降级。

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

## 对照实验

`ABLATION` 与 `results/ablation.json`：同一篇论文，一路是朴素分块（首行当标题、其余当要点），一路是完整流水线。页数同为 8，但证据映射 0→8、讲稿备注 0→8、渲染预览 0→8。复现：`python scripts/ablation.py`。

## 依赖缺失时的行为（降级说明）

`python-pptx` 是**可选依赖**。没有它时不会在 import 阶段崩掉，而是：

1. `build_deck.py` 返回 `status: partial`，写出 `deck.outline.md`（Markdown 大纲，含每页标题/要点/证据）与 `deck.partial.json`（缺什么、下一步怎么办）；
2. `render_preview.py` 在 deck 文件不存在时**按计划直接出图**，`preview_kind: "plan-rendered (no LibreOffice)"`；
3. `run_pipeline.py` 继续产出证据映射（`evidence_map`）与 `slides`，并把 `status` 标为 `partial`、在 `uncertainty` 里写明"没有生成 .pptx"。

所以缺库时交付的是**大纲 + 证据映射 + 逐页预览图**，而不是"构建失败"。

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
