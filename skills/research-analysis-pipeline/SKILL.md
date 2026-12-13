---
name: research-analysis-pipeline
description: "把一份科研数据表一次性推进到可交回的分析报告：导入与字段核对 → 清洗 → 统计（先查假设再选检验）→ 出图（矢量+300dpi）→ 报告回填，五步在同一环境串通，每步的输入输出与哈希写入 run_manifest.json，崩溃可续跑，报告里每个数字都能回溯到结果文件。用于实验数据整备、组会/投稿前的完整分析。不用于实验设计与论文写作。"
---

## 1. 用途与触发条件

从**原始表**跑到**可交回的报告**，中间五段不脱节。

适用：一份表 + 一句需求（"看看几组有没有差异，画个图，给我能放进组会材料的说明"）。
不适用：实验设计、样本量估算、论文写作、机器学习建模。

**这条链最容易断的地方**（题面点名）：每步单独都跑得通，但下游的数字和上游对不上——清洗掉多少行说不清、统计口径和清洗规则不一致、报告里的数字是手抄的。

本 Skill 的对策是三条：

1. **每步留痕**：`run_manifest.json` 记录每步的输入、输出、哈希、耗时；
2. **报告由结果生成**：报告里的数字从各步 `result.json` 直接填入，**不手抄**，并反向核对"每个数字都能在结果文件里找到"；
3. **可续跑**：`--resume` 跳过哈希未变的步骤，某一步崩了不必从头再来。

## 2. 路径与环境

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id` 与 `output_contract` |
| `/input/task.md` | 任务说明 |
| `/input/` 其他 | 数据表（CSV/TSV/SQLite）、可选数据字典 |
| `/app/output` | 交付目录（五段产物各一个子目录） |

## 3. 交付物

| 路径 | 内容 |
|---|---|
| `00_scan/fields.json` | 输入清单与字段扫描 |
| `01_clean/` | `cleaned.csv`、`issues.csv`、`changes.csv`、`qc_flags.csv` |
| `02_stats/` | `statistics.json`（描述统计 + 检验 + 效应量） |
| `03_figure/figures/` | `figure1.svg`（矢量）、`figure1.png`（300 dpi） |
| `report.md` | 五段式报告（数字由脚本回填） |
| `run_manifest.json` | 每步状态、输入输出、哈希、耗时 |
| `result.json` | `case_id`、五段摘要、自检、`output_contract` |

## 4. 步骤 0 · 立刻落盘

```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["pipeline not finished"]}
JSON
```

## 5. 标准流程

### 步骤 1 · 一条命令跑五段

```bash
python scripts/pipeline.py --input /input --out /app/output --case /input/case.json
```

它会依次调用三个引擎（都随包提供，无第三方依赖）：

| 段 | 引擎 | 做什么 |
|---|---|---|
| import | `scan()` | 列文件、读 `case.json`、记录字段扫描 |
| clean | `clean.run()` | 缺失标记（不填补）、重复剔除、异常标记、单位换算，记录行数变化 |
| analyse | `analyze.run()` | 先查正态性/方差齐性，再选 t / Mann-Whitney / ANOVA / Kruskal，给效应量与 CI |
| figure | `viz.run()` | 按数据结构选图型，输出 SVG + 300 dpi PNG，带轴标目/单位/样本量 |
| report | `build_report()` | 从上面三份 `result.json` 生成报告，并做数字回溯核对 |

### 步骤 2 · 看 manifest 确认五段都 ok

```bash
cat /app/output/run_manifest.json
```

每步应有 `"status": "ok"`、`duration_ms`、`inputs[]`、`outputs[]`（含 `sha256`）。
**某步失败时 manifest 会保留失败记录**，修好输入后加 `--resume` 只重跑失败及之后的部分。

### 步骤 3 · 核对报告数字

`report.md` 里每个数字都来自 `01_clean/result.json`、`02_stats/result.json`、`03_figure/result.json`。
脚本会做一次**反向核对**：把报告里的所有数字提出来，逐个确认能在结果文件中找到；找不到就写进 `uncertainty` 并把 `status` 降为 `partial`。

### 步骤 4 · 交付

确认 `verification.checks` 五项全 PASS：五步全 ok、行数已记录、图件已产出、报告数字可回溯、manifest 已写。回填 `output_contract`，更新 `status`。

## 6. 输出字段（平铺）

| 字段 | 含义 |
|---|---|
| `case_id` / `status` | 标识与状态 |
| `pipeline.stages` | 五段名称 |
| `pipeline.steps[]` | 每步名称、状态、耗时 |
| `cleaning` | 行数进/出、去重数、改动数、缺失数、异常数 |
| `analysis` | 结局变量、分组变量、所用检验 |
| `figure` | 图型、理由、svg/png、点数 |
| `verification.checks[]` | 五项自检 |
| `artifacts` | 各产物路径 |
| `uncertainty[]` | 未完成或有疑点的部分 |

## 7. 检查项（发现问题记 warning，不阻断）

| 检查 | 发现问题时 |
|---|---|
| 某步返回 `failed` | manifest 记录，状态降为 `partial` |
| 报告数字无法回溯 | 写进 `uncertainty` 并降 `status` |
| 清洗后行数为 0 | 明确报错，不生成空报告 |
| 图件未产出（无 Pillow） | 保留 SVG，注明未生成位图 |

## 8. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 输入无表 | 该步失败，manifest 留记录，退出码非 0 | `failed` |
| 中途崩溃 | 已完成的步骤保留，`--resume` 续跑 | `partial` |
| SQLite 打不开 | 报具体错误，不编数据 | `failed` |
| 分组层级过多 | 跳过组间检验，报告里说明 | `partial` |
| 时间将尽 | 已完成段落照常出报告 | `partial` |

## 9. 随附脚本

| 路径 | 用途 |
|---|---|
| `scripts/pipeline.py` | 编排器：五段调度、manifest、续跑、报告回填与核对 |
| `scripts/clean.py` | 清洗引擎（缺失/重复/异常/单位） |
| `scripts/analyze.py` | 统计引擎（假设检查 + 检验 + 效应量 + 纯 Python 分布函数） |
| `scripts/viz.py` | 绘图引擎（零依赖 SVG + 300 dpi PNG） |
| `scripts/selftest.py` | 端到端自检（含续跑与失败路径） |

## 10. 诚实性

- 报告数字由脚本填入，不手抄；无法回溯的数字会被标出。
- 清洗/统计/绘图的口径与规则写在各自 `result.json` 里，可逐条核对。
- 失败不掩盖：manifest 保留失败步骤与错误信息。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
