# plan.json 结构（可手改后重跑）

```
{
  "title": "汇报标题",
  "max_slides": 8,
  "slides": [
    {
      "kind": "title | content",
      "title": "本页主张（一句话）",
      "bullets": ["支撑要点 1", "支撑要点 2"],
      "evidence": ["E1", "E3"],
      "notes": "讲解备注：怎么讲、过渡到哪、被追问补什么"
    }
  ],
  "evidence": [
    {"id": "E1", "section": "Results", "quote": "论文原文句子（逐字）"}
  ]
}
```

## 规则

- `slides[].title` 是**主张**，不是章节名；
- `bullets` 不要与 `title` 重复，也不要超过 160 字符；
- `evidence` 里的 id 必须能在顶层 `evidence` 里找到；
- `notes` 不复述页面文字，写"怎么讲"；
- 所有数字必须能在论文原文里逐字找到（校验器会逐个回查）。

## 复用方式

1. 先跑一次脚本得到自动 `plan.json`；
2. 读它，把标题改成真正的主张、把要点改短、补上备注；
3. `python scripts/deck.py --plan plan.json --input ... --out ...` 重跑，只用改动后的计划生成 pptx。

这条路径让"人的判断"和"机器的一致性检查"各司其职：人决定讲什么，机器保证不越界。
