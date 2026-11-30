# Deep Residual Learning for Image Recognition

> 原文: `D:\DSH\papers\resnet-1512.03385.pdf` · 12 页 · 6 段 · 段号与原文一一对应（`s0001` 起）

## Abstract

**s0014**（正文 · 第 1 页）

- 原文：The depth of representations is of central importance for many visual recognition tasks. Solely due to our extremely deep representations, we obtain a 28% relative improvement on the COCO object detection dataset. Deep residual nets are foundations of our submissions to ILSVRC & COCO 2015 competitions1, where we also won the 1st places on the tasks of ImageNet detection, ImageNet localization, COCO detection, and COCO segmentation.
- 译文：表示的深度对许多视觉识别任务都至关重要。仅因为我们的表示极深，就在 COCO 目标检测数据集上取得了 28% 的相对提升。深度残差网络是我们提交给 ILSVRC 与 COCO 2015 竞赛的基础，我们还在这几项任务上取得了第 1 名：ImageNet 检测、ImageNet 定位、COCO 检测与 COCO 分割。

## 3.1. Residual Learning

**s0046**（正文 · 第 3 页）

- 原文：Let us consider H(x) as an underlying mapping to be fit by a few stacked layers (not necessarily the entire net), with x denoting the inputs to the first of these layers. If one hypothesizes that multiple nonlinear layers can asymptotically approximate complicated functions2, then it is equivalent to hypothesize that they can asymptotically approximate the residual functions, i.e., H(x) -x (assuming that the input and output are of the same dimensions).
- 译文：我们把 H(x) 看作要由若干堆叠层拟合的目标映射（不必是整个网络），x 表示这些层中第一层的输入。如果假设多层非线性层可以渐近逼近复杂函数，那么等价地它们也可以渐近逼近残差函数 H(x) − x。

**s0047**（正文 · 第 3 页）

- 原文：So rather than expect stacked layers to approximate H(x), we explicitly let these layers approximate a residual function F(x) := H(x) -x. The original function thus becomes F(x)+x. Although both forms should be able to asymptotically approximate the desired functions (as hypothesized), the ease of learning might be different.
- 译文：因此，与其期望堆叠层去逼近 H(x)，我们显式地让这些层逼近残差函数 F(x) := H(x) − x。原函数于是变成 F(x) + x。两种形式都能渐近逼近目标函数，但学习的难易程度不同。

**s0049**（正文 · 第 3 页）

- 原文：This reformulation is motivated by the counterintuitive phenomena about the degradation problem (Fig. 1, left). As we discussed in the introduction, if the added layers can be constructed as identity mappings, a deeper model should have training error no greater than its shallower counterpart.
- 译文：这种重新表述的动机来自关于退化问题的一个反直觉现象（图 1 左）。正如我们在引言中讨论的，如果更深的网络能以恒等映射构造，那么更深网络的训练误差不应高于较浅网络。

**s0050**（正文 · 第 3 页）

- 原文：The degradation problem suggests that the solvers might have difficulties in approximating identity mappings by multiple nonlinear layers. With the residual learning reformulation, if identity mappings are optimal, the solvers may simply drive the weights of the multiple nonlinear layers toward zero to approach identity mappings.
- 译文：退化问题说明，求解器可能难以用多个非线性层去逼近恒等映射。在残差表述下，如果恒等映射是最优的，求解器只需把多层非线性层的权重推向零，就能逼近恒等映射。

**s0051**（正文 · 第 3 页）

- 原文：In real cases, it is unlikely that identity mappings are optimal, but our reformulation may help to precondition the problem. If the optimal function is closer to an identity mapping than to a zero mapping, it should be easier for the solver to find the perturbations with reference to an identity mapping, than to learn the function as a new one. We show by experiments (Fig. 7) that the learned residual functions in general have small responses, suggesting that identity mappings provide reasonable preconditioning.
- 译文：实际情况下，恒等映射不太可能是最优的，但我们的重新表述可能有助于问题的预条件。如果最优函数更接近恒等映射而不是零映射，那么求解器以恒等映射为参照去找扰动，应当比从头学习一个新函数更容易。我们通过实验（图 7）表明，学到的残差函数通常响应很小，说明恒等映射提供了合理的预条件。
