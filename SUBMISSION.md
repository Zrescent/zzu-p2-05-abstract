# Graphical Abstract（图形摘要）Skill 提交说明

题目：05 Graphical Abstract（图形摘要）｜郑大第二期
工作契约：`graphical_abstract`。交付单页图形摘要，保留可编辑来源。

## 一、好任务：为什么这个问题值得做成 Skill

图形摘要是论文、基金与汇报里**最容易被快速浏览、也最容易被误读的一页**。它要在
单页内把「研究问题—方法—核心结果—结论」压缩成自洽视觉语言，同时能回到原始数据、
机制描述和实验记录逐项核对。

现有 Agent 的失败高度集中且不可见：实体张冠李戴、通路方向/因果相反、图例颜色与
数据编码不对应、同样输入两次运行版式完全不同、只留 PNG 说不清每个箭头从哪来、
图中数字在来源里找不到、画布溢出/字号过小/字体被替换后只能整张重画。

本题的三件可检验标准，正好把上述失败变成可自动化、可复核的验收点：

1. 每个实体、关系与数值能追到来源材料（**可核验性**）；
2. 同样输入稳定复现结构一致的图（**可复现性**，靠声明式 spec + 确定性渲染）；
3. 交付可继续编辑的源文件而非位图（**可编辑性**，分层 SVG + 文字不转曲）。

因此本 Skill 不是「提示词画画」，而是一条**主张优先、可复核、可编辑**的确定性管线。

## 二、好作品：这条管线具体做了什么

`submission/` 内含：

- `SKILL.md`：完整执行顺序、脚本接口、失败分支、result.json 契约。
- `scripts/`（纯 Python 标准库核心 + 导出后端级联）：
  - `render_abstract.py` — 声明式 spec → 分层可编辑 SVG（命名图层、稳定 id、
    `data-claim/data-source/data-group/data-status` 溯源属性、文字不转曲）。
  - `export_figures.py` — SVG → 真实 PNG/PDF，自动探测 cairosvg / rsvg-convert /
    inkscape / svglib+reportlab，记录用哪个后端、物理尺寸与失败原因。
  - `validate_abstract.py` — 画布越界、面板包含、重叠、目标尺寸最小字号、图例↔组别
    一致、相关↔因果方向、单位/比例尺、非 ASCII 字体、claim↔element 双向映射，
    并生成缩略图。
  - `apply_edits.py` — 对已有 SVG 按稳定 id 做局部改动（改文字/颜色/位移/删/插），
    保留其余全部元素，输出 edit_log。
  - `make_result.py` — 原样保留 case_id 与 output_contract，合并判断与检查记录，
    复制成品，缺文件如实写 `missing`。
  - `list_inputs.py` — 枚举输入并打印 case.json/task.md 全文。
- `references/`：`spec_schema.md`（字段契约）、`encoding_rules.md`（主张→图元映射、
  相关≠因果、缺证降级）、`troubleshooting.md`（后端/字体/失败分支/复核清单）。
- `assets/`：`palette.json`（Okabe-Ito 色盲安全色）、`layout_presets.json`（画布与字号预设）。
- `examples/spec_example.json`：一个**合成示例** spec，演示接口，不是正式答案。

方法上的关键取舍：

- **主张优先**：先写 claims（statement/evidence/source/strength/limitation/tradeoff/
  direction/causality_note），再画图。这直接落实「先列候选主张、证据、限定条件和取舍
  理由」与「不把相关写成因果」。
- **抽取与绘制分离**：LLM 只做科学判断（写 claims/spec/result_extra），渲染/导出/
  校验/改图是确定性脚本。这保证同输入结构一致、判断可回溯、错误可定位。
- **主张↔图元双向映射**：元素 `data-claim` + claims 的 `element_ids` 双向往返，
  `validate_abstract.py` 检查孤儿主张与孤儿元素。
- **示意与数据分离**：`evidence_status` 三态（data/schematic/missing），渲染脚本自动
  用实线/虚线/灰框区分，页底加图例说明；缺证逐级降级并写进结果。
- **方向语义化**：relation.type 直接决定箭头形状（激活实心三角、抑制 T 形、相关虚线
  无箭头），校验脚本拦截「相关被画成因果」。

## 三、好效果：如何证明它有用（诚实说明）

本 Skill 提供可复核的**过程证据**，但不编造平台得分或提速数据：

- `check_report.json` 把方向/单位/组别/图例/比例尺/字号/越界/重叠变成**可判定的
  error/warning 列表**，同一输入重复运行得到同一份报告，可做前后对照。
- `export_log.json` 记录实际使用的渲染后端、物理尺寸、分辨率与每个后端的失败原因。
- `edit_log.json` 记录每处局部改动的前后值与理由，支持独立复核「原图局部改动且保留
  其余部分」。
- `result.json` 保留 `case_id` 与 `output_contract` 全字段，并记录 status、sources、
  uncertainty、limitations、changes、missing。

**质量/效率增益是否成立，必须由平台用 3 个固定案例、基础 Agent 与 Skill Agent 各重复
3 次的公平对照来判定**；本说明不替代实际运行证据。预期增益点：基础 Agent 常见的方向
画反、图例错配、相关当因果、只有位图、数字无来源，均被脚本在交付前拦截或显式降级，
从而减少重绘与返工。

## 四、依赖与安装

- Python 3.8+。核心脚本仅用标准库。
- PNG/PDF 导出：`pip install cairosvg`（推荐），或系统装 rsvg-convert / inkscape /
  `pip install svglib reportlab` 任一。脚本自动探测并降级，缺后端只交付 SVG 并如实记录。
- 中文标签需系统有 CJK 字体（Noto Sans CJK SC / WenQuanYi）；无则用英文标签。

安装：把 `submission/` 目录复制为 `/skills/weekly-skill`（评测方执行），运行约定见
`SKILL.md`。本机开发自测见同级 `checks/`。

## 五、最小调用示例（合成，非正式案例）

输入：`examples/spec_example.json`（合成 spec，已显式标注为示例）。

```bash
cd /app/work
python3 /skills/weekly-skill/scripts/render_abstract.py \
  /skills/weekly-skill/examples/spec_example.json abstract.svg
python3 /skills/weekly-skill/scripts/export_figures.py \
  abstract.svg /skills/weekly-skill/examples/spec_example.json abstract.png abstract.pdf 300
python3 /skills/weekly-skill/scripts/validate_abstract.py \
  /skills/weekly-skill/examples/spec_example.json abstract.svg /app/work/claims.json /app/work
```

示意输出：`abstract.svg`（分层可编辑）、`abstract.png`（300 dpi）、`abstract.pdf`、
`thumbnail.png`、`check_report.json`、`export_log.json`。这些是示例，不代表任何正式案例结果。

## 六、限制

- 图形摘要的**科学正确性**最终是 LLM 判断（平台以 LLM Judge 评），脚本只做确定性的
  版式/导出/一致性校验，不能保证抽取内容本身正确。
- 重叠检测用几何包围盒近似，文字实测宽度未知，复杂文本遮挡需人工/缩略图复核。
- 中文字体是否可用取决于评测环境；非 ASCII 文本会提示但不强制。
- 复杂机制图/分子结构的精细绘制不在本 Skill 内，它以「实体—关系—数据编码」的
  图元语言为主，配合可内嵌原图。
