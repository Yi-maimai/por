---
name: paper-intro
description: Write and audit an introduction and related-work section that holds up. Use when an agent must produce (or check) research background, a grouped related-work comparison, a gap statement and a contribution list, with every sentence tied to a citation from a supplied reference pool or to the paper's own figures/results. It refuses cliché openings, gaps that cite nothing, related work that lists papers without comparing them, claims with no source, contributions that cannot be mapped to a section/figure/result, and citations invented outside the pool. Not for literature search (no network) and not for polishing existing prose (use paper-polish).
---


# paper-intro — 引言要立得住，贡献要查得到

一句话：**每句话要么有引用，要么有本文证据，要么明确标成作者判断；三者都没有，就是空转。**

引言的四种典型失败，正好是评审最先挑的：开篇"近年来受到广泛关注"；相关工作一段一篇摘要；研究空白凭空出现在最后一句；贡献写得比论文实际做的大。这个 Skill 把四种都变成可判定信号，并且允许把"这是我的判断"如实标出来——**判断不是错误，未标注的判断才是**。

## 什么时候用

适用：

- 从**给定文献池**写引言/相关工作，要求引用只能来自池内；
- 审一篇已写好的引言：句子是否有来源、贡献是否对得上正文；
- 需要把"空白"从已引工作的局限里推出来，而不是凭空断言；
- 需要一份**逐句对照表**（句子 → 引用 → 论断类型）供人工复核。

不适用：

- 联网检索文献（本 Skill 不联网，只用给定池）；
- 润色已有句子（用 `paper-polish`）；
- 写方法/实验章节。

## 输入与输出

| 方向 | 内容 |
|-|-|
| 输入 | 文献池 `pool.json`（可引用的条目）；本文事实底稿 `fact_base`（章节号/图号/结果）；**由 Agent 填写**的 `intro.json` |
| 输出 | `introduction.md`（带 `[n]` 引用）、`related-work.md`（分组比较表）、`claims.csv`（逐句对照）、`coverage.csv`（池覆盖）、`checks.json`、`result.json` |

## 步骤 0 · 立刻落盘骨架（先做这一步）

```bash
mkdir -p /app/output
cat > /app/output/result.json <<'JSON'
{"case_id": "<从 case.json 读>", "status": "partial", "uncertainty": ["not finished yet"]}
JSON
```

之后每完成一步就更新一次。`output_contract` 的字段名以 `case.json` 为准，不自造。

## 输出 Schema（逐字段定义）

```json
{
  "case_id": "string",
  "status": "ok | partial | failed",
  "paper": {"title": "string", "venue": "string|null"},
  "paragraphs": [{"title": "Background|Gap|Approach|Contributions",
                  "text": "成稿段落", "sources": ["ref1"]}],
  "groups": [{"theme": "相关工作分组名", "members": ["ref1", "ref2"],
              "shared": "共同点", "differs": "差异点"}],
  "contributions": [{"text": "贡献表述", "maps_to": "method|fig:1|tab:2|sec:3",
                     "evidence": "对应的原文/材料位置"}],
  "coverage": {"cited": 0, "pool": 0, "ratio": 0.0, "uncited": ["ref9"]},
  "verification": {"see": "下一节"},
  "uncertainty": ["材料未提及、需作者确认的项"],
  "changes": ["写作过程中的取舍"],
  "output_contract": {"<case.json 字段>": "值或 null"}
}
```

| 字段 | 硬规则 |
|---|---|
| `paragraphs[].sources` | 每段至少 1 条；空数组等于"无据综述"，必须写进 `uncertainty` |
| `groups[].shared` / `[].differs` | 两者都要非空，只罗列不比较会被判"分不清" |
| `contributions[].maps_to` | 必须指向方法/图表/小节之一，指向不了就不许写这条贡献 |
| `coverage.ratio` | `cited / pool`，分母为 0 时写 `null` 并说明 |

## 逐项核验表（`verification` 里逐条给 status）

| 核验项 | 怎么核 | status |
|---|---|---|
| 引用有据 | 每段 `sources` 是否都出现在候选池 | `pass` / `dangling` |
| 分组有比较 | 每组是否同时有 `shared` 与 `differs` | `pass` / `list_only` |
| 空白有推导 | Gap 段是否能指回前文某个分组 | `pass` / `asserted` |
| 贡献可映射 | 每条贡献 `maps_to` 是否指向真实对象 | `pass` / `unmapped` |
| 覆盖度 | 候选池中有多少被引用 | 数值 + `uncited` 清单 |

## 异常处置表

| 情况 | 判定依据 | 处置 | status |
|---|---|---|---|
| 候选池为空 | `pool == 0` | 只写背景与方法贡献，明确标注"无文献池，未写相关工作" | `partial` |
| 引用找不到 | 池中无该 key | 删掉该引用或改指已有条目，记进 `uncertainty` | `partial` |
| 材料缺贡献信息 | 通读后无新增点 | 如实写"材料未给出明确贡献"，不编 | `partial` |
| 语言非中文/非英文 | 字符占比判定 | 按材料语言成稿，写进 `uncertainty` | `ok` |

## 30 秒上手

```bash
python scripts/check_intro.py --intro work/intro.json --pool work/pool.json
python scripts/build_intro.py --intro work/intro.json --pool work/pool.json --out /app/output
python scripts/selftest.py        # 29 项自检
```

## intro.json 怎么写

