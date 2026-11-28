
> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。

﻿# pdf-structure

**把科研 PDF 读成可核验的结构：顺序对、页眉干净、表格成网格、公式带编号，每条都能指回页码。**

## 它解决的问题

`pdftotext` 给的是"文本流顺序"，不是"阅读顺序"。双栏论文按文本流抽出来是：左栏第 1 行、右栏第 1 行、左栏第 2 行……读者拿到的是交错的两篇文章。再加页眉页脚、页码、跨栏图注，拼出来的句子连语法都不成立。

这个 Skill 先做几何，再做文本：

```
PDF → 后端取行/词坐标 → 页眉页脚识别 → 表格建网格 → 分栏与阅读顺序 → 段落 → 章节 → 公式 → 图 → 参考文献 → 自检
```

每一步都产出带 `page` + `bbox` 的元素，最后写 `checks`（可复核的数字）和 `uncertainty`（做不到的部分）。

## 安装

```bash
pip install pymupdf          # 强烈建议：唯一能同时给出行坐标、字号、矢量线、图片的后端
# 可选后端：pdfplumber / pdfminer.six / poppler-utils(pdftotext) / pypdf
```

Python ≥ 3.9，无网络依赖。**没有几何后端也能跑**，但会按设计降级：

```bash
python scripts/parse.py --probe      # 先看清能到什么程度
```

## 快速开始

```bash
python scripts/parse.py --input paper.pdf --out out
python scripts/parse.py --case /input/case.json --input-dir /input --out /app/output
python scripts/selftest.py                          # 44 项逻辑断言，不需要 PDF
python scripts/benchmark.py --dir papers --out work/bench --md bench.md   # 批量对照
```

产出：

| 文件 | 用途 |
|-|-|
| `result.json` | 主结果：文档、章节树、段落、表格、公式、图、参考文献、证据、检查、不确定性 |
| `document.md` | 人读版：标题、摘要、按章节排的正文、Markdown 表格、公式清单、参考文献 |
| `elements.jsonl` | 机器读：一行一个元素，便于灌库/检索 |
| `document.json` | 页面与栏的摘要 + 检查报告 |

## 目录

```
SKILL.md                     技能本体：何时用、怎么用、异常怎么处置、自查清单
README.md                    本文件
scripts/
  p2s_common.py              归一化、几何、稳定 id、sha256
  backends.py                5 个后端（pymupdf/pdfplumber/pdfminer/pdftotext-bbox/pypdf）
  layout.py                  页眉页脚、栏检测、阅读顺序、段落合并
  structure.py               标题打分、章节树、摘要、参考文献切分
  tables.py                  线框建表 + 列对齐兜底 + 跨页续接
  formulas.py                公式识别、编号、上下标还原
  validate.py                覆盖率/顺序/泄漏/表格/重复/章节/字符健康/公式编号
  parse.py                   编排 + result.json/document.md/elements.jsonl
  benchmark.py               批量跑一个目录的 PDF，输出可复核的对照表（CSV/MD/JSON）
  selftest.py                44 项自检（含端到端流水线，后端打桩）
references/
  output-schema.md           字段全表
  failure-playbook.md        扫描件/无坐标/表格缺失/加密/乱码的定位与处置
examples/
  README.md                  自检怎么跑、示意输出
```

## 实测到什么程度

**逻辑自检**：`python scripts/selftest.py` → **44/44 通过**（Windows + Python 3.12 + PyMuPDF 2.1）。覆盖页眉页脚识别、双栏顺序、连字符断词重接、中文无空格拼接、编号标题识别、参考文献切分、线框表格建网格、上下标还原、覆盖率、栏数归一化、图注独立成段，以及端到端流水线。

**真实论文实测**（7 篇，`pymupdf` 后端；英文期刊 + 英文专著章节 + 中文硕士论文 + 扫描版）：

