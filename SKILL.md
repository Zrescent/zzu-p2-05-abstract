---
name: graphical-abstract
description: >
  Build or revise a single-page graphical abstract (研究问题→方法→核心结果→结论)
  from a fixed research case (case.json, task.md, papers/figures/data). Use when the
  task is to produce or edit a one-page research summary figure with a claim-first,
  evidence-backed workflow, claim↔element traceability, layered editable SVG plus
  real PNG/PDF exports, and source/version/export-check records. Do not use for
  ordinary multi-panel data charts (use a chart skill), poster/cover art, or for
  tasks that only need prose or a bare PNG with no editable source.
---

# Graphical Abstract（图形摘要）Skill

把一份研究材料压缩成**单页、可核验、可继续编辑**的图形摘要。目标不是「画得好看」，
而是三件可检查的事：①每个实体/关系/数值能追到来源材料；②同样输入稳定复现出结构
一致的图；③交付分层可编辑 SVG + 真实 PNG/PDF + 来源/版本/导出检查记录。

关键原则：**先列主张，再画图**。把「抽取与科学判断」和「确定性绘制/导出/校验」分开。
科学判断（主张、证据、强弱、取舍、方向）由你（执行 Agent）写成 `claims.json` 与
`spec.json`；渲染、导出、复核、局部改图、结果组装全部交给 `scripts/` 下的确定性脚本。

## 运行时路径（评测环境固定）

- 输入：`/input/case.json`、`/input/task.md`、论文/图/数据等实际材料。
- 依赖清单：`/input/environment/resources.yaml`（先读，按实际可用工具选后端）。
- 技能根：`/skills/weekly-skill`（脚本在 `scripts/`，参考在 `references/`，模板在 `assets/`）。
- 工作目录：`/app/work`（中间产物）。成品目录：`/app/output`（成品 + result.json）。
- 所有脚本用 `python3 /skills/weekly-skill/scripts/<name>.py ...` 运行；脚本内部按
  自身位置解析资源，不依赖进程工作目录。

## 执行顺序（每步都要做，做完再进下一步）

### 第 0 步：读输入，列检查表（不要凭题名/领域标签补造内容）

```bash
python3 /skills/weekly-skill/scripts/list_inputs.py /input
```

读全 `case.json` 与 `task.md` 原文，然后读实际材料（PDF 用 pdftotext 或已有解析层，
图和表格要打开看）。建立检查表：

- 原始材料清单、编辑范围、禁止改动项。
- `output_contract` 的每个字段与约束（画布尺寸、目标格式、必交付文件、比例尺/单位要求）。
- 本案例是「从材料新建摘要」还是「编辑已有图稿」（判断依据：材料里是否给了起始 SVG/图稿）。

材料缺失、冲突、无法判定分别记录；**不以文件名或领域标签猜测内容**。

### 第 1 步：写 claims.json（候选主张 + 证据 + 限定 + 取舍）

在 `/app/work/claims.json` 写候选主张列表，字段见
`references/spec_schema.md` 第 1 节。至少覆盖：研究问题、方法/机制、核心结果、结论。

每条主张写清 `statement / evidence / source / strength / limitation / tradeoff`，
以及 `direction`（increase/decrease/no_change/unknown）。核心结果必须能从来源材料
定位到具体图表/表格行列；找不到就降级（见 `references/encoding_rules.md` 第 5 节），
不要编造数值。**只标一条 `is_key:true`**（全页唯一核心结果）。

### 第 2 步：写 spec.json（主张→图元映射）

在 `/app/work/spec.json` 写映射，字段见 `references/spec_schema.md` 第 2 节与
`references/encoding_rules.md`。要点：

- `meta.reading_order` 默认 `["question","method","result","conclusion"]`；
  `meta.layout` 用 `row` 或 `grid`。面板可省略 x/y/w/h，脚本按阅读顺序自动均分布局。
- 每个元素带 `id`、`layer`、`claim_ids`、`source`、`evidence_status`（data/schematic/missing）。
- 数据元素带 `value/unit/group/encoding`；机制方向用 `relations[].type`（见 schema 2.2）。
- `highlight.claim_id` 指向 `is_key` 的主张，脚本画高亮框并标「核心结果（有证据）」。
- 颜色用 `assets/palette.json`；画布与字号预设用 `assets/layout_presets.json`。
- 只有来源给了比例尺才写 `scalebar`；来源没给就 `null` 并在 limitations 里说明。

