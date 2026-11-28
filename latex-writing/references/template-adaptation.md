# 模板适配与迁移核对清单

把已有稿件迁入期刊/会议/学位论文模板时，按此清单执行；每一步都依据实际打开的 `.cls`/`.sty`/模板说明，不凭印象。

## 1. 读懂目标模板（先读后迁）

- [ ] 打开 `.cls`/`.sty` 与模板自带示例 `.tex`，确认 `\documentclass` 的选项（字体字号、单双栏、语言、审稿/正式版）。
- [ ] 列出模板必填宏：`\title`、`\author`、`\institution`、`\thanks`、`\abstract`、`\keywords`、`\begin{document}` 前必须设置的值。
- [ ] 确认模板是否自带/要求特定宏包（`cite`、`natbib`、`biblatex`、`booktabs`、`algorithm` 等），不要重复加载冲突宏包。
- [ ] 确认参考文献方式：`\bibliographystyle` + `.bst`，还是 `biblatex` + `biber`，还是 `thebibliography` 手写环境。

## 2. 迁移正文（保留内容、替换格式）

- [ ] 逐段迁移正文与章节，去掉原文档 preamble 中与模板冲突的宏包与命令。
- [ ] 图片用模板支持的格式（`\includegraphics`），路径相对主文件；缺失图片记录到 `change_log`。
- [ ] 表格改写成模板样式（三线表/模板专用环境），列宽与对齐重新核对。
- [ ] 数学公式保留 `\label`/`\eqref` 编号体系，迁移后逐一确认编号未乱。

## 3. 迁移参考文献

- [ ] `.bib` 条目字段完整（author、title、journal、year、volume、pages/DOI）。
- [ ] 正文 `\cite` 键与 `.bib` 键逐字一致。
- [ ] 删除模板示例残留的 `thebibliography` 内容（若模板用 `.bib`）。
- [ ] 跑满 `pdflatex → bibtex/biber → pdflatex → pdflatex`，确认无未定义引用、编号正确。

## 4. 版式合规（编译后逐项核对）

- [ ] 标题、作者、单位、摘要、关键词、脚注/致谢齐全且顺序正确。
- [ ] 页边距、字号、行距、单双栏符合模板要求，正文无 `Overfull` 溢出。
- [ ] 图/表标题位置、编号连续、正文交叉引用正确。
- [ ] 模板必填的声明/基金号/作者贡献/利益冲突等段落已填或明确标注待补。

## 5. 冲突处理

- 宏包冲突（如 `hyperref` 加载顺序、`float` 与 `algorithm`）→ 按模板说明顺序加载；无法调和时改用模板推荐方案并记录。
- 模板缺失类文件/字体 → 用 `check_environment.sh` 确认缺口，改用可用等价资源并写入 `reproducibility`。
