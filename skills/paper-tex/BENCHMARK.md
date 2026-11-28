# 对照与增益（可复现）

本 Skill 的承诺是"每个问题定位到 `文件:行号`，并且不假装能编译"。下面的数字由仓库内命令直接产出。

## 怎么复现

```bash
python scripts/selftest.py              # 33 项自检（含 13 个注入缺陷）
python scripts/bench.py                 # 缺陷检出统计（JSON）
python scripts/check_tex.py --root <工程> --compile off              # 本 Skill
python scripts/check_tex.py --root <工程> --compile off --baseline   # 关掉全部检查
```

## 与"不加载本 Skill"的对照

| 指标 | 无 Skill（baseline） | 加载本 Skill |
|-|-|-|
| 注入缺陷检出数 | **0 / 13** | **13 / 13** |
| 自检通过 | — | 33 / 33 |
| 干净工程被接受（不误报） | 全部接受（因为没有检查） | 25 项全部接受 |
| 运行时间 | — | 约 0.8 s |

13 个缺陷都是 LaTeX 里真实会卡住人的那一类，每一条都带 `文件:行号`：

- 括号不配对 / 环境不匹配 / `$` 不成对
- `\ref` 指向不存在的 label / 重复 label
- `\cite` 没有 bib 条目
- 用了 `\toprule` 却没加载 `booktabs`
- 文本模式下的 `&`
- **`3.57%` 把后面半句注释掉**（编译通过、内容丢失）
- 图文件不存在 / 缺必须项（abstract 等）/ 缺 `build.json` / 轮次不足

baseline 的差别不是"少查了几条"，而是：其中 `comment_swallows_text` 这一条**根本不会报错**——编译成功，句子没了。没有这个检查，作者只会看到一段读起来有点短的正文。

## 编译这件事的诚实说明

本机没有 TeX 引擎，`compile.verified = false`，报告里会明说"只做了静态检查"。有引擎时 `--compile auto` 会真编译并解析日志。**静态检查不等于编译通过**，这条写在 SKILL.md 的限制里。

## 边界

- 13 条是我构造的缺陷，不是评审的固定案例。
- 静态检查抓不住宏展开、字体缺失、宏包冲突、页数超限。
- `build_tex.py` 生成的图是占位 PDF，投稿前必须替换。
