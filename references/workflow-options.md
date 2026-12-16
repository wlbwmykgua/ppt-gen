# 需求决策、改稿与上台使用

## 先理解任务

先读用户提供的评分表、报告和现有版本。课程汇报问评分重点、课程概念与证据；路演问希望获得的决策、受众与商业逻辑；论文问贡献、对照与局限；数据分析问口径、基准与决策；人物介绍问听众基础与代表性素材；工作汇报问结果与下一步。推断错误时以用户明确选择为准。没有评分表就不要声称满足了老师的具体评分点。

沿用 grill-me 轮次，只提影响交付的未决问题。提出带理由的建议，例如“财管课建议把工具详表放附录，正文讲单客收入能否覆盖调用成本，你希望保留多少产品演示？”不要把推荐当成已获确认。压缩成一张制作方案：用途与主线、材料/证据范围、交付物、时间/分工、视觉与隐私、待确认项。明确“直接做”则记录假设后推进。

## 写大纲、读大纲：先确定可以改到哪里

先读完材料，包括结论、附录、评分项与不可改部分。用一句话说明听众听完要理解或决定什么，找出哪里缺前提、重复、证据不足或一页有多个问题。动的是演示版本，不覆盖原稿。把 `outline_mode` 放在简报 JSON **顶层**，与交互模式、制作档位、视觉保真度、事实更新权限分别决定：

| 模式 | 适用情况 | 可以做什么 |
|---|---|---|
| 保留原稿 `preserve` | 已提供逐页大纲（`provided_outline:true`）且没要求改；原文、定稿或页序锁定；忠实转换 | 按原页序、页数、标题、正文及口径制作，问题单列，不擅改。明确锁定用 `outline_locked:true`。 |
| 智能优化 `smart` | 从主题、报告、零散材料新编大纲的默认值；用户要求优化原大纲 | 保留主张和必要证据，按理解顺序调页、压重复、拆开过密论点、改进标题和过渡。原有页数优先，用户给定的页数、时长和分工是约束。 |
| 自由重构 `rebuild` | 明确允许换主线或重讲故事 | 可从场景、冲突或决策切入，重选开头与收束，按需重组章节和主讲/备查；不表示必须减页或编故事。新推论、拟议验证与情境示例须标明，不把目标当实绩。 |

“直接做”委托的是执行，不等于允许重写。要求不明确且改动会影响承诺时，用原稿的一个具体例子问一次；无人值守保守处理。已确认方案续做不重问。要求改写已有图稿时，先走获准的独立大纲阶段，定稿后才按新图做忠实转换。只要讲稿、校对或只改一处，跳过重排。使用 `project_state.py record PROJECT --preference outline_mode=smart` 等记录本项目实际模式，不能保存为跨项目改稿许可。

### 原稿去向与多版比较

先按 [内容复核](content-review.md) 锁定必讲点。`brief_modes.py` 的 `story_review` 同时建议多类专项检查；按真实内容复核，不依赖关键词代替判断。每页回答一个问题，不代表每一页的标题都要写成问题。

针对一份有页序的原 PPT 或逐页大纲，在简报顶层写 `source_page_count`，每页填 `source_pages:[2,5]`（原始页码，从 1 开始）和 `purpose`，备查另标 `appendix:true`。沿用未换义页面的稳定 ID。新页无原页时给空数组和 `addition_reason`，仍需可追溯的证据或非论证理由。只有获准舍弃的页才列顶层 `omitted_pages:{"4":"与原 P3 完全重复，已确认删除"}`。用 `brief_modes.py` 核对原页去向；报告和多来源按来源 ID、章节及定位追溯，不套单稿页码。页码齐全不等于事实覆盖，逐项复核必讲观点、出处、数据和限定词。

