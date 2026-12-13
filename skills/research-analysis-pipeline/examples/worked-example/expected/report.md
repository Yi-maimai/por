# 多步骤分析报告

本报告的每个数字都由脚本从各步骤结果直接填入，没有手工抄写。

## 1. 数据导入与清洗

- 输入 20 行，清洗后 20 行
- 按主键剔除重复 0 行
- 单元格修复 2 处，缺失 1 个，异常标记 0 个

## 2. 统计分析

- 结局变量 `value`，分组变量 `group`
- welch_t：p = 1.475e-10；依据：both groups pass the normality check
- Cohen's d = -6.5678（95% CI [-8.8419, -4.2936]）

## 3. 图件

- 图型：grouped_bar；理由：group × __row__，按 note 分组
- 文件：`figure1.svg`（矢量），`fig.get('png')` = figure1.png
- 绘制点数：3

## 4. 可复现信息

- 每步的输入输出与哈希记录在 `run_manifest.json`
- 重复运行会复用哈希一致的产物（`--resume`）

