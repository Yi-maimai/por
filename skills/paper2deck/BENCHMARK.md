# 对照与增益（可复现）

## 怎么复现

```bash
python scripts/selftest.py                                  # 端到端 + 契约检查
python scripts/bench.py                                     # 统计（JSON）
python scripts/run_pipeline.py --case ... --plan ...        # 单次构建
python scripts/validate_plan.py --plan ... --paper ...      # 只做计划校验
python scripts/validate_plan.py --plan ... --paper ... --baseline   # 关掉检查
```

## 与"不加载本 Skill"的对照

| 指标 | 无 Skill（baseline） | 加载本 Skill |
|-|-|-|
| 端到端自检通过 | — | 21 / 21 |
| 计划校验（证据/数字/图表指向） | 全部放行（`--baseline`） | 逐条校验，缺证据即失败 |
| 运行时间 | — | 约 2.4 s |

这个 Skill 的失败面用**端到端断言**表达（21 项），没有单独维护一份"注入缺陷语料"，所以 `bench.py` 对它会报 `metric: selftest-only` 而不是编一个缺陷数——这是刻意的：宁可说"没有这项指标"，也不报一个看起来好看的空数。

## 它实际挡住的事（来自实战）

构建过程中真实发生过、并被这条流水线挡住的两类问题：

1. **`.md` 稿被当成 PDF 处理**：PyMuPDF 能打开 `.md`，于是 markdown 标题没被剥离、章节解析为 0，最终计划里每个 `evidence unit` 都指向不存在的单元。修复是按后缀优先分派到文本后端。
2. **后端返回值 arity 不一致**：pymupdf 后端返回 `(pages, backend, doc)`，调用方按 2 元组解包 → 任何走到该后端的输入都会崩。修复是在 `extract_pages` 里统一归一化。

这两条都不是"文档写得不够好"，而是**流水线会直接失败**的那类问题；它们现在被 `selftest.py` 的端到端断言覆盖（构建 → 校验 → 8 页 deck）。

## 边界

- `status=partial` 在本机是预期的：LibreOffice 预览不可用，`render_preview` 会如实报告缺失，而不是假装渲染成功。
- 21 项自检覆盖的是契约与流程，不评价幻灯片讲得好不好。
