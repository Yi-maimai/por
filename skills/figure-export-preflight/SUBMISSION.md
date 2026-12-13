# 规范导出与文件检查 · 提交说明

## 好任务

**适用场景**：论文图稿在作图软件里预览正常，交付时却卡在技术规格上——尺寸不是单栏宽、分辨率不够、颜色模式不对、PDF 里的字体没嵌入、TIFF 没压缩导致文件超限、EPS 打开报错。投稿系统和期刊编辑部只认文件属性，不认"我这边看着没问题"。

**典型输入**：一份技术要求 JSON（文件名、格式、物理尺寸、dpi、颜色模式、压缩、字体嵌入、透明度、线宽字号、大小上限）+ 一个提供 `make_figure()` 的 matplotlib 作图脚本。

**期望产出**：按 `file_name` 导出的图稿 + **基于真实文件实测**的 `preflight.json`。

**明确不处理**：重绘图形、改科学内容、数据分析、图像美化；也不声称"已在某软件中打开验证"——没运行过就不写。

**为什么值得做**：这类任务的价值全在"报告可信"。把要求的参数原样抄进报告很容易，但那是自证；真正的交付是**把导出的文件重新打开量一遍**，量不出来就承认量不出来。

## 好作品

**入口** `SKILL.md`，核心脚本 `scripts/export_artwork.py`，调用方式按题面约定：

```bash
python scripts/export_artwork.py <要求.json> <作图脚本.py> <输出目录>
```

**分工**：

| 部分 | 做什么 |
|---|---|
| 要求解析 | 兼容 `size_mm` / `width_mm` 等多种写法，归一格式名（`tif`→`tiff`） |
| 导出 | `pdf.fonttype=42` / `ps.fonttype=42` 嵌入 TrueType；按 mm 设画布；TIFF 带 dpi 与压缩；CMYK 经 PIL 真转换 |
| 实测 | TIFF 用 PIL 读像素/分辨率/模式/压缩；PDF 解析 MediaBox、页数、`/FontFile*`、位图数；EPS 解析 BoundingBox 与嵌入字体 |
| 判定 | 每项输出 `required` / `measured` / `pass` / `note`，`all_pass` 汇总 |

**三条诚实红线**（写进代码而不是只写进文档）：

1. 报告值来自重新读文件，**不复制请求参数**；
2. 测不出的项 `pass: null`，`all_pass` 不因 `null` 而通过；
3. matplotlib 缺失时明确失败、不写占位文件；不声称未运行过的软件兼容性。

**如何复用到新案例**：换要求 JSON 与作图脚本即可；格式与检查项由 JSON 驱动，不需要改代码。

## 好效果

**实际做过的验证**（`python scripts/selftest.py`，25/25 通过）：

自检的思路是**先用已知属性造文件，再看脚本能不能量回来**：

| 造出来的文件 | 已知属性 | 读回结果 |
|---|---|---|
| TIFF 1000×750 @300 dpi, LZW, RGB | 宽 84.67 mm | PASS（误差 <0.05 mm） |
| 同上但 CMYK | CMYK | PASS |
| PDF MediaBox 240.94×170.08 pt | 85×60 mm，1 页，字体嵌入 | PASS |
| PDF 不含 `/FontFile` | 未嵌入 | PASS（正确判定为 0） |
| EPS BoundingBox 240.94×170.08 | 85 mm，`%%BeginFont` | PASS |

判定逻辑也逐项验证过：

| 验证 | 结果 |
|---|---|
| 全符合时 `all_pass=true` | PASS |
| 要求 120 mm、实测 84.67 mm 时判 fail 且指名 `width_mm` | PASS |
| 量不出的 `min_font_pt` 记为 `null`（不是 true 也不是 false） | PASS |
| 压缩名 `tiff_lzw` 与 `lzw` 视为同一件事 | PASS |
| 无 matplotlib 时明确失败、不产出图稿、仍写 preflight.json 与 result.json | PASS |

**仍会失败或有限制的地方**：

- **依赖 matplotlib**：本机环境没有装，因此本轮只验证了"文件实测 + 判定 + 诚实失败"这条链，真实导出未在本机跑通；平台环境自带 scientific-python，应有 matplotlib；
- **CMYK 转换是 PIL 的通用转换**，不是 ICC 色彩管理，印刷色偏未做验证；
- **EPS 的透明**基本不可用，要求透明时只能展平并在报告里说明；
- 线宽/字号是从图对象读的，不是从文件量出来的，报告里已标注来源；
- 只支持 TIFF/PDF/EPS 三种格式，PNG/JPEG 未纳入检查。

以上均为实跑过的行为或明确的实现边界，未使用任何基准分数或未做过的检查。
