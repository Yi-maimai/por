# 自检摘要（示例，非正式评测结果）

- 输入：methods.json + facts.json（配置/数据集/结果/命令均来自 facts）
- 章节 6 个，六要素覆盖见 sections[].covers
- 参数 6 条，全部带 source 与 confidence
- 论断 2 条，算术核对结果见 claims[].arithmetic_check
- 复现清单：3/5 项有据，缺的标 [待作者确认]
- 检查器判定：ok

## 与「无 Skill 直接写方法章」相比，本交付多出

1. 每个参数都能追到 `config.yaml:行` 或表号，不靠记忆；
2. "提升 X%" 用算术核对，算不通会标 inconsistent 而不是照抄；
3. 复现清单（命令/版本/硬件/种子）单独列，缺项显式标注；
4. 限制条件指向具体失效场景，而不是泛泛而谈。
