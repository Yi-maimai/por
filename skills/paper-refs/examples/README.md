# 示例（示意，不是正式案例结果）

## 1. 自检

```bash
python scripts/selftest.py
# 30/30 checks passed
```

**11 项"必须拒收"**：

```
PASS  checker rejects: a gap in the numbering
PASS  checker rejects: a cited number with no entry
PASS  checker rejects: an entry that is never cited
PASS  checker rejects: a duplicate by DOI
PASS  checker rejects: a preprint of a published paper
PASS  checker rejects: a citation inside a heading
PASS  checker rejects: mixed citation styles
PASS  checker rejects: an article without a venue
PASS  checker rejects: an impossible DOI
PASS  checker rejects: an implausible year
PASS  checker rejects: a claim the reference does not support
```

**2 项"不能误报"**（同样重要）：

```
PASS  a range citation is not a number gap
PASS  two works by one author in one year are not merged
```

## 2. 真实运行记录（**示例**）

### 有问题的稿件

```bash
python scripts/extract_refs.py --input manuscript.md --out work
python scripts/build_refs.py --refs work/refs.json --out out --style vancouver
```

```json
{"status": "failed", "entries": 5, "citations": 5, "merges": 1,
 "issues": {"duplicate_entry": 1, "citation_only_at_paragraph_end": 1, "weak_topical_match": 3}}
```

检查器报出：

| 问题 | 具体 | 判断 |
|-|-|-|
| `duplicate_entry` | 条目 1 与 4 同 DOI `10.1109/CVPR.2016.90` | 正确：同一篇论文出现两次 |
| `citation_only_at_paragraph_end` | 第 2 段 4 句，只有末句挂了 `[5]` | 正确：典型"整段末尾敷衍" |
| `weak_topical_match` | "Their depth is central to accuracy [2-3]" vs 条目 2「Deep learning」重叠 0.0 | 正确：这句话与所引文献主题确实对不上 |

### 修好之后的稿件

```json
{"status": "ok", "entries": 3, "citations": 3, "merges": 0, "issues": {}}
```

渲染结果（**示例**）：

```
1. He K. Deep residual learning for image recognition. CVPR. 2016:770-778. doi:10.1109/CVPR.2016.90.
2. LeCun Y. Deep learning. Nature. 2015:436-444. doi:10.1038/nature14539.
3. Krizhevsky A. ImageNet classification with deep convolutional neural networks. NIPS. 2012.
```

## 3. 解析器迭代记录（**示例**）

第一版解析器在这份稿件上报废了两次，都是**真 bug**：

| 现象 | 原因 | 修法 |
|-|-|-|
| 5 条文献只提出 1 条 | 归一化把换行删了，整张文献表变成一行 | 改用保留换行的轻量归一化 |
| 标题是 `doi:10.1109/CVPR.2016.90`、DOI 是 `10.1109/CVPR` | DOI 正则在句点处截断；标题取"年份之后的第一段" | DOI 用 `10\.\d{4,9}/\S+` 再剥尾标点；标题改为**分段打分**（排除作者段、`In:` 段、年份段） |

改完后 5 条全部解析正确：题名、类型（`inproceedings`/`article`）、venue（`CVPR`/`Nature`/`NIPS`）、页码、DOI 都对。

## 4. 换成自己的稿件

1. `extract_refs.py` 先看 `summary`：引用数、条目数是否对得上；
2. `citation_map.csv` 逐行看：**这条引用是不是挂在了需要来源的那句话上**；
3. 重复条目看 `merges[].reason`，不确定的宁可不合并；
4. `missing_field` 缺什么就补什么，**不要编**；
5. `build_refs.py` 跑到 `passed`；
6. 换一种样式再渲染一次，确认格式转换没丢 DOI/卷期页。
