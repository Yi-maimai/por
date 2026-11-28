# 断言关系类型受控词表

`predicate` 字段必须取自本词表（大小写不敏感）。选择最能表达原文断言方向的关系，不造新词。

## 因果 / 作用

- `causes` 导致
- `leads_to` 导向
- `results_in` 结果为
- `induces` 诱发
- `inhibits` 抑制
- `suppresses` 抑制（表达）
- `activates` 激活
- `mediates` 介导
- `regulates` 调控
- `modulates` 调节
- `contributes_to` 促进/贡献于

## 变化 / 比较

- `increases` 增加
- `decreases` 减少
- `reduces` 降低
- `improves` 改善
- `prevents` 预防
- `protects_against` 防护
- `equal_to` 等于
- `greater_than` 大于
- `less_than` 小于
- `differs_from` 不同于
- `compared_to` 相比

## 关联 / 结构 / 功能

- `correlates_with` 相关
- `associated_with` 关联
- `binds_to` 结合
- `interacts_with` 相互作用
- `expressed_in` 表达于
- `localized_to` 定位于
- `contains` 包含
- `requires` 需要
- `depends_on` 依赖
- `has_function` 具有功能
- `has_property` 具有性质
- `is_a` 是（类型）
- `part_of` 是…的一部分
- `encodes` 编码
- `transports` 转运
- `converts` 转化
- `measured_in` 以…计量

## 规则

- 否定关系用肯定的关系词 + `conditions`/`assertion` 中的否定标记表达，或保留原文否定词；不要把"无显著差异"写成"显著差异"。
- 不确定使用哪个关系时，选最接近原文字面含义的，并在 `confidence.basis` 说明。
