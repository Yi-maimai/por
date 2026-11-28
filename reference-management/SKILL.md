---
name: reference-management
description: 用于学术稿件的参考文献与引用管理：引用插入定位、编号更新与交叉引用、文献去重归并、格式转换与字段补齐、来源核验与正文—文献一致性检查。当任务涉及整理参考文献、插入/删除/调序引用、重排编号、合并重复文献、BibTeX/RIS/EndNote 等格式转换、按 GB/T 7714 或 APA 规范排版，或核对正文论断与所引文献是否匹配时调用。按"读稿件与文献库→核对引用位置→重排编号→去重归并→格式转换→来源核验→双向一致性检查→交付"的流程执行，坚持"挂得对、编得顺、收得净、对得上"四条标准。不用于与引用管理无关的写作、翻译或问答任务。
---

# 参考文献与引用管理

把一份稿件和一份文献库整理成"引用挂对位置、编号同步、无重复、逐条可核"的成品。任何情况下先读完本条规则再动手，尤其不要凭题名或领域标签臆断文献内容。

## 1. 四条硬标准（验收依据）

- **挂得对**：引用插到真正需要来源支撑的那句话、那个位置，不是整段末尾或图表注附近。
- **编得顺**：插入、删除、调序后，正文编号与文末列表同步更新，编号连续、交叉引用与上标样式一致。
- **收得净**：同一文献以中英文题名、预印本与正式版、不同数据库导出等形式重复时，合并成一条并说明依据。
- **对得上**：每条引用真实存在、元数据准确，正文论断与所引文献主题和结论真的匹配。

## 2. 运行环境与路径约定

固定路径（以运行时实际挂载为准，不存在则回退到 `pwd` 下同名目录）：

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、目标规范（GB/T 7714/APA/顺序编码制等）、`output_contract`、材料清单 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录 |
| `/app/output` | 交付目录：`result.json` + 整理后稿件 + 同步文献表 + 校验报告 |

可用工具：`scientific-python`（`python3`）、`office-renderer`。材料可能是 Markdown/LaTeX 稿件 + BibTeX/RIS/EndNote/CNKI 导出的文献库；缺哪个如实标注，不臆造。

**铁律：读实际文件，不凭标签臆断。** 每条引用落到真实、可定位的文献记录上；不编造条目、不补造元数据；DOI 解析失败、字段缺失、条目歧义分别标注。

## 2.5 先明确要交付什么（最重要）

本技能要交付的是**整理后稿件 + 同步文献表 + 去重/校验报告 + `result.json`**。`result.json` 两条铁律：

1. **逐字段回填 `case.json` 的 `output_contract`**——字段名以契约为准，不自造；每个字段都要有值。
2. **早落盘、增量补全**：读完输入先写 `result.json` 骨架（`case_id` + `status:"partial"`），每完成一步更新一次。

## 3. 标准流程（七步）

### 步骤 0 · 读取输入

读 `task.md`（目标规范、引用制式、处理动作）与 `case.json`（`case_id`、`output_contract`、材料清单）。抄录目标引用制式（顺序编码制 / 著者—出版年制 / 脚注）与格式规范（GB/T 7714—2015 / APA 版本等）。

### 步骤 1 · 建文献库快照

把文献库（BibTeX/RIS/EndNote/CNKI 导出）解析成统一 JSON（`id, title, authors, year, doi, journal, volume, pages, type`）。每条保留来源与原始导出字段。字段缺失标 `missing`，不补造。

### 步骤 2 · 核对引用位置（挂得对）

逐句识别"需要来源支撑的论断句"（主张、数据、他人工作转述），把引用插到该句末尾，不整段末尾堆叠。区分：一句多引、多句一引、同一论断多来源。

### 步骤 3 · 重排编号与交叉引用（编得顺）

插入/删除/调序后重排编号，正文标记、文末列表、图表注、附录引用同步更新；编号连续、样式统一。

```bash
python3 scripts/cite_check.py --text /app/work/manuscript.md --bib /app/work/bibliography.json --out /app/work/cite_check.json
```

校验：每个正文引用有对应文献、每条文献被引用、编号 1..N 连续、上标/括号样式一致。

### 步骤 4 · 去重归并（收得净）

```bash
python3 scripts/dedupe.py --bib /app/work/bibliography.json --out /app/work/deduped.json
```

