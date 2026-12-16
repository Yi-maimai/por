---
name: figure-series-style-lock
description: "把一组科研插图做成风格统一的系列：先固化一份样式契约（配色/字体/线宽/画布/图例），再按对象 id 确定性分配颜色与画法，逐图产出可编辑 SVG（并给出位图预览），新增或替换图稿时沿用同一契约。提供样式配置、素材映射、对照校验与不一致检测。用于论文多图、汇报插图、图稿替换与增补。不用于凭空创作科学内容或美化单张图。"
---

## 1. 用途与触发条件

一张图好看不难，难的是**十张图看起来像一套**，而且**半年后补一张还像同一套**。

本 Skill 解决三件事：

1. **同一对象在所有图里同一画法**（形状、颜色、线宽、大小）；
2. **样式可复用**：样式存成 `style.json`，新增图只读它，不重新定；
3. **可校验**：出图后自动检查"有没有哪张图偷偷用了别的颜色/字号"。

适用：论文多图、组会系列插图、旧图替换、新图增补。
不适用：从零创作科学内容、单图美化、决定"顶刊风格"。

## 2. 三个可复用资产（本 Skill 的骨架）

| 文件 | 作用 | 谁读它 |
|---|---|---|
| `style.json` | 唯一视觉契约：调色板、字体与字号、画布与边距、线宽、图例样式、panel 标签格式 | 每一张图 |
| `assets.json` | 对象 → 画法/颜色/素材文件的映射 | 每一张图，以及之后新增的图 |
| `figures/*.svg` | 实际图稿（可编辑，元素带 `data-object`） | 人、评审、平台 |

**核心规则：颜色由对象 id 决定，不由它在图里的顺序决定。**

```
colour(object) = palette[ hash(object_id) % len(series_palette) ]
```

这样新增一张图、打乱对象顺序、删掉某个对象，其它对象的颜色都不会变。这是"系列统一"能长期维持的关键——按出现顺序配色，一加图就全乱。

## 2.5 素材怎么用（本轮重点）

输入给出的素材（`assets[]`：id / file / object）不是只记进 `assets.json`，而是**真正嵌入图稿**：

- 找到该 object 对应的素材文件（SVG），读取其 `viewBox` 与图形内容；
- 在图里该对象的节点位置，用 `<svg x=.. y=.. width=2r height=2r viewBox="...">` 内联绘制；
- 组上带 `data-asset="<id>"`，校验器据此确认"素材被用上"；
- 素材缺失、读不了、不是 SVG 时记入 `assets_info.missing` 与 `uncertainty`，节点退回默认画法，**不静默忽略**。

每张图另出一份 `figures/<id>.png` 预览（同一份图元栅格化），方便逐张比对风格。

这样"指定对象和素材是否用对"就从文档承诺变成了可核验事实：`asset_files_available` +
`assets_used_in_figures` 两条检查。

## 3. 标准流程

### 步骤 1 · 读输入，列出对象与图稿

读 `/input/case.json` 与 `task.md`，抄出三样东西：

- **对象清单**：每个对象的 id、显示名、科学含义、画法（圆形/方形/图标）；
- **可用素材**：每个素材文件对应哪个对象、用在哪张图；
- **图稿清单**：每张图的 id、标题、包含哪些对象、有哪些连线。

**输入里没给的对象，不要自己加。** 数量、朝向、节点数都按输入来。

### 步骤 2 · 建立或复用样式契约

- 新案例：用默认契约起步（Okabe-Ito 调色板 + 一套字号 + 1200×760 画布）；
- **已有 `style.json`**：直接复用，不要重新定；只有输入明确要求改时才改，并记录改了哪一项。

### 步骤 3 · 出图（两条路径，按环境选）

**路径 A（首选，有生图模型时）**：按 `references/prompt-contract.md` 拼提示词调用生图模型。
每张图的提示词必须包含**同一段样式子句**（颜色、字体风格、线宽、背景、图例位置）和**相同的负向提示**，只替换"这张图画什么"。这是让模型输出保持一致的唯一可靠办法。

