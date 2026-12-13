---
name: academic-deck-revision
description: "在**已有的学术 pptx** 上做页级编辑与多轮迭代：压缩/扩写、按受众改写、换语言、单条替换、备注改写、页序调整；每次改动只发生在占位符文字上，母版、版式、形状几何与其它页逐项核验不变；每轮生成逐页 diff 与版本快照，可按版本号回退。用于组会稿改答辩稿、评审版、双语版。不用于从零生成整稿、图形美化与写作润色。"
---

## 1. 用途与触发条件

现实里的 PPT 很少"一次生成完"：同一份研究材料要变成组会版、评审版、答辩版、英文版。难点不是写文字，而是**改一页不碰坏别人的一页**。

适用：在给定起始 deck 上做局部修改、多轮迭代、版本管理。
不适用：从零生成整稿（那是另一个 Skill）、重绘图形、润色文章。

**四条底线**（题面点名）：

1. **不许凭空造数字**：任何页面上的数字必须在原文/起始稿里出现过；
2. **不许覆盖模板**：只改占位符文字，母版/版式/页脚/形状几何不动；
3. **改坏要能回退**：每轮存快照，按版本号恢复；
4. **每轮要有逐页 diff**：不能只说"更新了幻灯片"。

## 2. 输入与调用

| 路径 | 含义 |
|---|---|
| `/input/*.pptx` | **起始 deck**（要改的稿子） |
| `/input/case.json` | `edits[]` 编辑指令、`glossary`、`file_name`、`output_contract` |

```bash
python scripts/revise.py --input /input --out /app/output --case /input/case.json
python scripts/revise.py --input /input --out /app/output --revert v1
```

## 3. 编辑指令（case.json 的 edits）

| op | 参数 | 说明 |
|---|---|---|
| `compress` | `slide`, `limit` | 压到指定字数；**若会压掉数字就放弃该次压缩** |
| `expand` | `slide` | 补足过短的要点（只扩已有信息，不加新事实） |
| `audience` | `slide`, `to` | 按受众改口吻（评审/导师/同行），用 `glossary` 展开缩写 |
| `language` | `slide`, `to` | 换语言；**不机器翻译**，缺译文就拒绝并提示补 |
| `replace` | `slide`, `find`, `with` | 单条替换；引入新数字会被守卫拒绝 |
| `notes` | `slide`, `text` | 重写讲解备注 |
| `reorder` | `order` | 按新的页序重排 |

## 4. 标准流程

### 步骤 1 · 读起始稿

`read_state()` 把 deck 读成"页 → 占位符 → 文字"的结构，同时记录每页的版式名、形状数。

### 步骤 2 · 应用编辑并过守卫

`apply_ops()` 逐条执行，然后做**数字守卫**：把编辑后的所有数字与起始稿的数字集合比对，出现新数字就**撤销该页改动**并记进 `rejected`。

### 步骤 3 · 写回 deck（只动文字）

`write_state()` 复制起始 pptx，只替换占位符里的文字；母版、版式、形状都不重建。

### 步骤 4 · 结构核验

`verify_structure()` 对比编辑前后的**页数、每页版式名、每个形状的坐标与尺寸**。任何一项不同就判 FAIL——这就是"改一页别改坏母版"的机械保证。

### 步骤 5 · 版本与回退

每轮写 `versions/<版本>.json` 快照 + `versions/index.json` 索引（含 sha、时间、说明）。
`--revert v1` 用快照重建，回到那一轮的文字状态。

### 步骤 6 · 交付

`deck.pptx` + `diff.csv`（逐页逐字段 before/after）+ `versions/` + `result.json`。
`rejected` 非空时写进 `uncertainty`，说明哪条指令被守卫拒绝、为什么。

## 5. 输出字段

| 字段 | 含义 |
|---|---|
| `input_deck` / `output_deck` | 起始稿与成稿 |
| `version` | 本轮版本号、sha、时间 |
| `changes[]` | 逐条编辑的前后对比 |
| `diff[]` | 逐页逐字段差异 |
| `rejected[]` | 被守卫拒绝的编辑与原因 |
| `structure` | 页数/版式/几何是否不变 |
| `verification.checks[]` | 七项检查 |
| `artifacts` | deck / diff / versions 路径 |

## 6. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 找不到起始 deck | 明确失败 | `failed` |
| 编辑引入新数字 | 撤销该页改动 + 记 `rejected` | `partial` |
| 要求换语言但没给译文 | 拒绝该条，提示补 `text_en` | `partial` |
| 版本号不存在 | 报错并列出可用版本 | `failed` |
| deck 被其它进程占用 | 重试后仍失败则明确报错 | `failed` |
| 无 LibreOffice | 不做 PDF 渲染，交付 pptx 并说明 | `partial` |

## 7. 随附文件

| 路径 | 用途 |
|---|---|
| `scripts/revise.py` | 读取 → 编辑 → 守卫 → 写回 → 核验 → 版本/回退 |
| `scripts/selftest.py` | 9 项自检（含"编造数字必须被拒"与"回退能复原"） |
| `references/edit-ops.md` | 编辑指令语法与写法建议 |

## 8. 诚实性

- 不造数字、不机器翻译、不替作者补事实；
- 被拒绝的编辑要写出来，不能静默跳过；
- 没渲染就说没渲染，不声称"已导出 PDF"。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
