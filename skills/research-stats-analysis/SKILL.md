---
name: research-stats-analysis
description: "把一份科研数据做成可复核的统计分析：先清洗（缺失/重复/异常），再做描述统计、假设检验、推断检验、效应量与置信区间，最后给出科研人员能判断的解读。检验方法按数据分布与设计自动选择，并在结果里并列假设检查与 p 值。用于组间比较、相关性分析、投稿前统计核对。不用于实验设计、样本量估算与论文写作。"
---

## 1. 用途与触发条件

回答"两组有没有差异、差异多大、这个结论有多确定"，并让第二个人能复算出同一组数字。

适用：描述统计、两样本/多样本比较、相关分析、分类数据关联、效应量与区间。
不适用：实验设计、样本量估算、论文写作、机器学习建模。

**四条不能越过的原则**（题面明确要求）：

1. **先查假设，再选检验**——正态性与方差齐性没查就套 t 检验，是本题最典型的失分点；
2. **p 值必须配效应量与区间**——只报 p 值等于没回答"差异多大"；
3. **统计显著 ≠ 实际重要**——解读里必须区分这两件事；
4. **每个数字都要能被复算**——样本量、缺失数、检验统计量、自由度全部写进 `result.json`。

## 2. 路径与环境

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id` 与 `output_contract` |
| `/input/task.md` | 任务说明与验收标准 |
| `/input/` 其他 | 数据表（CSV/TSV）或 SQLite 数据库（`.db`/`.sqlite`） |
| `/app/work` | 工作目录 |
| `/app/output` | 交付目录 |

先 `ls /input` 看清输入。**读实际文件，不凭文件名推断字段含义。**

## 3. 交付物与三条铁律

| 产物 | 内容 |
|---|---|
| `result.json` | `case_id`、数据集信息、描述统计、检验、效应量、解读、自检、`output_contract` |
| `statistics.json` | 字段级统计与检验明细（可被下游程序直接读） |
| `report.md` | 给人看的报告：表格 + 假设检查 + 解读 + 自检 |
| `cleaned.csv` | 用于分析的清洗后数据（缺失保留为空，不填） |

1. **契约**：逐字段回填 `case.json` 的 `output_contract`；拿不到填 `null` 并写进 `uncertainty`。
2. **早落盘**：先写 `{case_id, status:"partial"}` 骨架，每完成一步更新。
3. **如实**：`status` 只有 `ok`/`partial`/`failed`；`partial` 要写清哪一步没做、为什么。

## 4. 步骤 0 · 立刻落盘

```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

## 5. 标准流程

### 步骤 1 · 读输入，确认口径

读 `task.md` 与 `case.json`：研究问题是什么、比较哪两组、哪个是结局变量、单位是什么。
**字段含义不明时不要硬算**：写进 `uncertainty` 并在结果里标注"口径待确认"。

### 步骤 2 · 清洗（机器做）

一条命令跑主脚本，它自动完成：读 CSV/SQLite → 识别数值列/分类列 → 缺失标记（不填补）→ 重复行统计 → 异常值标记（IQR，只标不删）。

```bash
python scripts/analyze.py --input /input --out /app/output --case /input/case.json
```

### 步骤 3 · 看假设检查结果（这一步决定检验方法）

脚本会先跑：

- **正态性**：scipy 可用时 Shapiro-Wilk，否则偏度 z 检验 / D'Agostino K²（结果里注明用的是哪个）；
- **方差齐性**：Brown-Forsythe（中位数中心化的 Levene）。

**两组都通过正态性** → Welch t 检验；**有一组不通过** → Mann-Whitney U。
**多组且假设通过** → 单因素方差分析；**否则** → Kruskal-Wallis。

脚本会自动选，但你必须在报告里**转述它为什么这么选**（`why` 字段已经给出理由）。

### 步骤 4 · 补效应量与区间

脚本对两组比较给 Cohen's d / Hedges' g（含 95% CI），对多组给 η²，对相关给 r 与 Fisher z 区间。
**如果脚本没给出某个效应量**（例如组内方差为 0），不要编造——写进 `uncertainty`。

### 步骤 5 · 解读并自检

对照 `verification.checks`（样本量不超过行数、p 在 [0,1]、CI 包含估计值、n 与重算一致）逐条确认。
然后在 `report.md` 的解读部分补一句科研语言，例如"差异在统计上显著，但 95% CI 跨过 0.2 个标准差的临界，实际意义有限"。

### 步骤 6 · 交付

回填 `output_contract`，把 `status` 改成实际状态，确认 `report.md` 里每个数字都能在 `statistics.json` 中找到。

## 6. 输出字段（平铺）

| 字段 | 含义 |
|---|---|
| `case_id` | 案例标识 |
| `status` | `ok` / `partial` / `failed` |
| `dataset` | 来源、编码、分隔符、行列数、类型（csv/sqlite） |
| `analysis` | 结局变量、分组变量、数值列、分类列、重复行数 |
| `descriptive[]` | 每列的 n、缺失、均值、标准差、中位数、IQR、偏度、异常数 |
| `tests[]` | 假设检查与检验：方法名、统计量、自由度、p、`p_holm`、选择理由 |
| `effects[]` | Cohen's d / Hedges' g / η² / r² 及其区间 |
| `interpretation[]` | 科研语言的解读（显著性与实际意义分开说） |
| `verification.checks[]` | 自检项 |
| `environment` | Python 版本、numpy/scipy 是否可用、随机种子 |
| `output_contract` | 契约回填 |

## 7. 检查项（发现问题记 warning，不阻断交付）

| 检查 | 发现问题时 |
|---|---|
| 样本量是否小于 2 | 记 `warning:too_few`,该检验标 `p: null` |
| 组内方差是否为 0 | 记 `warning:zero_variance`，不输出 t 值 |
| 缺失率是否 > 30% | 记 `warning:high_missing`，解读里提示结论不稳 |
| p 是否被反复试方法"凑"出来 | 只跑一次预设流程；多检验用 Holm 校正并报告 `p_holm` |
| 报告数字与 `statistics.json` 是否一致 | 不一致则自检 FAIL、`status: partial` |

## 8. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 无表文件 | 明确 `failed`，列出目录内容 | `failed` |
| SQLite 无表 / 打不开 | 报具体错误，不编数据 | `failed` |
| 只有一列数值 | 只做描述统计，不跑推断 | `partial` |
| 分组列层级过多（>10） | 不做组间检验，说明原因 | `partial` |
| 正态性无法判断（n<8） | 用非参数检验并注明 | `partial` |
| 时间将尽 | 先落盘描述统计与已完成的检验 | `partial` |

## 9. 随附脚本

| 路径 | 用途 | 跑不起来时 |
|---|---|---|
| `scripts/analyze.py` | 主流程：读取 → 清洗 → 假设 → 检验 → 效应量 → 报告 → 自检 | 按第 5 节手工做，仍要产出四个文件 |
| `scripts/selftest.py` | 纯 Python 校验分布函数与端到端流程 | 可跳过，但要注明未自检 |
| `references/method-catalog.md` | 什么设计用什么检验、效应量怎么选 | 参考用 |

## 10. 诚实性

- 不伪造 p 值、不为了显著反复换检验方法；多检验一律加校正并同时报告原始 p 与 `p_holm`。
- 缺失不填补、异常不删除（只标记）。
- 置信区间不解释成"个体取值范围"。
- 样本量不足、假设不成立、口径不明，全部写进 `uncertainty`。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
