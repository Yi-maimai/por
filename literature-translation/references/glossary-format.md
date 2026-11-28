# 术语表格式与锁定执行规则

## 格式（JSON）

```json
{
  "sequence transduction": {"target": "序列转导", "domain": "NLP", "locked": true, "occurrences": 8},
  "attention mechanism":   {"target": "注意力机制", "domain": "NLP", "locked": true, "occurrences": 12}
}
```

字段：

| 字段 | 含义 |
|---|---|
| `target` | 锁定的目标语言译名 |
| `domain` | 领域（可选，帮助消歧） |
| `locked` | 是否锁定；`true` 表示全篇必须使用此译名 |
| `occurrences` | 源术语在原文出现次数（用于核对覆盖） |

## 锁定执行规则

1. 同一源术语（含大小写、单复数、连字符变体）→ 同一 `target`。
2. 译名不确定的术语：`locked: false` + `note` 说明；译文中临时统一用一个译名并标注。
3. 缩略语：首次出现给全称 + 括注缩略语，之后只用锁定形式。
4. 新增术语先入表再使用；禁止同一源术语在标题/正文/图注/结论译成两个名字。
5. 术语表随译文一起交付，便于复核与复用。
