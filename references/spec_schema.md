# spec.json / claims.json / edits.json 字段参考

渲染脚本只做确定性工作：按 `spec.json` 生成分层 SVG、按 `edits.json` 局部改图、
按 `check_report.json` 复核。科学判断（主张、证据、强弱、取舍）由执行 Agent 写进
`claims.json` 与 `spec.json`，脚本不替你做判断。所有路径在 /app/work 下生成。

## 1. claims.json —— 候选主张与证据（先写这个）

先列主张，再画图。每条主张都要能回答「图上为什么这样画」。

```json
[
  {
    "id": "c1",
    "statement": "处理组存活率高于对照组（45.2% vs 18.6%）",
    "evidence": "fig3A 柱状图；table2 第3行第2列",
    "source": {"ref": "figure03", "location": "3A / Table 2 row 3"},
    "strength": "measured | inferred | hypothesis | correlation_only | association",
    "limitation": "n=8，未报告置信区间",
    "tradeoff": "为了单页可读，只保留主效应，未画交互项",
    "direction": "increase | decrease | no_change | unknown",
    "is_key": true,
    "causality_note": "相关，非因果（未做机制实验）"
  }
]
```

字段说明：
- `strength`：`measured`（来源有数值）、`inferred`（从来源推断）、
  `hypothesis`（作者提出但未验证）、`correlation_only` / `association`
  （只观察到相关/关联，禁止画成因果箭头）。
- `direction`：编码方向时用，渲染脚本和校验脚本据此核对箭头方向与正负号。
- `is_key`：整页只突出一个「有证据的结果」，把它标为 true。`spec.json.highlight`
  指向它，渲染脚本给它加高亮框并标「核心结果（有证据）」。
- `causality_note`：来源材料若只给相关，务必写清，校验脚本会把
  `correlation_only` 主张被画成 activation/causation 箭头判为错误。

## 2. spec.json —— 主张到图元的映射

```json
{
  "schema_version": "1.0",
  "meta": {
    "title": "研究问题一句话",
    "description": "供 SVG <desc> 使用",
    "reading_order": ["question", "method", "result", "conclusion"],
    "layout": "row | grid",
    "requires_scalebar": false,
    "min_font_pt": 7.0
  },
  "canvas": {"width": 1800, "height": 1200, "dpi": 300,
             "physical": {"width_in": 6.0, "height_in": 4.0},
             "background": "#ffffff",
             "font_family": "DejaVu Sans, Arial, 'Noto Sans CJK SC', sans-serif"},
  "highlight": {"claim_id": "c3", "label": "核心结果（有证据）", "color": "#C1272D"},
  "panels": [
    {"id": "result", "label": "Result", "title": "核心结果",
     "x": 0, "y": 130, "w": 400, "h": 1000, "kind": "data|schematic|flow|mixed",
     "badge": 3, "fill": "#ffffff", "stroke": "#888888"}
  ],
  "elements": [
    {"id": "bar_treat", "type": "rect", "layer": "data",
     "x": 100, "y": 600, "w": 60, "h": 220,
     "fill": "#0072B2", "stroke": "#333333", "stroke_width": 1.5,
     "claim_ids": ["c3"], "source": {"ref": "figure03", "location": "3A"},
     "group": "treated", "value": 45.2, "unit": "%", "encoding": "length",
     "evidence_status": "data", "role": "result"}
  ],
  "relations": [
    {"id": "r1", "from": "node_x", "to": "node_y", "type": "activation",
     "label": "磷酸化", "claim_ids": ["c2"],
     "source": {"ref": "figure03", "location": "3B"},
     "evidence_status": "schematic"}
  ],
  "legend": [
    {"group": "treated", "label": "处理组", "color": "#0072B2",
     "symbol": "rect", "unit": "%", "n": 8,
     "source": {"ref": "table2", "location": "row 3"}}
  ],
  "scalebar": {"length": 10, "unit": "µm", "pixel_length": 200,
               "x": 100, "y": 900, "label": "10 µm",
               "source": {"ref": "figure03", "location": "3B scale bar"}},
  "legend_layout": {"x": 70, "y": 1130, "step": 30}
}
```

### 2.1 元素 type 与几何字段

