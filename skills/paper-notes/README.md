# paper-notes

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**把论文变成可复用笔记：骨架跟着论文自己的章节，每条论断都挂逐字证据与页码。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| 套 "Introduction / Methods / Results" 模板 | 论文的重点被抹平，章节名对不上 | 骨架由论文的 `sections` 生成，标题**照抄原文**；套模板会被检查器判 `generic_template` |
| 只记结论 | 让结论成立的条件丢了，笔记不可复用 | `method` 类必填 `conditions` / `assumptions`；`results` 必填 `numbers` / `comparisons` |
| "见第 3 节" | 回查时找不到具体位置 | 每条论断带 `segment_id` + `quote` + `page`；引文必须逐字 |
| 写成一篇文章 | 下次无法加工、无法比较 | 输出 `notes.json` / `notes.csv` / `claims.jsonl` 三种可检索形态 |

## 安装

```bash
pip install pymupdf          # 强烈建议：给出坐标与字号，章节识别才可靠
# 可选：pdfplumber / pdfminer.six / poppler-utils(pdftotext) / pypdf
```

Python ≥ 3.9，无网络依赖。

## 快速开始

```bash
python scripts/segment.py  --input paper.pdf --out work
python scripts/skeleton.py --segments work/segments.json
# 按 required_fields 填 work/notes.json
python scripts/check_notes.py --segments work/segments.json --notes work/notes.json
python scripts/render_notes.py --segments work/segments.json --notes work/notes.json --out out
python scripts/selftest.py            # 21 项自检，不需要 PDF
```

## 目录

```
SKILL.md                     技能本体：用法、字段字典、检查项、异常处置、自查清单
README.md                    本文件
scripts/
  p2n_common.py              归一化、几何、稳定 id、哈希
  backends.py                5 个 PDF 后端（pymupdf / pdfplumber / pdfminer / pdftotext / pypdf）
  layout.py                  页眉页脚、栏检测、阅读顺序、段落合并、**同行碎片合并**
  structure.py               标题打分、章节树、参考文献切分
  tables.py                  表格重建（表头作为可引用元素）
  formulas.py                公式识别与编号
  segment.py                 PDF → 段表（含 front_matter / figure_text / link 剔除、坏字形判定）
  skeleton.py                段表 → 按论文章节生成的笔记骨架
  check_notes.py             结构对齐 / 字段完备 / 证据绑定 / 可复用性
  render_notes.py            notes.md + notes.csv + claims.jsonl + result.json
  selftest.py                21 项自检（含 10 个"必须拒收"的反向用例）
references/
  output-schema.md           四个中间/最终文件的字段全表
  failure-playbook.md        扫描件/逐字分块/无章节/无局限/多论文 的处置
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **21/21 通过**。其中 **10 项是反向用例**：引文非逐字、证据指向不存在的段、论断无证据、论断数字不在证据里、凭空增加章节、把标题改成模板名、局限无证据、卡片字段空、通用模板标题、论断编号重复——**每一条都必须被拒收**，拒不掉就算失败。
- **真实论文端到端**：ResNet（CVPR，12 页）
  - 切段 349 段，识别出 **13 个正文节**
  - 骨架 **13 个 block**，与论文章节一一对应，`coverage = 1.0`
  - 填了 13 个 block 的字段、5 条论断、4 个知识点、2 条局限
  - 检查 → `passed`；产出 `notes.md` / `notes.csv` / `claims.jsonl` / `result.json`
- **过程中检查器抓到了我自己的两处错**：一条论断写了"128 万"而原文是"1.28 million"（数字不匹配）、一条证据的页码写成了第 1 页而原文在第 4 页。两处都是**真的错**，改的是笔记不是检查器。

## 没有验证到的部分

- 没有在评测平台的 3 个固定案例上跑过（看不到案例，也不应自造答案冒充）。
- 表格只把表头当作可引用元素，表体数值未逐格核验。
- 跨论文比较只做字段级并排（`notes.csv`），不做语义合并。
- 扫描件不处理（交给 OCR）；144 页级的中文长论文若文本层损坏，会判 `unusable` 而不是硬记。

## 设计取舍

1. **骨架来自论文，不来自模板**：模板会让笔记"看起来整齐"，但把论文真正的论证顺序抹掉。检查器专门拦这件事。
2. **条件与假设独立成字段**：结论可以抄，条件必须读。这是笔记能不能被复用的分水岭。
3. **引文必须逐字**：转述无法机器校验，等于没有证据。
4. **未报告就写未报告**：留空会被拦，编造会被引文校验拦，只有"如实说没写"能通过。
5. **脚本不写笔记**：理解由 Agent 做，机器只做结构与证据。分工清楚，两边都可复核。

## 许可

MIT。
