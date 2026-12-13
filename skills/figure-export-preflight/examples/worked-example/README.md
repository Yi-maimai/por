# 示例（自备，非隐藏案例）

- `requirements.json`：一份 TIFF 导出要求（85×60 mm、300 dpi、RGB、LZW、≤5 MB）；
- `figure.py`：提供 `make_figure()` 的最小 matplotlib 图稿。

运行：

`ash
python scripts/export_artwork.py examples/worked-example/requirements.json examples/worked-example/figure.py out/
`

**两种环境的预期**：

| 环境 | 结果 |
|---|---|
| 有 matplotlib | 生成 `Figure1.tif` 与 `preflight.json`，逐项实测 |
| 无 matplotlib | **明确失败**：不产出图稿，`preflight.json` 里 `error` 写明缺少渲染器 |

第二种不是 bug，是本题要求的诚实行为——不画占位图冒充图稿。

测量与判定逻辑的可信度见 `scripts/selftest.py`：它用已知属性的 TIFF/PDF/EPS 反向验证读取是否准确。
