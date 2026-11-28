# 异常处置手册

顺序：**先看 `quality` 与 `counts`，再决定要不要往下做笔记。** 一篇读不动的论文，最好的产出是"读不动"这个结论加原因。

## 0. 开跑先看三件事

```bash
python scripts/segment.py --input paper.pdf --out work
# 1) quality.verdict：ok / degraded / unusable
# 2) counts.by_type：body 是否为 0，sections 是否有标题
# 3) 抽 2 段把 page/bbox 对回原文
```

| 看到 | 含义 | 下一步 |
|-|-|-|
| `verdict=unusable` | 文本层损坏（逐字分块或坏字体），中位段长极小 | 停止，先 OCR，把结论写进 `uncertainty` |
| `verdict=degraded` | 少量坏字形 | 继续，但在 `open_questions` 标出受影响章节 |
| `body=0` | 版面解析失败或扫描件 | 换后端 / OCR |
| `sections=[]` | 标题识别不到 | 骨架会退化成一个 front block，需人工补章节名 |

## 1. 扫描件（无文本层）

`uncertainty` 会点名页号。处置：先 OCR，再对 OCR 文本重新切段。OCR 错字会进入引文，**必须在 `uncertainty` 写明"引文来自 OCR"**，否则"逐字"这个承诺是假的。

## 2. 文本层逐字分块（中文论文常见）

现象：`changes` 里有"merged N text fragment(s)"，中位段长很小。`layout.reflow_fragments` 已按基线合并同行碎片；若合并后仍碎（例如整页都碎），说明该 PDF 的排版不是按行输出的，硬记笔记会产生大量伪段——此时按 `unusable` 处理。

## 3. 字体映射损坏（私有区字符）

现象：`glyph_damage` 为真的段很多，文本里出现 `\ue5d2` 这类字符。

处置：
1. 少量：在 `open_questions` 记下受影响页，笔记里引用时避开这些字；
2. 大量（>20%）：判 `unusable`，建议 OCR。

## 4. 章节识别不到 / 章节错位

现象：`unanchored_sections` 非空，或 block 的标题与论文目录不符。

处置：
- 先确认不是 PDF 书签缺失（本 Skill 不读书签，只读字形与编号）；
- 论文用无编号标题且字号与正文相同 → 只能人工在 `notes.json` 里补 `heading`，但**必须与原文一致**；
- 不要在笔记里发明论文没有的章节（检查器会拦 `block_without_section`）。

## 5. 论文没有"局限"一节

`limitations` 不能留空。两种合格写法：

1. 找到最接近的原文（例如作者在 conclusion 里写 "future work"），引用它并写"论文未单列局限，据 X 段推断"；
2. 明确写 `reported_in_paper: false` 并给出理由，同时在 `open_questions` 记一条。

**不合格**：留空、写"无"而不解释、用常识补一条没有来源的局限。

## 6. 论断数字对不上

现象：`claim_number_not_in_evidence`，并指出具体数字。

处置：回原文核对是**写错**还是**单位/数量级换算**。原文写 `1.28 million`，笔记写"128 万"就会被判——因为证据里没有"128"。要么在证据里补上含该数字的原句，要么按原文单位写。

## 7. 表格与公式

- 表格只把**表头**作为可引用元素；表体数值要引用时，请在笔记里注明"表 N（第 X 页），数值需人工核对"。
- 公式按原文写法引用，不改写符号；公式编号要保留。

## 8. 多篇论文并排比较

每篇单独跑一次（各自的 `notes.json`），再用 `notes.csv` 汇总。字段是统一的，所以可以直接并排；但**语义合并（"这两篇结论矛盾"）属于人的判断**，不要写成机器结论。

## 9. 长文（100 页以上）

- 先看 `quality`；`ok` 再跑，否则会产出一堆伪段。
- 长文的 `sections` 多，骨架 block 会很多。可以只填任务要求的章节区间，但**未填的 block 要在 `open_questions` 里列出**，不要静默略过。

## 10. 交付前最后一遍

```bash
python scripts/selftest.py        # 21 项，含 10 个反向用例
```

再按 `SKILL.md` 的自查清单逐条过。检查器报的每一类问题，要么修掉，要么写进 `uncertainty`／`open_questions`——不能不提。
