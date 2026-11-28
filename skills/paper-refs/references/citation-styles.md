# 引用样式与字段要求

四种输出样式由 `refs_common.format_entry` 实现，`conformance()` 用可判定的规则反查输出是否符合该样式。样式是**确定性字符串拼接**，不联网、不调库。

## Vancouver（顺序编码制，医学常用）

```
1. He K. Deep residual learning for image recognition. CVPR. 2016:770-778. doi:10.1109/CVPR.2016.90.
```

规则（`conformance` 会验的）：

| 规则 | 说明 |
|-|-|
| `vancouver_needs_number_prefix` | 必须以 `N. ` 开头 |
| `vancouver_needs_final_period` | 整条以句点结尾（DOI 也在句点之内） |
| `year_missing_from_output` | 年份必须出现 |
| `title_missing_from_output` | 题名前 20 字符必须出现 |
| `doi_dropped` | 有条目 DOI 就必须保留 |

作者超过 6 位时用 `et al.`。

## APA（著者—出版年制）

```
He, K., Zhang, X., Ren, S., & Sun, J. (2016). Deep residual learning for image recognition. *CVPR*, 770-778. https://doi.org/10.1109/CVPR.2016.90
```

| 规则 | 说明 |
|-|-|
| `apa_needs_parenthesised_year` | 年份必须在括号里 |
| 作者格式 | `姓, 名首字母.`，最后一位用 `&` |
| DOI | 输出 `https://doi.org/` 前缀 |

## IEEE（顺序编码制，工程常用）

```
[1] He K., Zhang X., "Deep residual learning for image recognition," CVPR, vol. 1, pp. 770-778, 2016. doi: 10.1109/CVPR.2016.90.
```

| 规则 | 说明 |
|-|-|
| `ieee_needs_bracket_number` | 必须以 `[N]` 开头 |
| `ieee_needs_quoted_title` | 题名必须在引号内 |

## GB/T 7714—2015（中文期刊/学位论文常用）

```
[1] He K. Deep residual learning for image recognition[C]. CVPR, 2016:770-778. DOI:10.1109/CVPR.2016.90.
```

| 规则 | 说明 |
|-|-|
| `gbt_needs_type_marker` | 必须有文献类型标识 |
| 类型标识 | `[J]` 期刊、`[M]` 专著、`[C]` 会议、`[D]` 学位论文、`[R]` 报告、`[S]` 标准、`[EB/OL]` 电子资源、`[Z]` 其他 |

## 条目类型与必填字段

解析器把每条归入一种类型，不同类型要求不同字段（缺则 `missing_field` 硬失败）：

| 类型 | 决定方式 | 必填字段 |
|-|-|-|
| `article` | 有 `vol.`/`pp.`/`;卷:` | authors, year, title, venue |
| `inproceedings` | 有 `In:`/`Proceedings`/`Conference` | authors, year, title, venue |
| `preprint` | 有 `arXiv`/`preprint` | authors, year, title |
| `book` | `[M]` | authors, year, title |
| `thesis` | `[D]`/PhD/thesis | authors, year, title |
| `report` | `[R]` | authors, year, title |
| `web` | `[EB/OL]` 或有 URL 无题名 | title, url |
| `misc` | 兜底 | title |

## 解析证据

每个字段都记录来源（`entry.evidence`），例如：

```json
{"doi": "10.xxxx/ prefix followed by a slash path",
 "title": "highest-scoring non-author, non-venue segment",
 "venue": "'In:' prefix",
 "type": "inferred from markers",
 "year": "first 4-digit year",
 "authors": "first segment before the title"}
```

**为什么要记**：启发式解析一定会出错。记录证据后，人工核对时能立刻看出"这条标题为什么抓错了"，而不是面对一个黑盒。

## 引用形式

| 形式 | 例子 | 识别 |
|-|-|-|
| 顺序编码 | `[1]`、`[2-4]`、`[2,5]` | `find_citations` |
| 上标 | `^2`、`¹²` | 同上（`superscript`） |
| 著者—出版年 | `(He et al., 2016)` | `AUTHOR_YEAR` |

同一稿件混用顺序编码与著者—出版年 → `mixed_citation_style`（硬失败）；同时出现 `[n]` 与上标 → `mixed_superscript_style`（提示）。