合并同一文献的中英文题名、预印本与正式版、期刊与会议版本、不同数据库导出；每条合并给依据（DOI/规范化题名/卷期页一致）；同名作者不同文献不误合并。

### 步骤 5 · 格式转换与字段补齐

按目标规范转换（见 `references/formats.md`）；保留 DOI、卷期页、文献类型标识等关键字段；中英文混排与标点按规范处理；缺字段标 `missing`，不猜。

### 步骤 6 · 来源核验（对得上）

通过 DOI、数据库检索或原文比对核验条目真实性；检出编造条目与元数据错配；逐句判定正文论断与所引文献主题/结论是否对应；证据不足标 `uncertainty`。

### 步骤 7 · 双向一致性检查与交付

正文引用 ↔ 文献列表双向核对；交付可继续编辑的稿件 + 同步文献表 + 去重/校验报告 + `result.json`（见第 8 节）。

## 4. 引用插入细则

- 引用位置：支撑句句末（标点前），不整段末尾。
- 顺序编码制：`[1]`、`[1,3]`、`[1–3]`；著者—出版年制：`(Smith, 2020)`、`Smith et al. (2020)`。
- 一句多引用逗号分隔；多句共用同一引用不重复挂。

## 5. 去重细则

- 判据优先级：DOI > 规范化题名（去标点/大小写/空格）> 作者+年份+卷期页。
- 合并后保留最完整元数据，来源差异写入 `merge_note`。
- 同名作者不同文献、预印本与正式版（内容不同）→ 不合并或标 `related`，给依据。

## 6. 格式转换细则

- 字段映射见 `references/formats.md`：BibTeX/RIS/EndNote/CNKI 字段 → 统一 JSON 字段。
- 目标规范（GB/T 7714—2015、APA 7）的作者、标点、年份、文献类型标识按规范输出。
- 缺字段显式标注，不补造。

## 7. result.json 输出契约

`/app/output/result.json` 必须含 `case_id` 并回填 `case.json` 的 `output_contract` 全部字段。默认字段（模板见 `assets/result.template.json`）：

```json
{
  "case_id": "<来自 case.json>",
  "status": "success | partial | failed",
  "artifacts": {
    "manuscript": "/app/output/manuscript.md",
    "bibliography": "/app/output/bibliography.json",
    "deduped": "/app/output/deduped.json",
    "cite_check": "/app/output/cite_check.json"
  },
  "refs": {
    "entries": 42, "duplicates_merged": 3, "in_text_cites": 41,
    "unmatched_cites": 0, "uncited_entries": 0,
    "engine": "agent + scripts"
  },
  "result": { "summary": "…", "deliverables": "…", "verification": "…" },
  "uncertainty": ["…"],
  "limitations": ["…"]
}
```

## 8. 交付前自检清单（逐项打勾）

- [ ] `result.json` 含 `case_id` 且回填 `output_contract` 全部字段
- [ ] 每条引用挂到真正需要支撑的句子位置
- [ ] 编号连续、交叉引用与上标/括号样式一致
- [ ] 重复文献已合并并说明依据，同名不同文献未误合并
- [ ] 目标规范格式正确，DOI/卷期页/类型标识保留
- [ ] 每条引用真实存在、元数据准确、与论断匹配
- [ ] 正文 ↔ 文献列表双向一致（`cite_check.py` 通过或逐条说明 flags）
- [ ] 缺字段/歧义/无法核验已明确标注

## 9. 诚实性与部分结果

- 文献库字段缺失、DOI 解析失败、条目歧义、编号冲突、稿件格式不支持、文件损坏 → 分别标注处置。
- 无法完整整理时，先交付诚实部分结果，再增量补全。
- 不伪造缺失的软件状态或数据，不编造条目与基准分数。

## 10. 随附脚本与资源

以本技能目录为根（运行时即 `/skills/weekly-skill`）：

| 路径 | 用途 |
|---|---|
| `scripts/cite_check.py` | 正文引用 ↔ 文献列表双向一致性 + 编号连续性检查 |
| `scripts/dedupe.py` | 文献条目去重（DOI/题名/卷期页判据）并输出合并依据 |
| `references/formats.md` | 引用制式与 BibTeX/RIS/EndNote/CNKI 字段映射 |
| `references/dedup-rules.md` | 去重与归并判据 |
| `assets/result.template.json` | result.json 模板 |

脚本一律从技能目录解析相对路径；失败（非零退出）时读输出定位原因，不静默继续。
