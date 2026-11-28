# 引用制式与字段映射

## 引用制式

| 制式 | 正文 | 文末列表 | 上标/样式 |
|---|---|---|---|
| 顺序编码制 | `[1]` `[1,3]` `[1–3]` | 按引用顺序编号 | 通常上标 |
| 著者—出版年制 | `(Smith, 2020)` / `Smith et al. (2020)` | 按作者字母序 | 括号内 |

## 统一 JSON 字段（中间格式）

```json
{"id": "…", "title": "…", "authors": ["…"], "year": "…", "doi": "…",
 "journal": "…", "volume": "…", "pages": "…", "type": "journal|conference|preprint|book|thesis"}
```

## 各来源字段映射

| 统一字段 | BibTeX | RIS | EndNote | CNKI 导出 |
|---|---|---|---|---|
| title | title | T1 | Title | 题名 |
| authors | author | AU/A1 | Author | 作者 |
| year | year | PY | Year | 年份 |
| doi | doi | DO | DOI | DOI |
| journal | journal/booktitle | JO/JF | Journal | 刊名 |
| volume | volume | VL | Volume | 卷 |
| pages | pages | SP/EP | Pages | 页码 |
| type | entrytype | TY | Reference Type | 文献类型 |

## 目标规范要点（GB/T 7714—2015 / APA 7）

- GB/T 7714：作者（≤3 全列，>3 列前 3 + "等"），题名，[文献类型标识]，刊名，年，卷(期): 页码。
- APA 7：作者姓氏+首字母，年份括号内，题名句首大写，卷斜体，DOI 以 https://doi.org/ 形式。
- 中英文混排与标点按规范；缺字段显式标注，不补造。
