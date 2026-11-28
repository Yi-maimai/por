# 双语段落对齐输出格式

## 目标

译文每段可回到原文段落与句子，译法依据可查。

## 段落格式

```markdown
## [段 1]（原文 p.2 左栏第 1 段）
**原文**：The dominant sequence transduction models are based on complex recurrent networks.
**译文**：主流的序列转导模型基于复杂的循环网络。
**译法依据**：
- 术语 "sequence transduction" → 序列转导（glossary#3）
- 指代 "are based on" 保持被动语态，不改写为主动
```

## 约定

- 段号与原文一一对应；跨页/跨栏段落标注 `续接 p.N→p.M`。
- 每个段块至少包含：原文、译文、译法依据（术语来源、指代还原、语序调整理由）。
- 数字/单位/公式/图表编号/文献引用在译文中保持原样或按目标语言惯例映射，不改值。
- 译不准/不确定的句子在该句后标 `[译注：…]` 或 `[?]`，并写入 `uncertainty`。
- 未译部分（如专有名词、作者名、术语）用 `[原文保留：…]` 标注。

## 输出文件

- `bilingual.md`：双语对齐正文。
- `glossary.json`：术语表（含锁定译名与依据）。
- `verify.json`：核验清单。
