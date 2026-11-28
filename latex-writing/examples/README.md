# 最小调用示例（示意，非正式用例结果）

本示例演示一次完整的"编译 → 诊断 → 核对"最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 源文件：`examples/minimal/main.tex`（含一个编号公式 `\label{eq:energy}`、一个三线表 `\label{tab:energy}`、一处 `\eqref`/`\ref` 与一条 `thebibliography` 引用）。

## 调用方式

```bash
# 1) 盘点环境（假设技能目录为 /skills/weekly-skill）
bash /skills/weekly-skill/scripts/check_environment.sh /app/work/build.env.log

# 2) 编译（自动检测引擎 pdflatex、无 bib 工具，多轮跑满）
bash /skills/weekly-skill/scripts/compile.sh /app/work/main.tex --outdir /app/work/build \
  2>&1 | tee /app/work/build.log

# 3) 解析日志，定位残留错误/警告
python3 /skills/weekly-skill/scripts/diagnose.py /app/work/build/build.log
```

## 示意输出

`compile.sh` 尾部：

```
compile.sh: engine=pdflatex bib=none outdir=/app/work/build
compile.sh: using latexmk (-pdf)
compile.sh: log errors=0 warnings=0 fatal=0 undef=0
compile.sh: SUCCESS (/app/work/build/main.pdf)
```

`diagnose.py`：

```
diagnose.py: 0 errors, 0 warnings
diagnose.py: no errors or warnings detected
```

## 预期产物

- `/app/work/build/main.pdf`：编译产物。
- `/app/work/build/build.log`：编译日志（可复现证据）。
- 用 `pdf-text-tool` 抽取文本、`pdf-render-tool` 出 PNG 后，确认公式编号 `(1)`、表编号 `Table 1`、正文 `Equation (1)` / `Table 1` 交叉引用均已解析，无 `??`。
