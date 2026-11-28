# 修改类型词表

每一处修改必须声明类型，类型来自这张封闭表。词表外的值在构建阶段直接拒绝——"润色"不是类型。

| 类型 | 中文 | 何时用 | 例子 |
|-|-|-|-|
| `grammar` | 语法 | 硬错误：冠词、单复数、主谓一致 | `a a clear` → `a clear` |
| `syntax` | 句法 | 结构错误：悬垂修饰、残句 | `Having trained the model, the results...` → 补主语 |
| `punctuation` | 标点 | 空格、逗号、破折号、引号 | `87.6% ,` → `87.6%,` |
| `collocation` | 搭配 | 动宾/形名搭配不地道 | `help the optimization` → `improve optimization` |
| `article` | 冠词 | a/an/the 的增删 | `the training time` → `training time` |
| `preposition` | 介词 | in/on/for 误用 | `experiments on` vs `experiments in` |
| `tense` | 时态 | 方法段过去时、结论段现在时 | `we show` → `we showed`（方法段） |
| `voice` | 语态 | 被动过度/主动过度 | `was observed by us` → `we observed` |
| `agreement` | 一致 | 主谓、代词指代 | `the results shows` → `shows` |
| `plural` | 单复数 | 可数名词 | `a lot of experiment` → `many experiments` |
| `dangling_modifier` | 悬垂修饰 | 分词短语主语错位 | 同上 |
| `long_sentence` | 长句切分 | 一句超过 ~40 词 | 拆成两句 |
| `redundancy` | 冗余 | 空转的引导句、重复表达 | `It is important to note that` 删除 |
| `nominalisation` | 名词化 | `the X of` 可还原为动词 | `evaluate the performance of` → `evaluate how well ... performs` |
| `wordiness` | 冗长 | `in order to`、`due to the fact that` | `in order to` → `to` |
| `register` | 语域 | 口语化、简称、人称 | `can't` → `cannot`；`very long` → `substantial` |
| `tone` | 语气 | 绝对化、宣传化 | `proves` → `indicates`（**仅当原文本就该弱化且不改变作者意图**） |
| `terminology` | 术语 | 同一概念统一写法 | `data set` → `dataset` |
| `abbreviation` | 缩写 | 首次出现形式、`et al.` | `et al` → `et al.` |
| `clarity` | 清晰度 | 指代不清、歧义 | 明确 `this` 指什么 |
| `cohesion` | 衔接 | 缺少逻辑连接、过度使用 | 补/删 `However` |
| `translationese` | 翻译腔 | 直译结构 | `carry out a research` → `conduct a study` |

## 使用原则

1. **一处修改可以有多类型**（`["redundancy", "grammar"]`），但每条类型都应该在理由里有一句对应说明。
2. **`tone` 慎用**：把 `proves` 改成 `indicates` 会弱化结论，这可能不是作者的意思。默认不改；确需改时 `risk` 标 `high` 并在理由里说明依据。
3. **不要用 `clarity` 兜底**：说不清哪里不清楚时，先别改。
4. **`terminology` 必须配合 `terminology` 声明**，否则无法检查全篇一致性。

## 与检查器的对应

| 类型 | 主要触发的检查 |
|-|-|
| grammar / syntax / punctuation / collocation / article / preposition / tense / voice / agreement / plural / dangling_modifier | `new_lint_introduced`、`issue_not_fixed` |
| redundancy / wordiness / nominalisation / long_sentence | `gratuitous_edit`（若原文无问题） |
| register / tone | `register_mismatch`、`claim_strengthened`、`hedge_weakened` |
| terminology / abbreviation | `term_variant`、`term_inconsistency`、`author_year_changed` |
| clarity / cohesion / translationese | `length_out_of_range`、`gratuitous_edit` |