只做用户要的版本。要求比较时，用独立目录从同一原稿分别编排，给出各版主线、主讲/备查页数、原页→新页去向、关键取舍和建议场景。对比大纲不自动生图。选定或更改版本后同步页码、引用、claim 对应关系、讲稿与时间；重新分析版式和派生短提示词，按实际内容差异决定能否复用图片。

## 课堂内页的信息密度

课堂汇报、论文讲解和项目答辩默认用**详解型**。无需单独问档位。精简型（`light`）突出一个观点和必要依据；均衡型（`standard`，一般分享、路演默认）给观点、证据和简短解释；详解型（`rich`）让同学能跟着证据推出结论。旧版 `reading` 仍用于指定的书面阅读稿。制作档位 `quality` 不决定信息量。

收到追问时更新结构化选项，不只追加到 brief。例如“精简一点，多留白”改为 `options.density=light`、`options.whitespace=airy`；若只说“留白多”，不改变密度。授权改文案时先修订大纲，再重新规划；脚本不会擅自增删上屏文字。

在**编写或获准优化大纲时**，先问“只看这一页，听众能解释为什么吗？”把能改变理解的一步写进上屏文案，不只留给讲稿。例如：

- 调研：同口径的数据、分母和抽样局限；有依据时再提改进方案。
- 演算：条件、关键中间量和结果，选一个临界值或变化情境验算。
- 技术：最小可复现的输入、关键代码或步骤、输出及易错原因。
- 答辩：在同一约束下比较备选方案，说明取舍；有依据时再问条件变化会怎样。

按内容选用，不逐页套表、不以字数为目标。只用可追溯的材料或能复算的推导，未获准不加模拟数据。原稿锁定、忠实转换、仅改版式时不得据此改写。封面、过渡和收尾可以简洁。投影看不清时先减装饰、合并重复说明；需拆页或移走证据时先确认权限。

## 可执行的计划

运行 `python scripts/brief_modes.py request.json`。输入为当前项目的 UTF-8 JSON；可从已确认简报和 ledger 取值，不让用户手填：
```json
{"brief":"财务管理课程小组汇报","scene":"course","seconds":480,"demo_seconds":60,"reserve_seconds":30,
 "speakers":["甲","乙"],"rubric":["收益","风险"],"options":{"quality":"standard","density":"rich","fidelity":"polish"},
 "slides":[{"id":"unit-margin","question":"增长是否覆盖变动成本","purpose":"说明单位经济","evidence":["claim-01"],"rubric_ids":["收益"],"data":{"series":"approved"}},
 {"id":"stress","question":"成本翻倍会怎样","purpose":"讨论敏感性","evidence":["claim-02"],"rubric_ids":["风险"]}]}
```
先按简报确定主线和预算，再按大纲复跑。用稳定 ID 追踪评分点和章节，核对每项覆盖是否有实质证据。未覆盖的必选项应补证据或明确告知，不可虚构。每页回答一个问题，说明结论、依据、与下一页关系。封面、演示等非论证页可用角色说明。主线优先于照抄章节；保留完整细节到附录需符合授权与页数。

未指定制作档位时，规划和项目初始化均默认 `standard`（两套多版式总览，不另做定稿图册）。若简报或已启用的偏好指定了其他档位，初始化时将规划结果传给 `--quality`。续做沿用项目已保存的档位；缺少档位时按标准模式推算新增阶段。明确要求的模板或阶段优先。

