# 示例（自备，非隐藏案例）

包里**不放 pptx**（提交只收文本）：

1. 在 `examples/worked-example` 下运行 `python make_template.py` 生成 `template.pptx`；
2. `python scripts/tplfit.py --input examples/worked-example --out out/ --case examples/worked-example/case.json`；
3. 看 `out/fit_report.csv`：每页的字号、行数、填充率、是否溢出。

`paper.md` 提供源材料，用于数字回查。
