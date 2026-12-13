# 示例（合成数据，非隐藏案例）

`examples/worked-example/input/` 是一份 **合成** 的脏表，专门用来演示本 Skill 的接口：

- `measure_lead.csv`：6 行，含未加引号的千分位（`1,200 mg/L`）、哨兵缺失（`-999`）、
  检出限标记（`<0.01`）、未检测（`ND`）、录入缺失（`n/a`）、重复行、单位混写（`ug/mL`）；
- `data_dictionary.json`：字段的键、单位、上下限；
- `workorder.md`：清洗任务书。

`examples/worked-example/expected/` 是脚本跑出来的结果，可直接复跑核对：

`ash
python scripts/clean.py --input examples/worked-example/input --out /tmp/dc-example --case examples/worked-example/case.json
`

**这不是任何隐藏案例的答案**，只是接口演示。
