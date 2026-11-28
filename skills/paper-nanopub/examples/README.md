# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 22/22 checks passed
```

22 项里 **12 项是"必须拒收"的反向用例**——一个只会放行的检查器等于没有检查：

```
PASS  checker rejects: quote not verbatim
PASS  checker rejects: evidence on the wrong page
PASS  checker rejects: subject not covered by evidence
PASS  checker rejects: object not covered by evidence
PASS  checker rejects: compound claim
PASS  checker rejects: claim with two sentences
PASS  checker rejects: empirical claim without conditions
PASS  checker rejects: predicate outside the vocabulary
PASS  checker rejects: claim type outside the list
PASS  checker rejects: garbage is not trig
PASS  checker rejects: a missing publication-info graph
PASS  checker rejects: a head without the pubinfo link
PASS  checker rejects: pubinfo without createdBy
PASS  builder rejects: duplicate assertion
```

另有正向用例：合法断言集必须通过、nanopub id 必须确定、TriG 必须能往返解析。

## 2. 真实运行记录（**示例**）

ResNet（12 页）→ 349 段 → 7 条断言：

```bash
python scripts/segment.py  --input resnet.pdf --out work
# 写 work/claims.json（7 条）
python scripts/build_nanopubs.py --claims work/claims.json --segments work/segments.json --out out
```

结果：

```json
{"status": "ok", "nanopubs": 7, "claims": 7, "issues": {}}
```

`nanopubs.md` 节选（**示例**）：

```markdown
| 编号 | 断言（主语 — 谓词 — 宾语） | 条件 | 证据 |
|-|-|-|-|
| c001 | residual nets — `achieves` — a depth of up to 152 layers | 在 ImageNet 分类任务上，残差结构而非 plain 结构 | `s0003`（第 1 页） |
| c002 | ensemble — `achieves` — 3.57% top-5 error | 两个 152 层残差网络的集成 | `s0165`（第 7 页） |
| c007 | our detection method — `uses` — Faster R-CNN | 附录 A 的检测基线 | `s0277`（第 10 页） |
```

`nanopubs.trig` 里每条断言是一个四图结构，`prov:wasQuotedFrom` 指向的论文节点带标题/作者/年份，链条完整。

## 3. 检查器抓到的三处问题（**示例**）

| 报出的问题 | 真相 | 改了什么 |
|-|-|-|
| `evidence_does_not_cover_object: object localization` | 原文是 "classify and localize the objects"，我写的是概括 | 改成原文里出现的 `localize the objects` |
| `claim_compound`（object 含 "and"） | "classify and localize" 是两件事 | 断言只保留定位 |
| `claim_multiple_sentences`（`3.57%`） | 检查器把小数点当成句号 | **改检查器**：ASCII 句点只在后接空格或结尾时才算句子结束 |

前两处是断言的错，第三处是检查器的错。**两种都要修**——只改一边就会把"看起来通过"当成"真的对"。

## 4. 换成自己的论文

1. `segment.py` 先看 `quality.verdict`，`unusable` 就别拆；
2. 读原文，把每个结论写成一行主谓宾，主宾用**原文的字面**；
3. 谓词从词表里选，选不出就说明还没拆干净；
4. 每条断言挂一段逐字引文；
5. `build_nanopubs.py` 跑到 `passed`；
6. 有把握不准的，写进 `open_questions` 或留空并说明——**不要编**。
