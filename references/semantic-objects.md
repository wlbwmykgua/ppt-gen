# 从图片到可编辑对象

## 确认两种权威

1. 自己生成：先在 slide-copy-ledger 的每页保存稳定 id、question、purpose、evidence、rubric_ids、精确文案、modules（id、role、parent、reading_order、asset 引用）、links（from、to、type）、版式意图、表格和图表数据引用。资产及数据引用统一用绝对 path + sha256。记录图表单位、日期、分母、来源定位与验证状态。图像只决定最终几何、视觉与层级，不替代原数据。
2. 外部图片：离线 OCR 与原图互相校对；先逐区域列清单，再写坐标、对应对象 ID、类型、归属、数据、资产来源和不可确定项。优先采用用户提供的独立素材与原始数据。比较轴标签、柱数、节点、边、表格维度、关键数值和单位，不以相似度代替逐项检查。两者冲突先标注，不按像素高度补齐数据。已知数据走原生图表，未知数据只还原可调形状，并明确没有 Excel 数据。
3. 新转换沿用受保护的离线 prepare → 按页重建和源素材策略 → record → finalize → 完整 editable-deck QA。交接提示附必需的模块 ID、连线端点、表格和数据文件。上游不支持的关系在下游处理。禁止修改上游运行目录、伪造通过或把旧文件当作新转换。仅复用已拆解对象做回归或对现有 PPT 改稿时，使用 deck-revision；注明不是从零转换。

## 插画页的分层

- 离线识别的 `blocks[].box_px` 是原图左上角起算的 [x,y,宽,高]；与文字提示框不一致时对照原图，不按检出数量删字。算式、单位、正负号须看图复核。若公式 SVG 导出失败，可用同一 LaTeX 导出独立 PDF，再转透明 PNG，保留源码；这仍是图片，不称为可编辑公式。
- 一张透明素材分拆图中，各素材的**外接矩形**也要分开，留足背景间隔。切分后核对数量、边缘和归属；合并、缺件时只重做有问题的素材。不用这种排版约束设计幻灯片。
- 按原图和已核对的文字清单重建。已有图里的示例按委托保留，不把示例变成项目事实；新生成的页面若夹带未授权示例，先回到图片阶段纠正。准备前检查空页脚已显式记录，避免漏字段触发重跑。
- 按权限优先复用独立素材。必须分离时，依照转换工具的素材流程取得无字场景底图和独立透明插画。只把连续纸纹、人物环境等共享部分留在底层，不把功能模块、标注和标题烘进背景。局部色块能随模块分离时一并分离；固定在底图的部分交付时说明。绝不把原图盖在可编辑层上。
- 对白、标签、年龄、价格、清单等小字都用原生文字；标签底签与文字分开。为同一功能的前景素材、标题和说明取一致的中文名称并组合，保留独立品牌和标题组。再点入组可分别编辑，不要全页合组。标题分框时识别真实主标题，避免把最大字号的英文缩写当页名。
- 用实际渲染核对字体、回退字重、行距、插画边缘和无字底图。字体名按当前环境验证，不硬编码某台 Mac 的字体。精确 16:9 用整数尺寸检查（宽×9 = 高×16）；上游仅因英寸舍入有误时先保留原件，在独立副本修正画布、复核对象边界并重新绑定渲染与验证，不能复用旧哈希。

按[字体与图标](typography.md)核查缺字、字宽和字重。预览与实际渲染不同时，检查导出 PDF 的真实字体（如 `pdffonts`）和混排基线；已安装或字体集首款均不代表实际选用。按目标环境重渲染，不保证未测设备。`adjustments` 只对确认过的文本框（含组内子对象）或原生表格指定 `font_family`，可另设 `latin_font_family`；不传组、图片或字体文件名，不覆盖有例外的混排。

## 语义层构建

