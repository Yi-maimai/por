---
name: research-data-cleaning
description: "把一份含存储/编码故障的科研数据表按数据字典与清洗任务书清成可复核的结果：区分未检测/低于检出限/录入缺失/真值 0，按字段规则处理缺失、异常、重复、单位与格式，产出清洗表 + 字段级问题清单 + 改动记录 + 质量报告，且报告数字与结果表逐项对得上。用于实验数据清洗、汇总表整备、投稿前数据核对。不用于统计建模、论文写作或数据库运维。"
---

## 1. 用途与触发条件

把一份"从仪器/论文表里转录出来"的数据表，按**数据字典 + 清洗任务书 + 字段级 QC 规则**清成可直接进入下游统计的结果，并让第二个人能逐字段复跑核对。

适用：缺失值/异常值/重复记录/格式与单位转换/质量报告这五类问题。
不适用：统计建模与假设检验、图表美化、数据库运维、实验设计、论文写作。

**三条不能越过的红线**（题面明确要求）：

1. **缺失与无效值只能标记，不能填补**——不要用均值/中位数/插值补任何源值；
2. **不要推断总体统计量**——样本就是样本，不从小表外推分布；
3. **报告里的每个数字都必须能在清洗表里数出来**——报告 ≠ 表 就是失败。

## 2. 路径与环境

| 路径 | 含义 |
|---|---|
| `/input/case.json` | `case_id` 与 `output_contract`（要回填的字段名） |
| `/input/task.md` | 清洗任务书与验收标准 |
| `/input/` 其他文件 | 数据表（CSV/TSV）、数据字典、QC 规则 |
| `/app/work` | 工作目录 |
| `/app/output` | 交付目录 |

先 `ls /input` 把文件列出来再动手。**读实际文件，不凭文件名猜内容。**

## 3. 交付物与三条铁律

| 产物 | 内容 |
|---|---|
| `result.json` | `case_id`、统计、字段级问题、自检、`output_contract` |
| `cleaned.csv` | 清洗后的表（缺失保留为空，不填） |
| `issues.csv` | 字段级问题：缺失数/率、数值样本量、异常标记数 |
| `changes.csv` | 每一处改动：行、字段、改前、改后、动作、依据 |
| `quality_report.md` | 给人看的质量报告（数字必须与上面一致） |

1. **契约**：逐字段回填 `case.json` 的 `output_contract`，键名以契约为准；拿不到就 `null` + 写进 `uncertainty`。
2. **早落盘**：先写 `{case_id, status:"partial"}` 骨架，每完成一步更新一次。
3. **如实**：`status` 只能是 `ok`/`partial`/`failed`；`partial` 要写清缺什么、卡在哪、谁能接手。

## 4. 步骤 0 · 立刻落盘

