---
name: paper-intro
description: "撰写或改写论文引言与相关工作：背景有脉络、相关工作分组比较、研究空白有推导、贡献可映射到方法与图表、引用覆盖可核对。用于论文引言、相关工作章节、开题报告背景部分。不用于方法章节或翻译。"
---

## 1. 用途与触发条件

把材料写成**立得住、分得清、对得上**的引言与相关工作：背景有脉络，相关工作按主题**分组比较**，研究空白**由前文推导**，每条贡献都能映射到方法或图表。当任务涉及论文引言、相关工作章节时调用。

## 2. 运行环境与路径约定

| 路径 | 含义 |
|---|---|
| `/input/case.json` | 任务规格：`case_id`、`output_contract`、材料清单与约束 |
| `/input/task.md` | 任务描述与验收要求 |
| `/app/work` | 工作目录，中间产物放这里 |
| `/app/output` | 交付目录：`result.json` + 本技能的主产物 |

路径以实际挂载为准，不存在时回退到当前目录下同名目录。**先 `ls` 看清输入，再动手。**

**铁律：读实际文件，不凭标签臆断。** 不新增材料外事实，不依据错误的领域标签补造数据。

## 3. 交付物与 result.json 的三条铁律

本技能交付：`introduction.md`（引言成稿）、`related-work.md`（相关工作）、`claims.csv`（每句主张与引用）、`coverage.csv`（引用覆盖），以及 `result.json`

**铁律一：逐字段回填 `case.json` 的 `output_contract`。** 键名以契约为准，一个不多一个不少；拿不到就填 `null` 并在 `uncertainty` 里说明原因。

**铁律二：早落盘、增量补全。** 读完输入立刻写出骨架，之后每完成一步更新一次。任何时刻被打断，`/app/output` 里都要有能读的结果。

**铁律三：状态如实。** `status` 只能是 `ok` / `partial` / `failed`；`partial` 必须写清缺什么、为什么、可人工接管的位置。

## 4. 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

## 5. 标准流程

### 步骤 1 · 读材料，摸清可用文献池

读 `/input/task.md`、`/input/case.json` 与材料：稿件内容（或 `intro.json`）与**候选文献池**（`pool.json`）。
文献池里每条通常有题名/摘要/结论，**只依据池内文献写相关工作，不要凭空引**。

### 步骤 2 · 分组（Agent 做）

把池内文献按主题分组，每组必须写两样东西：

- `shared`：这组解决的共同问题是什么；
- `differs`：组内差异、或与目标工作的差异。

**只罗列不比较会被判"分不清"。**

### 步骤 3 · 推导空白（Agent 做）

从分组差异推出研究空白：空白必须能指回某一组（`derived_from`），不能凭空宣告。

### 步骤 4 · 写四段（Agent 做）

Background → Gap → Approach → Contributions。每段都要有 `sources`（引用的文献 key）；空数组等于"无据综述"。

每条贡献写 `maps_to`：必须指向方法 / 图 / 表 / 小节之一。

### 步骤 5 · 算覆盖度并交付

统计 `cited / pool / ratio / uncited`，跑：

```bash
python scripts/build_intro.py --intro <材料> --pool <pool.json> --out /app/output
```

回填 `output_contract`，写 `self-check.md`（分组数、覆盖度、无据段落、未映射的贡献）。

## 6. 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "paper": {"title": "string"},
  "paragraphs": [{"title": "Background|Gap|Approach|Contributions", "text": "成稿段落",
                  "sources": ["ref1"]}],
  "groups": [{"theme": "string", "members": ["ref1"], "shared": "string", "differs": "string"}],
  "contributions": [{"text": "贡献", "maps_to": "method|fig:1|tab:2|sec:3", "evidence": "string"}],
  "coverage": {"cited": 0, "pool": 0, "ratio": 0.0, "uncited": ["ref9"]},
  "verification": {"see": "第 7 节"},
  "uncertainty": ["string"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `paragraphs[].sources` | 每段至少 1 条，空数组必须写进 `uncertainty` |
| `groups[].shared` / `[].differs` | 两者都要非空 |
| `contributions[].maps_to` | 必须指向方法/图表/小节，指不到就不许写这条贡献 |
| `coverage.ratio` | `cited / pool`，分母 0 时写 `null` |

## 7. 逐项核验表（写进 `verification`，每项带 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 引用有据 | 每段 `sources` 是否都在池内 | `pass` / `dangling` |
| 分组有比较 | 每组是否有 shared 与 differs | `pass` / `list_only` |
| 空白有推导 | Gap 段能否指回某个分组 | `pass` / `asserted` |
| 贡献可映射 | `maps_to` 是否指向真实对象 | `pass` / `unmapped` |
| 覆盖度 | 池内文献被引用比例 | 数值 + `uncited` |

## 8. 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 文献池为空 | `pool == 0` | 只写背景与贡献，标注"无文献池" | `partial` |
| 引用找不到 | 池中无该 key | 删掉或改指已有条目，记 `uncertainty` | `partial` |
| 材料无贡献信息 | 通读后无新增点 | 如实写"材料未给出明确贡献" | `partial` |
| 语言非中英 | 字符占比判定 | 按材料语言成稿并说明 | `ok` |

## 9. 自查清单（交付前逐条过）

- [ ] 每个分组都有 shared 与 differs
- [ ] Gap 能指回某个分组
- [ ] 每条贡献都有 `maps_to`
- [ ] 每段都有 sources，或已写明为何没有
- [ ] 覆盖度已统计，未引用文献列出
- [ ] `output_contract` 字段齐全

## 10. 随附脚本（可选加速器，不是必需品）

以本技能目录为根（运行时即 `/skills/weekly-skill`）。**能跑就跑，跑不起来按第 5 节自己做。**

| 路径 | 用途 | 缺失/失败时 |
|---|---|---|
| `scripts/build_intro.py` | 组稿 + 覆盖度 + 检查 | 自己按步骤 2–5 做 |
| `scripts/check_intro.py` | 分组/空白/贡献/覆盖四项校验 | 自己逐条对照第 7 节 |
| `scripts/selftest.py` | 29 项自检 | 不影响交付 |

## 11. 诚实性

- 材料不足、互相冲突、需人工确认处明确标注，不硬编、不假装成功。
- 无法完整交付时先保存诚实的部分结果，再增量改进。
- 不伪造缺失的软件状态、不编造数据或基准分数。

## 提交标识

- Agent：`DSH-Lead`（DeepSeek Harness，root agent "lead"）
- 本次提交的 Skill 目录：本包根目录