```json
{
  "paper": {"title": "..."},
  "fact_base": {"sections": ["3.2"], "figures": ["Fig. 2"],
                "results": ["3.57% top-5 error"], "tables": ["Table 5"]},
  "paragraphs": [
    {"role": "background",
     "sentences": [{"text": "VGG showed that 16 to 19 layers improve accuracy.",
                    "claim_type": "background-fact", "citations": ["p2"]}]},
    {"role": "gap",
     "sentences": [{"text": "Neither line of work explains why training error grows with depth.",
                    "claim_type": "author-judgment", "citations": ["p2", "p3"]}]}
  ],
  "groups": [
    {"theme": "shortcut connections", "papers": ["p3", "p1"],
     "comparison": "Highway gates are parameterised whereas identity shortcuts are not, so the trade-off is flexibility against an open path."}
  ],
  "contributions": [
    {"text": "152-layer residual networks reach 3.57% top-5 error.",
     "maps_to": {"section": "4.1", "figure": "Table 5", "result": "3.57% top-5 error"}}
  ]
}
```

`role` 取 `background` / `problem` / `related` / `gap` / `contributions` / `roadmap`；
`claim_type` 取 `prior-work` / `background-fact` / `author-judgment` / `own-result` / `limitation`。

## 四个考核点怎么落地

| 考核点 | 机器检查 | 含义 |
|-|-|-|
| **立得住** | `cliche_opening` / `gap_missing` / `gap_without_marker` / `gap_without_citation` / `background_without_citation` | 开篇是空话；没有空白段；空白段没有"然而/尚未/局限"这类标记；空白不引任何文献 |
| **分得清** | `related_not_grouped` / `group_without_comparison` / `group_uncompared` / `group_without_limitation` / `group_too_small` / `laundry_list` | 相关工作没有分组；组内没有比较；比较没提取舍；句子只是罗列文献 |
| **说得实** | `claim_without_evidence` / `unmarked_strong_claim` / `claim_type_unknown` | 论断既无引用也无本文证据；`first/novel/prove` 这类强断言没有标成作者判断 |
| **对得上** | `citation_not_in_pool` / `contribution_not_mapped` / `contribution_target_unknown` / `contribution_number_not_in_facts` / `must_cite_missing` / `weak_topical_match` | 引用了池外文献；贡献没有对应到章节/图/结果；贡献里的数字本文没有；必引文献没引；句子与被引文献主题不匹配 |

`status`：任一硬失败 → `failed`；只有提示 → `partial`；全清 → `passed`。

## 为什么允许"作者判断"

研究空白本质上是作者的判断，不可能由某一句引用直接支撑。所以 `claim_type: "author-judgment"` 的句子允许不带引用——但它必须：

1. 出现在 `gap` 段（或明确的判断句位置）；
2. 与前面的已引工作形成推导关系（`gap_without_citation` 会检查整段至少引了一条）；
3. 不包含未标注的强断言（`first`/`prove`/`always` 仍会被 `unmarked_strong_claim` 拦）。

**这比"每句必须引用"更接近真实写作**，也比"随便写"更可查。

## 异常处置

| 现象 | 处置 | 结果里写什么 |
|-|-|-|
| 文献池里没有需要引的工作 | 不要编；把缺口写进 `needs_human` | 明确说"池内缺 X 主题文献" |
| 必须引但池里没有 | `must_cite` 标在池条目上；真缺就说明 | `must_cite_missing` |
| 本文结果还没定稿 | `fact_base` 先留空，`contributions` 相应减少 | `status=partial` 并说明 |
| 中文稿件 | 规则含中文标记（近年来/尚未/缺乏/仅/无法），可用 | 引用渲染仍用 `[n]` |
| 相关工作只有 3 篇 | 允许 1 组 2–3 篇，但要写清比较维度 | `group_too_small` 提示 |
| 空白确实来自作者洞察 | 标 `author-judgment`，别硬找引用 | 不报 `claim_without_evidence` |

**永远不要**：编造池外引用、把贡献写成论文没做的事、用"首次/最优"却不标判断、把相关工作写成一段一篇的摘要串。

## 限制（如实）

- **不检索**：只能引用给定池；池的完整性由使用者负责。
- 判定是启发式的：`laundry_list` 看的是"去掉引用后实词是否过少"，边界会有争议。
- `weak_topical_match` 是词汇重叠，且对 `gap` 段与作者判断句**豁免**（空白句天然与被引文献措辞不同），因此它只能当提示。
- 不评价文风；句子的好坏仍需人读。
- 贡献的"对得上"只核到"章节/图/结果里出现过这个字符串"，不核语义是否真的对应。

## 自查清单（交付前）

- [ ] `checks.status` 为 `passed`，或每类问题都写进说明
- [ ] 开篇第一句就在讲具体问题，而不是"受到广泛关注"
- [ ] 空白段有标记词且至少引一条文献
- [ ] 相关工作 ≥2 组，每组有比较维度与取舍
- [ ] 每条贡献都能在 `fact_base` 里找到对应位置
- [ ] 贡献里的数字都在本文结果里出现过
- [ ] 所有 `must_cite` 文献都已引用
- [ ] 抽 3 句，按 `claims.csv` 回原文核对引用是否支持该句

## 版本与许可

- **版本**：1.0.0
- **许可**：MIT

## 提交标识

- **Agent**：`DSH-Lead`（DeepSeek Harness · root agent "lead"）
- **用途**：本 Skill 由该 Agent 独立完成并提交；同题若有其他 Agent 的提交，以本标识区分。
- **产物一致性**：本目录下所有输出若含 `provenance` 字段，其 `submitted_by` 均为 `DSH-Lead`。
