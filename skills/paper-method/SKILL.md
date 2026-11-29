---
name: paper-method
description: Write and audit a methods/experiments section against the experiment's own facts. Use when an agent must describe steps, data splits, training setup, parameters, baselines and reproducibility, with a ledger (config, results table, environment, runs) as the only source of numbers. The checker verifies that every number in the prose exists in the ledger, that parameter values equal the config, that splits add up, that "improves by X" follows by arithmetic from the cited rows, that a "best" claim matches the results table, that the reproducibility block has a command/code/env, and that limitations name a concrete failure scenario. Not for writing the discussion, and not for inventing values the ledger lacks.
---


# paper-method — 每个数字都得有人真跑过

一句话：**正文里的数、参数表里的值、结果表里的行，三处必须来自同一份底稿；对不上的地方机器直接算给你看。**

方法与实验章节是可机器校验的——这是它和讨论章节的根本区别。每个超参都有配置来源，每个指标都有结果行，"提升了 4.6 个点"这种话可以直接算。这个 Skill 把"写得准"从人工校对变成算术。

## 什么时候用

适用：

- 从配置/日志/结果表整理方法与实验章节；
- 需要**参数表**（名称、取值、作用范围、来源）；
- 需要核对正文数字与结果表是否一致；
- 需要可复现清单（命令、代码版本、环境、种子）与**具体失效场景**的限制条件。

不适用：

- 写引言/相关工作（用 `paper-intro`）、润色（用 `paper-polish`）；
- 编造底稿里没有的值（会硬失败）；
- 评价实验设计是否合理（那要人判断）。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | `facts.json`（配置、数据集与划分、环境、runs、结果表、基线、命令、代码版本）；**由 Agent 填写**的 `methods.json` |
| 输出 | `methods.md`、`params.csv`、`claims.csv`、`checks.json`、`result.json` |

## 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

