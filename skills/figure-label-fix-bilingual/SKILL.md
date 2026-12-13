---
name: figure-label-fix-bilingual
description: "修正科研图稿里的文字标签并按案例要求完成中/英/中英双语排版：以给定文本为准逐字替换，只做排版层面的规范化（单位空格、全半角标点、科学符号），按宽度换行与限幅缩字号，避让图形与其它标签，并且只改 <text> 节点、其余图形逐字节不动。用于图稿改字、术语统一、双语版本制作。不用于自行翻译术语、改写科学表述或重绘图形。"
---

## 1. 用途与触发条件

图里字写错了、单位写法不统一、要出中英双语版——改完之后**文字要准、版式要能读、图形不能动**。

适用：错字/符号修正、单位与标点规范化、长标签换行、中/英/双语版本。
不适用：自行翻译、为了排版删掉科学限定语、重绘图形、改配色。

**四条红线**（题面明确要求）：

1. **文本以输入为准**：Skill 不改写、不"优化"、不自行翻译；
2. **语言版本严格按要求**：要求英文就只出英文，不因为提问是中文就加中文；
3. **不能为了短而删内容**：限定语（如 "in vitro"、"at 25 °C"）必须保留；
4. **非目标图形不能动**：除 `<text>` 之外的节点逐字节保持原样。

## 2. 输入长什么样

`/input/case.json` 通常给出：

```json
{
  "case_id": "...",
  "language": "zh | en | both",
  "font": {"family": "...", "size_pt": 9, "min_size_pt": 6, "max_width_pt": 120, "max_lines": 2},
  "figures": [{"id": "fig1", "file": "fig1.svg"}],
  "labels": [{"id": "n1", "figure": "fig1", "original": "旧文字",
              "text_zh": "中文正确文本", "text_en": "Exact English text"}],
  "output_contract": ["labels", "figures"]
}
```

找不到 `case.json` 时，脚本会退化为"扫描 `/input` 下的 SVG"，并在结果里写明这一假设。

## 3. 标准流程

### 步骤 1 · 核对文本，不做创作

对每个标签，按 `language` 取文本：

| 要求 | 取哪个字段 | 注意 |
|---|---|---|
| `zh` | `text_zh` | 英文文本存在也不用 |
| `en` | `text_en` | 中文文本存在也不用 |
| `both` | `text_zh` + 换行 + `text_en` | 顺序固定：中文在上、英文在下 |

缺哪个就报 `missing_language_text`，**不要翻译补上**。

### 步骤 2 · 只做排版规范化

`scripts/bilingual.py` 内置规则（每条都会记进 `labels.csv` 的 `rules` 列）：

| 规则 | 例 |
|---|---|
| 数值与单位之间加空格 | `5mg/L` → `5 mg/L` |
| 微符号统一 | `µm` → `μm` |
| 乘号、减号、度数 | `2x3` → `2 × 3`；`10-20` → `10−20`；`25°C` → `25 °C` |
| 中文文本用全角标点 | `结论,见下.` → `结论，见下。` |
| 英文文本标点不动 | `Result, see below.` 保持原样 |
| 去多余空格 | 连续空格 → 单个 |

**规则只改写法，不改词。** 任何规则命中都会写进 `labels.csv`，可被人工否决。

### 步骤 3 · 排版：换行、缩字号、避让

| 决策 | 规则 |
|---|---|
| 换行 | 按**实测宽度**折行（CJK 每字 1 em，拉丁按字符宽度估算），最多 `max_lines` 行 |
| 缩字号 | 放不下才缩，每次 0.5 pt，**下限 `min_size_pt`**，不无限缩 |
| 避让 | 标签框与图形/其它标签冲突时，上下依次偏移，取第一个不冲突的位置 |
| 例外 | **原本就画在节点内部的标签不赶出去**——那是设计选择，不是排版事故 |
| 双语行距 | `dy = 字号 × line_height`（默认 1.25） |

### 步骤 4 · 只改文字节点（可验证）

脚本对输入 SVG 做外科手术：正则定位 `<text>`，只替换其内容为 `<tspan>` 行，其它标记原样保留。
然后把"剔除所有 text 后的 SVG"做前后比对：

```
strip_text_nodes(before) == strip_text_nodes(after)   →  drawing_untouched
```

这条让"图形没动"从口头承诺变成**可机械检验的断言**。

### 步骤 5 · 出图与交付

```bash
python scripts/bilingual.py --input /input --out /app/output --case /input/case.json
```

产物：`figures/*.svg`（改好文字）、`labels.csv`（原文/修正/规则/字号）、`report.md`、`result.json`。

### 步骤 6 · 若输入是位图（PNG/JPG）

位图无法做外科手术，只能重新生成。此时：

1. 用 `references/prompt-contract.md` 的模板拼提示词，**把已核对的准确文本逐字放进引号**；
2. 明确要求"只改文字，不改图形与指示关系"；
3. 生成后用 `labels.csv` 逐条人工/视觉核对——**这一步不能省**，位图文字模型经常多字少字。

## 4. 校验清单（result.json 的 verification）

| 检查 | 含义 | 不过怎么办 |
|---|---|---|
| `all_labels_replaced` | 每个标签都找到了对应文本节点 | 查 `original` 与图里的实际文字是否一致 |
| `text_matches_given_text` | 只用了给定文本 | 回退规则性改动 |
| `language_version_respected` | 没有多出/缺少语言 | 检查 `language` 字段与取文本逻辑 |
| `drawing_untouched` | 非 text 节点逐字节一致 | 说明有节点被误改，必须回退 |
| `no_layout_problems` | 无重叠、无找不到节点 | 调 `max_width_pt` / `min_size_pt` |

## 5. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 缺某语言文本 | 报 `missing_language_text`，不翻译 | `partial` |
| 找不到原文对应的文本节点 | 报 `text_node_not_found` 并列出候选 | `partial` |
| 缩到下限仍放不下 | 允许超出行数上限，并在报告说明 | `partial` |
| 输入是位图 | 走提示词路线，并声明无法机械校验 | `partial` |
| 无图稿 | 明确失败 | `failed` |

## 6. 随附文件

| 路径 | 用途 |
|---|---|
| `scripts/bilingual.py` | 文本规范化 + 版式 + SVG 外科替换 + 校验 + 自检 |
| `references/typography-rules.md` | 排版规则逐条说明与争议处理 |
| `references/prompt-contract.md` | 位图路线下的提示词模板 |

## 7. 诚实性

- 不自行翻译、不改写科学表述、不删限定语；
- 每条排版改动都留痕，可逐条否决；
- 位图路线明确标注"无法机械校验文字"，不冒充已核对；
- 校验不过不交付。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
