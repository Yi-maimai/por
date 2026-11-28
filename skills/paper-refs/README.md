# paper-refs

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**正文引用、文献条目、条目字段，三者对不上就报出来；合并与不合并都要给理由。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| 只检查格式 | 正文 `[7]` 而列表只有 6 条，格式再对也没用 | `number_gap` / `number_without_entry` / `entry_never_cited` |
| "智能去重" | 同作者同年的两篇不同论文被合并 | `possible_false_merge` 明确**不合并**并说明原因 |
| 只给渲染结果 | 没人知道为什么这两条被合并 | `merges[].reason`：同 DOI / 预印本与正式版 / 标题相似度数值 |
| 引用主题不匹配没人查 | `[2]` 挂在了一句与它无关的话上 | `weak_topical_match` + `citation_map.csv` 逐句对照 |
| 缺字段就留空 | 投稿被编辑部退回 | `missing_field` 按类型列出缺什么 |

## 安装

Python ≥ 3.9，无网络依赖。可选：`pip install python-docx pymupdf`（读 `.docx` / `.pdf` 时需要）。

## 快速开始

```bash
python scripts/extract_refs.py --input manuscript.md --out work
python scripts/build_refs.py --refs work/refs.json --out out --style vancouver
python scripts/selftest.py            # 30 项自检
```

产出：

| 文件 | 用途 |
|-|-|
| `references.<style>.md` | 目标样式的文献表（vancouver / apa / ieee / gbt7714） |
| `references.bib` | BibTeX，可直接进 Zotero/JabRef |
| `references.ris` | RIS，可进 EndNote |
| `citation_map.csv` | 正文句子 → 引用 → 解析到的条目 → 主题重叠度 |
| `checks.json` | 完整检查报告（含合并理由与不合并理由） |
| `result.json` | 平台读的结构化结果 |

## 目录

```
SKILL.md                     技能本体：四个考核点、合并判据、异常处置、自查清单
README.md                    本文件
scripts/
  refs_common.py             引用识别、文献解析（分段打分）、去重判据、四种样式渲染与校验
  extract_refs.py            稿件 → 正文引用 + 文献条目 + 解析证据
  check_refs.py              挂得对 / 编得顺 / 收得净 / 对得上
  build_refs.py              渲染 + BibTeX + RIS + 引用对照表 + result.json
  selftest.py                30 项自检（11 个拒收 + 2 个防误报）
references/
  citation-styles.md         四种样式的规则、类型标识、字段要求、解析证据格式
  output-schema.md           字段全表 + 失败处置
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **30/30 通过**。11 个拒收用例覆盖：断号、引用超界、孤儿条目、同 DOI 重复、预印本与正式版、标题里挂引用、混用两种引用制、缺 venue、非法 DOI、年份离谱、主题不匹配。
- 2 个防误报用例：`[2-4]` 这种区间引用不算断号；同作者同年的两篇不同论文**不合并**。
- **真实运行**：一份带 5 条文献的稿件 → 报出「条目 1 与 4 同 DOI」「第 2 段只有末句挂引用」「3 处主题不匹配」，`status=failed`；修好后 3 条文献、3 处引用、`status=ok`。
- 解析器在这份稿件上翻了两次车（换行被抹平导致只提出 1 条；DOI 在句点处被截断），都已修，并写进 `examples/README.md`。

## 没有验证到的部分

- **不联网**：不核验 DOI 是否真实存在、不查数据库、不补全字段。所有"对得上"都在稿件内部成立，不是与外部世界对账。
- 解析是启发式：段落切分、题名打分依赖标点习惯；每条都记录了 `evidence`，便于人工核对。
- 主题匹配是词汇重叠，不是语义理解；低分只提示"可能不匹配"。
- 四种样式覆盖常见格式，不保证与某期刊模板逐字一致；中文作者名缩写规则未做中西文区分。
- 不自动重编号（那会改动正文文字），只报告并提供 `citation_map.csv` 供人工修改。

## 设计取舍

1. **合并不是越多越好**：错误合并比重复条目更难修，所以 0.70–0.85 相似度区间一律不合并。
2. **每条判断带理由**：`merges[].reason` 必须能被人反驳（同 DOI 是硬证据，标题相似度是软证据）。
3. **不自动改正文**：改编号会动到正文文字，属于作者的决定；本 Skill 只出对照表和报告。
4. **记录解析证据**：启发式解析一定会错，能看出"为什么抓错"比抓对更重要。
5. **字段缺失就报缺失**：编造元数据比缺字段危害大得多。

## 许可

MIT。
