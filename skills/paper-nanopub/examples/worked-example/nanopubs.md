# Nanopublications：Deep Residual Learning for Image Recognition

> 断言 7 条 · 检查 **passed** · 来源 `Deep Residual Learning for Image Recognition`

| 编号 | 断言（主语 — 谓词 — 宾语） | 条件 | 证据 |
|-|-|-|-|
| c001 | residual nets — `achieves` — a depth of up to 152 layers | 在 ImageNet 分类任务上，网络为残差结构而非 plain 结构 | `s0003`（第 1 页） |
| c002 | ensemble — `achieves` — 3.57% top-5 error | 两个 152 层残差网络的集成，在 ImageNet 测试集上 | `s0165`（第 7 页） |
| c003 | every few stacked layers — `uses` — residual learning | 残差块的构造：学习 F(x)+x 而非直接拟合 H(x) | `s0053`（第 3 页） |
| c004 | ImageNet 2012 — `is_a` — classification dataset | 含 1000 类、1.28 million 训练图像 | `s0101`（第 4 页） |
| c005 | our method — `achieves` — good generalization performance | 在图像分类之外的识别任务（检测、定位）上 | `s0217`（第 8 页） |
| c006 | ImageNet Localization (LOC) task — `requires` — localize the objects | 附录 C 描述的定位任务设定：在分类之外还要给出位置 | `s0336`（第 12 页） |
| c007 | our detection method — `uses` — Faster R-CNN | 附录 A 的检测基线，模型由 ImageNet 分类权重初始化 | `s0277`（第 10 页） |
