---
name: figure-export-preflight
description: "按给定技术要求把 matplotlib 图稿导出为 TIFF/PDF/EPS，并基于真实文件做预检：格式、物理尺寸、分辨率、颜色模式、压缩、字体嵌入、矢量性、线宽字号、文件大小逐项实测，输出 preflight.json（required/measured/pass/all_pass）。测不出来的项记 null 而不是通过。用于投稿图稿的规范导出与交付前自查。不用于重绘内容或美化图形。"
---

## 1. 用途与触发条件

图在软件里好看，导出后可能：边被裁、符号丢了、文件打不开、分辨率不够、颜色模式不对。

本 Skill 做两件事：**按要求导出**，然后**把导出的文件再读回来量一遍**。

适用：投稿图稿导出（TIFF/PDF/EPS）、交付前技术自查、期刊规格核对。
不适用：重绘图形、改科学内容、图像美化。

## 2. 调用方式（题面指定的接口）

```bash
python scripts/export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

- `<要求.json>`：给 `file_name`、`format`、物理尺寸、`dpi`、`color_mode`、`compression`、`font_embedded`、`transparent`、`min_line_width_pt`、`min_font_pt`、`max_file_kb` 等；
- `<作图脚本.py>`：必须提供 `make_figure()`，返回 matplotlib `Figure`；
- 输出：`<输出目录>/<file_name>` 与 `<输出目录>/preflight.json`、`result.json`。

## 3. 三条诚实红线（本题评分核心）

1. **preflight 只写实测值**：导出后重新打开文件读属性，不把"我传了 300 dpi"当成"文件是 300 dpi"。
2. **测不出的项记 `null`**，绝不记 `true`。例：PDF 里量不出最小字号时，`min_font_pt` 的 `pass` 是 `null` 并注明原因。
3. **没运行过的软件不许声称兼容**。不许写"已确认可在 Illustrator 打开"这类未做过的检查。

另外两条与本题直接相关：

- 位图放大是"插值放大"，**不许**说成"恢复原生高分辨率"；
- matplotlib 缺失时**明确失败**，不写空文件、不画占位图冒充图稿。

## 4. 标准流程

### 步骤 1 · 读要求，确认可测性

读 `<要求.json>`，把要求分成两类：

| 类别 | 例子 | 测法 |
|---|---|---|
| 文件属性 | 格式、尺寸、dpi、颜色模式、压缩、大小 | 直接解析文件（PIL / PDF 结构 / EPS 注释） |
| 图对象属性 | 最小线宽、最小字号 | 从 matplotlib Figure 对象读（文件里量不准） |

第二类要在 `note` 里写明"measured on the figure object"，不要伪装成文件实测。

### 步骤 2 · 导出

```bash
python scripts/export_artwork.py requirements.json figure.py out/
```

脚本内部：

- 设 `pdf.fonttype=42`、`ps.fonttype=42`（TrueType 嵌入）；
- 按 `size_mm` 设画布英寸数；
- TIFF 走 `dpi` + `pil_kwargs.compression`；要求 CMYK 时先出 RGB 再转 CMYK 存 TIFF；
- PDF/EPS 保持矢量（不栅格化）。

### 步骤 3 · 读 preflight，逐项修

```json
{"checks":[{"check":"width_mm","required":85,"measured":84.67,"pass":true}],"all_pass":true}
```

| 失败项 | 常见原因 | 修法 |
|---|---|---|
| `width_mm` | `bbox_inches='tight'` 改变了画布 | 不要用 tight bbox；用 `fig.set_size_inches` |
| `dpi` | TIFF 未写入 dpi 元数据 | 保存时传 `dpi=` |
| `color_mode` | matplotlib 只出 RGB | 用 PIL 转 CMYK 后存 TIFF |
| `font_embedded` | PDF 用了 Type3 | 设 `pdf.fonttype=42` |
| `vector_graphics` | 图里有 `imshow` | 去掉位图层或接受失败并说明 |
| `file_size_kb` | TIFF 未压缩 | 用 LZW/ZIP |
| `min_line_width_pt` | 线太细 | 调图稿线宽（`make_figure` 里改） |

**修完必须重跑**，让 preflight 重新实测——不许手改 preflight.json。

### 步骤 4 · 交付

确认 `preflight.all_pass == true`；若不能全通过，在 `result.json` 的 `uncertainty` 里逐条写明哪项没过、为什么、需要谁来决定。

## 5. 输出字段

| 文件 | 内容 |
|---|---|
| `<file_name>` | 实际图稿 |
| `preflight.json` | `checks[]`（`check`/`required`/`measured`/`pass`/`note`）、`all_pass`、`not_measured[]`、`error` |
| `result.json` | `case_id`、`file`、`requirements`、`preflight` 摘要、`artifacts`、`uncertainty` |

## 6. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 无 matplotlib | 明确失败、写明原因、不写文件 | `partial` |
| 作图脚本无 `make_figure()` | 明确报错 | `partial` |
| 目标格式不支持透明 | 展平到白底并注明 | `partial` |
| 尺寸无法精确到要求 | 记录实测与差值，不四舍五入凑通过 | `partial` |
| 某项不可测 | `pass: null` + 原因 | 保持 |

## 7. 随附文件

| 路径 | 用途 |
|---|---|
| `scripts/export_artwork.py` | 导出 + 文件实测 + preflight 生成 |
| `scripts/selftest.py` | 用"已知属性的文件"反向验证测量是否可信（25 项） |
| `references/spec-fields.md` | 要求字段含义与常见坑 |

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
