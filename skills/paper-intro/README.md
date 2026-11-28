# paper-intro

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**引言立得住、相关工作分得清、空白说得实、贡献对得上——每句都有出处或明确标为判断。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| "近年来 X 受到广泛关注" | 空转铺垫，没有具体问题 | `cliche_opening`（中英文两套词表） |
| 相关工作一段一篇摘要 | 没有分组、没有比较，读者看不出取舍 | `related_not_grouped` / `group_without_comparison` / `laundry_list` |
| 空白凭空出现在最后一句 | 没有从已引工作推出 | `gap_without_marker` / `gap_without_citation` |
| 贡献写得比论文大 | 对不上图表与实验 | `contribution_target_unknown` / `contribution_number_not_in_facts` |
| 引用靠记忆编 | 池里根本没有这篇 | `citation_not_in_pool` |

## 安装

Python ≥ 3.9，无网络依赖，无第三方包。

## 快速开始

```bash
python scripts/check_intro.py  --intro work/intro.json --pool work/pool.json
python scripts/build_intro.py  --intro work/intro.json --pool work/pool.json --out out
python scripts/selftest.py              # 29 项自检
```

产出：

| 文件 | 用途 |
|-|-|
| `introduction.md` | 渲染后的引言，引用按文献池顺序编号 |
| `related-work.md` | 分组比较表（主题 / 代表工作 / 比较维度与取舍） |
| `claims.csv` | 逐句：角色、论断类型、引用键、渲染编号、本文证据 |
| `coverage.csv` | 池内每条文献：是否被引、在哪类段落被引 |
| `checks.json` | 完整检查报告（硬失败 + 提示） |
| `result.json` | 平台读的结构化结果 |

## 目录

```
SKILL.md                     技能本体：四个考核点、为什么允许作者判断、异常处置
README.md                    本文件
scripts/
  intro_common.py            空话/空白/局限/比较/强断言 词表；文献池加载；引用渲染
  check_intro.py             立得住 / 分得清 / 说得实 / 对得上
  build_intro.py             渲染引言与分组表，导出逐句对照与覆盖表
  selftest.py                29 项自检（15 个拒收 + 4 个防误报）
references/
  output-schema.md           字段全表 + 失败处置手册
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **29/29 通过**。15 个拒收用例：空话开篇、空白段无标记、空白不引文献、没有空白段、相关工作不分主、一组只有一篇、组内无比较、组内引用池外文献、论断无证据、强断言未标注、引用编造、贡献无映射、贡献指向不存在的位置、贡献数字本文没有、必引文献漏引、没有贡献段。
- 4 个防误报用例：VGG 这类**缩写**能匹配到全称记录、`gap` 段豁免词汇重叠检查、引用按池顺序渲染、覆盖表标出必引项。
- **真实运行**：ResNet 引言（5 段、2 个主题分组、3 条贡献）→ `status=ok`、coverage 1.0。

## 没有验证到的部分

- **不联网检索**：只能引用给定池；池缺什么，Skill 只能说"缺"，不能补。
- `laundry_list`、`weak_topical_match` 都是启发式，边界会有争议；后者对空白段与作者判断句豁免，因此只能当提示。
- 贡献的"对得上"只核字符串是否出现在 `fact_base` 里，不核语义是否真的对应。
- 不评价文风与流畅度。

## 设计取舍

1. **允许"作者判断"**：研究空白不可能由某一句引用直接支撑。硬要求每句都引用，只会逼出假引用。
2. **引用只能在池内**：这是"不编文献"唯一的机器保证。
3. **比较要有维度**：`group_without_comparison` 是硬失败——按时间罗列是引言最常见的糊弄方式。
4. **贡献必须映射到事实**：`maps_to` 里写 `Fig. 2` 就要能在 `fact_base` 找到 `Fig. 2`。
5. **不写正文**：正文由 Agent 写，脚本只做判定与导出——判定可以复核，写作不能替代。

## 许可

MIT。
