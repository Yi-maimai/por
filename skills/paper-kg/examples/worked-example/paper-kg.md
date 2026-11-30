# 文献知识图谱：Deep Residual Learning for Image Recognition

> 节点 8 · 关系 4 · 查询 4 · 检查 **passed**

## 实体

| id | 类型 | 规范名 | 别名 | 证据 |
|-|-|-|-|-|
| `e_4cbfe4bd9a` | method | residual learning | — | `s0003`（第 1 页） |
| `e_83a564ab04` | method | residual nets | residual networks | `s0003`（第 1 页） |
| `e_62321eb2b5` | dataset | ImageNet | — | `s0003`（第 1 页） |
| `e_b08bf64eb2` | result | 3.57% error | 3.57% top-5 error | `s0012`（第 1 页） |
| `e_5b3ac31fbc` | method | our detection method | — | `s0277`（第 10 页） |
| `e_e1e49ba213` | method | Faster R-CNN | — | `s0277`（第 10 页） |
| `e_1a9e2ac521` | dataset | CIFAR-10 | — | `s0167`（第 7 页） |
| `e_3a77a54988` | concept | degradation | — | `s0020`（第 1 页） |

## 关系

| id | 源 | 关系 | 目标 | 证据强度 | 条件 | 原文 |
|-|-|-|-|-|-|-|
| `r_1476d2e660` | residual nets | `uses` | residual learning | direct | — | We present a residual learning framework to ease the trainin |
| `r_6dad6e3a02` | residual nets | `evaluated_on` | ImageNet | direct | — | On the ImageNet dataset we evaluate residual nets |
| `r_f8010c9e38` | residual nets | `achieves` | 3.57% error | direct | — | An ensemble of these residual nets achieves 3.57% error |
| `r_a938e114ac` | our detection method | `uses` | Faster R-CNN | direct | — | our detection method based on the baseline Faster R-CNN [32] |

## 查询示例

### q1：哪些方法用到了 residual learning?

- 命中：r_1476d2e660

### q2：在 ImageNet 上报告了什么结果?

- 命中：r_f8010c9e38

### q3：检测任务用了哪个基线?

- 命中：r_a938e114ac

### q4：1000 层时是否仍优于 plain 网络?

- 命中：（无确定结果）
- 说明：原文只给出 CIFAR-10 上 1000 层的分析,没有与 plain 网络的直接对比数值,属于无法确定;不建立边
