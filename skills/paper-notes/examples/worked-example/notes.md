# Deep Residual Learning for Image Recognition

> Kaiming He, Xiangyu Zhang, Shaoqing Ren, Jian Sun · 2016 · CVPR · 计算机视觉 / 深度网络训练

> 章节对齐：13/13 个正文节 · 检查状态：**passed**

## 论文卡片

| 字段 | 内容 |
|-|-|
| 标题 | Deep Residual Learning for Image Recognition |
| 作者 | Kaiming He, Xiangyu Zhang, Shaoqing Ren, Jian Sun |
| 年份 | 2016 |
| 发表处 | CVPR |
| 领域 | 计算机视觉 / 深度网络训练 |
| 研究问题 | 加深网络是否只是堆叠更多层？深网络为何出现退化？ |
| 数据 | ImageNet 2012（1000 类）、CIFAR-10、PASCAL VOC、MS COCO |
| 方法 | 残差学习：学习 F(x)+x，用恒等捷径连接实现 |
| 成立条件 | 配合归一化初始化与 BatchNorm；极深网络需在 34 层以上才有明显收益 |
| 主要发现 | 152 层残差网络取得 3.57% top-5 错误率；退化由优化困难而非过拟合导致 |
| 局限 | 主要在分类任务上验证；表格与公式为原文结构，未做独立复算 |

## Abstract

> 第 1 页 · 块 `n01` · 覆盖 8 段 · 角色 abstract

- **目的**：提出残差学习框架，使极深网络的训练不再随深度增加而退化
- **方法**：把层重新表述为学习相对于输入的残差函数 F(x)+x，用恒等捷径连接实现
- **发现**：152 层残差网络比 VGG 深 8 倍但复杂度更低；集成取得 3.57% 的 ImageNet 错误率
- **论断**：深度带来的精度收益可以在不退化的情况下取得
- 依据：`s0003`（第 1 页）　> Deeper neural networks are more difficult to train.
- 依据：`s0016`（第 1 页）　> Deep convolutional neural networks [22, 21] have led to a series of breakthrough

## 1. Introduction

> 第 1 页 · 块 `n02` · 覆盖 16 段 · 角色 introduction

- **研究问题**：加深网络是否只是简单地堆叠更多层？
- **缺口**：更深的网络一旦能收敛，就会出现退化：训练误差反而升高，且并非过拟合
- **贡献**：给出残差学习框架、在 ImageNet/CIFAR-10 上的系统实验、以及检测与定位任务上的迁移结果
- 依据：`s0018`（第 1 页）　> learning better networks as easy as stacking more layers
- 依据：`s0046`（第 3 页）　> Let us consider H(x) as an underlying mapping to be fit by a few stacked layers

## 2. Related Work

> 第 2 页 · 块 `n03` · 覆盖 6 段 · 角色 related

- **前人工作**：VLAD / Fisher Vector 用残差向量编码；多重网格与分层基预处理把问题化为多尺度残差
- **缺口**：这些做法说明残差重构有利于优化，但没有把它用于极深网络的训练范式
- 依据：`s0038`（第 2 页）　> Residual Representations.
- 依据：`s0039`（第 2 页）　> the widely used Multigrid method [3] reformulates the system

## 3.1. Residual Learning

> 第 3 页 · 块 `n04` · 覆盖 5 段 · 角色 section

- **目的**：把期望映射 H(x) 改写为 F(x)+x，让堆叠层只学残差
- **要点**：若恒等映射最优，把残差推零比用非线性层拟合恒等映射更容易
- 依据：`s0047`（第 3 页）　> approximate a residual function F(x) := H(x) -x

## 3.2. Identity Mapping by Shortcuts

> 第 3 页 · 块 `n05` · 覆盖 11 段 · 角色 section

- **目的**：给出残差块的实现形式 y = F(x, {Wi}) + x
- **要点**：恒等捷径不增加参数与计算量；维度不匹配时用投影捷径
- 依据：`s0053`（第 3 页）　> We adopt residual learning to every few stacked layers.
- 依据：`s0054`（第 3 页）　> y = F(x, {Wi}) + x.

## 3.3. Network Architectures

> 第 3 页 · 块 `n06` · 覆盖 10 段 · 角色 section

- **目的**：定义 plain 网络与残差网络的对照结构，便于比较退化现象
- **要点**：plain 基线沿用 VGG 的设计哲学，残差版本只在其中插入捷径
- 依据：`s0069`（第 3 页）　> Plain Network.

## 3.4. Implementation

