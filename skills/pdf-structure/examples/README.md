# 示例（示意，不是正式案例结果）

本目录不含预置的"标准答案"。示例以两种方式存在：

1. **自检内置的合成文档**（`scripts/selftest.py` 的 `build_doc()`）：三页、双栏、页眉页码、一张线框表、一个带编号的公式、一条图注。它的作用是验证"分栏顺序、表格网格、公式编号"这些判断逻辑，不需要任何 PDF。
2. **一段真实降级路径的实测记录**（见下文），说明没有几何后端时结果长什么样。

## 跑自检

```bash
python scripts/selftest.py
# 38/38 checks passed
```

自检断言的不只是"没崩"，而是具体判断：

```
PASS  header detected
PASS  page number detected
PASS  two columns detected
PASS  gutter between columns
PASS  spanning title comes first
PASS  left column precedes right column
PASS  hyphenated word rejoined
PASS  CJK joined without a space
PASS  numbered headings found
PASS  two reference entries split
PASS  table has 3 rows / 2 cols
PASS  superscript restored
PASS  full coverage when everything is accounted
PASS  pipeline found the ruled table
PASS  pipeline dropped the header
PASS  markdown keeps table
```

## 示意输出（**示例**，取自上文的合成文档）

```json
{
  "status": "ok",
  "document": {"pages": 3, "backend": "pymupdf", "geometry": true,
               "body_font_size": 10.0, "columns_detected": [2, 2, 2]},
  "sections": [{"id": "sec2", "title": "1 Introduction", "number": "1", "level": 1,
                "page": 1, "confidence": 0.5, "signals": ["numbering:1", "size+20%"]}],
  "tables": [{"id": "tab1", "page": 2, "rows": 3, "cols": 2, "method": "ruled",
              "confidence": "high",
              "cells": [[{"text": "Sample"}, {"text": "Value"}],
                        [{"text": "A"}, {"text": "1.5"}],
                        [{"text": "B"}, {"text": "2.5"}]]}],
  "equations": [{"id": "eq001", "number": "1", "page": 3,
                 "raw": "E = m c2 (1)", "markdown": "E = m c<sup>2</sup> (1)"}],
  "checks": {"status": "passed",
             "checks": {"coverage": {"coverage_ratio": 1.0, "pass": true},
                        "reading_order": {"violations": 0, "pass": true}}}
}
```

## 真实降级路径的实测（**示例**）

用 `pypdf`（无坐标）解析一份 8 页 PPT 导出的 PDF：

```json
{
  "status": "partial",
  "backend": "text-only",
  "pages": 8,
  "coverage": {"chars_in_pdf_text_layer": 668, "chars_accounted": 668,
               "coverage_ratio": 1.0, "pass": true},
  "failed_checks": ["sections", "geometry"],
  "uncertainty": [
    "no line coordinates available from backend 'text-only': column order cannot be recovered, text follows the PDF content stream",
    "backend 'text-only' carries no font metrics: heading detection relies on numbering and known section names only",
    "no reference list detected (no 'References' heading found)"
  ]
}
```

这段输出正好说明设计意图：**降级不是失败，隐瞒降级才是。** 覆盖率仍是 1.0（一个字没丢），但无坐标导致分栏与章节不可信，于是 `status` 判为 `partial` 并逐条列出原因。

## 换成自己的论文

```bash
python scripts/parse.py --input your-paper.pdf --out out
python scripts/parse.py --probe        # 若 best_available 是 text-only，先装 pymupdf
```

解析后按 `SKILL.md` 的"质检回路"检查四件事：覆盖率、顺序违规、页眉泄漏、表格置信度。