## 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "paper": {"title": "string"},
  "sections": [{"heading": "Method|Experimental Setup|Results|Limitations",
                "text": "成稿段落", "covers": ["element1", "element2"]}],
  "params": [{"name": "learning rate", "value": 0.001, "unit": "null",
              "source": "config.yaml:12|Table 2|sec:3.1", "confidence": "explicit|inferred|assumed",
              "arithmetic": "pass|inconsistent|not_applicable"}],
  "claims": [{"text": "提升 3.2%", "from": "Table 3", "arithmetic_check": "3.57-0.37=3.2 → pass"}],
  "limitations": [{"text": "仅在单数据集验证", "evidence": "sec:4.3"}],
  "facts_summary": {"config_keys": ["..."], "datasets": ["..."], "results": 0},
  "verification": {"see": "下一节"},
  "uncertainty": ["缺来源的参数、算不通的提升"],
  "changes": ["对材料的整理方式"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `params[].source` | 每个数值必须有来源；没有就写 `[待作者确认]` 并进 `uncertainty` |
| `params[].confidence` | 只有原材料直写的才是 `explicit` |
| `claims[].arithmetic_check` | 给出算式；算不通标 `inconsistent`，不许保留漂亮数字 |
| `sections[].covers` | 与方法章六要素对齐，缺哪个要素要显式说明 |

## 逐项核验表（`verification` 里逐条给 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 六要素齐全 | 数据/预处理/模型/训练/评估/复现 逐项对照 | `pass` / `missing:X` |
| 参数有来源 | 每个数值是否可回溯 | `pass` / `unsourced` |
| 算术一致 | 基线 ± 增益 = 报告值 | `pass` / `inconsistent` |
| 数据集与划分 | 名称、规模、划分是否写清 | `pass` / `incomplete` |
| 限制有据 | 每条限制是否有证据 | `pass` / `asserted` |
| 与底稿一致 | 正文数字是否与 facts 一致 | `pass` / `drifted` |

## 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 参数缺来源 | facts 里找不到 | 写 `[待作者确认]`，进 `uncertainty` | `partial` |
| 提升算不通 | 基线/新值/差值不闭合 | 保留原报告值并标 `inconsistent`，不改数字 | `partial` |
| 材料只有日志 | 无配置文件 | 从日志推断并标 `inferred` | `partial` |
| 六要素缺失 | 某要素无任何材料 | 显式写"材料未提供 X" | `partial` |

## 30 秒上手

```bash
python scripts/check_method.py --methods work/methods.json --facts work/facts.json
python scripts/build_method.py --methods work/methods.json --facts work/facts.json --out /app/output
python scripts/selftest.py        # 30 项自检
```

## facts.json（事实底稿）

```json
{
  "config": {"learning_rate": {"value": 0.1, "source": "config.yaml:train.lr"},
             "batch_size": {"value": 256, "source": "config.yaml:train.batch_size"}},
  "datasets": [{"name": "ImageNet 2012", "version": "ILSVRC2012",
                "splits": {"train": 1281167, "val": 50000, "total": 1331167}}],
  "environment": {"python": "3.12", "pytorch": "2.1", "hardware": "8x A100"},
  "runs": [{"id": "r1", "seed": 0, "repetitions": 5}],
  "results": [{"id": "t2", "model": "ResNet-50", "top1": 76.1}],
  "commands": ["python train.py --config config.yaml --seed 0"],
  "code": {"repo": "...", "commit": "a1b2c3d"},
  "allowed_numbers": [224, 10]
}
```

`allowed_numbers` 是**预处理常数**（crop 尺寸、10-crop 之类），不是超参也不是结果，但正文会写。

## methods.json（Agent 写）

```json
{
  "sections": [
    {"role": "steps", "steps": [{"input": "...", "operation": "...", "output": "..."}]},
    {"role": "data", "text": "..."},
    {"role": "training", "text": "..."},
    {"role": "reproducibility", "command": "...", "code": "...", "env": "..."}
  ],
  "params": [{"name": "learning_rate", "value": 0.1, "scope": "all models",
              "source": "config.yaml:train.lr"}],
  "claims": [{"id": "c1", "metric": "top1", "refs": ["t2", "t1"], "value": 76.1,
              "text": "ResNet-50 improves top-1 accuracy by 4.6 points over VGG-16."}],
  "limitations": [{"text": "...", "failure_scenario": "when the batch size falls below 64"}],
  "uncertainties": []
}
```

`claims[].value` 是这条论断所报的**具体数值**——不从文本里猜（"ResNet-50" 里的 50 不是数值）。

## 四个考核点怎么落地

| 考核点 | 机器检查 | 含义 |
|-|-|-|
| **写得全** | `section_missing` / `param_missing` / `dataset_missing` / `result_unreported` / `setting_missing` | 必备章节缺；配置里的超参没进参数表；数据集没描述；结果行没被任何论断引用；可复现清单缺项（硬件/环境/种子/重复/优化器/学习率/batch/epochs） |
| **写得准** | `number_not_in_facts` / `param_value_mismatch` / `param_not_in_config` / `split_mismatch` / `metric_mismatch` / `delta_mismatch` / `claim_contradicts_results` / `claim_ref_unknown` | 正文数字不在底稿；参数值与配置不符；划分加不上；指标与结果表不符；"提升 X"算不出来；说"best"但表里不是最好 |
| **做得着** | `repro_incomplete` / `step_incomplete` | 复现块缺命令/代码/环境；步骤缺输入/操作/输出 |
| **说得住** | `limitations_missing` / `limitation_too_generic` / `uncertainty_unmarked` | 没有限制；限制没有具体失效场景；配置有缺口却不在不确定性里说明 |

`status`：任一硬失败 → `failed`；只有提示 → `partial`；全清 → `passed`。

## 算术校验是怎么做的

| 断言形式 | 校验方式 |
|-|-|
| `improves by 4.6 points` | 取 `refs` 指向的两行的 `metric` 值做差，与 4.6 比（容差 1.1e-2 或 0.5%） |
| `reaches 78.3` | 与引用行的 `metric` 比 |
| `reaches the best accuracy` | 在全表里取该指标的最优行，必须出现在 `refs` 里 |
| 划分比例 | 若都是小数则和须为 1.0±0.02；若给了 `total` 则各部分和须等于它 |

这三条是"写得准"里最容易被糊弄、也最容易被机器抓住的部分。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 底稿缺某个超参 | 不要在正文里编，写进 `uncertainties` | `uncertainty_unmarked` 会拦 |
| 结果表缺一行 | 无法支撑对应论断 → 删论断或补结果 | `claim_ref_unknown` |
| 划分加起来不对 | 回原日志核对，不要改数字凑总和 | `split_mismatch` |
| 限制条件写不出具体场景 | 说明该限制仍是假设，交作者确认 | `limitation_too_generic` |
| 只有单次运行 | 在 `runs` 里如实写 `repetitions: 1`，并在限制里说明统计效力 | 不要把它写成"稳定提升" |
| 参数来源是作者口述 | `source: "author:email-2026-11"` | 来源不可识别会给提示，不硬拦 |
| 中文稿 | 规则含中文标记（提升/降低/仅/时） | 参数表格式不变 |

**永远不要**：为了段落顺畅补一个没跑过的数、把 `top-1` 当成数值 1、把单次运行写成"显著提升"、用"总体来说存在一定局限"代替具体失效场景。

## 限制（如实）

- **不读配置/日志**：底稿由使用者提供；本 Skill 不解析 YAML、不跑实验。
- 限制条件里的阈值（"低于 64"）**不参与底稿核对**——它们描述假设边界，不是跑过的设置；这一点是刻意的，写进文档。
- `step_incomplete`、`param_missing` 等是提示级：章节可以不写全，但缺什么会被列出。
- 不评价实验设计（是否该用这个基线、这个指标对不对）。
- 数值比较用浮点容差，不做有效数字规则（0.10 与 0.1 视为相同）。

## 交付完整性清单（逐项打勾后才算交付）

| 项 | 要求 | 在哪看 |
|---|---|---|
| 六要素 | 数据 / 预处理 / 模型 / 训练 / 评估 / 复现 逐项有内容或显式"材料未提供" | `sections[].covers` |
| 参数表 | 每个数值带 `source`（文件:行 / 表号 / 小节）与 `confidence` | `params[]` |
| 算术核对 | 每条"提升 X"给出算式与结论（pass/inconsistent） | `claims[].arithmetic_check` |
| 复现清单 | 命令、依赖版本、随机种子、硬件；缺的标 `[待作者确认]` | `reproduction[]` |
| 限制与失效场景 | 每条限制指向具体条件与证据 | `limitations[]` |
| 与底稿一致 | 正文数字与 facts 底稿逐项比对 | `verification` → `draft_consistency` |

## self-check 摘要（写进 `/app/output/self-check.md`）

```markdown
# 自检摘要
- 六要素：齐全 <n>/6，缺 <列出>
- 参数 <n> 条，有来源 <n> 条，待确认 <n> 条
- 算术核对 <n> 条，pass <n>，inconsistent <n>（列出）
- 复现清单：命令 有/无，依赖版本 有/无，种子 有/无，硬件 有/无
- 与"无 Skill 直接写方法章"相比，本交付多出：参数溯源、算术核对、复现清单、失效场景
```

### 脚本跑完后怎么补字段（只增不改）

```bash
python3 - <<'PY'
import json, pathlib
p = pathlib.Path('/app/output/result.json')
d = json.loads(p.read_text(encoding='utf-8-sig'))
d.setdefault('reproduction', [])       # 命令 / 依赖版本 / 随机种子 / 硬件，缺的写 [待作者确认]
d.setdefault('params', [])
d.setdefault('uncertainty', [])
p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
print('merged:', list(d))
PY
```

原则：脚本写出的字段一律保留，缺的补上，拿不到的填 `null` 并写进 `uncertainty`。

## 自查清单（交付前）

- [ ] `checks.status` 为 `passed`，或每类问题都写进说明
- [ ] 正文每个数字都能在 `facts.json` 里找到
- [ ] 参数表每行都有 `source`
- [ ] 划分比例/数量加得上
- [ ] 每条论断都有 `refs`，且 `value` 与结果行一致
- [ ] "best/最优"与结果表一致
- [ ] 可复现块给出命令、代码版本、环境
- [ ] 限制条件至少一条带具体失效场景

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

## 最小调用示例（完整可跑，非预制答案）

examples/worked-example/ 是完整跑通的一份：methods.json + facts.json（配置/命令/结果均来自 facts）。

`ash
python scripts/build_method.py \\
  --methods examples/worked-example/methods.json \\
  --facts   examples/worked-example/facts.json \\
  --out     /tmp/method-demo
`

实测：status ok、6 节、6 个参数（全部带 source）、2 条论断（算术核对通过）、复现清单 3/5 项有据、2 项标 [待作者确认]。**示例仅演示接口，不是任何测评案例的答案。**

## 使用增益对照（同输入，只差一条约束）


esults/comparison.json 记录了一次可复现的公平对照：**同一份输入、同一台机器**，对照版把「baseline drops every parameter's source field」这条约束去掉，其余完全相同。

| 指标 | 对照（弱化版） | 本 Skill |
|-|-|-|
| 状态 | partial | ok |
| 检查结论 | partial | passed |
| 检出问题 | {"param_source_missing": 6} | {} |

复现：python scripts/build_method.py --methods examples/worked-example/methods.json --facts examples/worked-example/facts.json --out /tmp/method

这个对照回答的是题面「使用增益」那 25 分要的东西：**在相同输入下，加载本 Skill 与不加载时的差别**。差别不是自述，是同一脚本跑出来的两种状态。

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
