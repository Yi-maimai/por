# 实体与关系词表

图谱的价值在于**可查询**。自由命名的实体类型和关系类型无法查询、无法比较、也无法检查方向，所以两者都是封闭词表：词表外的值在构建与检查阶段都会被拒。

## 实体类型（10 类）

| 类型 | 含义 | 例子 |
|-|-|-|
| `paper` | 论文本身 | "Deep Residual Learning for Image Recognition" |
| `author` | 作者 | "Kaiming He" |
| `method` | 方法、算法、模型 | "residual learning"、"Faster R-CNN" |
| `task` | 任务或基准 | "ImageNet classification" |
| `dataset` | 数据集或语料 | "ImageNet"、"CIFAR-10" |
| `material` | 材料、化合物、样本 | "LaSrGa3O7" |
| `metric` | 指标名 | "top-5 error" |
| `result` | 具体结果或数值 | "3.57% error" |
| `concept` | 理论构造或现象 | "degradation" |
| `tool` | 软件、库、仪器 | "Caffe" |

选类型的三个问题：**它是被使用的东西（method/tool/dataset）、被测量的东西（metric/result）、还是被讨论的东西（concept/task）？**

## 关系类型（12 个）

方向一律 **source → target**。`requires_condition = 是` 的关系**必须**写 `conditions`，因为它们只有在特定前提下才成立。

| 关系 | 方向含义 | 需要条件 | 例子 |
|-|-|-|-|
| `uses` | source 用 target 构建/运行 | 否 | residual nets → residual learning |
| `evaluated_on` | source 的结果在 target 上测 | 否 | residual nets → ImageNet |
| `achieves` | source 取得 target 这个结果 | 否 | residual nets → 3.57% error |
| `outperforms` | source 在所述指标上优于 target | **是** | ResNet-152 → VGG-16（条件：ImageNet top-5） |
| `improves_over` | source 在 target 的基础上改进 | **是** | 版本 B → 版本 A |
| `part_of` | source 是 target 的组成部分 | 否 | residual block → residual nets |
| `compared_with` | source 与 target 被对照 | **是** | 方法 A → 方法 B |
| `causes` | source 是 target 的原因 | **是** | degradation → higher training error |
| `requires` | 只有 target 成立时 source 才成立 | **是** | 结论 → 前提 |
| `contradicts` | source 与 target 相冲突 | **是** | 本文结论 → 他人结论 |
| `measures` | source 是量化 target 的指标 | 否 | top-5 error → classification accuracy |
| `authored` | source（作者）写了 target（论文） | 否 | Kaiming He → 本文 |

## 事件强度（每条边必填）

| 值 | 含义 | 使用条件 |
|-|-|-|
| `direct` | 引文直接陈述该关系 | 默认；引文必须同时提到两端 |
| `inferred` | 由多处陈述推出 | 必须在 `conditions` 或 `quote` 里说明推理链 |
| `co-mentioned` | 仅同段出现、关系为弱 | **不推荐**；会被检查器提示，且不能回答强查询 |

## 别名的处理

1. 同一对象的不同写法放 `aliases`，并写 `merge_basis`（依据哪句原文判断同一）。
2. **同缩写两种展开**（如 "CNN" 在一篇文里指两个东西）不要合并——拆成两个实体，各自只保留自己那条别名，否则判 `alias_collision`。
3. **大小写**：`canonical` 用原文最完整的那次写法；别名可以放缩写。
4. **全称/简称**：正文首次出现通常给全称，简称作别名。

## 扩充词表

需要新类型/新关系时：

1. 在 `scripts/kg_schema.py` 的 `ENTITY_TYPES` 或 `RELATIONS` 里加；
2. 在本文件表格里加一行（方向 + 是否需要条件 + 例子）；
3. 在 `changes` 里记录新增理由。

新增要求：**方向明确、可判定、不与已有类型重叠**。做不到通常是还没想清楚这条断言在说什么。
