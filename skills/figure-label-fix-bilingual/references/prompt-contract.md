# 位图路线：调生图模型改文字时的提示词契约

当输入图稿是 PNG/JPG 而不是 SVG 时，无法做外科手术式替换，只能重新生成。此时**提示词就是唯一的精度控制手段**。

## 一、必须逐字给出准确文本

```
Replace ONLY the following labels; keep all other content identical.
1) "<原文字>" -> "<准确文本>"
2) "<原文字>" -> "<准确文本>"
```

- 标点、大小写、斜体、上下标必须与给定文本**完全一致**；
- 不要把中文引号、全角括号"顺手"改成半角；
- 不要在提示词里改述文本（改述 = 引入新错误）。

## 二、必须钉死的"不要动"

```
Do not change: shapes, arrows, colours, line weights, layout, object count,
relative positions, panel order. Only text glyphs change.
Do not translate, do not summarise, do not drop qualifiers
(e.g. "in vitro", "at 25 °C", "n = 3") even if the text is long.
```

## 三、语言版本

| 案例要求 | 提示词写法 |
|---|---|
| 仅中文 | `All labels in Simplified Chinese only.` |
| 仅英文 | `All labels in English only. No Chinese characters anywhere.` |
| 中英双语 | `Each label has two lines: Chinese first, English second, same font size.` |

**提问语言不影响输出语言**——即使用中文提问，要求英文的图稿也只出英文。

## 四、长标签

```
If a replacement is longer than the original, wrap it to at most 2 lines and keep
the font size within 10% of the original; move the label slightly if it would
cover a shape.
```

## 五、生成后的核对（必做）

位图无法机械校验文字，必须逐条核对：

1. 对照 `labels.csv` 的 `corrected` 列，逐字检查每个标签；
2. 特别检查：数字、单位、上下标、希腊字母、括号；
3. 检查语言版本是否有残留的另一种语言；
4. 检查非目标区域是否被改动（节点数、箭头、颜色）；
5. 把核对结论写进报告，**不要声称"已自动校验"**。

## 六、什么时候应该拒绝走位图路线

- 案例要求"除文字外完全不变"且图形复杂 → 位图重生成必然改动图形，应要求 SVG 输入或如实说明做不到；
- 需要精确字号/坐标 → 位图不可控。
