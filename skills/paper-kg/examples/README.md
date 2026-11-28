# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 30/30 checks passed
```

30 项里 **21 项是"必须拒收"的反向用例**——一个只会放行的检查器等于没有检查：

```
PASS  checker rejects: entity type outside the schema
PASS  checker rejects: entity not present in its segment
PASS  checker rejects: entity without evidence
PASS  checker rejects: entity pointing at an unknown segment
PASS  checker rejects: entity page mismatch
PASS  checker rejects: relation outside the schema
PASS  checker rejects: edge source unknown
PASS  checker rejects: edge target unknown
PASS  checker rejects: edge quote not verbatim
PASS  checker rejects: edge whose text does not mention the target
PASS  checker rejects: self loop
PASS  checker rejects: relation needing a condition without one
PASS  checker rejects: duplicate entity
PASS  checker rejects: alias collision between two entities
PASS  checker rejects: alias merged without a stated basis
PASS  checker rejects: too few queries
PASS  checker rejects: query pointing at an unknown edge
PASS  checker rejects: empty query without an explanation
PASS  checker rejects: orphan node without a reason
PASS  checker rejects: graphml with a dangling edge
PASS  checker rejects: graphml that is not xml
```

## 2. 真实运行记录（**示例**）

ResNet（12 页）→ 349 段 → 8 个实体、4 条关系、4 个查询：

```bash
python scripts/segment.py --input resnet.pdf --out work
# 写 work/kg-input.json
python scripts/build_kg.py --input work/kg-input.json --segments work/segments.json --out out
```

结果：

```json
{"status": "ok", "nodes": 8, "edges": 4, "queries": 4, "issues": {}, "unresolved": 0}
```

`paper-kg.md` 节选（**示例**）：

```markdown
> 节点 8 · 关系 4 · 查询 4 · 检查 **passed**

| id | 类型 | 规范名 | 别名 | 证据 |
|-|-|-|-|-|
| `e_83a564ab04` | method | residual nets | residual networks | `s0003`（第 1 页） |
| `e_4cbfe4bd9a` | method | residual learning | — | `s0003`（第 1 页） |
| `e_b08bf64eb2` | result | 3.57% error | 3.57% top-5 error | `s0012`（第 1 页） |

| 源 | 关系 | 目标 | 证据强度 | 原文 |
|-|-|-|-|-|
| residual nets | `uses` | residual learning | direct | We present a residual learning framework to ease the training of networks |
| residual nets | `achieves` | 3.57% error | direct | An ensemble of these residual nets achieves 3.57% error |
```

查询（**示例**）：

| 查询 | 结果 |
|-|-|
| q1 哪些方法用到了 residual learning？ | `residual nets — uses → residual learning` |
| q2 在 ImageNet 上报告了什么结果？ | `residual nets — achieves → 3.57% error` |
| q3 检测任务用了哪个基线？ | `our detection method — uses → Faster R-CNN` |
| q4 1000 层时是否仍优于 plain 网络？ | **无确定结果**：原文只给出 CIFAR-10 上 1000 层的分析，没有与 plain 网络的直接对比数值，故不建立边 |

## 3. 检查器抓到的三处问题（**示例**）

| 报出的问题 | 真相 | 改了什么 |
|-|-|-|
| `entity_not_in_text: degradation` | 我引的是"障碍是梯度消失"那段，那句话里没有 degradation | 改引到真正写 "a degradation problem has been exposed" 的段 |
| `entity_lowercase`（4 条） | **检查器的误报**：`residual learning`、`degradation` 这类方法名本来就是小写 | **改检查器**：删掉这条规则，换成"实体名过短"检查 |
| `orphan_nodes` | 有节点没连边也没写理由 | 补 `standalone_reason` |

前两处说明同一件事：**检查器也会错**。方法名小写不是问题，"实体不在原文"才是问题——前者改规则，后者改数据。

## 4. 换成自己的论文

1. `segment.py` 先看 `quality.verdict`，`unusable` 就别建；
2. 读原文，先只抽**能在正文里指出字面**的实体；
3. 连关系时，每条边先找到**同时提到两端**的那句话——找不到就不连；
4. 有别名就写 `merge_basis`，同缩写先拆开；
5. 写 3 个以上真问题，含一个"原文答不了"的，并写清原因；
6. `build_kg.py` 跑到 `passed`；
7. 抽两个节点、两条边回原文核对。
