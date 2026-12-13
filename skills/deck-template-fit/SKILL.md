---
name: deck-template-fit
description: "把论文内容真正套进给定 pptx 模板：先量版式与占位符的真实尺寸，再按模板字号阶梯排字，溢出就降一级、降到底仍溢出就明确报溢出不硬塞；只用模板的母版与占位符填内容，不新建浮动文本框；成稿后重新打开核验版式继承、占位符归属、字号下限与数字出处。用于论文配模板出稿、单位/会议统一版式适配。不用于重绘图形或改写科学结论。"
---

## 1. 用途与触发条件

"套模板"最常见的假象是：内容浮在母版上、标题被压成 6 pt 才勉强塞下、图片被拉变形。看着像用了模板，其实继承关系根本不存在。

适用：给定 pptx 模板 + 论文内容 → 一版真正继承模板的成稿。
不适用：从零设计版式、重绘图表、改写结论。

**四条底线**：

1. **只填占位符**，不新建浮动文本框；
2. **字号只能在模板阶梯里降**，降到下限仍溢出就**报溢出不硬塞**；
3. **页面数字必须来自源材料**；
4. **版式继承要真实发生**：每页的 layout 必须是模板自带的。

## 2. 输入

| 路径 | 含义 |
|---|---|
| `/input/*.pptx` | 模板（文件名含 template/模板/master 优先） |
| `/input/case.json` | `slides[]`：每页 `kind`、`title`、`bullets`、`notes`、可选 `size_pt` |
| `/input/*.md` | 源材料（用于数字回查） |

## 3. 标准流程

### 步骤 1 · 量模板

`inspect_template()` 读出每个版式的占位符：`idx`、类型、宽高（pt）、默认字号。这一步决定后面所有容量计算。

### 步骤 2 · 先量后排（不写字）

`plan_slide()` 对每页正文：

1. 按字符宽度表估算行数与所需高度；
2. 与占位符真实高度比较；
3. 放不下就沿模板字号阶梯（28→24→22→20→18→16→14→12）降一级再算；
4. 降到 12 pt 仍放不下 → `fits: false` 并在 `fit_report.csv` 与 `uncertainty` 里写清楚。

**绝不在放不下的情况下硬写**——硬写的结果就是导出后文字压边。

### 步骤 3 · 填（只碰占位符）

```bash
python scripts/tplfit.py --input /input --out /app/output --case /input/case.json
```

打开模板 → 按选定的版式加页 → 只往 `placeholder(idx)` 里写 → 需要时设字号（在阶梯内的值）→ 写备注。

### 步骤 4 · 重新打开核验

成稿不是"存了就算"，要再打开检查：

| 检查 | 含义 |
|---|---|
| `layouts_inherited_from_template` | 每页版式名都在模板里 |
| `text_lives_in_placeholders` | 没有非占位符的文字形状（没有浮动文本框） |
| `title_placeholder_used` | 标题占了 `idx=0` |
| `no_microscopic_fonts` | 最小字号 ≥ 10 pt |
| `numbers_from_source` | 页面数字都能在源材料里找到 |
| `no_overflowing_slide` | 没有溢出页 |

### 步骤 5 · 交付

`deck.pptx` + `fit_report.csv`（每页：版式/字号/行数/填充率/是否溢出）+ `result.json`。
溢出页写进 `uncertainty`，让作者决定是删内容还是换版式。

## 4. 输出字段

| 字段 | 含义 |
|---|---|
| `template` | 文件名、版式列表、画布尺寸（pt） |
| `deck` | 成稿名、页数、逐页用了哪些占位符 |
| `fit[]` | 每页排字决策：字号、行数、填充率、是否溢出 |
| `verification.checks[]` | 六项核验 |
| `artifacts` | deck / fit_report 路径 |

## 5. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 无 pptx 模板 | 明确失败 | `failed` |
| 模板缺所需版式 | 退到最接近的版式并记录 | `partial` |
| 正文降到 12 pt 仍溢出 | 报溢出，不写超框内容 | `partial` |
| 标题过长 | 按占位符宽度换行，不缩到 10 pt 以下 | `partial` |
| 字体缺失 | 记录，不改成别的字体族 | `partial` |

## 6. 随附文件

| 路径 | 用途 |
|---|---|
| `scripts/tplfit.py` | 量模板 → 排字 → 填充 → 核验 → 自检 |
| `scripts/selftest.py` | 10 项自检（含"溢出必须被报出"） |
| `references/template-checklist.md` | 模板准备与常见坑 |

## 7. 诚实性

- 溢出就说溢出，不靠缩字号掩盖；
- 模板没有的版式就说用了哪个替代版式；
- 数字逐字回查，找不到不写；
- 导出件若未生成（无渲染器）要写明。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
