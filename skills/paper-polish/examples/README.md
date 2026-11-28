# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 33/33 checks passed
```

33 项里 **19 项是"必须拒收"的反向用例**，因为润色的失败模式几乎都是"看起来很顺、其实改了意思"：

```
PASS  checker rejects: original not quoted verbatim
PASS  checker rejects: a number changed
PASS  checker rejects: a citation dropped
PASS  checker rejects: a cross-reference changed
PASS  checker rejects: the hedge disappeared
PASS  checker rejects: the claim was strengthened
PASS  checker rejects: negation lost
PASS  checker rejects: a new undefined acronym
PASS  checker rejects: a new lint problem introduced
PASS  checker rejects: nothing was actually fixed
PASS  checker rejects: gratuitous rewrite of a clean sentence
PASS  checker rejects: register lowered
PASS  checker rejects: edit type outside the vocabulary
PASS  checker rejects: reason too short
PASS  checker rejects: reason is a generic label
PASS  checker rejects: duplicate edit for one unit
PASS  checker rejects: edit for an unknown unit
PASS  checker rejects: register not declared
PASS  checker rejects: a length blow-up
```

另有 3 项是**"不能误报"**的正向用例，它们同样重要：

```
PASS  fixing 'et al' is not a citation change
PASS  deleting a stray space counts as a change
PASS  expanding a contraction is not a lost hedge
```

## 2. 真实运行记录（**示例**）

```bash
python scripts/ingest.py --input manuscript.md --out work
# 写 work/edits.json（7 条）
python scripts/build_polish.py --units work/units.json --edits work/edits.json --out out
```

```json
{"status": "ok", "edits": 7, "coverage": 0.778, "lint": "10 → 0", "issues": {}}
```

`edits.md` 节选（**示例**）：

```markdown
| 单元 | 类型 | 风险 | 原文 | 改后 | 理由 |
|-|-|-|-|-|-|
| `p002s001` | wordiness, nominalisation | low | In order to evaluate the performance of the proposed method, we conducted experiments on three benchmark datasets. | To evaluate how well the proposed method performs, we conducted experiments on three benchmark datasets. | 'In order to' carries no meaning that 'to' does not; 'the performance of' is a nominalisation of 'how well ... performs'. |
| `p002s002` | redundancy, grammar | low | It is important to note that the results show a a clear improvement over the baseline [12]. | The results show a clear improvement over the baseline [12]. | The lead-in asserts importance instead of showing it, and the article is duplicated ('a a'). |
| `p002s005` | register, collocation | medium | We think that this may indicate that the residual connections help the optimization. | This may indicate that the residual connections improve the optimization. | First-person opinion framing is not journal register; 'help the optimization' is not idiomatic collocation. |
```

数字 `84.2%`/`87.6%`、引用 `[12]`、限定词 `may`、否定 `not` 全部原样保留——检查器逐条比过。

## 3. 检查器抓到的三处问题（**示例**）

| 报出的问题 | 真相 | 改了什么 |
|-|-|-|
| `edit_changes_nothing`（`p001s003`） | 我把"删掉逗号前的空格"判成"没改" | **改检查器**：空白折叠而不是全删，删空格算真改动 |
| `hedge_weakened: can`（`p003s001`） | `can't → cannot` 被当成"can"这个限定词消失 | **改检查器**：`can` 在 `can't` 里是否定不是限定词 |
| `author_year_changed`（`(Zhang et al, 2019)` → `(Zhang et al., 2019)`） | 补一个句点被当成改了引用 | **改检查器**：作者-年份比较前先规范化 |

三条都是检查器的误报，不是改稿的错。**误报同样要修**——一个总在报警的检查器，最后会被人忽略。

## 4. 换成自己的稿件

1. `ingest.py` 先看 `stats.lint_by_kind`，知道这篇的主要毛病是什么；
2. 只改命中 lint 的句子；没问题的句子不动（`gratuitous_edit` 会拦）；
3. 每改一句，问自己：**限定强度变了吗？数字动了吗？引用还在吗？**
4. `build_polish.py` 跑到 `passed`；
5. 抽 3 条 edit 按 id 回原文核对；
6. 有拿不准的（比如原文本身可能写错了），写进 `needs_human`，不要替作者决定。
