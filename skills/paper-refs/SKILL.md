---
name: paper-refs
description: Audit and format a manuscript's citations and reference list. Use when an agent must check that in-text citations and the bibliography agree (no gaps, no orphans, correct order), find duplicates with a stated merge reason (same DOI, preprint vs published, title near-match), refuse false merges of different works by one author, verify each entry has the fields its type needs and a plausible DOI, flag sentences whose citation does not match the cited topic, and render the list in Vancouver, APA, IEEE or GB/T 7714 plus BibTeX and RIS. Not for fact-checking reference metadata against databases (no network), and not for writing new citations.
---


# paper-refs — 引用和图谱之外的第三种对账

一句话：**正文编号、文末条目、条目字段，三者必须彼此对得上；合并要给出理由，不合并也要给出理由。**

参考文献管理最常见的四类事故：正文有 `[7]` 而列表只有 6 条；列表里躺着从没被引用的条目；同一篇文献因为预印本/正式版各留一条；两个同作者同年不同文被"智能"合并成一条。这个 Skill 把这四件事都变成机器检查，并且**每条判断都带理由**。

## 什么时候用

适用：

- 投稿前查引用一致性（编号连续、无孤儿、顺序正确）；
- 合并重复条目（中英文题名、预印本与正式版、不同数据库导出）；
- 格式转换（BibTeX/RIS ↔ Vancouver/APA/IEEE/GB/T 7714）；
- 检查条目字段完整性与 DOI 形态；
- 抽出"正文句子 ↔ 所引文献"的对照表，供人工判断主题是否匹配。

不适用：

- 联网核验 DOI 是否真实存在（本 Skill 不联网，只查形态与内部一致性）；
- 生成新引用（需要检索能力）；
- 完整文献管理系统的去重策略调优。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 带正文引用与参考文献表的稿件：`.md` `.txt` `.tex` `.docx` `.pdf` |
| 中间产物 | `refs.json`（正文引用 + 条目 + 解析证据） |
| 输出 | `references.<style>.md`、`references.bib`、`references.ris`、`citation_map.csv`、`checks.json`、`result.json` |

## 30 秒上手

```bash
python scripts/extract_refs.py --input manuscript.md --out work
python scripts/build_refs.py --refs work/refs.json --out out --style vancouver
python scripts/selftest.py            # 30 项自检
```

`build_refs.py` 内部先跑检查再渲染；检查不过照样产出文件，但 `status` 与退出码如实反映。

## 四个考核点怎么落地

| 考核点 | 机器检查 | 含义 |
|-|-|-|
| **挂得对** | `citation_in_heading` / `citation_in_caption` / `citation_only_at_paragraph_end` | 引用挂在标题或图注里；或整段只有末句挂了一个引用（典型的"整段末尾敷衍"） |
| **编得顺** | `number_gap` / `number_without_entry` / `entry_never_cited` / `entry_number_mismatch` / `out_of_order` / `mixed_citation_style` / `mixed_superscript_style` | 编号断号、引用超界、条目孤儿、声明编号与位置不符、首次出现顺序乱、同一稿件混用两种引用制 |
| **收得净** | `duplicate_entry` / `possible_false_merge` | 同 DOI、标题高度相似、预印本与正式版 → 合并并给出理由；同作者同年但题目不同 → **不合并**，并说明为什么不合并 |
| **对得上** | `missing_field` / `invalid_doi` / `year_implausible` / `weak_topical_match` / `style_violation` | 条目缺该类型必填字段、DOI 形态不合法、年份离谱、正文句子与被引文献主题词重叠过低 |

`status`：任一硬失败 → `failed`；只有提示 → `partial`；全清 → `passed`。

## 合并判据（收得净）

只有下列情况才合并，且每条都写进 `merges[].reason`：

| 判据 | 合并 | 理由示例 |
|-|-|-|
| DOI 完全相同 | 是 | `same DOI (10.1109/CVPR.2016.90)` |
| 标题相似度 ≥ 0.95 | 是 | `titles match (similarity 0.97)` |
| 标题相似且一条是预印本、一条是正式版 | 是 | `preprint and published version share the title` |
| 同第一作者 + 同年 + 标题相似 0.85–0.95 | 是 | `same first author, year and near-identical title` |
| 同第一作者 + 同年 + 标题相似 0.70–0.85 | **否** | `possible_false_merge`：同作者同年的不同工作，不能合并 |

最后一行是这个 Skill 的态度：**错误合并比重复条目更难修**，所以宁可留给人工。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 找不到参考文献表 | 明确报"未找到 References/参考文献 标题" | `status=partial`，`uncertainty` 说明 |
| 条目跨行、编号丢失 | 提取器按 `[n]`/`n.` 切分；无编号时按段落切 | `entry.declared_index = null` |
| 中文/英文条目混排 | 解析器都不依赖字符集；GB/T 7714 输出用 `[J]/[M]/[C]` 标识 | 混排不影响检查，格式按所选 style |
| 条目字段缺失 | `missing_field` 列出缺哪个字段、什么类型 | 不猜、不补 |
| DOI 形态可疑 | `invalid_doi` | 联网核验不在本 Skill 范围 |
| 正文引用与被引主题不符 | `weak_topical_match` 给出重叠度 | 交人工判断，不自动改引用 |
| 扫描件 PDF | 先 OCR（同系列 `pdf-structure` 的 `--ocr`） | `uncertainty` 写明 |

**永远不要**：把没引用的条目悄悄删掉、把两个同作者同年的不同工作合并、改动条目里的数字/年份/页码去"对齐"正文、在没联网的情况下声称 DOI 已验证存在。

## 限制（如实）

- **不联网**：不核验 DOI 是否真实、不查数据库、不补全元数据。
- 解析是启发式：作者列表、题名、卷期的切分依赖标点习惯；每条都记录了 `evidence`，便于人工核对。
- 主题匹配是词汇重叠，不是语义理解：重叠低只说明"可能不匹配"，需要人看。
- 四种样式覆盖常见格式，不保证与特定期刊的模板逐字一致。
- 中文条目按 GB/T 7714 输出类型标识，但作者名缩写规则未做中西文区分。

## 自查清单（交付前）

- [ ] `checks.status` 为 `passed`，或每类问题都写进说明
- [ ] 正文编号 1..N 连续、无超界、无孤儿条目
- [ ] 所有合并都在 `merges` 里有理由
- [ ] `possible_false_merge` 逐条人工确认过
- [ ] 每条目都有该类型的必填字段
- [ ] `references.bib` 能被 BibTeX 解析（`@` 条目数 = 条目数）
- [ ] 抽 3 条，按 `citation_map.csv` 回正文核对

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
