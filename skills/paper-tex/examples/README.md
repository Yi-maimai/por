# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 33/33 checks passed
```

13 个拒收用例，**每条都验两件事**：问题被识别出来，并且报告里带位置（`file:line`）。

```
PASS  checker rejects: an unclosed brace
PASS    ...and reports a location for it
PASS  checker rejects: a mismatched environment
PASS  checker rejects: an odd number of $
PASS  checker rejects: a reference with no label
PASS  checker rejects: a citation with no bib entry
PASS  checker rejects: a duplicated label
PASS  checker rejects: a package that is never loaded
PASS  checker rejects: an unescaped ampersand in text
PASS  checker rejects: a percent that swallows a sentence
PASS  checker rejects: a missing figure file
PASS  checker rejects: a missing abstract
PASS  checker rejects: no build record
PASS  checker rejects: too few compile rounds
```

防误报用例（这些更难得）：

```
PASS  a comment containing a brace does not count
PASS  a verbatim body does not count
PASS  ampersands inside tabular are not text errors
PASS  escaped percent is not a swallowed comment
PASS  a project with one used label reports nothing about labels
```

## 2. 真实运行记录（**示例**）

ResNet 结构化内容 → 4 个 `.tex` + `refs.bib` + `build.json`：

```bash
python scripts/build_tex.py --paper paper.json --out out
```

```json
{"status": "ok", "files": 4, "issues": {}, "compile_verified": false}
```

`report.md` 头两行（**示例**）：

```markdown
> 文件 4 · bib 条目 3 · 检查 **ok**

编译：**未验证** —— no TeX engine on this machine: the source was checked statically; compilation was NOT verified
```

## 3. 检查器抓到的一个真 bug（**示例**）

第一版示例正文写了：

```latex
The ensemble reaches 3.57% top-5 error, computed with the loss in Eq.~\eqref{eq:loss}.
```

`%` 之后全被注释掉。**编译不会报错**，只是这句话只剩 `3.57`。检查器的表现是：

```
comment_swallows_text  sections/03-experiments.tex:3
  unescaped '%' after '3.57' comments out 78 characters: escape it as \%
unused_label           sections/03-experiments.tex:3   eq:loss
```

第二行是连累出来的症状：`\eqref` 被注释掉，于是 `eq:loss` 变成"未使用"。**顺着 `unused_label` 能找回真正的原因**——这正是"报错要报到根因"的价值。

修法是把正文改成 `3.57\%`，然后这一类检查留在了工具里。

## 4. 检查器自己的三处缺陷（同样修了）

| 现象 | 根因 | 修法 |
|-|-|-|
| verbatim 里的 `{ }` 被算成括号错误 | 括号计数用的是"只去注释"的行，没用"屏蔽 verbatim"后的代码 | 括号/数学检查改读 `masked_lines` |
| `$a + b$` 里的 `&` 被当文本错误 | 只识别 `\begin{equation}` 这类环境，不认行内 `$...$` | 加行内数学与 `\[...\]` 区间判断 |
| 同一文件里重复的 `\label` 查不出 | 用 dict 收集 label，重复键被静默覆盖 | 改成按 `(key, line)` 列表收集 |

## 5. 换成自己的稿子

1. 有 `paper.json` 就 `build_tex.py` 直接生成；没有就用 `check_tex.py --root <目录>`；
2. 先修 `comment_swallows_text` 与 `undefined_*`——这两类会直接导致内容或编号错误；
3. 再修 `missing_package`（否则报错指向无关行）；
4. 补 `build.json`，轮次 ≥2；
5. 有 TeX 的机器上跑一次 `--compile force`，把 `compile.verified` 记进报告；
6. **占位图必须替换**，`build.json.note` 里已经写明。
