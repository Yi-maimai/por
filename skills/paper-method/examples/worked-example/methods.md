# Deep Residual Learning for Image Recognition

> CVPR 2016

> 段落 6 · 参数 6 · 论断 2 · 检查 **passed**

## 方法步骤

1. **输入**：ImageNet 2012 training split　**操作**：resize the shorter side to 256 and take 224 crops　**输出**：224 pixel training batches of 256 images
2. **输入**：224 pixel batches　**操作**：forward the residual block, compute cross entropy, update with SGD momentum 0.9　**输出**：updated weights after each of the 90 epochs
3. **输入**：held-out images　**操作**：centre crop and average the logits over 10 crops　**输出**：top-1 accuracy per model

## 数据集与划分

We use ImageNet 2012 (ILSVRC2012), with 1281167 training images and 50000 validation images; all models are trained on the training split only and evaluated on the validation split.

## 训练设置

All models are trained for 90 epochs with batch size 256 and learning rate 0.1 under SGD with momentum 0.9 and weight decay 0.0001; each configuration is repeated with 5 random seeds on 8x A100 GPUs.

## 评测设置

We report top-1 accuracy on the 50000 validation images using 10-crop testing.

## 对照实验

We compare against VGG-16 trained under the same budget and the same 90 epochs.

## 可复现性

- **命令**：`python train.py --config config.yaml --seed 0`
- **代码版本**：commit a1b2c3d in the project repository
- **环境**：Python 3.12, PyTorch 2.1, CUDA 12.1 on 8x A100
- **数据获取**：ImageNet 2012 downloaded from the official release page

### 参数表

| 参数 | 取值 | 作用范围 | 来源 |
|-|-|-|-|
| optimizer | SGD  | all models | `config.yaml:train.optimizer` |
| learning_rate | 0.1  | all models | `config.yaml:train.lr` |
| batch_size | 256  | all models | `config.yaml:train.batch_size` |
| epochs | 90  | all models | `config.yaml:train.epochs` |
| momentum | 0.9  | all models | `config.yaml:train.momentum` |
| weight_decay | 0.0001  | all models | `config.yaml:train.weight_decay` |

### 实验论断与结果对账

| 编号 | 论断 | 引用结果 | 指标 |
|-|-|-|-|
| c1 | ResNet-50 improves top-1 accuracy by 4.6 points over VGG-16 under the same budget. | t2, t1 | top1 |
| c2 | ResNet-152 reaches the best top-1 accuracy of 78.3 on the validation split. | t3 | top1 |

### 结果表（事实底稿）

| id | 模型 | top1 |
|-|-|-|
| t1 | VGG-16 | 71.5 |
| t2 | ResNet-50 | 76.1 |
| t3 | ResNet-152 | 78.3 |

### 限制与失效场景

- The recipe assumes large batches; it degrades when the batch size falls below 64, because the learning rate schedule is no longer matched to the update count.（失效场景：when the batch size falls below 64）
