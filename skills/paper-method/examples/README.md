# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 30/30 checks passed
```

**15 项"必须拒收"**：

```
PASS  checker rejects: a number that is not in the ledger
PASS  checker rejects: a parameter value that differs from the config
PASS  checker rejects: a parameter that is not in the config
PASS  checker rejects: a config key missing from the table
PASS  checker rejects: a dataset that is never described
PASS  checker rejects: a mismatched metric
PASS  checker rejects: a delta that does not follow from the table
PASS  checker rejects: a best claim the table contradicts
PASS  checker rejects: a claim pointing at an unknown result
PASS  checker rejects: a missing section
PASS  checker rejects: a reproducibility block without a command
PASS  checker rejects: a step without an output
PASS  checker rejects: a missing limitations list
PASS  checker rejects: a generic limitation
PASS  checker rejects: a config gap that is smoothed over
```

**7 项防误报与工具用例**：

```
PASS  identifiers are not treated as reported values
PASS  a name suffix is stripped before comparing
PASS  split fractions that sum to one are fine
PASS  split fractions that do not sum to one are caught
PASS  split sizes that add up to the total are fine
PASS  split sizes that do not add up are caught
PASS  a correct delta is accepted
PASS  a wrong delta is rejected
```

## 2. 真实运行记录（**示例**）

ResNet 方法+实验：7 段、6 个参数、2 条论断。

```bash
python scripts/build_method.py --methods methods.json --facts facts.json --out out
```

```json
{"status": "ok", "sections": 7, "params": 6, "claims": 2, "issues": {}}
```

`methods.md` 节选（**示例**）：

```markdown
### 参数表

| 参数 | 取值 | 作用范围 | 来源 |
|-|-|-|-|
| learning_rate | 0.1 | all models | `config.yaml:train.lr` |
| batch_size | 256 | all models | `config.yaml:train.batch_size` |

### 实验论断与结果对账

| 编号 | 论断 | 引用结果 | 指标 |
|-|-|-|-|
| c1 | ResNet-50 improves top-1 accuracy by 4.6 points over VGG-16. | t2, t1 | top1 |
| c2 | ResNet-152 reaches the best top-1 accuracy of 78.3. | t3 | top1 |
```

`4.6` 是 `76.1 − 71.5` 算出来的；`best` 在全表里核对过（78.3 确实是最高）。

## 3. 四个真实 bug（**示例**）

第一版检查器在演示上直接崩了或误报，全部是它自己的问题：

| 现象 | 根因 | 修法 |
|-|-|-|
| 崩溃 `TypeError: float(None)` | 做差正则把数字放进了第 1 组，代码读第 2 组 | 读 group(1) |
| `number_not_in_facts: 224 / 10 / 1` | crop 尺寸、10-crop 是预处理常数；`top-1` 里的 1 是标识符 | 新增 `allowed_numbers`；数字提取前剔掉 `ResNet-50`、`top-1` 这类标识符 |
| `metric_mismatch: stated=50.0` | 从论断文本里取第一个数字，拿到的是 `ResNet-50` 的 50 | 论断显式声明 `value`，不再从文本猜 |
| `setting_missing: software_env` | 复现块的环境信息在 `env` 字段里，而文本收集没包含该字段 | 把 `command/code/env/data_access` 纳入待检文本 |

另外**刻意豁免**了一条：限制条件里的阈值（"低于 64"）不参与底稿核对——它描述假设边界，不是跑过的设置。这条写进了 `SKILL.md` 的限制说明，而不是悄悄放过。

## 4. 换成自己的实验

1. 先把底稿整理好：`config` 每个超参都要有 `source`；结果表每行要有 `id`；
2. 写章节，**数字只能从底稿抄**；预处理常数放进 `allowed_numbers`；
3. 参数表逐行写 `source`；
4. 论断写 `refs` + `value`，"提升 X"要能算出来；
5. 可复现块给命令、代码版本、环境；
6. 限制写成"在什么情况下失效"，不要写套话；
7. `build_method.py` 跑到 `passed`。
