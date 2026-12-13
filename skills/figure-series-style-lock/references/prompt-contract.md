# 调生图模型时的提示词契约

当环境里有生图模型时，系列图的一致性**几乎全部取决于提示词是否稳定**。规则只有一条：

> 每张图共享同一段"样式子句"，只替换"这张图画什么"。

## 一、提示词结构（五段固定顺序）

```
[STYLE]  固定样式子句（每张图逐字相同）
[SUBJECT] 这张图的对象与关系（每张图不同）
[ASSETS] 引用哪些素材、素材对应哪个对象（每张图按需）
[LAYOUT] 画布比例、面板标号位置、图例位置（每张图相同）
[NEGATIVE] 负向提示（每张图逐字相同）
```

## 二、样式子句模板

`[STYLE]` 段从 `style.json` 机械填入，不要手写：

```
flat vector scientific diagram; background {paper};
palette strictly limited to {palette_list};
outline weight {stroke_pt}pt; rounded corners {corner_r}px;
sans-serif labels, title {title_pt}pt, labels {label_pt}pt, legend {legend_pt}pt;
no gradients, no drop shadows, no 3D, no photorealism, no textures;
legend at bottom-left, panel label at top-right
```

`{palette_list}` 只列**对象可用颜色**（primary/secondary/accent/highlight/muted/warn），
不要把 ink/grid/paper 写进去——否则模型会把背景色当成对象色。

## 三、负向提示（固定）

```
photorealistic, 3D render, gradient fill, drop shadow, texture, noise,
hand-drawn, sketch, watermark, text other than labels, extra objects,
different colour scheme, inconsistent line weight, cropped elements
```

## 四、每张图只改 [SUBJECT]

```
[SUBJECT] {figure.title}: nodes {object labels in order}, edges {from->to list},
node count {n}, orientation {left-to-right | top-to-bottom}
```

**节点数与原图一致**是硬要求：输入给几个对象就画几个，不增不减。

## 五、种子与重试策略

| 情形 | 做法 |
|---|---|
| 支持 seed | 整个系列**用同一个 seed**，只换 [SUBJECT] |
| 不支持 seed | 记录每次的请求 id 与参数；不一致就重生成该张，不改样式子句 |
| 重试 | **只改 [SUBJECT] 的措辞**，永不动 [STYLE]/[NEGATIVE] |

## 六、生成后的检查（脚本已实现可自动化部分）

1. 抽样主色，确认都落在 `style.json` 的调色板内；
2. 同一对象在不同图里的主色一致；
3. 图例色块与对象色一致；
4. 字号/线宽目测一致（脚本对 SVG 可精确检查，对位图给近似）。

不通过就重生成那一张，**不要用后处理改色**——后处理改一张，其它图就对不上了。

## 七、什么时候不要用生图模型

- 需要精确坐标、精确节点数、可编辑元素时：**用 `scripts/series.py` 出 SVG**，模型只用来做风格参考图；
- 需要位图预览时：先出 SVG，再栅格化，而不是反过来。
