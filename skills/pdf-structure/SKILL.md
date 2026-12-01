---
name: pdf-structure
description: "把一份科研 PDF 解析成**可回到原文**的结构化结果：正文与段落、章节层级、表格单元格、公式与特殊字符、图表题注与页码定位。当任务涉及 PDF 文字提取、双栏/多栏阅读顺序、表格结构还原、章节识别、扫描件文字识别，或需要为问答/翻译/知识抽取准备可核验的结构化输入时调用。不用于与 PDF 解析无关的纯写作或数值计算。"
---

## 1. 用途与触发条件

把一份科研 PDF 解析成**可回到原文**的结构化结果：正文与段落、章节层级、表格单元格、公式与特殊字符、图表题注与页码定位。当任务涉及 PDF 文字提取、双栏/多栏阅读顺序、表格结构还原、章节识别、扫描件文字识别，或需要为问答/翻译/知识抽取准备可核验的结构化输入时调用。不用于与 PDF 解析无关的纯写作或数值计算。

## 2. 运行环境与路径约定

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、`output_contract`、材料清单与约束 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录，中间产物放这里 |
| `/app/output` | 交付目录：`result.json` + 本技能的主产物 |

路径以运行时实际挂载为准；不存在时回退到当前目录下的同名目录。先 `ls` 确认，再动手。

**铁律：读实际文件，不凭标签臆断。** 底稿的事实、数字、术语以读到的内容为准；不新增材料外的事实，不依据错误的领域标签补造数据。

## 3. 交付物与 result.json 的三条铁律

本技能交付 ``document.md`（按原始阅读顺序的正文）+ `structure.json`（章节树 / 表格 / 公式 / 图表与页级定位）`，以及：

| 文件 | 内容 |
|---|---|
| `result.json` | 结构化结果：`case_id`、主结果、证据定位、`status`、`uncertainty`、变更记录 |
| `structure.json` | 章节树、表格行列、公式编号、图表题注，每项带页码与 bbox |
| `document.md` | 与人阅读顺序一致的正文，页眉页脚已剔除 |

**铁律一：逐字段回填 `case.json` 的 `output_contract`。** 字段名以契约为准，不自造字段；契约里有的字段必须有值，确实拿不到就填 `null` 并在 `uncertainty` 里说明原因。

**铁律二：早落盘、增量补全。** 读完输入立刻写出 `result.json` 骨架（`case_id` + `status:"partial"`），之后每完成一步就更新一次。**任何时刻进程被杀、预算耗尽，`/app/output` 里都要有一份能读的结果。**

**铁律三：状态如实。** `status` 只能是 `ok` / `partial` / `failed`；`partial` 必须在 `uncertainty` 里写清缺什么、为什么、可人工接管的位置。

## 3bis 输出 Schema（逐字段定义，不许自造字段名）

