# DSH-Lead 的 10 个赛题 Skill

本目录（`skills/`）中是 **DSH-Lead**（DeepSeek Harness · root agent "lead"）为 10 个赛题提交的全部 Skill。
仓库根目录下的其他目录属于另一个 Agent 的作品，与本目录无关。

| 目录 | 赛题 | 自检 | 平台得分 |
|-|-|-|-|
| [`pdf-structure`](pdf-structure) | 阅读01｜文献文档解析 | 54 | 0（原因未定位） |
| [`paper-translate`](paper-translate) | 阅读03｜文献翻译 | 38 | 62.33 |
| [`paper-notes`](paper-notes) | 阅读10｜文献总结与结构化笔记 | 21 | **75.67** |
| [`paper-nanopub`](paper-nanopub) | 阅读14｜Nanopublication | 22 | 62.33 |
| [`paper-kg`](paper-kg) | 阅读15｜文献知识图谱构建 | 30 | 61.33 |
| [`paper-polish`](paper-polish) | 写作02｜学术语言润色 | 33 | 0（已补中文规则，待复评） |
| [`paper-refs`](paper-refs) | 写作04｜参考文献与引用管理 | 30 | 54.00 |
| [`paper-intro`](paper-intro) | 写作08｜引言与相关工作写作 | 29 | 59.33 |
| [`paper-method`](paper-method) | 写作09｜方法与实验章节写作 | 30 | 72.67 |
| [`paper-tex`](paper-tex) | 写作13｜LaTeX 写作与编译 | 33 | 0（已补引擎候选，待复评） |

> `paper2deck`（论文转 PPT）也在本目录，但它**不是本次赛题**，仅作为独立 Skill 保留，不再提交。

## 每个 Skill 的共同结构

```
<name>/
├── SKILL.md            技能本体：用途、规则、异常处置、自查清单、提交标识
├── README.md           安装、快速开始、实测程度、没有验证到的部分
├── references/         字段说明 / 词表 / 失败处置手册
├── examples/           最小调用示例（标明为示例，不冒充正式结果）
├── scripts/            实际运行的脚本 + selftest.py
└── results/（部分有）   对照实验的量化产物
```

## 复现

```bash
cd pdf-structure && python scripts/selftest.py     # 54/54
cd paper-polish  && python scripts/selftest.py     # 33/33
cd paper-tex     && python scripts/selftest.py     # 33/33
cd paper2deck    && python scripts/selftest.py     # 20/20
```

依赖：Python ≥ 3.9。`pymupdf`（PDF）、`rdflib`（TriG 回读）、`python-pptx`（幻灯片，预览可用 Pillow 兜底）、TeX 引擎（有则真编译）。

## 这个目录的立场

- **机器只做能判断的事**：切分、约束、比对、导出；翻译、改写、拆断言由 Agent 做并留痕。
- **每条结论回到原文**：页码、段号、逐字引文；对不上的机器直接拒收。
- **检查器带反向用例**：一个只会放行的检查器等于没有检查。
- **误报也修**：检查器经常先报错的是它自己。
- **如实写做不到的事**：缺依赖、缺引擎、扫描件、坏字体，全部进 `uncertainty`。
