# paper-kg

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**把一篇论文变成能查、能回查的小图谱：实体有字面，关系有同一句话，导出能被图工具直接读。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| 实体凭常识补（"attention mechanism" 原文没写） | 图谱里混进了论文没说过的概念 | `canonical`/别名必须出现在所引段落，否则 `entity_not_in_text` |
| 两句话各提一个实体就画一条边 | 共现被当成关系 | 引文**必须同时提到两端**，否则 `edge_does_not_mention_*` |
| 同对象两个节点 / 不同对象被合并 | 图不可查询，错误难修 | `duplicate_entity`、`alias_collision`、`merge_without_basis` |
| 导出 JSON 就宣称"可导入图工具" | 换个工具就打不开 | 导出 GraphML 并**解析回来**验证节点/边一致 |
| 没写过任何查询 | 无法证明图"能查" | 至少 3 个查询，且空结果必须写清原因 |

## 安装

```bash
pip install pymupdf          # 解析 PDF；GraphML 校验只用标准库 xml.etree
```

Python ≥ 3.9，无网络依赖。

## 快速开始

```bash
python scripts/segment.py --input paper.pdf --out work
# 写 work/kg-input.json（实体 + 关系 + 查询）
python scripts/build_kg.py --input work/kg-input.json --segments work/segments.json --out out
python scripts/selftest.py            # 30 项自检，不需要 PDF
```

产出：

| 文件 | 用途 |
|-|-|
| `paper-kg.json` | 图谱本体（节点/边/查询 + 全部证据字段） |
| `paper-kg.graphml` | 标准 GraphML，Gephi/yEd/NetworkX 可直接打开 |
| `nodes.csv` / `edges.csv` | 并排比较、表格校对 |
| `paper-kg.md` | 人读版：实体表、关系表（含原文）、查询结果 |
| `result.json` | 平台读的结构化结果 + 检查报告 |

## 目录

```
SKILL.md                     技能本体：输入格式、四条硬规则、检查项、异常处置
README.md                    本文件
scripts/
  kg_common.py               归一化、几何、稳定 id、哈希
  backends.py / layout.py / structure.py / tables.py / formulas.py / segment.py
                             PDF → 段表（复用已实测的版面引擎）
  kg_schema.py               实体/关系词表、id 生成、GraphML 导出与回读
  build_kg.py                名字解析 → 图谱 → 导出 → 调用检查器 → result.json
  check_kg.py                实体接地、关系接地、别名、查询、导出校验
  selftest.py                30 项自检（21 个反向用例）
references/
  entity-relation-schema.md  10 类实体、12 个关系（方向/是否需要条件）
  output-schema.md           kg-input.json / paper-kg.json / result.json 字段
  failure-playbook.md        共现冒充关系、别名冲突、增量更新 的处置
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **30/30 通过**。其中 **21 项是"必须拒收"的反向用例**：实体不在原文、类型不在词表、页码错、关系不在词表、端点不存在、引文非逐字、引文没提到另一端、自环、缺条件、重复实体、别名冲突、合并无依据、查询不足 3 个、查询指向不存在的边、空查询无解释、孤立节点无理由、GraphML 悬空边、GraphML 非 XML 等。
- **真实论文端到端**：ResNet（12 页）→ 349 段 → **8 个实体、4 条关系、4 个查询** → GraphML 回读一致 → `status=ok`。
- 过程中检查器抓到我两处真问题：`degradation` 引错了段（那句话里没有这个词）、有节点孤立没写理由；另一处是**检查器自己的误报**（把 `residual learning` 这类小写方法名判为不合格），已删掉该规则换成"实体名过短"检查。

## 没有验证到的部分

- 没有在平台 3 个固定案例上跑过（看不到案例，也不应自造答案）。
- 规模：**单篇设计**，10–50 节点量级；跨论文增量合并只给了 id 规则（规范名哈希），合并器没有实现。
- 实体/关系词表是封闭的 10 类 / 12 个关系，词表外会被拒；扩词表有文档但需人工决定。
- 表格只把题注当证据，表体数值需人工核对。
- 扫描件不处理（交给 OCR）。

## 设计取舍

1. **关系必须"同句"支持**：这是本 Skill 最硬的一条，也是最容易偷懒的一条。放宽到"同段"会让图谱迅速充满假边。
2. **词表封闭**：开放命名无法查询，也无法检查方向。
3. **错误合并比重复节点更糟**：所以别名冲突一律拦下，让人来决定。
4. **查询必须包含"答不了"**：这既是题面要求，也是常识——一张只能回答已知问题的图没有价值。
5. **脚本不判断真假**：机器能证明"这条边有同句证据且两端都出现过"，不能证明"这个关系在科学上成立"。后者要人看，所以 `needs_human` 永远保留。

## 许可

MIT。