- `scene`: course / pitch / research / analysis / portrait / work / general。可省略自动建议。
- `quality`: quick / standard / premium，与 guided / stepwise / continuous 独立。默认快速不试样、标准比较两套、精品三套；顶层 `preview_count` 可指定 2 或 3，`stop_after:"style-options"` 只看候选总览。每套一张图，同一组代表页。`sample_id` 是必含页，默认最难页，不代表只看这一页。详见 [选样](visual-system.md)。已有定稿、忠实还原设置 fixed_design / reconstruction，明确 request_previews、request_overview 时覆盖默认。将实际阶段传给 init --target 或 retarget --target；不要无条件从头跑。
- `density` 按上方三档解析，课程、学术和数据分析默认 rich。用户明确说“精简一点”“均衡型”“详解型”时，分别写入 `options.density` 为 light、standard、rich；不要让“标准制作模式”覆盖密度。改稿权限仍由 outline_mode 决定。
- `whitespace`: airy 留白多、balanced 均衡、compact 紧凑。新设计的课程和学术详解默认 compact，其他默认 balanced。允许独立指定，如“课堂汇报，多留白”用 rich + airy。将规划结果的 `scene`、`options.density`、`options.whitespace` 写进审核版 ledger，再按需用各页 `layout.whitespace` 覆盖。沿用用户明确选择及已启用的偏好，不把旧默认值当作新选择。
- 新设计先读完整大纲并标注每页 layout，见 [visual-system.md](visual-system.md)。`layout_ids` 是全稿版式，`layouts` 仅是计划另做的样板数量，不是总页数。awaiting-outline / needs-layout-review 不能开图；明确旧六版时才设 legacy_six。
- `fidelity`: faithful 保持原图、文案及信息顺序，仅修复重建缺陷；polish 允许字号、对齐和留白调整；redesign 按内容重组。后两种需有相应授权，不能借此更新事实。原生页保留，混合页先核实哪些区域需重建。
- 把以上选择用 project_state.py record --preference 保存到项目。跨项目仅在用户明确要求保存时，给 `brief_modes.py` 一个仅含白名单偏好的 JSON，使用 `--save-profile-with-consent` 写入用户配置目录 .config/ppt-gen/preferences.json（新建，不覆盖）。除 quality、density、whitespace、fidelity 外可保存 language=zh|en|source、preferred_format=editable|image|ask、teacher_review=on|off。不得保存文档、题目、姓名、账号或隐私授权。仅按用户约定启用 `--use-profile`；本次要求和原稿约束优先；格式偏好不能增加交付范围。配置不随 skill 发送。

## 时间、分工与答辩

明确“最多/限时/不能超”使用 duration_mode=strict；“大概”使用 approximate；未给时长自然分配，不强设总长。在项目 preferences 和 notes.timing 同步记录 requested_duration_seconds（notes 中叫 requested_seconds）、duration_mode、reserve_seconds、demo_seconds 和 speakers 数组。总长 480 秒含演示 60 秒、机动 30 秒，正文和口头转场预算 390 秒。每页 target_seconds 包含本页 demo_seconds 和 pause_seconds，机动时间不摊进每页。total_seconds 是各页目标之和。演示只记一次；停顿只填额外静默。严格限时要求计划及正文估读分别加机动时间后均不超限；近似默认允许 10% 误差。超时先删枝节，重估，不篡改语速。时间标签不等于排练。

按叙事段落连续分人，按估读时长再平衡；每页写 speaker、可直接说的 script、操作 cue、换人 transition、可跳过句 cut。演示页附 demo_fallback，给断网时可直接讲的结论。讲稿首页列分工和时间，答辩备选与跳过提示不计入口播；正文转场计时一次。改页序后复核人名、总长、页码和交接语。

课程、论文、答辩默认做一次内部教师审稿：依次问“评分点在哪里体现？最强反例？数字口径、成本、样本或因果能否自洽？”。给最关键的 2–4 个问题写出 1 句回答、支持页及来源；证据不足明确待核实，不能把假设改成事实。需要讲稿时各页 `defense` 放在对应页口播之后，分开标注，文末可做索引，不额外出文件；仅忠实转换时不要把备答或观点写入原稿。

## 交付清单

交付时只列实测结果：正文/附录、估读及人员、原生表格/数据图表与组合数、保留为位图的区域、原稿未确认的数据、修改与投屏验证范围、剩余警告。不要把形状数量当作可编辑程度；未测的软件、排练和窗口交互不能声称已测试。
