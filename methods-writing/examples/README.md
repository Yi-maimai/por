# 最小调用示例（示意，非正式用例结果）

本示例演示一次"抽要素 → 写步骤 → 参数表 → 核验 → 复现清单"的最小流程。以下输出均为**示意**，不代表任何正式测试用例的结果。

## 输入

- 配置文件、日志、代码、数据说明、实验记录。

## 调用方式（假设技能目录为 `/skills/weekly-skill`）

```bash
# 1) （Agent 抽六要素、写步骤、生成参数表与复现清单，产出 /app/work/methods.md）

# 2) 校验六要素、参数来源、复现清单
python3 /skills/weekly-skill/scripts/check_methods.py --text /app/work/methods.md --out /app/work/check.json
```

## 示意输出

`check_methods.py`：

```
elements: steps=true setup=true params=true dataset=true baseline=true repro=true all_present=true
params: assignments=28 unsourced=4
repro: code_version=true environment=true seed=true command=true data_access=true all_present=true
```

## 预期产物

- `methods.md`：方法与实验章节成稿。
- `params.json`：带来源的参数表。
- `repro.json`：复现清单。
- `check.json`：六要素/参数来源/复现核验报告。
