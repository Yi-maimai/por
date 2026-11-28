# 字段说明与失败处置

## 1. `facts.json`（事实底稿，**由使用者/Agent 提供**）

| 字段 | 说明 |
|-|-|
| `config` | 超参 → `{value, source}`；`source` 形如 `config.yaml:train.lr`、`log.txt:line 42`、`author:email-2026-11` |
| `datasets[]` | `{name, version, splits{train,val,test,total}}`；splits 可给比例也可给数量 |
| `environment` | `{python, pytorch, cuda, hardware, ...}` |
| `runs[]` | `{id, seed, repetitions}` |
| `results[]` | 结果表行：`{id, model, <metric>: number}`；`id` 供论断引用 |
| `baselines[]` | 基线对象与预算是否相同 |
| `commands[]` / `code` | 复现命令与仓库版本 |
| `allowed_numbers` | 预处理常数（crop 尺寸、crop 次数），正文会写但不属于超参或结果 |

## 2. `methods.json`（**由 Agent 填写**）

| 字段 | 必填 | 说明 |
|-|-|-|
| `sections[].role` | 是 | `steps` / `data` / `training` / `evaluation` / `baselines` / `ablation` / `reproducibility` / `limitations` |
| `sections[].steps[]` | steps 段必填 | 每步 `input` / `operation` / `output` |
| `sections[].command` `code` `env` | reproducibility 段必填 | 缺一即 `repro_incomplete` |
| `params[]` | 是 | `name` / `value` / `unit` / `scope` / `source` |
| `claims[]` | 是 | `id` / `text` / `metric` / `refs[]` / `value` / `higher_is_better` |
| `limitations[]` | 是 | `text` + `failure_scenario`（必须含 when/if/当…时 这类具体条件） |
| `uncertainties[]` | 条件性 | 底稿缺 `source` 的超参必须在这里说明 |

## 3. `checks.json`

| 键 | 含义 | 严重度 |
|-|-|-|
| `number_not_in_facts` | 正文数字不在底稿（不含限制段） | 硬失败 |
| `param_value_mismatch` | 参数值与配置不符 | 硬失败 |
| `param_not_in_config` | 参数表里的参数配置里没有 | 硬失败 |
| `split_mismatch` | 划分比例/数量加不上 | 硬失败 |
| `metric_mismatch` | 论断数值与结果行不符 | 硬失败 |
| `delta_mismatch` | "提升 X"算不出来 | 硬失败 |
| `claim_contradicts_results` | 说 best/最优，但表里另有更好 | 硬失败 |
| `claim_ref_unknown` | 引用了不存在的结果行 | 硬失败 |
| `dataset_missing` | 事实里的数据集没在正文描述 | 硬失败 |
| `section_missing` | 缺必备章节（`limitations` 可用顶层列表替代） | 硬失败 |
| `setting_missing` | 可复现清单缺项 | 硬失败 |
| `repro_incomplete` | 复现块缺命令/代码/环境 | 硬失败 |
| `limitations_missing` / `limitation_too_generic` / `limitation_empty` | 限制缺失或太泛 | 硬失败 |
| `uncertainty_unmarked` | 配置有缺口却没写进不确定性 | 硬失败 |
| `param_missing` | 配置里的超参没进参数表 | 提示 |
| `param_source_missing` / `param_source_unrecognised` | 参数没写来源 / 来源前缀不可识别 | 提示 |
| `result_unreported` | 结果行没被任何论断引用 | 提示 |
| `step_incomplete` | 步骤缺输入/操作/输出 | 提示 |
| `section_role_unknown` | 章节角色不在词表 | 提示 |

## 4. 失败处置

### `number_not_in_facts`
回底稿找这个数。三种可能：①它确实在配置/日志里，但没进 `facts.json`（补底稿）；②它是预处理常数（加进 `allowed_numbers`）；③它是编的（删掉）。

### `delta_mismatch`
"提升 4.6 个点"必须等于引用两行的差。检查：是不是引用错了行？是不是算错方向？是不是把"百分点"和"相对提升 %"混了？

### `claim_contradicts_results`
写了"最好"但表里还有更好的行。要么把更好那行也引上，要么改断言。

### `split_mismatch`
划分加起来不等于总数。**不要改数字凑总和**，回日志核对。

### `setting_missing`
可复现清单缺项。缺什么补什么；确实没记录就写进 `uncertainties`。

### `limitation_too_generic`
把"总体来说存在一定局限"换成具体场景："当 batch size 低于 64 时，学习率调度与更新步数不匹配，精度下降"。**说不出来就不算限制**。

### `uncertainty_unmarked`
配置里某个超参没有 `source`。要么补来源（配置文件、日志行、作者确认），要么在 `uncertainties` 里写明"该值来自作者口述，仓库中未找到"。

### 交付前
```bash
python scripts/selftest.py      # 30 项
```
再按 `SKILL.md` 自查清单过一遍。所有硬失败要么修，要么在说明里写清为什么保留。
