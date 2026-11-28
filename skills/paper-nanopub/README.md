# paper-nanopub

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**把论文拆成可核验的断言，导出为能被程序直接读的四图 TriG。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| 整段结论塞进一个 `assertion` 字段 | 无法逐条核对，也无法比较 | 拆成 主语—谓词—宾语；并列/多句会被拒收 |
| 谓词自由发挥（"表明""有助于"） | 下游无法比较，无法入库 | 10 个受控谓词，词表外直接拒绝 |
| 证据给一个章节号 | 回查时找不到 | 每条断言带 `segment_id` + 逐字引文 + 页码 |
| 只导出 JSON，声称"符合规范" | 解析器一跑就崩 | 输出 TriG，**用 rdflib 解析回来验证** |

## 安装

```bash
pip install pymupdf rdflib     # pymupdf 解析 PDF，rdflib 校验 TriG
# 可选后端：pdfplumber / pdfminer.six / poppler-utils(pdftotext) / pypdf
```

Python ≥ 3.9，无网络依赖。`rdflib` 只在校验时需要（`build_nanopubs.py` 会调用它）。

## 快速开始

```bash
python scripts/segment.py --input paper.pdf --out work
# 写 work/claims.json（见 SKILL.md 的字段与四条硬规则）
python scripts/build_nanopubs.py --claims work/claims.json --segments work/segments.json --out out
python scripts/selftest.py            # 22 项自检
```

产出：

| 文件 | 用途 |
|-|-|
| `nanopubs.trig` | 四图 TriG，一条断言一个 nanopublication |
| `nanopubs.json` | 同样的内容，给不读 RDF 的下游 |
| `claims.csv` | 断言行表，便于并排比较与人工校对 |
| `nanopubs.md` | 人读版：断言表 + 条件 + 证据锚点 |
| `result.json` | 平台读的结构化结果 + 检查报告 |

## 目录

```
SKILL.md                     技能本体：断言规则、四图结构、检查项、异常处置
README.md                    本文件
scripts/
  np_common.py               归一化、几何、稳定 id、哈希
  backends.py / layout.py / structure.py / tables.py / formulas.py / segment.py
                             PDF → 段表（复用已实测的版面引擎，含碎片合并与坏字形判定）
  np_vocab.py                命名空间、受控谓词词表、TriG 序列化、确定性 id
  build_nanopubs.py          输入校验 → TriG → 调用检查器 → 导出
  check_nanopubs.py          rdflib 解析回来验证：四图/词表/证据/原子性/来源链
  selftest.py                22 项自检（12 个反向用例）
references/
  predicate-vocabulary.md    10 个谓词的方向与定义、扩充规则
  output-schema.md           claims.json / TriG / result.json 字段
  failure-playbook.md        扫描件/多结论/证据跨图/谓词不够用 的处置
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **22/22 通过**（Windows + Python 3.12 + rdflib 7.6）。其中 **12 项是"必须拒收"的反向用例**：引文非逐字、页码错、主宾不被证据覆盖、断言含并列、断言含多句、缺条件、谓词不在词表、类型不在列表、重复断言、TriG 语法错、缺 pubinfo 图、head 缺链接、pubinfo 缺 createdBy。
- **真实论文端到端**：ResNet（12 页）→ 349 段 → 我写了 **7 条断言** → 生成 **7 个 nanopublication** → TriG 被 rdflib 重新解析 → `status=ok`、`issues={}`。
- 过程中检查器抓到我自己三处错：`ImageNet Localization` 那条我写了 `object localization`（原文是 "localize the objects"，属于**概括代替字面**）、`object` 里含 `and`（**没拆干净**）、以及一条 `3.57%` 被旧规则误判为"两句话"（**检查器自己的 bug**：把小数点当成句号）。前两处改断言，后一处改规则。

## 没有验证到的部分

- 没有在平台 3 个固定案例上跑过（看不到案例，也不应自造答案）。
- **不是 Trusty URI**：id 是主谓宾+证据的 SHA-256 前缀，确定性但不做 RDF 规范化，不能声称符合 Trusty URI 规范。
- 谓词词表是 `pcn:` 自有命名空间，**没有对齐 CiTO/PROV 等外部词表**（断言关系在现有公开词表里没有稳定对应，硬套会失真）。这是取舍，不是遗漏。
- 表格只把题注当证据，表体数值需人工核对。
- 扫描件不处理（交给 OCR）。

## 设计取舍

1. **词表封闭**：开放谓词看起来灵活，实际让"关系准确"无从检查。10 个够覆盖论文里的常见断言，不够时按文档扩。
2. **主宾必须是原文字面**：这是"对得上"最硬的一条。写概括很容易，但概括无法被证据支持。
3. **构建先拒、检查再验**：构建阶段拦结构错误（词表、重复、空字段），检查阶段解析 TriG 再验内容（证据、页码、覆盖）。两道关，各自能单独复跑。
4. **id 确定性**：同一断言重复运行得到同一个 URI，便于去重；同时明确它不是 Trusty URI。
5. **脚本不判断真假**：机器只能证明"这条断言挂了证据且结构合法"，不能证明"这条断言在科学上成立"。后者必须由人看，所以 `needs_human` 永远保留。

## 许可

MIT。
