# 异常处置手册

顺序：**先定位，再处置，最后记录。** 任何一步都不能用猜测顶替事实。

## 0. 先做三件事

```bash
python scripts/parse.py --probe                       # 这台机器有什么后端
python scripts/parse.py --input paper.pdf --out out   # 跑一遍，看摘要
cat out/document.md | head -40                        # 人眼扫一眼
```

摘要里的 `failed_checks` 和 `uncertainty` 就是下面要处理的分支。

## 1. 抽不出任何文字

**现象**：`status=failed`，`backend_attempts` 里多个后端 `empty` 或 `unavailable`。

**判断**：
- 全部 `unavailable` → 环境没有 PDF 库，装 `pymupdf`；
- 全部 `empty` → 图片型/扫描件；
- 有 `failed` 且含 `encrypted` → 加密。

**处置**：

| 情况 | 做法 |
|-|-|
| 扫描件 | 先用 OCR（`ocr-tool`）出文本层，再拿 OCR 的文本/PDF 解析；OCR 结果要注明来源 |
| 加密 | 索取未加密版本；有密码时 `qpdf --decrypt in.pdf out.pdf` 后解析，`changes` 记一笔 |
| 字体无映射（乱码） | 文本能出来但 `text_health.replacement_ratio` 高；考虑 OCR 兜底，并在 `uncertainty` 写明页码 |

**禁止**：凭题注或常识把文字补全。

## 2. 只有纯文本后端（`geometry=false`）

**现象**：`document.geometry=false`，`status=partial`，`checks.geometry` 说明无坐标。

**后果**：分栏不可信、表格基本不可用、标题只靠编号与常见节名。

**处置**：
1. 首选安装几何后端：`pip install pymupdf`；
2. 装不上时，**明确接受降级**：结果里 `status=partial` 已表达，正文顺序按文本流；
3. 需要双栏论文的正文时，不要用降级结果做逐段引用——它会交错两栏。

## 3. 覆盖率低（`coverage_ratio < 0.98`）

**判断顺序**：
1. 打开 `document.md`，对比论文目录：缺的是正文、表格、还是公式？
2. 查 `removed_lines`：是不是页眉/页脚正则误伤了正文（例如首页的机构信息被当成页眉删掉）；
3. 查 `tables`：表格里的文字是否既没进表格也没进正文（说明表格区域没被排除干净）。

**处置**：

| 原因 | 做法 |
|-|-|
| 页眉阈值误伤 | 调 `layout._band()`（默认 7.5% / 92.5%），或用 `--backend` 换一个可给出更准 bbox 的后端 |
| 表格区域未识别 | 用 `--strict` 关闭对齐兜底再对照，确认是"没识别"还是"识别错" |
| 图内文字 | 图内文字本来就不在文本层（矢量字除外）；在 `uncertainty` 注明"图内文字未解析" |

## 4. 阅读顺序违规（`reading_order.violations > 0`）

**现象**：同一栏内存在 y 倒退。

**原因**：栏被切成三段以上（如页脚注释形成第三条"栏"），或通栏图注被误判成普通行。

**处置**：
1. 看 `document.json` 里该页的 `columns`；
2. 若是脚注挤出了假栏：把该页 `--strict`（跳过对齐表）或增大 `min_gap`（`layout.detect_columns`）；
3. 若是通栏元素被漏判：该行宽度是否 < 0.62 页宽？是的话它会参与分栏统计——在 `detect_columns` 前把这类行按"跨栏"处理。

**记录**：修正后重跑，`violations` 必须回到 0；不能靠"看起来对"。

## 5. 表格数量为 0，或表格明显错

**判断**：
- 论文里的表格是**三线表**（只有上下粗线 + 表头细线）→ 竖线缺失，`ruled` 建不出网格；
- 表是**图片** → 文本层里没有内容；
- 表跨页且第二页无重复表头 → 合并依赖 `cols` 相同，可能没合上。

**处置**：

| 情况 | 做法 |
|-|-|
| 三线表 | 依赖 `aligned` 兜底；若被跳过（行数/列数不足），手工放宽 `build_tables` 的阈值，并把 `confidence` 标 `low` |
| 图片表 | 结果里不产出表格，`uncertainty` 写"Table N 为图片，未解析"，不要凭肉眼抄数字 |
| 跨页续表 | 检查两页 `cols` 是否一致；不一致时不做合并，反而更安全 |

## 6. 章节树不对

**现象**：`sections` 里混进了正文首行，或标题漏了。

**判断**：看 `signals`。`["short"]` 单独成立不会过阈值（0.5），所以漏检通常是字号信息缺失（后端无字体）。

**处置**：
- 有字体后端：确认 `body_font_size` 估计是否被图注拉低；
- 无字体后端：靠编号规则（`1 Introduction`、`2.1 Methods`）兜底，若论文用无编号标题，就只能人工补，并在 `uncertainty` 说明。

## 7. 公式乱码或上下标丢失

**判断**：`equations[].confidence` 为 `medium/low`，或 `scripts` 为空但 `raw` 里明显有指数。

**处置**：
- 字号差 < 18% 时上下标判定会失效（`_span_script` 阈值 0.82）→ 保留 `raw`，让下游按原文处理；
- 符号字体（Symbol/MTExtra）按 `SYMBOL_MAP` 映射常见希腊字母，映射不到的字符原样保留，不猜。

## 8. 重复段落（`duplicates`）

**原因**：跨页重叠抽取，或双栏页的两栏被当成同一顺序抽了两遍。

**处置**：确认 `bbox` 不同页不同位置后再删；如果确实重复，说明分栏/分页边界有问题，回到第 4 节。

## 9. 页眉泄漏（`furniture_leak.leaked` 非空）

**原因**：页眉不在上下带内（例如首页的期刊信息在正文区），或重复次数不足以被判定为页眉（<50% 页）。

**处置**：把该文本加入 `furniture` 的显式清单，或在 `document.md` 手工剔除并记录。**不要**为了"干净"删掉可能属于正文的文本。

## 10. 交付前最后一遍

```bash
python scripts/selftest.py            # 逻辑没退化
```
然后按 `SKILL.md` 的自查清单逐条过。降级就写降级——评审看的是"你说的与做出来的是否一致"。
