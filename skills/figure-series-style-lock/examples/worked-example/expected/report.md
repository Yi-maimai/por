# 系列图样式与素材说明

- 图稿数：3；对象数：4；素材数：2

## 统一样式

| token | 值 |
|---|---|
| palette.primary | `#0072B2` |
| palette.secondary | `#E69F00` |
| palette.accent | `#009E73` |
| palette.highlight | `#CC79A7` |
| palette.muted | `#56B4E9` |
| palette.warn | `#D55E00` |
| palette.ink | `#222222` |
| palette.grid | `#DDDDDD` |
| palette.paper | `#FFFFFF` |
| typography.family | `Noto Sans CJK SC, Source Han Sans SC, Microsoft YaHei, sans-serif` |
| typography.title_pt | `12` |
| typography.label_pt | `9` |
| typography.caption_pt | `8` |
| typography.legend_pt | `8` |

## 对象 → 颜色（确定性，与图的顺序无关）

| 对象 | 颜色 | 说明 |
|---|---|---|
| 细胞 | `#56B4E9` | 研究对象 |
| 酶 | `#0072B2` | 催化组分 |
| 产物 | `#CC79A7` | 代谢产物 |
| 抑制剂 | `#009E73` | 新增对象 |

## 图稿

- `figures/fig1.svg` — 图 1 基础通路（对象 2 个）
- `figures/fig2.svg` — 图 2 产物生成（对象 2 个）
- `figures/fig3.svg` — 图 3 全通路（含抑制剂）（对象 4 个）

## 自检

- fig1:palette_only_from_style: PASS — ok
- fig1:font_sizes_from_style: PASS — 3 sizes
- fig1:objects_complete: PASS — expected 2, found 2
- fig1:panel_label_present: PASS — panel label group
- fig2:palette_only_from_style: PASS — ok
- fig2:font_sizes_from_style: PASS — 3 sizes
- fig2:objects_complete: PASS — expected 2, found 2
- fig2:panel_label_present: PASS — panel label group
- fig3:palette_only_from_style: PASS — ok
- fig3:font_sizes_from_style: PASS — 3 sizes
- fig3:objects_complete: PASS — expected 4, found 4
- fig3:panel_label_present: PASS — panel label group
- object_colour_stable_across_figures: PASS — stable
- asset_files_available: PASS — all declared assets found
- assets_used_in_figures: PASS — 5 placements
- legend_uses_the_same_colours: PASS — 3 distinct legend palettes
