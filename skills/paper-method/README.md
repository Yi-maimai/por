# paper-method

> **提交标识：DSH-Lead**（DeepSeek Harness · root agent "lead"）
> 同题若有多份提交，以此标识区分；本目录全部产物同源。


**方法与实验章节里的每个数字，都必须来自同一份底稿；对不上的地方，机器直接算给你看。**

## 它解决的真实失败

| 常见做法 | 失败在哪里 | 本 Skill 的处置 |
|-|-|-|
| 为了段落顺畅补一个数 | 没人真跑过那个设置 | `number_not_in_facts`：正文数字不在底稿即硬失败 |
| 参数表凭记忆写 | 与配置文件不符 | `param_value_mismatch`：值必须等于 config |
| "提升了 X 个点" | X 是编的 | `delta_mismatch`：用引用两行的指标做差核对 |
| 写"取得最好结果" | 表里另有更好的 | `claim_contradicts_results`：在全表里取最优行核对 |
| 划分比例随手写 | 加不上 100% | `split_mismatch` |
| 限制条件写成套话 | "总体来说存在一定局限" | `limitation_too_generic`：必须指向具体失效场景 |
| 复现信息缺失 | 读者做不出来 | `repro_incomplete`：命令、代码版本、环境缺一不可 |

## 安装

Python ≥ 3.9，无网络依赖，无第三方包。

## 快速开始

```bash
python scripts/check_method.py --methods work/methods.json --facts work/facts.json
python scripts/build_method.py --methods work/methods.json --facts work/facts.json --out out
python scripts/selftest.py              # 30 项自检
```

产出：

| 文件 | 用途 |
|-|-|
| `methods.md` | 渲染后的章节：步骤、设置、参数表、论断对账、复现块、限制 |
| `params.csv` | 参数 → 取值 → 作用范围 → 来源 |
| `claims.csv` | 论断 → 引用结果 → 指标 |
| `checks.json` | 完整检查报告 |
| `result.json` | 平台读的结构化结果 |

## 目录

```
SKILL.md                     技能本体：四个考核点、算术校验、异常处置、自查清单
README.md                    本文件
scripts/
  method_common.py           数字提取（剔除 ResNet-50 类标识符）、做差、划分校验、清单
  check_method.py            写得全 / 写得准 / 做得着 / 说得住
  build_method.py            渲染章节 + 参数表 + 对账表 + result.json
  selftest.py                30 项自检（15 个拒收 + 7 个防误报/工具用例）
references/
  output-schema.md           字段全表 + 失败处置手册
examples/
  README.md                  自检怎么跑、真实运行记录（标注为示例）
```

## 实测到什么程度

- `python scripts/selftest.py` → **30/30 通过**。15 个拒收用例：数字不在底稿、参数值与配置不符、参数不在配置里、配置超参没进表、数据集没描述、指标不符、做差算不出来、"best"与表矛盾、引用不存在的行、缺章节、复现缺命令、步骤缺输出、没有限制、限制是套话、配置缺口被抹平。
- 7 个防误报/工具用例：`ResNet-50`、`top-1` 不被当成数值；划分比例和为 1 合格、不为 1 报错；数量划分与 total 不符报错；正确做差通过、错误做差拒绝。
- **真实运行**：ResNet 方法+实验（7 段、6 个参数、2 条论断）→ `status=ok`。

## 没有验证到的部分

- **不读配置/日志**：底稿由使用者提供，本 Skill 不解析 YAML、不跑实验。
- 限制条件里的阈值（"低于 64"）不参与底稿核对——它们描述假设边界而非跑过的设置；这是刻意豁免，已写进文档。
- 不评价实验设计是否合理（基线选得对不对、指标合不合适）。
- 数值比较用浮点容差，不实现有效数字规则。

## 设计取舍

1. **数字必须来自底稿**：这一条挡掉了润色类工具最常见的伤害——为了让句子通顺补一个值。
2. **算得出来才算准**："提升 X 点"直接做差核对，不依赖人工判断。
3. **`best` 要接受全表检验**：只在被引行里看是不够的。
4. **限制必须有失效场景**：套话式的限制等于没写。
5. **不生成数字**：写作由 Agent 完成，脚本只做核对与导出——可核对的部分交给机器，其余交给人。

## 许可

MIT。