> 第 4 页 · 块 `n07` · 覆盖 2 段 · 角色 section

- **目的**：说明训练细节，使结果可复现
- **要点**：ImageNet 上沿用 [21, 41] 的实践：短边随机采样 [256, 480]、10-crop 测试
- 依据：`s0097`（第 4 页）　> Our implementation for ImageNet follows the practice in [21, 41].

## 4.1. ImageNet Classification

> 第 4 页 · 块 `n08` · 覆盖 43 段 · 角色 section

- **目的**：在 ImageNet 2012 上评估残差网络
- **要点**：1000 类、128 万训练图像；报告 top-1 与 top-5 错误率
- 依据：`s0101`（第 4 页）　> We evaluate our method on the ImageNet 2012 classification dataset [36] that con

## 4.2. CIFAR-10 and Analysis

> 第 7 页 · 块 `n09` · 覆盖 27 段 · 角色 section

- **目的**：在 CIFAR-10 上做更细的分析，验证退化与残差的作用
- **要点**：5 万训练 / 1 万测试图像、10 类；可训练到 100 层以上并探索 1000 层
- 依据：`s0167`（第 7 页）　> We conducted more studies on the CIFAR-10 dataset [20], which consists of 50k tr

## 4.3. Object Detection on PASCAL and MS COCO

> 第 8 页 · 块 `n10` · 覆盖 2 段 · 角色 section

- **目的**：验证残差网络在检测任务上的泛化能力
- **要点**：在 PASCAL VOC 与 MS COCO 上按检测基线协议评估
- 依据：`s0217`（第 8 页）　> Our method has good generalization performance on other recognition tasks.

## A. Object Detection Baselines

> 第 10 页 · 块 `n11` · 覆盖 7 段 · 角色 section

- **目的**：附录 A：说明检测实验所用的基线方法
- **要点**：基于 Faster R-CNN [32]，模型由 ImageNet 分类权重初始化
- 依据：`s0277`（第 10 页）　> In this section we introduce our detection method based on the baseline Faster R

## B. Object Detection Improvements

> 第 10 页 · 块 `n12` · 覆盖 30 段 · 角色 section

- **目的**：附录 B：报告为竞赛所做的检测改进
- **要点**：改进基于深度特征，因此也应能从更深的网络中受益
- 依据：`s0287`（第 10 页）　> For completeness, we report the improvements made for the competitions.

## C. ImageNet Localization

> 第 12 页 · 块 `n13` · 覆盖 10 段 · 角色 section

- **目的**：附录 C：说明 ImageNet 定位任务的解法
- **要点**：把分类与定位结合，基于 RPN [32] 框架做修改
- 依据：`s0336`（第 12 页）　> The ImageNet Localization (LOC) task [36] requires to classify and localize the 

## 关键论断与证据

| 编号 | 论断 | 证据 |
|-|-|-|
| c001 | 残差网络可加深到 152 层，其集成在 ImageNet 上取得 3.57% 的 top-5 错误率 | `s0003`（第 1 页）；`s0165`（第 7 页） |
| c002 | 残差块把目标映射改写为 F(x)+x，恒等捷径不引入额外参数 | `s0047`（第 3 页）；`s0053`（第 3 页） |
| c003 | 更深的 plain 网络会出现退化：训练误差随深度上升，而不是过拟合 | `s0018`（第 1 页） |
| c004 | ImageNet 2012 含 1000 类，训练图像 1.28 million 张 | `s0101`（第 4 页） |
| c005 | 同一套残差特征可直接迁移到检测任务，并在 PASCAL VOC 与 MS COCO 上评估 | `s0217`（第 8 页）；`s0277`（第 10 页） |

## 知识点

- **residual function**：堆叠层学习相对于输入的差值映射 F(x)，而非直接拟合 H(x)（`s0047`）
- **shortcut connection**：跳过一层或多层、执行恒等映射的连接，输出与堆叠层输出相加（`s0053`）
- **degradation**：网络加深后训练误差反升的现象，与过拟合不同（`s0018`）
- **plain network**：仅堆叠卷积层、不含捷径的对照网络（`s0069`）

## 局限与前提

- 结论主要在图像分类上验证；检测/定位为迁移实验，未系统覆盖其他模态　（依据：`s0217`（第 8 页））
- 深度收益在 1000 层时是否仍成立，论文只给出 CIFAR-10 上 1000 层的探索，未给通用判据　（依据：`s0167`（第 7 页））

## 待查问题

- 1000 层时精度下降的原因（论文提到但仍属开放问题）
- 恒等捷径与投影捷径的收益边界