**路径 B（无生图模型时）**：用自带脚本直接产出矢量图

```bash
python scripts/series.py --input /input --out /app/output --case /input/case.json
```

产出 `figures/<id>.svg`（可编辑）、`style.json`、`assets.json`、`report.md`。

两条路径产物不同，但**样式契约是同一份**，所以可以混用：模型出的位图做草图，脚本出的 SVG 做终稿。

### 步骤 4 · 校验一致性（必做，不能跳过）

```bash
python scripts/series.py --input /input --out /app/output --case /input/case.json
# 自检结果在 result.json 的 verification.checks 里
```

脚本会重新读回每张 SVG，检查：

| 检查 | 不合格说明什么 |
|---|---|
| `palette_only_from_style` | 有人手工改过颜色，或模型给了新颜色 |
| `font_sizes_from_style` | 字号跑出契约（常见于缩放图时） |
| `objects_complete` | 对象漏画/多画，科学内容被改 |
| `panel_label_present` | 少了 a/b/c 面板标号 |
| `object_colour_stable_across_figures` | **同一个对象在不同图里颜色不同**（最严重） |
| `legend_uses_the_same_colours` | 图例与实际颜色对不上 |

任何一项 FAIL 就回到步骤 3 重做，**不要带着不一致交付**。

### 步骤 5 · 交付

确认 `result.json` 的 `verification.all_ok` 为 true，回填 `output_contract`，并在报告里写明：
图稿数量、对象数量、素材对应关系、样式版本、以及"哪些对象是新加的、沿用了哪个槽位"。

## 4. 新增或替换一张图时（本题重点考察）

1. 读**已有的** `style.json` 与 `assets.json`，**不要重建**；
2. 新对象：`colour(object)` 自动落入空槽位（哈希决定），并追加到 `assets.json`；
3. 已有对象：颜色与画法必须与 `assets.json` 完全一致；
4. 重跑校验，确认老图未受影响（老图 SVG 应逐字节不变）。

脚本的渲染是确定性的：同样的输入与样式，产出逐字节相同的 SVG。所以"老图变了"一定是人为改动，可定位。

## 5. 输出字段（平铺）

| 字段 | 含义 |
|---|---|
| `case_id` / `status` | 标识与状态 |
| `figures[]` | 每张图的 id、svg 路径、对象数 |
| `style` | 调色板、字体字号、几何参数（即 `style.json` 内容） |
| `assets` | 素材 → 对象的映射 |
| `object_colours` | 每个对象实际使用的颜色 |
| `verification.checks[]` | 一致性检查结果 |
| `artifacts` | 各产物路径 |
| `output_contract` | 契约回填 |

## 6. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 没有图稿清单 | 明确失败，列出 case.json 里有什么 | `failed` |
| 输入给了素材但没有对象对应关系 | 保留素材、在 `uncertainty` 标注未使用 | `partial` |
| 对象数超出调色板槽位 | 复用槽位并在报告说明（同色不同对象） | `partial` |
| 图稿需要位图但无生图模型 | 只交 SVG，注明未生成位图 | `partial` |
| 校验不过 | 不交付，先修 | `failed` |

## 7. 随附文件

| 路径 | 用途 |
|---|---|
| `scripts/series.py` | 出图 + 一致性校验 + 自检 |
| `references/style-schema.md` | `style.json` 字段说明与取值建议 |
| `references/prompt-contract.md` | 调生图模型时的提示词契约与种子策略 |

## 8. 诚实性

- 不虚构"与顶刊一致的风格"，只保证**本系列内部一致**；
- 输入没给的对象不添加，节点数与朝向按输入；
- 素材没用到、对象没画全，写进 `uncertainty`；
- 校验不过就不交付，不靠"看起来还行"。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