在不可变底稿上使用 `python scripts/semantic_edit.py --plan plan.json --out revised.pptx --report relationships.json`。用 python-pptx 查看每页 shape_id、name、text、left/top/width/height，结合实际渲染确认后填计划。input 必须绑定当前 PPTX，pages 按实际页序逐页覆盖并给出真实标题（标题占位、明确命名“主标题”或上方大字）。无改动页仅写 page 和 title。先用小样验证，变更顺序为命名、位置/字号、合并行、单元格、原生表、连接器、图表、组合。所有 ID 是该页真实的数值 shape_id，不能用 OCR 行号。示例结构，ID 应按本页替换：
```json
{"schema_version":1,"input":{"path":"/abs/base.pptx","sha256":"…"},"pages":[
 {"page":1,"title":"服务能力","names":[{"id":3,"name":"主标题"}],
  "paragraphs":[{"name":"问答说明","ids":[12,13]}],
  "connectors":[{"name":"问答到中枢","start":14,"end":20,"start_site":3,"end_site":1,"curve":true,"replace_ids":[22]}],
  "groups":[{"name":"智能问答","ids":[7,8,9,12,14]},{"name":"服务中枢","ids":[19,20]}],
  "linked_groups":[["智能问答","服务中枢"]]},
 {"page":2,"title":"成本比较","cells":[{"table":13,"cells":[
  {"row":2,"column":1,"picture":14,"indent_pt":42,"margin_pt":10},
  {"row":2,"column":3,"glyph":"✓","color":"357F6C"}],"old_marks":[25]}]}
]}
```

- 一张功能卡一个中文命名组合，含背景、标题、正文、图标、素材、端点；连接线在外，端点附到实际模块或随组移动的锚点。已有连线保留，仅缺失时创建。linked_groups 验证两端分别归属。正文按语义段合并单行框，首行 ID 保留。不得跨列或把独立段落乱合。移动后检查外部线条是否重排。
- 单元格行列从 1 开始。picture 将嵌入的独立图片改成单元格图片项目符号；glyph 用于普通列表标记。old_marks 仅含确认已替代的旧装饰。skip 用零基段号跳过续行。format 可为按 rows、columns 指定的 margin_bottom、font_pt、line_pt 等点值。保留真实表格在顶层。单元格修改使用 change_type=text、object_id=table:13/r3/c4。添加行或调整高度，检查图标是否仍对齐。
- 对应的 tables / charts 项：name、box_emu=[左,上,宽,高]、authority={path,sha256}、replace_ids（只替代本区域旧对象，不留重复层）。数据 JSON 需 verification=verified 或 user-authority 和 source_locator。表格 rows 是等长字符串矩阵，比例可用 widths_emu、heights_emu。图表 type=column|bar|line|pie，categories 为非空字符串数组、series 为 [{name,values}]，每个系列长度必须一致。只在完整数据授权时创建，并在副本改数、重开核对内嵌工作簿。没有数据时不得填模拟值。复杂或不支持的图表须显式报告限制。
- 上游宽屏宽度舍入偏小 ≤0.05 磅时，计划顶层可设 `normalize_wide:true`。原生表格可指定 `style.font_family / latin_font_family`，`style.format` 支持 `border / fill / text_color`（六位 RGB）、`border_pt` 和 `align`（left / center / right，垂直居中）。简单 `table_text` 每行用 | 分列，交付按单元格位置核对，不印分隔符或路径。图表 `series_colors` 按系列顺序（饼图按扇区），`font_pt / value_format` 沿用原稿；百分数不重复乘 100。
- 投影缩看时，让趋势线比网格更清晰，交点和图例可分辨。仅在有需要时调整 `line_pt`（折线）、`grid_color`、`tick_step`（按原数值单位），不为放大差距截断柱形图基线。
- `adjustments` 只改指定对象。圆点变扁、人像横拉等失真时，对未裁剪图片用 `contain_picture:true` 按原比例在原框内居中，再按需 `dx_pt/dy_pt` 微调；不改变图片字节。可单独用 `font_scale` 或原生 `picture_outline`（0–1 相对轮廓）。优先核对投影缩看时数字与中文笔画粗细、单位间距。底稿不覆盖；新手改稿重读 ID 和哈希。

## 验收

### 原图对照与 WPS 公式

