# 受控谓词词表

Nanopublication 的价值在于**关系明确**。自由文本的谓词（"表明""有助于""相关工作"）无法被程序比较，也无法被下游复用。本词表是封闭的：**词表外的谓词在构建阶段直接被拒**。

方向一律是 **subject → object**。定义写的是"当这条断言为真时，世界处于什么状态"。

| 谓词 | 中文 | 方向含义 | 用法示例（subject — 谓词 — object） |
|-|-|-|-|
| `achieves` | 取得 | subject 达到 object 所示的实测结果 | `residual nets` — achieves — `a depth of up to 152 layers` |
| `outperforms` | 优于 | subject 在所述指标上优于 object | `ResNet-152` — outperforms — `VGG-16` |
| `uses` | 使用 | subject 用 object 构建/运行（数据、工具、方法） | `every few stacked layers` — uses — `residual learning` |
| `is_a` | 属于 | subject 是 object 的实例或子类 | `ImageNet 2012` — is_a — `classification dataset` |
| `causes` | 导致 | subject 是 object 的原因 | `degradation` — causes — `higher training error` |
| `enables` | 使得 | subject 使 object 成为可能 | `shortcut connections` — enables — `identity mapping` |
| `requires` | 需要 | 只有 object 存在/成立时 subject 才成立 | `ImageNet Localization (LOC) task` — requires — `localize the objects` |
| `measured_on` | 测量于 | subject 的结果是在 object 上测得的 | `3.57% top-5 error` — measured_on — `ImageNet test set` |
| `reports` | 报告 | 论文把 object 作为发现报告出来（subject 通常是论文） | `this paper` — reports — `degradation is not caused by overfitting` |
| `limits` | 限制 | subject 对 object 构成约束或边界 | `one-dimensional model` — limits — `conclusions about lateral uniformity` |

## 选择规则

1. **先问"这句话在断言一个结果，还是一个关系？"**
   - 结果（有数值/有对比）→ `achieves` / `outperforms` / `measured_on`
   - 结构（谁由谁构成）→ `uses` / `is_a`
   - 机制（因果、使能）→ `causes` / `enables`
   - 边界（前提、限制）→ `requires` / `limits`
2. **一条断言只用一个谓词**。出现"既提升精度又降低复杂度"这类，拆成两条，各自绑定证据。
3. **`reports` 慎用**：它把断言降级成"论文这么写过"，只在无法给出更具体关系时使用（例如作者的主观判断）。
4. **方向不能反**：`A requires B` 与 `B requires A` 是两条不同的断言，且通常只有一条为真。

## 扩充词表

词表不够用时，按同样格式加一条，并同时更新：

- `scripts/np_vocab.py` 的 `PREDICATES`（构建与检查都读它）；
- 本文件的表格；
- 在 `changes` 里记录"新增谓词 X，理由 Y"，避免不同论文各造一套。

新增谓词的要求：**方向明确、定义可判定、不与已有谓词重叠**。做不到这三点，通常是断言还没拆干净。

## 与外部词表的关系

`pcn:` 是本 Skill 的命名空间，不是要取代 `prov:` / `pav:` / `dct:`——这三个只用于来源与元数据（`prov:wasDerivedFrom`、`prov:wasQuotedFrom`、`pav:createdBy`、`dct:title`）。断言内容本身用 `pcn:`，因为科研断言的关系在当前公开词表里没有稳定对应（CiTO 偏引用类型，PROV 偏过程），硬套会失真。这一点在 `README.md` 里也写明，属于已知取舍。