| type | 几何字段 | 说明 |
|---|---|---|
| `rect` | x,y,w,h,(rx) | 矩形；rx 圆角 |
| `circle` | cx,cy,r | 圆 |
| `ellipse` | cx,cy,rx,ry | 椭圆 |
| `line` | x1,y1,x2,y2 | 线段 |
| `polyline` / `polygon` | points=[[x,y],...] | 折线/多边形 |
| `path` | d="M... L..." | 路径；`path_fill` 控制填充 |
| `image` | x,y,w,h,href | 嵌图；本地 href 会被 base64 内嵌 |
| `node` | x,y,w,h,text | 便捷：圆角矩形 + 居中文字 |
| `text` | x,y,text | 文本；text_anchor/baseline 可选 |
| `arrow` | x1,y1,x2,y2,relation | 独立箭头，不依赖元素 id |

通用字段：`id`、`layer`、`fill`、`stroke`、`stroke_width`、`opacity`、
`dash`（如 "4,4"）、`claim_ids`、`source`、`group`、`value`、`unit`、
`encoding`（length/position/area/color/opacity/width）、`error`、
`evidence_status`（data/schematic/missing）、`role`、
`font_size`、`font_weight`、`font_family`、`text_fill`、`text_anchor`。

### 2.2 relation type 与箭头语义（校验脚本据此核对）

| type | 图形 | 含义 |
|---|---|---|
| `activation` / `stimulates` / `promotes` | 实线实心三角箭头 | 激活/促进 |
| `inhibition` / `suppresses` / `blocks` | 实线 T 形端 | 抑制/阻断 |
| `flow` / `process` | 实线箭头 | 流程/转化，非因果 |
| `causation` / `leads_to` | 实线箭头 + 标注 | 因果 |
| `association` / `correlation` | 虚线、无箭头 | 相关/关联，禁止画成因果箭头 |
| `conversion` | 实线箭头 | 物质/形态转化 |

`points` 可显式给折线端点；不给时脚本按 from/to 元素中心自动连直线。

### 2.3 视觉约定（自动应用）

- `evidence_status="data"`：实线实底、真实数值+单位。
- `evidence_status="schematic"`：自动加虚线描边，标 `data-status="schematic"`。
- `evidence_status="missing"`：灰色虚线占位，降级，写入 limitations。
- 页底自动加一行图例说明区分「实线=数据 / 虚线=示意 / 灰框=缺证据」。
- `highlight.claim_id` 指向的元素的包围盒会被高亮框圈出。

## 3. edits.json —— 原图局部改动

编辑已有 SVG 时使用，保留其余所有元素：

```json
{
  "edits": [
    {"op": "set_text", "target": "gene_label", "text": "TP53", "reason": "修正基因名"},
    {"op": "set_attr", "target": "bar_treat", "attr": "fill", "value": "#0072B2", "reason": "对齐图例"},
    {"op": "replace_text", "find": "Bax", "replace": "BAX", "reason": "统一蛋白名"},
    {"op": "translate", "target": "node_x", "dx": 0, "dy": 20, "reason": "避让"},
    {"op": "remove", "target": "unused_arrow", "reason": "来源材料无此关系"},
    {"op": "insert_after", "after": "node_x", "xml": "<g id=\"new\">...</g>", "reason": "补一个实体"}
  ]
}
```

## 4. result_extra.json —— 交给 make_result.py 的科学判断

```json
{
  "status": "success | partial | failed",
  "main_result": {
    "title": "单页摘要标题",
    "reading_order": ["question", "method", "result", "conclusion"],
    "key_result": {"claim_id": "c3", "statement": "...", "evidence": "...",
                   "encoding": "length", "direction": "increase", "unit": "%",
                   "group": "treated"}
  },
  "sources": [{"ref": "figure03", "location": "3A", "used_for": "core result bar"}],
  "uncertainty": [{"claim_id": "c2", "note": "方向来自推断，未见直接机制实验"}],
  "limitations": ["scale bar 在来源材料中缺失，未绘制"],
  "changes": [{"from": "原始图例色 #ff0000", "to": "#0072B2", "reason": "红绿色盲适配"}],
  "notes": "……"
}
```

`make_result.py` 会把 case_id 与 output_contract 原样从 case.json 复制进
result.json，并合并上述字段、claims 列表、check_report 摘要、export 后端与
edit_log。缺文件时明确写入 `missing` 与 `limitations`，不编造状态。