- 已核实数据的图表，按原图选填 `font_family/font_color`、`legend_position`（top/bottom/left/right）、`value_bounds:[最小,最大]`、`tick_marks`（none/inside/outside/cross）、`axis_color/grid_pt`。`axis_titles:true` 只从绑定数据的 `category_title/value_title` 读轴名和单位。折线 `markers:[["circle",8],["diamond",6]]` 按系列配直线标记；条柱 `gap_width:85` 为间隔百分比。只填观察到的属性，不裁数值或截断柱图零点。重开核对工作簿、顺序、图例、刻度、标记、标签避让和数字精度，等大比较原图，不用相似度代替验数。
- 行内单步四则：`inline_math` 放 `{ids:[前缀框,公式图,后缀框],authority,image,tex,text,font_pt}`。三项绑定为逐页文案、公式图与 TeX 原稿，`text` 为整句；恢复为普通文字，不称为公式对象。
- WPS 可编辑版有**可信原式且是独立公式图**时，先在副本试一条最难的。页面 `native_math` 数组，每项如 `{"id":5,"authority":{"path":"绝对路径","sha256":"文件摘要"},"font_family":"Kingsoft Math","font_pt":22,"color":"142D40"}`。绑定 JSON：`{"verification":"verified","source_locator":"来源页与式号","page":3,"id":5,"image_sha256":"PPT 内该图原始字节摘要","tex":"\\frac{F}{p-v}"}`。仅限核实或用户授权原式，不从 OCR 猜。先试目标机实际可用的数学字体；WPS 可从其可用的 `Kingsoft Math` 试起，尤其检查 ∑ 下限是否压住符号，不能以另一渲染器正常代替验证，不向外分发字体。依赖本地 Pandoc（sandbox），只接受单条受限 TeX，无定界符。保持原框、层次、ID，裸 Office Math 公式，不叠盖位图。
- 重开核对分子分母、上下标、求和限和占位；在目标 WPS 进入“公式工具”，改一项，保存重开验证。逐式决定：字形走样、无可靠源、缺工具、目标环境无法验证或只剩“图片工具”，去掉该项从不可变底稿重跑，保留原图与可用源码。不得用公式实验稿替换已验收稿。跨设备未测试须说明，保留静态放映备份。

对图文组合，从实际对象中选有代表性的短标签、小字或易溢出的标题。用新证据目录运行 `python scripts/edit_probe.py revised.pptx probe.json qa/probe-v1`，例如：

```json
{"schema_version":1,"pages":[{"page":1,"group":"语音助手","old":"语音助手：","new":"语音提醒：","dx_pt":-8}]}
```

每个抽查页一次，顶层组合必须唯一且含独立图片，原文字串在单个文字 run 内唯一匹配，必要时加对应的数值 `shape_id`。按可用空间选非零的 `dx_pt` 或 `dy_pt`。工具另存仅改字和再移组的两个测试副本，重开检查组员并分别渲染。目检 `edit-probe.json` 对应图片：改字无重影，移动时图文跟随，其他区域不受影响；对比实测时按需展示原图、交付版与明确标注的测试副本。像素有差异不代表排版正确，测试副本不能替代交付件。未覆盖的表格、折线关系、图表或纯文字页仍按对象类型实测，不能仅凭此诊断通过整稿。

运行 `python scripts/semantic_review.py relationships.json review-dir`。逐页检查原图、底稿和新版，查看 review-dir 下的对照，检查照片边缘残字、字号、遮挡、表格换行和模块层次。对副本实改重开并渲染；核对关系图移动、表格行高和原生数据。通过后用同一命令附加 `--inspected` 生成页面级结构改稿检查点。若有用户指定的单个改字、数据或额外对象改动，另加逐对象检查点与独立证据并逐项复核；自动清单不证明这些变更。版式之外的实质修改不应使用仅结构改稿路径。

把语义处理作为有独立 QA 的 deck-revision，底稿和新版分别是 original-pptx / revised-pptx。新建转换时内部先完成上游验收，随后通过独立版本化子项目或 retarget 运行改稿验收，保留两份记录，只交最终请求的文件。传 --original-pptx、--revised-pptx、--revision-checkpoints 及通用权威、已 verify 的状态到 validate_delivery.py；不可用上游结果给修改后的文件背书。讲稿、后续改稿都指向最终通过的版本。
- 柱、条以零为基线，横条按来源从上到下读；按原稿需要设 `show_values:true` 显式标值，和 `value_format` 共用格式。若图片截断轴或反序，说明差异再重建。饼图只给同一总体中的非负构成且合计大于零；盈亏用正负柱，不把负值改绝对值。
