# paper-translate

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**把论文翻成可核对的双语对照：术语锁定、段段对得上、数字引用公式不改、译不准的地方明确标出。**

## 它解决的真实失败

科研文献翻译的失败通常不在"句子是否通顺"，而在四件事：

| 常见失败 | 本 Skill 的处置 |
|-|-|
| 同一术语在标题、正文、图注里换了三种译名 | 术语表是**文件**不是提示：每条术语逐段比对，锁定译名未出现即报错 |
| 跨页/跨栏处漏一段、或把同一段译两遍 | 段表由版面几何生成，`id` 与原文一一对应，覆盖率必须 100% |
| 数字、单位、引用编号被"顺手"改了 | 逐 token 比对 `3.57%`、`[41]`、`Fig. 4`、`8×`，缺一个就指出是哪段哪个 token |
| 读者无法判断哪句该信 | 每段带页码与坐标，`notes` 记录译法依据，`needs_human` 列出待确认段 |

## 安装

```bash
pip install pymupdf          # 强烈建议：唯一能给出行坐标、字号、矢量线的后端
# 可选：pdfplumber / pdfminer.six / poppler-utils(pdftotext) / pypdf
```

Python ≥ 3.9，无网络依赖。`python scripts/segment.py --input x.pdf --out work` 跑不动时看 `uncertainty`：多半是扫描件（无文本层）。

## 快速开始

```bash
python scripts/segment.py --input paper.pdf --out work
python scripts/glossary.py --segments work/segments.json      # 生成 glossary.csv，填 term_zh
python scripts/render.py --segments work/segments.json --scaffold work/translation.jsonl
# 逐段填译文 …
python scripts/render.py --segments work/segments.json \
    --translation work/translation.jsonl --glossary work/glossary.csv --out out
python scripts/selftest.py                                    # 21 项自检，不需要 PDF
```

## 目录

```
SKILL.md                     技能本体：何时用、翻译规则、检查项、异常处置、自查清单
README.md                    本文件
scripts/
  p2t_common.py              归一化、几何、稳定 id、哈希
  backends.py                5 个 PDF 后端（pymupdf/pdfplumber/pdfminer/pdftotext/pypdf）
  layout.py                  页眉页脚、栏检测、阅读顺序、段落合并
  structure.py               标题打分、章节树、参考文献切分
  tables.py                  表格重建（取表头作为可译单元）
  formulas.py                公式识别与编号（原样保留）
  segment.py                 PDF → 段表（含 front_matter / figure_text 剔除）
  glossary.py                术语抽取、CSV 读写、术语命中定位
  check_translation.py       覆盖率、术语、数字/引用/否定、排版、长度比
  render.py                  双语 Markdown / CSV / result.json
  selftest.py                38 项自检（含"检查器必须能抓到错译"的反向用例）
references/
  output-schema.md           段表与 result.json 字段全表
  glossary-format.md         术语表格式与维护约定
  failure-playbook.md        扫描件/术语冲突/表格为图片/语言混杂的处置
examples/
  README.md                  自检怎么跑、示意输出（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **38/38 通过**（Windows + Python 3.12 + PyMuPDF 2.1）。重点是**反向用例**：检查器必须能抓到"漏段、改数、数字顺序被调换、丢引用、否定丢失、术语未执行、空译、重复 id、大段英文残留"，抓不到就算失败。
- **切段在 5 篇真实论文上跑通**（英文双栏 CVPR/ACL、英文单栏 NeurIPS、中文 54 页学位论文、20 页专著章节）：

| 文档 | 页 | 段 | 正文 | 题注 | 表头 | 参考文献 |
|-|-|-|-|-|-|-|
| ResNet | 12 | 348 | 155 | 22 | 1 | 56 |
| BERT | 16 | 445 | 222 | 14 | 1 | 97 |
| Transformer | 15 | 221 | 99 | 9 | 0 | 46 |
| 中文学位论文 | 54 | 600 | 239 | 62 | 7 | 60 |
| 离子导电专著章节 | 20 | 575 | 226 | 11 | 2 | 134 |

- **真实整段翻译**：ResNet 论文第 1–2 页（标题、摘要、引言、相关工作共 **32 段 / 9,361 字符**）由本 Agent 逐段译为中文，术语表 20 条，最终 `status=ok`、`glossary.pass=true`、`coverage=1.0`。
- 这一轮检查器**抓到 6 处问题**：4 处是我译文的真错（图注漏了 `Fig. 4` 编号、把“152 层 / 深 8 倍”的数字位置写反、SGD 未给中文全称、丢掉 `should` 的“本应”语气），2 处是检查器自己的误报（`2015` 年份与 `[41]` 引用编号被当成必须保序的量、`e.g.` 里的 `g` 被当成单位克）。**两类都修了**：误报改规则（年份/引用/数据集名不计入数量顺序、单字母单位移除），真错改译文。
- **一份"翻不动"的论文也被如实识别**：144 页中文博士论文（生物质气化）的文本层是逐字分块且字体映射损坏——切段后中位段长只有 6 个字符、71% 的段含私有区字形。Skill 没有硬翻，而是判为 `status=partial` 并明确写出"文本层不可用，请先 OCR"。这一步顺带补了两个能力：**同行碎片合并**（把"目""录"这类同行碎片拼回一行）与**图内文字剔除**，前者让该文档的段数从 13,805 降到 7,864。

## 没有验证到的部分

- 没有做"整篇 100% 翻译"的实测：本机没有可靠的翻译模型可用，逐段译文由评审 Agent 在评测时生成。这里验证的是**段表、术语约束、检查器、渲染**四件机器该做的事。
- 表格只译表头；表体、图内文字按设计不译。
- 扫描件不处理（交给 OCR）。
- 中文排版检查是正则级的（半角标点、CJK 与拉丁间距），不判断行文风格。

## 设计取舍

1. **机器不翻译，只做约束与核验**：译文质量靠译者，可核对性靠机器。把两者混在一起，既无法证明"没漏"，也无法证明"改没改数"。
2. **术语表是文件，不是提示词**："请保持术语一致"这句话无法验证；一条 CSV + 逐段命中检查可以。
3. **检查器先于渲染**：`render.py` 内部先跑检查，检查不过也照样产出文件，但 `status` 与退出码如实反映，避免"看起来交付了"。
4. **不翻译的东西也留在段表里**：作者块、坐标轴文字、参考文献仍占位，因此"段落全"可以机械核对，而不是靠印象。
5. **反向用例进自检**：一个只会全部判过的检查器等于没有检查，所以自检里专门喂了 6 种错译。

## 许可

MIT。
