# 视觉编码与降级规则（执行 Agent 必读）

图上每一个图元都要回到一条 `claim`。做图前先问：这条信息是「数据」还是「示意」？
来源材料有没有对应数字、方向、组别、单位？

## 1. 主张 → 图元映射

| 想表达 | 用哪个图元 | 必填字段 | 常犯错误 |
|---|---|---|---|
| 组间差异的数值 | `rect`（柱）+ `encoding:"length"` | `value`,`unit`,`group` | 柱高与数值不符、缺单位 |
| 连续趋势 | `polyline`/`path` | `value`,`unit` | 把相关画成因果 |
| 点/样本分布 | `circle` + `encoding:"position"` | `group`,`value`,`unit` | 未标样本量 |
| 面积/占比 | `circle`/`rect` + `encoding:"area"` | `value`,`unit` | 用直径当面积 |
| 分类颜色 | `fill` 用分类色 | `group` + legend 条目 | 图例颜色与数据不一致 |
| 机制/通路方向 | `relations[].type` | `from`,`to`,`type` | 抑制画成激活、上下游颠倒 |
| 研究对象/实体 | `node` | `text`（实体名，用规范名） | 基因/蛋白/物种名拼错 |
| 比例尺 | `scalebar` | `length`,`unit`,`pixel_length`,`source` | 有显微图却不放比例尺 |

## 2. 方向、量纲、组别、比例尺、图例五项硬约束

1. **方向**：激活/促进用实心三角箭头；抑制/阻断用 T 形端；仅相关用虚线无箭头。
   `strength=correlation_only|association` 的主张若被画成 `activation/causation`
   箭头，校验脚本直接判错。
2. **量纲**：数值必须带 `unit`；同一面板同一量纲不要混用 mg/mL 与 g/L。
3. **组别**：数据元素的 `group` 必须与 `legend[].group` 一一对应；少图例判错，
   多图例判警告。
4. **比例尺**：凡有显微图/结构图且来源给了比例尺，必须原样保留长度与单位；
   来源没给比例尺就明确写「缺失」，不要自己估。
5. **图例**：颜色、标记形状、单位与数据编码一致；色觉友好见 palette.json。

## 3. 相关 ≠ 因果

- 来源材料只报告「A 与 B 相关/伴随变化」时，画虚线、无箭头，`strength` 用
  `association` 或 `correlation_only`，并在 `causality_note` 写明。
- 只有来源明确写了「A 引起/导致/促进/抑制 B」才可用因果箭头。
- 因果方向以来源语句为准：箭头从因到果。中文「B 被 A 抑制」方向仍是 A→B（T 端）。

## 4. 示意 vs 数据

- **数据（data）**：来源有数值/统计/图像证据，画实线实底，带真实数值与单位。
- **示意（schematic）**：结构、机制、流程的概括，无逐项数值；画虚线/浅色，
  `evidence_status:"schematic"`，不得伪造数字标签。
- **缺证据（missing）**：图面某块信息来源找不到；画灰色虚线占位并写进
  `limitations`，不要用编造值补上。

渲染脚本会在页底自动加一行图例说明区分这三类。

## 5. 缺证降级（必须可复现）

当某条「核心结果」在来源材料里找不到数值、方向或组别时，按顺序降级：

1. 数值缺失但方向可判 → 只画方向箭头/趋势，不画具体柱高与数字，`strength:"inferred"`。
2. 方向也判不了 → 改为无方向的中性关系（虚线），`strength:"association"`。
3. 整条主张证据不足 → 不占核心位置，放到结论/展望区作「待验证」灰框，
   `evidence_status:"missing"`，并在 result.json 的 `uncertainty` 记录。
4. 比例尺/单位缺失 → 不绘制该标注，`limitations` 写「来源未提供」。

任何降级都要写进 `changes` 或 `limitations`，不能悄悄改。

## 6. 版式与阅读顺序

- 默认四区 `question → method → result → conclusion`，按 `reading_order` 编号。
- `meta.layout` 用 `row`（≤4 面板横排）或 `grid`（>4 或方形画布 2×2）。
- 面板不写 x/y/w/h 时，渲染脚本按阅读顺序自动均分布局。
- 唯一「核心结果」放第三位并用 `highlight` 高亮，别让页面有三个焦点。
- 小字号：以目标物理尺寸换算，正文 ≥ 7 pt、注释 ≥ 6 pt（见 layout_presets.json）。

## 7. 颜色

使用 `assets/palette.json`：分类色用 Okabe-Ito 色盲安全色；示意用灰；高亮用
`#C1272D`。避免「红绿编码同一连续变量」；每类颜色都要能灰度区分（查看
`grayscale_l` 值是否拉开）。
