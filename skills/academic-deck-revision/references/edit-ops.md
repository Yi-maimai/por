# 编辑指令语法

`case.json` 里的 `edits` 是一组有序指令，逐条执行，每条只作用于指定页。

## 通用字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `slide` | 是（`reorder` 除外） | 页码，从 1 开始 |
| `op` | 是 | 操作名 |

## 各操作

### compress

``json
{"slide": 2, "op": "compress", "limit": 80}
``

压到 limit 字符以内，先保留完整句，再退到截断。
**如果压缩会删掉任何数字，放弃这次压缩**（宁可长，不可丢数）。

### expand

``json
{"slide": 3, "op": "expand", "limit": 220}
``

只补已有信息，不引入新事实。

### audience

``json
{"slide": 4, "op": "audience", "to": "reviewer"}
``

按受众改口吻；用 `glossary` 展开缩写：

``json
{"glossary": {"ADC": "模数转换器（ADC）"}}
``

### language

``json
{"slide": 5, "op": "language", "to": "en"}
``

**不做机器翻译**：检测到目标语言文本缺失就直接拒绝，并提示补译文。

### replace

``json
{"slide": 2, "op": "replace", "find": "2.5 %", "with": "2.5 %（n=40）"}
``

单条替换。引入新数字会被守卫拒绝并撤销该页改动。

### notes

``json
{"slide": 2, "op": "notes", "text": "这页先给结论，再交代证据来源。"}
``

### reorder

``json
{"slide": 1, "op": "reorder", "order": [1, 3, 2, 4]}
``

`order` 必须是当前页号的一个排列；否则拒绝。

## 写在最后

每条被拒绝的指令都会出现在 `result.json` 的 `rejected` 里，不得静默跳过。