参考 `examples/spec_example.json` 看最小可渲染结构（该文件是合成示例，不是正式答案）。

### 第 3 步：渲染 + 导出（确定性脚本）

```bash
python3 /skills/weekly-skill/scripts/render_abstract.py /app/work/spec.json /app/work/abstract.svg
python3 /skills/weekly-skill/scripts/export_figures.py /app/work/abstract.svg /app/work/spec.json /app/work/abstract.png /app/work/abstract.pdf 300
```

- 编辑模式（材料给了起始图稿且任务要求局部改动）改用：
  `python3 /skills/weekly-skill/scripts/apply_edits.py <原始.svg> /app/work/edits.json /app/work/abstract.svg`
  再对结果跑 export。edits 字段见 `references/spec_schema.md` 第 3 节。
- 导出失败时读 `export_log.json`，按 `references/troubleshooting.md` 换后端或降级。

### 第 4 步：复核（校验 + 缩略图）

```bash
python3 /skills/weekly-skill/scripts/validate_abstract.py /app/work/spec.json /app/work/abstract.svg /app/work/claims.json /app/work
```

读 `check_report.json`：error 必须修复（尤其「相关被画成因果」「图例缺组」「超出画布」
「字号过小」）；warning 逐条判断。缩略图 `thumbnail.png` 用于肉眼复查小尺寸可读性。
改动 spec 后只需重跑 render + validate；画布/内容变了再重导 PNG/PDF。

### 第 5 步：写 result_extra.json 并交付

在 `/app/work/result_extra.json` 写科学判断，字段见 `references/spec_schema.md` 第 4 节：
`status / main_result / sources / uncertainty / limitations / changes`。然后：

```bash
python3 /skills/weekly-skill/scripts/make_result.py /input/case.json /app/work /app/output /app/work/result_extra.json
```

`make_result.py` 把 `case_id` 与 `output_contract` **原样**复制进 `/app/output/result.json`，
合并 claims、check 摘要、export 后端、edit_log，并复制 SVG/PNG/PDF/thumbnail/claims/spec
等成品到 `/app/output`。缺文件时写入 `missing` 与 `limitations`，不伪造状态。

## 脚本接口速查

| 脚本 | 作用 | 退出码非 0 的含义 |
|---|---|---|
| `list_inputs.py /input` | 枚举输入并打印 case.json/task.md 全文 | 目录不存在 |
| `render_abstract.py SPEC [OUT.svg]` | spec→分层 SVG | 参数缺失 |
| `export_figures.py SVG [SPEC] [PNG] [PDF] [DPI]` | SVG→PNG/PDF（后端级联） | 所有后端失败 |
| `validate_abstract.py SPEC [SVG] [CLAIMS] [WORKDIR]` | 校验+缩略图，写 check_report.json | 存在 error |
| `apply_edits.py SVG EDITS.json [OUT.svg]` | 局部改图，写 edit_log.json | 有 edit 失败 |
| `make_result.py CASE WORK OUT [EXTRA]` | 组装 result.json 并复制成品 | 参数缺失 |

依赖：核心脚本只用 Python 3 标准库。PNG/PDF 导出需 `cairosvg`（或 rsvg-convert /
inkscape / svglib+reportlab 任一），脚本自动探测并降级；不强制某个后端。

## 失败与降级

- **材料缺关键数值/方向/组别/单位/比例尺**：按 `references/encoding_rules.md` 第 5 节
  逐级降级，写入 `uncertainty` 与 `limitations`，绝不编造。
- **相关≠因果**：来源只给相关时用虚线无箭头 + `strength:"association"`，写 `causality_note`。
- **字体/中文/导出失败**：见 `references/troubleshooting.md`。全部后端失败时只交付 SVG，
  `result.json.missing` 明确写 PNG/PDF，`export.success=false`。
- **部分完成**：`status:"partial"`，`missing` 列缺口，`limitations` 说明原因。

## 自查（交付前）

对照 `references/troubleshooting.md` 第 4 节清单逐项过：case_id/output_contract 原样、
claim↔element 双向可核验、五项硬约束（方向/量纲/组别/比例尺/图例）、三类视觉区分、
唯一核心结果高亮、SVG 分层可编辑、PNG 分辨率与 PDF 尺寸一致、缺证降级已记录。

**禁止**：编造来源材料里没有的数字/方向/组别/得分/增益；把相关写成因果；输出只有位图；
用预制答案或正式案例结果冒充实际运行。
