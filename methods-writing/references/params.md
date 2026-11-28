# 参数表格式与来源标注规则

## 参数表格式

| 参数 | 取值 | 单位 | 作用对象 | 来源 |
|---|---|---|---|---|
| learning_rate | 1e-4 | — | optimizer | config.yaml#train.lr |
| batch_size | 32 | — | dataloader | train.py:40 |
| epochs | 50 | — | training | config.yaml#train.epochs |

## 来源标注规则

- 每个数值参数有来源：`配置文件名#键`、`日志行`、`代码位置`、或 `作者确认`。
- 无来源 → `[待作者确认]`，不补造数值。
- 正文数值与参数表、配置/日志逐处一致。

## 数据集与划分

- 名称 + 版本（如 `CIFAR-10 v1`）、规模、预处理、划分比例（如 80/10/10）与随机方式（固定 seed）。
- 各子集用途明确（训练/验证/测试）；版本含混导致复现失败的显式标注。

## 复现清单

- 代码版本（commit hash）、环境（conda/requirements/docker）、随机种子、运行命令、数据获取方式。
- 缺项列入追问清单。
