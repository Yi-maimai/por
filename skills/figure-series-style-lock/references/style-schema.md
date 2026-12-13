# style.json 字段说明

style.json 是系列图的**唯一视觉契约**。改它等于改整个系列，因此：

- 新增图稿时**只读不写**；
- 修改任何字段都要在 eport.md 记录"改了什么、为什么"。

## 字段

| 字段 | 类型 | 说明 | 建议 |
|---|---|---|---|
| `palette` | object | 颜色 token → 十六进制 | 用 Okabe-Ito；对象色 6 个够用 |
| `typography.family` | string | 字体族（逗号分隔回退） | 含中文时把 CJK 字体放前面 |
| `typography.title_pt` | number | 标题字号 | 12 |
| `typography.label_pt` | number | 节点标签 | 9 |
| `typography.legend_pt` | number | 图例 | 8 |
| `geometry.canvas_w/h` | number | 画布像素 | 1200×760（单栏放大后仍可读） |
| `geometry.margin` | number | 边距 | 64 |
| `geometry.node_r` | number | 节点半径 | 46 |
| `geometry.stroke_pt` | number | 线宽 | 1.6 |
| `labels.panel_prefix/suffix` | string | 面板标号格式 | `(a)` |

## 对象配色规则

``
colour(object) = series_palette[ sha256(object_id) % len(series_palette) ]
``

`series_palette` = `palette` 去掉 `ink` / `grid` / `paper`（这三个是中性色，不用于对象）。

这条规则保证：

- 同一对象在任何图里颜色相同；
- 图稿顺序变化不影响颜色；
- 删除对象不会让其它对象变色；
- 新增对象落到某个槽位，且之后永远不变。

## 验证

`python scripts/series.py --input <输入> --out <输出>` 运行后，`verification.checks` 里会逐项报告是否仍满足契约。
