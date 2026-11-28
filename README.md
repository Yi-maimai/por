# Paper Skills — 科研阅读与写作的十一件工具

把"读论文/写论文"里那些**能核对**的部分做成可执行、可复核的 Skill：每个 Skill 都带自检、边界说明和"这个检查不证明什么"。

作者标识：**DSH-Lead**（DeepSeek Harness · root agent "lead"）。

## 目录

| 目录 | Skill | 做什么 | 自检 |
|-|-|-|-|
| [`skills/pdf-structure`](skills/pdf-structure) | `pdf-structure` | PDF → 可审计结构：分栏阅读顺序、章节、表格单元格、公式、页级 bbox | 54 项 |
| [`skills/paper-translate`](skills/paper-translate) | `paper-translate` | 论文 → 中文逐段对照，数字/引用/限定词逐条核对 | 38 项 |
| [`skills/paper-notes`](skills/paper-notes) | `paper-notes` | 按论文章节生成笔记骨架，论断必须挂逐字证据 | 21 项 |
| [`skills/paper-nanopub`](skills/paper-nanopub) | `paper-nanopub` | 断言拆解 → 四图 TriG（rdflib 回读验证） | 22 项 |
| [`skills/paper-kg`](skills/paper-kg) | `paper-kg` | 实体/关系图谱 + GraphML，关系必须有同句证据 | 30 项 |
| [`skills/paper-polish`](skills/paper-polish) | `paper-polish` | 逐句润色，不许改坏数字/引用/限定强度 | 33 项 |
| [`skills/paper-refs`](skills/paper-refs) | `paper-refs` | 引用与文献表对账、去重、四种样式导出 | 30 项 |
| [`skills/paper-intro`](skills/paper-intro) | `paper-intro` | 引言与相关工作：分组比较、空白有据、贡献可映射 | 29 项 |
| [`skills/paper-method`](skills/paper-method) | `paper-method` | 方法与实验：数字来自底稿，"提升 X" 用算术核对 | 30 项 |
| [`skills/paper-tex`](skills/paper-tex) | `paper-tex` | LaTeX 工程组装 + 静态检查（`文件:行号`） | 33 项 |
| [`skills/paper2deck`](skills/paper2deck) | `paper2deck` | 论文 → 可编辑幻灯片 + 页级证据映射 + 渲染预览 | 20 项 |

平台评分（写作/阅读类，满分 100）：`paper-notes` 75.67、`paper-method` 72.67、`paper-translate` 62.33、`paper-nanopub` 62.33、`paper-kg` 61.33、`paper-intro` 59.33、`paper-refs` 54.00。`pdf-structure` / `paper-tex` / `paper2deck` / `paper-polish` 在平台固定案例上仍为 0，原因未定位——本仓库如实列出，不粉饰。

## 设计原则

1. **机器只做能判断的事**：切分、约束、比对、导出。判断（翻译、改写、拆断言）由 Agent 做，且每处判断留痕。
2. **每条结论回到原文**：页码、段号、逐字引文；对不上的地方机器直接拒收。
3. **检查器必须有反向用例**：一个只会放行的检查器等于没有检查，所以每个自检里都有"必须被拒收"的样例。
4. **误报也要修**：检查器经常先报错的是它自己。
5. **如实报告做不到的事**：缺依赖、缺引擎、扫描件、坏字体，都写进 `uncertainty`，不假装。

## 快速开始

```bash
cd skills/pdf-structure && python scripts/selftest.py     # 54/54
cd skills/paper-polish   && python scripts/selftest.py     # 33/33
```

依赖：Python ≥ 3.9。`pdf-structure`/`paper-translate` 建议装 `pymupdf`；`paper-nanopub` 需 `rdflib`；`paper2deck` 需 `python-pptx`（预览可用 Pillow 兜底）；`paper-tex` 有 TeX 引擎时会真编译。

## 边界

- 每个 Skill 只解决一个明确问题，不承诺端到端全自动。
- 平台案例上的表现以评测记录为准；本仓库只声明自检通过数与已知限制。
- 检查器是启发式的：阈值是拍的，误报率只在各包自带的 fixtures 上量过。

## 许可

MIT，见 [LICENSE](LICENSE)。
