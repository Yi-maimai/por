# 术语表格式与全篇统一规则

## 格式（JSON）

```json
{
  "embedding": {"target": "嵌入", "form": "embedding", "locked": true},
  "Bidirectional Encoder Representations from Transformers": {"target": "BERT", "form": "BERT", "locked": true}
}
```

## 规则

1. 同一概念全篇同一写法（中英文对应、大小写、连字符、缩写）。
2. 缩写首次出现给全称 + 括注缩写，之后只用缩写。
3. 同义混用归一（embedding / 词向量 / 嵌入 → 锁定一个）。
4. 跨章节漂移修正；术语表随稿交付，便于复核。
5. 新增术语先入表再使用；不确定译名标 `locked: false` + `note`。
