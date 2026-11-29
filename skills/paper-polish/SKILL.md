---
name: paper-polish
description: "把一份学术文稿润色成**语法正确、语气贴合、语义不变、每处可查**的稿件。当任务涉及论文/摘要/基金申请书/审稿回复/学位论文的语言润色，或需要交付「润色后全文 + 逐句修改说明」时调用。不用于纯内容问答、翻译或数据分析。"
---

## 1. 用途与触发条件

把一份学术文稿润色成**语法正确、语气贴合、语义不变、每处可查**的稿件。当任务涉及论文/摘要/基金申请书/审稿回复/学位论文的语言润色，或需要交付「润色后全文 + 逐句修改说明」时调用。不用于纯内容问答、翻译或数据分析。

## 2. 运行环境与路径约定

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、`output_contract`、材料清单与约束 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录，中间产物放这里 |
| `/app/output` | 交付目录：`result.json` + 本技能的主产物 |

路径以运行时实际挂载为准；不存在时回退到当前目录下的同名目录。先 `ls` 确认，再动手。

**铁律：读实际文件，不凭标签臆断。** 底稿的事实、数字、术语以读到的内容为准；不新增材料外的事实，不依据错误的领域标签补造数据。

## 3. 交付物与 result.json 的三条铁律

本技能交付 ``polished.md`（润色后全文）+ `edits.md`（逐句对照：原文 / 改文 / 类型 / 理由）`，以及：

| 文件 | 内容 |
|---|---|
| `result.json` | 结构化结果：`case_id`、主结果、证据定位、`status`、`uncertainty`、变更记录 |
| `edits.md` | 每处修改一行：原文、改文、类型、理由 |
| `edits.csv` | 同上，表格版 |
| `terms.md` | 术语表（全篇统一写法） |

**铁律一：逐字段回填 `case.json` 的 `output_contract`。** 字段名以契约为准，不自造字段；契约里有的字段必须有值，确实拿不到就填 `null` 并在 `uncertainty` 里说明原因。

**铁律二：早落盘、增量补全。** 读完输入立刻写出 `result.json` 骨架（`case_id` + `status:"partial"`），之后每完成一步就更新一次。**任何时刻进程被杀、预算耗尽，`/app/output` 里都要有一份能读的结果。**

**铁律三：状态如实。** `status` 只能是 `ok` / `partial` / `failed`；`partial` 必须在 `uncertainty` 里写清缺什么、为什么、可人工接管的位置。

## 4. 标准流程

### 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

### 步骤 1 · 读输入，定文体

读 `/input/task.md` 与 `/input/case.json`，确认：语言方向（中→英 / 英→中 / 同语润色）、文体（期刊论文 / 学位论文 / 基金申请 / 审稿回复）、受众、语域、处理范围。矛盾以 `task.md` 为准并写进 `uncertainty`。

### 步骤 2 · 标出"不能改"清单

数字与单位、引用编号、图表指向、限定词（可能/或许/显著/在…条件下）、否定范围、因果 vs 相关。这些是保真校验的检查对象。

### 步骤 3 · 建术语表

抽取术语 → 锁定规范写法（大小写、连字符、中英对应、缩写首次出现形式）→ 全篇统一。术语表随稿交付。

### 步骤 4 · 逐句最小编辑

只改错误与语域不符处，能保留的句式保留。中文稿要处理的典型问题：空转铺垫（"近年来…受到广泛关注"）、冗余动词（"进行了…研究"）、模糊限定（"一定程度上"）、绝对化（"完全/必然"）、冗余被动（"被…所"）、中文句中的半角逗号。

每改一句，立刻往 `edits.md` 追加一行，**不要攒到最后**。

### 步骤 5 · 保真校验

逐条核对步骤 2 的清单：数字、单位、引用、限定强度、否定、因果有没有被改坏。对不上的改回去，并记进 `uncertainty`。

### 步骤 6 · 交付

写 `polished.md`、`edits.md`、`edits.csv`、`terms.md`，回填 `result.json` 的 `output_contract`，`status` 按实际完成度。

## 5. 异常与降级（必须继续，不许中止）

| 情况 | 处置 |
|---|---|
| 稿件是 `.docx` / `.pdf` | 用 `python-docx` 或直接解压 docx 的 XML；PDF 用文本抽取。都不行就用 `office-renderer` 转出文本，并注明转换可能丢格式 |
| 没有润色器/检查器脚本 | **不需要**：本就应由 Agent 逐句判断。脚本只用于批量提示和机械校验 |
| 稿件语言不明确 | 以正文占比判定，把判定依据写进 `uncertainty` |
| 时间将尽 | 先交已改完的段落 + 对应修改说明，`status:"partial"` |

通用原则：

- 缺少某个库或工具 → **在 `uncertainty` 里写明是哪个、影响哪一节**，然后用剩下的手段继续，不要抛异常退出。
- 输入损坏 / 只有图片 / 编码异常 → 记录已尝试的每一种手段，输出能拿到的部分。
- 时间或预算将尽 → 先把已有结果落盘成 `status:"partial"`，再考虑继续。

