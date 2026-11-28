# 常见 LaTeX 错误：分类、定位与修法

编译通过后再逐条处理。定位时先看 `file:line:` 或 `l.<line>`，再读错误前后 3 行上下文；不要只读第一条错误，级联错误常在同一处根因。

## 1. 未定义控制序列 / Undefined control sequence

- 根因：命令名拼错；宏包未加载；命令在当前模式不可用；模板宏未定义。
- 定位：错误行的 `\...` 即问题命令。
- 修法：
  - 拼写 → 对照文档改正（`\frac`、`\alpha`、`\sumn` → `\sum` 等）。
  - 宏包 → 在 preamble 加载对应宏包（`\usepackage{amsmath}` 等），并确认加载顺序。
  - 模式 → 数学符号只能在数学模式内使用（`_`、`^`、`\frac` 等）。

## 2. 未定义引用 / Reference · Citation undefined

- 根因：多轮编译未收敛；`\label`/`\cite` 键拼错或缺失；`.bib` 未跑 `bibtex`/`biber`；`\label` 放在了被计数环境之外。
- 定位：警告中给出的键名。
- 修法：
  - 先跑满 `pdflatex → bibtex/biber → pdflatex → pdflatex`。
  - 键名与 `.bib`/`\label` 逐字对齐（区分大小写）。
  - 收敛后仍有 `??`/`[?]` → 键确实缺失，补上。

## 3. 文件 / 宏包 / 字体缺失（File ... not found / I can't find file）

- 根因：`.tex`/`.bib`/图片/`.cls`/`.sty`/字体路径不对或未提供；宏包/字体未安装。
- 定位：报错给出的文件名与引用它的行。
- 修法：
  - 相对路径错误 → 用相对主文件的路径或放进 `\graphicspath`。
  - 宏包缺失 → 安装对应 TeX Live/CTAN 包，或改用等价已安装宏包（记录替代方案）。
  - 字体缺失 → 用 `fc-list` 查可用字体，换成可用字体并记录。

## 4. 数学环境错配（Missing $ inserted / Display math ... / Extra }, or forgotten $）

- 根因：数学模式 `$...$`、`\[...\]`、`equation`/`align` 未闭合或错配。
- 定位：`l.<line>` 附近缺少配对符号。
- 修法：逐行核对 `$`、`\(...\)`、`\[...\]`、`\begin{...}...\end{...}` 配对；编辑时成对输入。

## 5. 括号 / 分组不配对（Missing } inserted / Extra } / Runaway argument / Paragraph ended before）

- 根因：`{`/`}` 或 `\begin`/`\end` 不配对；命令的必需参数未闭合。
- 定位：报错行起向前追溯最近的未闭合分组。
- 修法：用编辑器括号高亮，从报错处向外核对；先补闭合再重编。

## 6. 环境错配（\begin{...} ended by \end{...} / Environment ... undefined）

- 根因：`\begin`/`\end` 名称不一致或嵌套错乱；环境未定义（缺宏包）。
- 定位：报错给出的两个环境名与行号。
- 修法：名称对齐；未定义环境补对应宏包（`amsthm`、`algorithm`、`tabularx` 等）。

## 7. 表格错误（Extra alignment tab / Misplaced \noalign / \caption outside float）

- 根因：列声明数与 `&` 数不符；`\hline`/`\toprule` 位置错误；`\caption` 不在 `table`/`figure` 内。
- 定位：报错行对应表格某行。
- 修法：
  - 列数 = 列声明数；漏写 `&` 或 `\\`。
  - `\toprule`/`\midrule`/`\bottomrule` 只放表格首行、分界、末行。
  - `\caption` 放进 `table`/`figure` 浮动环境。

## 8. 浮动体 / 表格过大（Too many unprocessed floats / Float too large / Dimension too large）

- 根因：浮动体堆积、表格/图片超宽超高、尺寸计算溢出。
- 定位：报错所指浮动体或尺寸。
- 修法：
  - 宽表改用 `tabularx`/`longtable`/`\resizebox`（先改列宽，缩放是最后手段）。
  - 加 `[!htbp]` 或 `\clearpage` 释放浮动体；不要用 `\resizebox` 掩盖列宽问题。

## 9. 编码与字体（Unicode character ... not set up / Font ... not loadable）

- 根因：源文件编码与 `inputenc` 声明不符；`pdflatex` 遇到 Unicode 字符（中文、特殊符号）而无支持。
- 定位：报错的字符码位。
- 修法：
  - 中文/`fontspec` 文档改用 `xelatex`/`lualatex` 编译。
  - `pdflatex` 文档统一 UTF-8 + `\usepackage[utf8]{inputenc}`，或用 LaTeX 命令替代裸 Unicode 符号。

## 10. 编译不收敛（Rerun / Label(s) may have changed / Citation ... on page ... undefined）

- 根因：引用计数/交叉引用需要再跑一轮。
- 修法：继续跑 `pdflatex`，直到 `Rerun` 消失；`.bib` 改动后重跑 `bibtex/biber` 再跑两遍 `pdflatex`。

## 通用纪律

- 改一处、编一次、看诊断，避免一次多处改动引入新错。
- 报错级联时先修第一个根因（通常修好它，后续多条消失）。
- 退出码 0 但存在 `Overfull \hbox`：检查正文是否溢出，可局部容忍的要记录到 `change_log`，不要静默忽略。
