# 示例（合成数据，非隐藏案例）

`input/measurement.csv` 是一份 **合成** 的两组数据：control 均值约 10、treated 均值约 12，各 15 例，
额外含 1 个缺失值与 1 个重复行，用来演示缺失标记与重复统计。

`expected/` 是脚本跑出来的结果，可直接复跑核对：

`ash
python scripts/analyze.py --input examples/worked-example/input --out /tmp/stats-example
`

已知答案：两组正态性通过、方差齐性通过 → Welch t 检验，均值差约 -2.0，
Cohen's d 约 -6.57（两组差异远大于组内波动），p 远小于 0.001。

**这不是任何隐藏案例的答案**，只是接口演示。