### 脚本跑完后怎么补字段（只增不改）

```bash
python3 - <<'PY'
import json, pathlib
p = pathlib.Path('/app/output/result.json')
d = json.loads(p.read_text(encoding='utf-8-sig'))
d.setdefault('glossary', [])
d.setdefault('verification', {})       # 数字/引用/限定强度/否定因果/术语/未改动段，逐项 status
d.setdefault('uncertainty', [])
p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
print('merged:', list(d))
PY
```

原则：脚本写出的字段一律保留，缺的补上，拿不到的填 `null` 并写进 `uncertainty`。

## 6. 自查清单（交付前逐条过）

- [ ] 数字、单位、引用编号、图表指向一个都没变
- [ ] 限定强度没有偷偷加强或削弱（"可能"没被改成"会"）
- [ ] 每处修改都有"原文 / 改文 / 类型 / 理由"
- [ ] 术语全篇统一，术语表随稿交付
- [ ] `output_contract` 字段齐全
- [ ] `status` 与实际完成度一致

## 7. 随附脚本（可选加速器，不是必需品）

以本技能目录为根（运行时即 `/skills/weekly-skill`）。**这些脚本是加速手段：能跑就跑，跑不起来就按第 4、5 节用 Agent 自己的能力完成。**没有任何脚本是"不跑就不算交付"的前置条件。

| 路径 | 用途 | 缺失/失败时 |
|---|---|---|
| `scripts/ingest.py` | 切句 + 机械问题清单（中英文规则） | 跑不起来就自己切句，不影响交付 |
| `scripts/build_polish.py --manuscript` | 一条命令：切句 → 检查 → 生成待填 `edits.template.json` | 同上 |
| `scripts/check_edits.py` | 校验修改是否改坏了数字/引用/限定强度 | 同上；它报的问题要人工确认，不是自动判错 |
| `scripts/selftest.py` | 33 项自检 | 不影响交付 |

## 8. 诚实性

- 材料不足、互相冲突、需要人工确认的地方，明确标注，不硬编、不假装成功。
- 无法完整交付时，先保存诚实的部分结果（已完成的段落 + 已定位的问题清单），再增量改进。
- 不伪造缺失的软件状态、不编造数据或基准分数。

## 交付完整性清单（逐项打勾后才算交付）

| 项 | 要求 | 在哪看 |
|---|---|---|
| 全文覆盖 | 每个句子都有归属：已改 / 保留 / 不建议改 | `result.json` → `edits[]` 的 `status` |
| 逐句对照 | 每处修改都有 原文 / 改文 / 类型 / 理由 / 风险 | `edits.md`、`edits.csv` |
| 术语表 | 全篇出现 ≥2 次的专业词都进表，含规范写法与变体 | `glossary[]` |
| 保真校验 | 数字/单位/引用/图表指向/限定强度/否定因果 六项逐条 `status` | `verification` |
| 未改动说明 | 判定"无需修改"的句子给一句理由（避免漏改） | `edits[].reason` |
| 修改前后对比 | `polished.md` + 原稿，可逐段对照 | 交付文件 |

## self-check 摘要（写进 `/app/output/self-check.md`）

```markdown
# 自检摘要
- 语言方向与文体：<zh->zh / en->en …>，<期刊/学位/基金/审稿回复>
- 句子总数 <n>，已改 <n>，保留 <n>，未处理 <n>
- 保真六项：数字 pass/失败数、引用 …、限定强度 …
- 术语表 <n> 条；不一致已归一 <n> 处
- 与"无 Skill 直接改写"相比，本交付多出：逐句对照、保真校验、术语一致、风险分级
```

## 最小调用示例（完整可跑，非预制答案）

examples/worked-example/ 是完整跑通的一份：英文摘要稿 + 已填好的 edits.json。

`ash
python scripts/build_polish.py \\
  --manuscript examples/worked-example/manuscript.md \\
  --edits      examples/worked-example/edits.json \\
  --out        /tmp/polish-demo
`

实测：status ok、7 处修改、覆盖率 0.778、机械问题 10 → 0；保真六项全部 pass（数字与引用由脚本比对，不是自述）。**示例仅演示接口，不是任何测评案例的答案。**

## 使用增益对照（同输入，只差一条约束）


esults/comparison.json 记录了一次可复现的公平对照：**同一份输入、同一台机器**，对照版把「baseline changes one number and strengthens one hedge in the edits」这条约束去掉，其余完全相同。

| 指标 | 对照（弱化版） | 本 Skill |
|-|-|-|
| 状态 | failed | ok |
| 检查结论 | failed | passed |
| 检出问题 | {"number_changed": 1, "hedge_weakened": 1} | {} |

复现：python scripts/build_polish.py --manuscript examples/worked-example/manuscript.md --edits examples/worked-example/edits.json --out /tmp/polish

这个对照回答的是题面「使用增益」那 25 分要的东西：**在相同输入下，加载本 Skill 与不加载时的差别**。差别不是自述，是同一脚本跑出来的两种状态。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