```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

## 5. 标准流程

### 步骤 1 · 读字典与任务书（先读，再碰数据）

从 `/input` 找出三样东西并读：

1. **数据字典**：字段含义、类型、单位、允许范围、主键；
2. **清洗任务书**（`task.md`）：本案例要求做哪几类处理、验收标准；
3. **QC 规则**：每个指标的上下限、缺失/检出限约定。

把"每个字段该怎么处理"整理成一张表记进 `/app/work/rules.md`。**规则不清的字段，宁可标 `null` 也不要猜。**

> 字典可以是 JSON，也可以是 Markdown 表格（`| 字段 | 单位 | 最小 | 最大 |`）；QC 规则单独成表时，脚本会自动并入对应字段的规则。

### 步骤 2 · 读数据并记录存储故障

一条命令跑主脚本（它自动探测编码与分隔符，并把探测依据记进 `result.json`）：

```bash
python scripts/clean.py --input /input --out /app/output --case /input/case.json
```

脚本会完成：编码/分隔符探测 → 单元格规范化（千分位、科学计数法、`<0.01` 这类检出限标记）→ 单位换算（按字典声明的目标单位，换算因子写进 `changes.csv`）→ 重复识别（按主键，忽略大小写与空格）→ 字段级缺失率与异常标记 → 质量报告 → 自检。

### 步骤 3 · 处理脚本报出的"拿不准"

脚本会把**无法判断**的东西写进 `uncertainty` 与 `issues`，例如：单位不在换算表里、主键冲突、整列为空。对每一条：

- 能在任务书/字典里找到依据的 → 补进 `/app/work/rules.md`，重跑；
- 找不到依据的 → **保留原值并在 `uncertainty` 说明**，不要替作者做决定。

### 步骤 4 · 补质量报告里任务书要求的内容

对照 `task.md` 的验收条目，检查报告是否覆盖：每类问题的条数、每个字段的处理规则、转换映射、去重保留依据、人工确认清单。

### 步骤 5 · 自检并交付

```bash
python scripts/selftest.py    # 规则自检（可选，不影响交付）
```

确认 `result.json` 的 `verification.checks` 全为 PASS：**缺失计数、重复剔除、每处改动都有依据**三项必须对上。最后回填 `output_contract`，把 `status` 改成实际状态。

## 6. 输出字段（平铺，不要嵌套 Schema）

| 字段 | 含义 |
|---|---|
| `case_id` | 案例标识 |
| `status` | `ok` / `partial` / `failed` |
| `input` | 文件名、`sha256`、编码、编码依据、分隔符、行列数 |
| `cleaning` | 输入行数、输出行数、剔除重复数、改动单元格数、单位换算统计、缺失单元格数、异常标记数、主键列 |
| `fields[]` | 每字段：`field`、`missing`、`rate`、`numeric`、`outliers` |
| `verification.checks[]` | 自检项与 PASS/FAIL |
| `artifacts` | 各产物相对路径 |
| `uncertainty[]` | 拿不准、需人工确认的项 |
| `output_contract` | 契约回填 |

## 7. 检查项（发现问题记 warning，不阻断交付）

| 检查 | 发现问题时 |
|---|---|
| 缺失值是否被误填 | 记 `warning:imputed_value`，改回空值 |
| 单位换算是否可逆 | 换算因子必须写进 `changes.csv`，否则记 warning |
| 重复组是否有保留依据 | 记 `kept_row` 与 `dropped_rows` |
| 异常值是否被删 | 只标不删；删了记 warning 并恢复 |
| 报告数字是否等于表内计数 | 不等则 `verification` 判 FAIL、`status: partial` |

**只有当"改错会导致下游数据错误"时才拒绝**（例如把数字改成了另一个数字），其余一律 warning。

## 8. 异常处置

| 情况 | 处置 | status |
|---|---|---|
| 编码乱码 | 依次试 `utf-8-sig`/`gb18030`/`cp1252`，记录探测依据 | `ok` |
| 单位不在换算表 | 保留原值 + 记 `unknown_unit` | `partial` |
| 主键冲突 | 按"保留首条、其余列入 duplicates"处理并说明 | `partial` |
| 整列为空 | 保留字段、标 100% 缺失 | `partial` |
| 文件损坏/无表 | 明确失败原因，不编造数据 | `failed` |
| 时间将尽 | 先落盘已完成的清洗表与统计 | `partial` |

## 9. 随附脚本

| 路径 | 用途 | 跑不起来时 |
|---|---|---|
| `scripts/clean.py` | 主流程：探测 → 规范化 → 换算 → 去重 → 统计 → 报告 → 自检 | 按第 5 节手工做，仍要产出五个文件 |
| `scripts/selftest.py` | 用合成脏表验证规则 | 可跳过，但要在 `uncertainty` 注明未自检 |
| `references/fault-catalog.md` | 常见注入故障与修法 | 参考用 |

## 10. 诚实性

- 不伪造缺失数据的值、不编造 QC 阈值、不虚构运行日志。
- 未做的处理与未验证的假设，一律写进 `uncertainty`。
- 改动原表结构（列改名、列排序）必须写进 `changes.csv`。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
### 规则外置与运行日志（可核验）

- 规则默认值在 
eferences/rules-default.json（缺失词、单位换算表、日期格式、QC 口径），
  可用 --rules <文件> 覆盖；实际生效的规则会写入 <out>/rules_used.json 并记录 sha256；
- 每次运行写 <out>/run_log.json：输入文件 sha256、Python 版本、规则来源与哈希、三步的耗时与行数变化；
- 日期列按 ISO 8601 规范化（2024/1/2 → 2024-01-02），每次改动记入 changes.csv（action=date_normalisation），可逆；
- 空表（只有表头）会明确返回 `failed`，不会崩溃、也不会输出空报告。


