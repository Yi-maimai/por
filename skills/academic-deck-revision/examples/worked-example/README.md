# 示例（自备，非隐藏案例）

1. `python examples/worked-example/make_start.py` 生成起始稿 `start.pptx`（在 examples/worked-example 下运行）；
2. 把 `start.pptx` 放进一个输入目录，连同 `case.json`；
3. `python scripts/revise.py --input <输入目录> --out <输出目录> --case <输入目录>/case.json`。

包里**不放 pptx**（提交只收文本），起始稿在运行时生成。

`expected/` 是跑出来的 diff 与版本记录（纯文本），用来对照格式。
