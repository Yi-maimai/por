# 要求字段与常见坑

## 一、字段表

| 字段 | 类型 | 含义 | 怎么测 | 常见坑 |
|---|---|---|---|---|
| `file_name` | string | 输出文件名（含扩展名） | — | 扩展名与 `format` 不一致 |
| `format` | string | `tiff` / `pdf` / `eps` | 文件头 | 写成 `tif` 还是 `tiff` 要归一 |
| `size_mm.width/height` | number | 物理尺寸（毫米） | TIFF：px ÷ dpi × 25.4；PDF：MediaBox × 0.3528 | `bbox_inches='tight'` 会悄悄改尺寸 |
| `dpi` | number | 位图分辨率 | TIFF 的 XResolution/YResolution | 只改文件头 dpi 标记 ≠ 真有细节 |
| `color_mode` | string | `RGB` / `CMYK` / `grayscale` | TIFF 的 SamplesPerPixel/Photometric | matplotlib 默认只出 RGB，CMYK 要转 |
| `compression` | string | `lzw` / `zip` / `none` | TIFF 的 Compression 标签 | `tiff_lzw` 与 `lzw` 是同一件事 |
| `font_embedded` | bool | 字体是否嵌入 | PDF 里 `/FontFile*`；EPS 里 `%%BeginFont` / `Type42` | Type3 字体不算嵌入 |
| `transparent` | bool | 是否保留透明 | TIFF 的 alpha 通道；PDF 的 `/SMask` | EPS 基本不支持透明，必须展平 |
| `vector` | bool | 是否要求矢量 | PDF/EPS 无大位图；TIFF 一定不是 | `imshow` 会把 PDF 变成位图夹心 |
| `min_line_width_pt` | number | 最小线宽 | 从图对象读 | 文件里量不准，必须说明来源 |
| `min_font_pt` | number | 最小字号 | 从图对象读 | 同上 |
| `max_file_kb` | number | 文件大小上限 | 文件字节数 | 未压缩 TIFF 极易超 |

## 二、尺寸换算

| 目标 | 公式 |
|---|---|
| mm → inch | `mm / 25.4` |
| mm → pt | `mm / 25.4 × 72`（≈ `mm × 2.8346`） |
| px → mm（已知 dpi） | `px / dpi × 25.4` |
| PDF 点 → mm | `pt × 0.3528` |

**85 mm = 240.94 pt**（单栏），**180 mm = 510.24 pt**（双栏）。

## 三、格式选择

| 需求 | 选 |
|---|---|
| 期刊要位图、要求 300 dpi 以上 | TIFF（LZW 压缩，RGB） |
| 需要矢量、文字可选中 | PDF（`pdf.fonttype=42`） |
| 老投稿系统只收 EPS | EPS（注意：不支持透明、渐变弱） |
| 印刷要 CMYK | TIFF（转换后检查色偏） |

## 四、最容易造假的四个地方（本题会查）

1. **改 dpi 标记冒充高分辨率**：文件头写 600 dpi，实际像素只有 300 dpi 的量——像素数不骗人。
2. **插值放大**：把小图放大后保存，细节并没有回来。
3. **声称"已验证在某软件打开"**：没跑过就不能写。
4. **手改 preflight.json**：报告必须是脚本实测写出的。

## 五、preflight 字段语义

```json
{"check":"width_mm","required":85,"measured":84.67,"pass":true,"note":"tolerance ±0.6 mm"}
```

- `pass: true` — 实测满足要求；
- `pass: false` — 实测不满足；
- `pass: null` — **测不出来**，`note` 必须写清为什么（例如"图对象不可用"）。

`all_pass` 只有在**所有项都为 true** 时才为 true；`null` 不算通过。