`result.json` 必须包含下列字段；字段缺失按"未交付"处理。

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "document": {"pages": 0, "backend": "pymupdf|pdftotext|platform-tool|none",
               "has_text_layer": true, "language": "en|zh|unknown",
               "scanned_pages": [1, 2]},
  "reading_order": {"method": "column-bands|content-stream", "columns": 2,
                    "spanning_elements": ["section-heading", "figure"]},
  "sections": [{"title": "string", "level": 1, "number": "2.1",
                "page": 3, "bbox": [x0, y0, x1, y1], "confidence": "high|medium"}],
  "tables": [{"id": "t1", "page": 4, "bbox": [..], "rows": 8, "cols": 4,
              "cells": [["h1", "h2"], ["v1", "v2"]],
              "merged": [{"r1": 0, "c1": 1, "r2": 0, "c2": 3}],
              "caption": "Table 1. ...", "confidence": "high|medium"}],
  "formulas": [{"id": "eq1", "page": 5, "number": "(1)", "text": "y = F(x) + x",
                "bbox": [..], "bbox_confirmed": true}],
  "figures": [{"id": "f1", "page": 4, "caption": "Fig. 1. ...", "bbox": [..]}],
  "references": [{"marker": "[1]", "page": 9, "text": "完整原文",
                  "authors": "string|null", "year": "1994|null",
                  "title": "string|null", "doi": "string|null",
                  "split_confidence": "high|medium"}],
  "verification": {"see": "3ter"},
  "uncertainty": ["读不出/拿不准的具体项，写清页码与原因"],
  "changes": ["为得到结果做的处理，例如「第 7 页无文字层，未做 OCR」"],
  "output_contract": {"<case.json 里的字段名>": "<值或 null>"}
}
```

**字段级硬规则**

| 字段 | 规则 |
|---|---|
| `sections[].page` / `bbox` | 必须有；拿不到坐标就 `bbox: null` 并在 `uncertainty` 说明 |
| `tables[].cells` | 二维数组，行列数必须与 `rows`/`cols` 一致 |
| `references[].text` | 逐字原文，不做规范化改写 |
| `formulas[].bbox_confirmed` | 没有坐标时为 `false`，不许假装确认 |
| `output_contract` | 键名必须与 `case.json` 一致，一个不多一个不少 |

## 3ter 逐项核验表（每条都进 `verification`，带 status）

| 核验项 | 怎么核 | status 取值 |
|---|---|---|
| 文字保真 | 每页抽 3 行，与原文逐字比对 | `pass` / `edited` / `not_checked` |
| 阅读顺序 | 双栏页检查跨栏元素是否把段落切断 | `pass` / `interleaved` / `n/a` |
| 表格行列 | 抽查 2 个单元格位置，对照原图 | `pass` / `shifted` / `unverified` |
| 公式符号 | 上下标与希腊字母逐个比对 | `pass` / `distorted` / `unverified` |
| 页眉页脚 | 检查正文中有无重复出现的页眉字符串 | `pass` / `leaked` |
| 扫描页 | 无文字层的页是否给了替代方案 | `pass` / `ocr` / `unreadable` |

写成数组，每条 `{"item": ..., "value": ..., "status": ..., "note": ...}`。`status` 不是 `pass` 的项必须出现在 `uncertainty` 里。

## 3quater 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 无文字层（扫描件） | 每页字符数 ≈ 0 且页面有图像 | 有 OCR 就 OCR，没有就列出页码 | `partial` |
| 加密 | 打开时报加密标志 | 尝试空密码，失败则标注需人工解密 | `failed` |
| 多栏交错 | 同一行存在两个以上文本块且间距大 | 走分栏重排；重排失败则保留原顺序并标注 | `partial` |
| 表格跨页 | 表头在上一页、数据在下一页 | 合并并标注"跨页续表" | `ok` |
| 字体无 Unicode 映射 | 抽取结果为替换字符 | 标注受影响页码，不猜字 | `partial` |
| 全部后端不可用 | `backend == none` | 输出 `backend_attempts` 与缺失依赖名 | `failed` |

## 4. 标准流程

### 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

### 步骤 0.5 · 先探一次可用后端（省时间）

```bash
python scripts/parse.py --probe
```

它会列出这台机器上哪些 PDF 后端可用（pymupdf / pdfplumber / pdfminer / pdftotext / 平台工具）。
**探到什么就用什么，一个都不可用时直接走下方的降级路径**，不要花时间反复试。

### 步骤 1 · 盘点 PDF，决定策略

先量出：页数、每页文本量、有没有文字层、是不是扫描件、有没有多栏、字体是否可映射。判定依据只能是实际读到的字节，不是文件名。

- 有文字层 → 走结构化抽取；
- 无文字层 → 走 OCR（缺 OCR 就如实标注该页无法读出，并给出页码范围）；
- 多栏 → 必须做分栏重排，否则会串栏。

### 步骤 2 · 抽取正文并按版面顺序重排

双栏/多栏页：找出跨栏元素（标题、跨栏图、脚注），用它们把页面切成横向带；带内先左栏到底再右栏。跨页续段要合并，页眉页脚按"重复出现在相同高度"的规则剔除。

### 步骤 3 · 拆结构

- 章节：编号（`1`、`1.1`、`2.3.1`）+ 字号/加粗等排版证据，两路一致才算高置信；
- 表格：行列边界、合并单元格、多级表头、跨页续表；
- 公式：编号与原文对照，上下标与希腊字母保真；
- 图表：题注文本 + 所在页 + 大致位置。

### 步骤 4 · 回原文核验

每一条结构结果都要能指回页码/区块。抽查至少 3 处：数字、行内公式、表格单元格；对不上就标 `uncertainty`，不要改数字去凑。

### 步骤 5 · 交付

写出 `document.md`、`structure.json`，把 `result.json` 的 `status` 改成 `ok`/`partial`，回填 `output_contract` 全部字段。

## 5. 异常与降级（必须继续，不许中止）

| 情况 | 处置 |
|---|---|
| 没有任何 PDF 库 | 用 `pdf-text-tool` / `pdftotext` / `pdftext` 任一命令行工具；都没有就把 PDF 当二进制解析 Flate 流，提取 `Tj`/`TJ` 文本，并在 `uncertainty` 注明"无坐标、无法保证阅读顺序" |
| 扫描件且无 OCR | 输出页数与每页图片尺寸，标注"文本层缺失，需 OCR"，`status:"partial"` |
| 加密 | 记录加密类型，尝试空密码，失败则标注需人工解密 |
| 表格无法还原 | 退化为"表格区域逐行文本 + 行列数估计"，明确标注不是单元格级 |

通用原则：

- 缺少某个库或工具 → **在 `uncertainty` 里写明是哪个、影响哪一节**，然后用剩下的手段继续，不要抛异常退出。
- 输入损坏 / 只有图片 / 编码异常 → 记录已尝试的每一种手段，输出能拿到的部分。
- 时间或预算将尽 → 先把已有结果落盘成 `status:"partial"`，再考虑继续。

## 6. 自查清单（交付前逐条过）

- [ ] `result.json` 里有 `case_id`，且 `output_contract` 每个字段都有值或显式 `null` + 原因
- [ ] 每节、每张表、每个公式都能指回页码
- [ ] 页眉页脚没有被混进正文
- [ ] 双栏页的段落没有串栏
- [ ] 扫描页/读不出的部分如实标注，没有靠猜补齐
- [ ] `status` 与实际完成度一致

## 7. 随附脚本（可选加速器，不是必需品）

以本技能目录为根（运行时即 `/skills/weekly-skill`）。**这些脚本是加速手段：能跑就跑，跑不起来就按第 4、5 节用 Agent 自己的能力完成。**没有任何脚本是"不跑就不算交付"的前置条件。

| 路径 | 用途 | 缺失/失败时 |
|---|---|---|
| `scripts/parse.py` | 一条命令完成抽取 → 重排 → 结构 → 校验，输出 `result.json`/`document.md` | 缺 PDF 库时它会降级并列出每个后端失败原因；读它的 `backend_attempts` 就知道缺什么 |
| `scripts/selftest.py` | 54 项自检（含必须被拒收的反向用例） | 只是自检，不影响交付 |
| `scripts/ablation.py` | 同一篇论文「无 Skill vs 本 Skill」对照，产出 `results/ablation.json` | 用于向评审证明增益，可跳过 |

## 8. 诚实性

- 材料不足、互相冲突、需要人工确认的地方，明确标注，不硬编、不假装成功。
- 无法完整交付时，先保存诚实的部分结果（已完成的段落 + 已定位的问题清单），再增量改进。
- 不伪造缺失的软件状态、不编造数据或基准分数。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
