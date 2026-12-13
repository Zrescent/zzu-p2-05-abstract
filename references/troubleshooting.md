# 失败分支与导出检查

## 1. 导出后端与依赖

`export_figures.py` 按顺序尝试，成功即停：

1. **cairosvg**（Python，pip install cairosvg）：SVG→PNG 与 SVG→PDF 都支持，最省事。
2. **rsvg-convert** / **inkscape**（系统二进制）：`shutil.which` 探测。
3. **svglib + reportlab**（pip install svglib reportlab）：先出 PDF，再 `pdftoppm` 出 PNG。
4. 全部失败：只交付 SVG，`export.success=false`，`result.json` 的 `missing` 写 PNG/PDF，
   并在 `export.errors` 记录每个后端失败原因。**不要**伪造渲染成功的状态。

运行前先读 `environment/resources.yaml` 看官方预装了哪些工具；按实际可用后端选。
依赖安装在 /app 环境里自行 `pip install`，脚本不强依赖某个后端。

## 2. 字体与中文

- SVG 字体族默认 `DejaVu Sans, Arial, 'Noto Sans CJK SC', 'WenQuanYi Micro Hei', sans-serif`。
- 图中出现中文时，导出依赖系统装了 CJK 字体；没装会渲染成方框。
  `validate_abstract.py` 会统计非 ASCII 文本并提示「verify CJK font」。
- 应对：优先用英文标注；必须中文时，确认环境有 Noto Sans CJK SC / WenQuanYi，
  或用 `fc-list :lang=zh` 检查；仍不行就把中文标签改用拉丁转写并在图注保留中文。
- 文字始终是可编辑 `<text>`，不要转成 path（转曲线就失去了「可编辑源文件」）。

## 3. 常见失败与处置

| 症状 | 检查 | 处置 |
|---|---|---|
| 元素超出画布 | validate 报 `bbox outside canvas` | 缩小/平移，或加面板自动布局 |
| 字号过小 | validate 报 `below N pt` | 按 layout_presets 提升字号或缩小物理尺寸 |
| 图例缺组 | `data groups without legend` | 补 legend 条目或去掉未用组 |
| 相关被画成因果 | `correlation ... drawn as causation` | relation.type 改 association + 虚线 |
| 无比例尺 | `image element but no scale bar` | 来源有就补，没有就写 limitations |
| 导出失败 | export.errors 各后端报错 | 换后端，或只交付 SVG 并写明 |
| 元素重叠 | validate 报 `overlap` | 平移元素或改用 grid 布局 |

## 4. 复核清单（交付前逐项过）

- [ ] `result.json` 含原样 `case_id` 与 `output_contract` 全部字段。
- [ ] 每个关键元素有 `data-claim`、`data-source`；每条 claim 至少映射到一个元素。
- [ ] 方向、单位、组别、比例尺、图例五项与来源一致。
- [ ] `data` / `schematic` / `missing` 三类视觉区分可见。
- [ ] 唯一核心结果被 `highlight` 圈出，其余信息不抢焦点。
- [ ] SVG 分层 `<g id="layer-*">`、元素 `id`、文字可编辑。
- [ ] PNG 分辨率、PDF 页面尺寸与 `spec.canvas.physical` 一致（见 export_log）。
- [ ] `check_report.passed=true`（或所有 error 都有合理解释）。
- [ ] 缺证降级、不确定、修改都已写入 result.json，未编造得分/增益。

## 5. 预算内自保

- 尽早跑通 render→export→validate→make_result 并落盘首版 result.json，再逐项改。
- 每次改 spec 只重跑 render + validate；只有 spec/画布变了才重导 PNG/PDF。
- 单次运行 64 次模型请求、900 秒：把时间留给「读材料→写 claims/spec→复核」，
  渲染/导出/校验交给脚本，不逐像素手工调。
