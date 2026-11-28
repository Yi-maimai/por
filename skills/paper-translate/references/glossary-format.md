# 术语表格式与维护

术语表是本 Skill 唯一的"译名权威"。它是一个 UTF-8 CSV，每行一条，**由人（或 Agent）填写 `term_zh` 之后**才真正起到约束作用。

## 列

| 列 | 必填 | 含义 |
|-|-|-|
| `term_en` | 是 | 原文术语，大小写不敏感匹配，容忍复数 `s` |
| `term_zh` | 是* | 锁定译名。空着等于该条不参与检查 |
| `category` | 否 | `acronym` / `phrase` / `unit` / `name` |
| `do_not_translate` | 否 | `yes` 表示保留原文（模型名、数据集名、单位、物种名） |
| `note` | 否 | 取义说明，例如"这里指网络本体，不是学习方法" |

\* `do_not_translate=yes` 时 `term_zh` 可空。

```csv
term_en,term_zh,category,do_not_translate,note
residual learning,残差学习,phrase,,核心方法名
residual network,残差网络,phrase,,指网络本体，与上一条区分
VGG,,acronym,yes,模型名保留原文
ImageNet,,acronym,yes,数据集名保留原文
```

## 匹配规则

- 大小写不敏感，词边界匹配，允许词尾多一个 `s`（`network` 命中 `networks`）。
- **不做**词形还原：`optimize` 不会命中 `optimization`。需要覆盖时把两种形式都写进去。
- 匹配在"段原文"上进行，命中后要求该段译文中出现 `term_zh`。

## 怎么生成

```bash
python scripts/glossary.py --segments work/segments.json
```

输出候选：缩写及其展开（`convolutional neural network (CNN)` → 同时给出 `CNN` 与展开式）、重复出现的首字母大写短语、词频 ≥2 的候选。生成后**必须人工过一遍**：

1. 删掉不是术语的候选（"This paper" 之类）；
2. 填 `term_zh`；
3. 模型名/数据集名/单位标 `do_not_translate=yes`；
4. 同形不同义（如 `cell` 在电池里是"电池单元"、在表格里是"单元格"）拆成两条更精确的条目，或加 `note` 说明取舍。

## 维护

- 术语表**随提交一起给出**，别人用同一份表就能复现同一译名。
- 多篇文献共用时，把通用术语放在 `glossary-common.csv`，篇目特有的放 `glossary-<name>.csv`，用 `--merge` 合并：
  ```bash
  python scripts/glossary.py --segments work/segments.json \
      --merge glossary-common.csv --out work/glossary.csv
  ```
- 改术语表会改变检查结果：改完必须重跑 `render.py`，不能只改表不重跑。

## 常见冲突

| 冲突 | 处置 |
|-|-|
| 原文同一词在两处取义不同 | 拆成两条（用更长的上下文限定），或保留一条 + `note` 说明"按语境取义"，并在译文 `notes` 记录 |
| 术语表译名与领域惯例不一致 | 以术语表为准（它代表本项目口径）；若确需改，改表并重跑，不要只在某一段特例 |
| 缩写既有展开式又有缩写 | 两条都登记：展开式给中文译名，缩写标 `do_not_translate=yes`（缩写通常保留） |