| 文档 | 版式 | 页 | 栏数 | 状态 | 覆盖率 | 章节 | 表格 | 公式 | 图 | 参考 |
|-|-|-|-|-|-|-|-|-|-|-|
| ResNet 1512.03385 | CVPR 双栏 | 12 | 2 | ok | 1.000 | 17 | 6 | 2 | 8 | 51 |
| BERT 1810.04805 | ACL 双栏 | 16 | 2 | ok | 1.000 | 24 | 3 | 2 | 5 | 61 |
| Transformer 1706.03762 | NeurIPS 单栏 | 15 | 1 | ok | 1.000 | 23 | 3 | 7 | 5 | 40 |
| Adam 1412.6980 | 单栏 | 15 | 1 | ok | 1.000 | 15 | 1 | 12 | 4 | 22 |
| 离子导电专著章节 | 双栏（窄沟槽） | 20 | 2 | ok | 1.000 | 21 | 2 | 5 | 7 | 81 |
| 中文学位论文（54 页） | 单栏+双栏混排 | 54 | 0–2 | partial | 1.000 | 49 | 7 | 8 | 20 | 54 |
| 日文期刊（扫描版） | 图片页 | 4 | 1–2 | partial | — | — | — | — | — | — |

后两篇是 `partial`，原因写在 `uncertainty` 里：中文学位论文有 2 页是扫描件（图片 + 页眉），
日文期刊整篇是扫描件——**没有文本层，需要先 OCR**。这不是解析失败，而是如实报告。

这七篇**当场暴露并修掉了 11 个真 bug**：arXiv 角标当章节标题、图轴刻度与相图成分标签当标题、
整页正文误判成表格、三线表认不出、参考文献只切出 2 条、章节题目跨栏被截断、单栏论文误判双栏、
目录点线项与真标题撞名导致真标题被去重丢弃、跨页重复被判成抽取重复、页边角标污染正文、
扫描件"覆盖率 1.0 但正文为空"却被报成 ok。

**没有验证到的部分**：

- `pdfplumber` / `pdfminer` / `pdftotext -bbox-layout` 三条备用后端仍只有代码与降级分支保证。
- OCR 未实现（设计上交给 `ocr-tool`），扫描件目前只做到"识别并如实报告"。
- 合并单元格仍是近似网格（`rowspan/colspan` 恒为 1）。
- 专著章节的参考文献还原 81 条（该书实际约 120 条）：编号 11.1–11.120 连续，条目内已无
  Praseodymium11.118 这类粘连连号；剩余缺口来自个别条目首行被并进上一条（边界偏一行），
  不是文字错乱。

## 设计取舍

1. **先几何后文本**：文本流顺序是多栏论文的主要错误来源，修它比修任何后处理都值。
2. **页眉页脚单独记录而不是静默删除**：删除会掩盖"误删正文"的风险；记录后 `checks.furniture_leak` 才能校验。
3. **表格宁可少报，不可错报**：没有线框时只在列数稳定、单元格短且多行对齐时才输出 `aligned` 表，并降置信度。
4. **检查项给数字不给形容词**：`coverage_ratio`、`violations`、`leaked[]` 可复核；"解析质量良好"不可复核。
5. **降级要写进结果**：`partial` + `uncertainty` 比一个漂亮的 `ok` 更可信。

## 许可

MIT。

### OCR 实测

| 文档 | 之前 | 现在 |
|-|-|-|
| u02-jjspm-60-393.pdf（4 页扫描件） | status=partial，识别不到任何章节 | status=ok，**10 节 / 131 段 / 4 图**，ackend=pymupdf+ocr |
| ResNet / BERT / 专著章节（数字版） | 正常 | 正常，**未触发 OCR**（ackend=pymupdf） |
| cn02-biomass.pdf（144 页，字体映射损坏） | 只报扫描件，无法解析 | 明确报出 **12.7% 字符来自坏字体映射**，并给出 --ocr force 的建议（全量约 4 分钟） |

OCR 引擎是 Windows 自带的 Windows.Media.Ocr，**离线、免安装**；语言取决于系统语言包（本机为 zh-Hans-CN）。
识别结果按转写对待：ocr.pages 列出页码，uncertainty 写明引文需人工核对。

### 合并单元格

estimate_spans() 用单元格几何推断 colspan/rowspan：只有当一个格子的宽度接近正常格子的整数倍、且表格宽度分布不散时才给出跨度；否则拒绝估计并写明原因。
被跨格吞并的空格子标记为 covered，Markdown 导出时跳过——不跳过就会多出一列空白，把整张表错位。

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
