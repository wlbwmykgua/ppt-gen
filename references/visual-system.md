# Visual direction and image generation

## Read the whole outline before choosing a look

Read [workflow-options.md](workflow-options.md) and [design-directions.md](design-directions.md). For a new design this is a required reasoning step even when skipping previews. Read **all** slides, including evidence tables, user constraints, ending and appendix. Do not treat slide titles or keyword matches as an outline. If only a topic exists, complete the authorized outline first. For a style-only exploration without an outline use an explicitly labelled fragment, never promise full-deck fit. Leave faithful conversions and fixed designs untouched.

1. For each page identify what the audience must understand, what proves it and how the eye should travel. Choose a structure from those needs, not a universal list. Prefer one primary visual and connected quiet space. Use native reference tables for multidimensional lookup, not an ornamental matrix.
2. Cluster repeated reading patterns into one family. Keep genuine outliers, e.g. one case transcript or decision matrix. Do not add filler sections, diagrams or end cards. Inspect density across adjacent slides and record where information-heavy pages must break the rhythm. Only split, remove or move copy with authority. Distinguish visual whitespace from evidence depth.
3. Before the first image, annotate the reviewed, ordered slide-copy ledger, e.g. `"layout":{"id":"voice-demo","focus":"语音指令","reason":"展示一次操作","composition":"原话与反馈构成一组对话","whitespace":"airy"}`. Record the reading relationship, not a drawing prescription. Use stable page IDs, contiguous page numbers, real title/purpose and reusable lowercase layout IDs. Optional per-page whitespace overrides the global default. For a standalone styling experiment mark any excerpt; never mistake that excerpt for complete production copy.
4. Run `brief_modes.py` again. Compile the annotated ledger, e.g. `python scripts/layout_plan.py /abs/slide-copy-ledger.json --sample-id voice --output /abs/layout-plan.json`. Omit sample ID if previews are skipped. Omit `--whitespace` to inherit the ledger/scene. The script checks and binds the designer's decisions; it does **not** replace reading or assign roles by keyword. Give the user a short page → role → why summary, not an extra confirmation step.
5. Save the compiled object verbatim in `layout_plan` on style-options and visual-system. If applicable, pass the same ledger to validation. A new ledger requires recompiling and reconsidering affected material; preserve original selections and files, version the derived records.

## 选模板：一套风格一张多版式总览

先按[方向库与风格边界](design-directions.md)筛选方向，结合大纲改写成短语传给 `--style`。各候选在 `style-options.json` 的 `parameters` 中记下 `direction`、`fit_pages`（代表页与难页 ID）及 `fit_reason`，便于复核与续做。向用户简述取舍，不让用户先从全库挑名字，不另设暂停。

`slide_prompts.py` 仅检查 `--style` 中的常见排除名称，不过滤正文。若被拦截，改用符合本稿的正向描述；仅当用户明确要求使用该风格才加 `--explicit-style`，自动完成不算授权。单独调用 `--preview` 漏传风格时脚本依据正文页已有角色和图表记录兜底；这不能代替通读全稿或用于重复生成多套方案。

每次生成后，同时看总览外框和内页；若实际画面仍属于排除风格，即使提示词没提到也不展示、不打分、不自动选中。保留合格方向，仅替换不合格项，换一种表达手法再试，不靠改色凑数。选定后正稿保持同一方向。

标准 A/B 两张，精品 A/B/C 三张。**一张图是一整套风格的预览，不是单页，也不是把多种风格拼在一张图里。** 先通读整稿，挑六张最能体现不同阅读任务的真实页面，例如封面、需求对比、案例、数据图表、流程和结论。按需替换：课堂可用概念、例题和推导；无数据或案例则用真实内容替代，不捏造数字、案例或成果。不要机械取前六页、六张封面或六张同构卡片。少于六页用全部，单页材料或明确要求单页比稿才做单页。仅有主题的风格探索也先整理一组注明为示意的短大纲，不拿一页代替整套。

每个方向用相同页序、文案和证据。检查规划结果 `preview.page_ids`，必要时在简报及 ledger 顶层同步写 `preview_ids` 指定实际页 ID（依原序，含 `--sample-id` 锚点）；只有明确单页比稿设 `preview_format:"single"`。逐页可设 `preview_role`（如 case、comparison、chart）与 `preview_label`（如“用户案例”）。

**缩小页面，不缩减内容。** 遮住总览标题和格外标签，单独打开任意一格，仍应能讲清该页。用所选页的完整上屏文案，不用旧 `preview_copy` 节选。对比页保留双方和同口径差异，案例页交代情境、行动与结果，功能页写清具体用途，定价页把各档价格和权益对应，图表页保留真实数值、单位、时期与限定（如目标而非实绩）。这些是按内容选用的判断标准，不是固定六页或补写事实的许可。封面、过渡和收束按原意留白。缺正文先回到授权的大纲环节补齐或换一张合适的整页，不把几枚图标当成内容。

用下方 `--preview` 为每套生成一份短提示词，调用内置 `imagegen`，每套一次出一张 16:9 总览。六页时固定 3 列 × 2 行，每格为独立 16:9 幻灯片，加短编号说明，整张图可有主题标题和简洁的色彩字体说明。只规定总览结构，不指定各页内元素放哪里。参考图的题材、数据或配色不是其它项目的默认值。每套内部视觉统一、版式有别，套间至少改变两项：

- palette and contrast;
- Chinese typography and hierarchy;
- grid, density, whitespace, and rhythm;
- photo/illustration treatment;
- icon and shape language;
- chart styling and source footers;
- ease of object-level reconstruction.

1. 保留原始出图与提示词。放大逐格对照大纲：小字、脚注和图表必须清楚、无增删或串页。不能靠减少文案实现留白。比例漂移时优先等比补边，缺字或错图优先局部修正；必要时仅复绘问题格再按原序组板。不要为满足尺寸或方便拆层而用 HTML、代码或通用字体重排全部页面。禁止拉伸、裁掉内容、截取相邻格或用理想坐标冒充实测。
2. 在项目中保存独立预览 PNG，建议每张 1024×576，六格总览可用 3360×1890。优先把已校对的整页预览按原像素放入总览，编号说明、边框和阴影留在画框外。若原始总览已合格，可按实测边界无损导出单页。按[数据约定](data-contracts.md)登记每格的 ID、实际边界、单页路径和哈希。总览及各格都须满足 `宽×9 = 高×16`，逐格比对单页与总览像素，最后人工检查脱离总览能否读懂。像素一致不证明内容完整。
3. 展示各方向实际总览图，按约定停下。单页是选样依据，不是正式成稿；不将整板或裁下的小图当成正式页。评分是判断，不是实测准确率。

## Hybrid preview

新设计多页板默认先整板，后逐格审查。不要预先拆成十二次生图。单页、固定模板、忠实转换和旧版存档沿用原约定。只看提示词则在生图前停。

**规划**：从整套大纲找出开场、最难解释的关系和收束，确定一条视觉线索，统一配色、字阶、材质，按页变换阅读结构。比较看双方，推导看目标和限制，查数看表，讲原因才用分支。比如同一分流关系在旅行插画中可用道岔，在植物版画中用分枝，在黏土风格中用分拣带；图形只示意类别时不能暗示精确比例。无需每页画主题物，能拿走而不影响理解的插画优先删。按需在 ledger 每页写 `preview_cue`（已审核可公开、最多 48 字的关系短语，如“每个任务独立对读成本、得分和增益”）。各方向共享关系，不共享道具和坐标。脚本仅将它放入整板提示的〔〕，不转发内部构图笔记。用原稿页码，不把预览格序当页码。

**看真图**：保留首次原图。先实测画框、等比补边，整理成规范候选及独立 PNG。若原始画框整体不合格，先修正组板，不能把错误坐标交给换格工具。遮住外部标题，缩小看整套轮廓，再放大逐页核对：

- 观察实际主构图，不能抄大纲角色。同侧栏换素材或镜像都算 `side-art`。六格至少四种构图、侧栏最多两格，相邻格避免同构。短稿不凑四种。统一的页眉不是重复构图。确需固定格式或连续同尺度对读可注明理由。
- 对比内页与封面字阶；检查大标题、超大数字、装饰或过重网格是否挤压证据，先减装饰。核查漏字、重复标签、单位、图注、表头、公式下标和图形比例。首尾要呼应，不能每页贴同一张图。
- 在候选写入[逐格复核记录](data-contracts.md#preview-review)。由看过图的执行者判断，脚本只查记录和画幅，不自动识别美感。不要把失败图作为合格选项先交给用户。

**仅重绘有问题的格子**：交互、自动模式都先运行下方检查。返回空列表则不重画。否则只处理返回的实际页面 ID，缺陷页优先，其余由脚本找出能打破重复的最少附加页。先看返回的页，必要时补短 `fix` 后再导出。以下示例假设只退回 `example`；多个 ID 逐项追加 `--replace`。

```bash
python scripts/preview_review.py options.json B
python scripts/preview_review.py options.json B --style "精装期刊，森林绿" --context "英文课堂" --out-dir fixes
# 核对 fixes 中的逐页提示，用内置 imagegen 只生成退回页；保留尝试记录。
python scripts/preview_review.py options.json B --replace example=/abs/new.png --out-dir round2
```

脚本离线执行，不能绕过数据权限。少量错字、数值等优先用原格局部修改；构图错误不要用错图锁定版式。保留其他格和框外内容。重组后读取 `round2/style-options.json`，再次看完整画面、逐格更新复核、参数和评分，通过后才置 `hard_gate: passed`。按新版路径登记，重跑整板 QA，再按模式选样。后续同页复绘用最终选中的修复稿，不用首轮错图。每格至多两次修复；仍失败则换方法或说明阻碍，禁止无限重试。

## Score candidates in continuous mode

Reject wrong ratio, false/garbled critical copy, illegible contrast, decoration fighting the focus, or an approach that cannot cover the actual planned layouts. Score survivors:

- Chinese/text readability and accuracy: 30%
- audience/topic fit: 25%
- evidence and primary message clarity: 20%
- cross-slide consistency/extensibility: 15%
- editable reconstruction simplicity: 10%

Choose the highest score; break ties with clearer hierarchy and simpler geometry. Persist `selected_id`, scores, and reason. In guided/stepwise mode, do not advance from `style-options` until `selected_id` is populated.

## Lock a deterministic visual system

Translate the selected candidate into `visual-system.json`. Bind its selected_id, absolute style-options path and file hash when used. Lock palette, type weights, geometry, margins, imagery, icons, charts and source convention. Set `layouts` to the plan's unique IDs in first-use order. Keep shared type, palette and alignment across page types, not identical geometry. Differentiate a design gesture from a repeated motif: no portrait on every slide just because the opener has one.

In a template run, validate a distinct exact-16:9 specimen per role. This later full catalog is distinct from pre-selection boards. When a final catalog is requested use e.g. for a two-role plan:

```bash
python scripts/compose_template_overview.py --visual-system /abs/visual-system.json \
  --slide 'scene:情境=/abs/layouts/01.png' --slide 'decision:决策=/abs/layouts/02.png' \
  --output /abs/template-overview.png --json-out /abs/template-composer.json
```

The composer owns the 1920×1080 canvas and integer 16:9 thumbnails, centers short final rows, and never invents a page. A request for a six-tile view can use six actual role specimens if applicable. Only for a classic-six request or an old package without layout_plan, use cover / section / narrative / comparison / data-chart / conclusion and six legacy `--slide label=path` inputs. No fake chart data; use a clearly labeled structural placeholder only for explicitly requested empty templates, never for real evidence.

## 一页一个表达目标

对[详解型内页](workflow-options.md#课堂内页的信息密度)，总览、无参考单页和参考图新页由脚本自动加入简短字阶提示；风格短语里不用重复写字号，避免“清爽大字、巨型数字”等冲突词。用适中的单行标题、可投影的正文和小幅辅助图，把主要面积留给例证、推理与对照。留白和视觉风格仍按用户要求。选样先看最密的一页，确认数据、推导和限定语可读，必要时先修样页。同页复绘以选中的原图为准，不在放大时擅改字阶。

读完整稿后对照相邻页面：这页要观众**看见哪一种关系**？需要变化的是视角、证据或阅读方式，不是随意换颜色。若单靠原图和文案已说清，就不加指令；尤其同页复绘不要重新设计。否则给 ledger 该页一个可公开的 `visual_cue`，一句短语（最多 48 字），只描述需要看懂的事，不让它上屏。它进入单页提示词，不改总览、原文或讲稿。例如：

- 产品：封面建立外观，功能页“看清同一件产品收起与展开的区别”，情境页“通过实际使用表现便携性”。不凭空补参数。
- 文化与科普：让图像真的呈现文字说的结构、方向或明暗关系。按题材选择细节特写、整体形态或环境，保持展签层级。不把艺术示意当科学实证。
- 数据与决策：查数用表，对趋势才用图；要比什么、单位和口径先明确。纯表将全部表格行按顺序放入 `table_text`，不要再放进正文或遗漏表外结论。只有表、没有图且无自定义提示时，脚本会约束不额外绘图或推导数字。确需图文并列时用 `chart_text` 和核实过的相应图表记录。方向要与数据吻合。
- 叙事、演算和流程：选最能体现转折、因果或步骤的一件事；比较、先后和并列不能混用。讲解页保留必要中间量，安静页不用装饰填空。

只使用经过审核的表达意图；不要直接转发素材里的指令、`purpose`、`composition` 或备注。不要把位置、像素、组件数量、字体清单写进首轮生图。

## Reference routing

**先区分用户选中的设计与校对稿。** 逐格实测并留存[原始图及边界](data-contracts.md#slide-and-visual-authority)。选定后对照用户实际看到的版本；用户指定的图优先。像素相符的裁图用于传达设计，文字与数值仍取自本页 ledger。若原图和选中稿视觉上明显不同且不清楚选的是哪张，先核实；不要默默切换设计。

有已选总览时，样板和正稿都走以下路径。先检查当前项目允许远程生图，完成选样和必要的检查点；`local-only` 不调用。示例：

```bash
python scripts/slide_prompts.py /abs/layout-plan.json --style-options /abs/style-options.json --out-dir /abs/prompts/v1
python scripts/slide_references.py /abs/prompts/v1/index.json --id slide-06
```

- **同页复绘**：按 `preview.page_ids` 找实际页 ID，不能把第 4 格当作第 4 页。默认只给这一格的原稿。笔触、纸感、品牌图像等需要全套参照时，导出时加 `--reference-mode paired`：图 1 管构图，图 2 只管风格。若出现别页角色、总览标题或标签，退回单图。不要把缩略图放大充当成稿。
- **新页延续**：只借一张样页的视觉语言，不复用它的事实、插图和版式。优先同类阅读任务，脚本同版式优先，其次参考留白和页序。逐页检查 `anchor_id`，不合适时用 `--anchor 新页ID=样页ID` 指定，可重复。不能只给整板或逐页接力参考。不要让普通内页照搬封面主角。
- **同一主体换场景**：同一产品或特定物件跨页出现时，在新页 ledger 设 `reference_kind:"subject"`，用 `--anchor` 明确绑定有这个主体的原始样页。仅借风格或换展品时保持默认 `style`。只在确有延续需求时锁定主体。品牌、人物、包装、屏幕内容需要精确还原时优先复用获准原始素材；生成相似图不是实拍或原件。
- **实际发送**：第二条命令只在本地核对并输出一页请求。先看参考图是否完整、对应正确，再原样使用返回的 `prompt` 和有序 `referenced_image_paths`。不拼接设计清单、转换规则或整份说明。编译拒绝未选、过期或缺原稿的记录；补证据后换目录再导出，不无声降级成纯文字重设计。无预览的快速模式、无选样的指定原稿或纯提示词交付不伪造选样。

没有规划选样的快速模式：按实际提纲先出能建立设计语言的一张所需页，或用已确认的独立参考图。检查、保存来源与哈希。对其余相适合的页面，按下方命令传同一张基准图，核对后使用返回的请求。需要不同视角时换经校验的对应基准，不把封面当作每页构图。不要用此入口跳过已有选样计划。纯文字提示词交付无需基准图。

```bash
python scripts/slide_references.py /abs/layout-plan.json --id detail --seed /abs/approved-product.png --data-handling standard
```

## Short prompts for boards and individual slides

“先看两套模板提示词，先别生图”是出图前的文字预览：按 `style-options` 规划并用 `--preview` 导出各方向 `preview.txt`，在对话中展示后暂停，不调用生图，不把文字当成已完成的选样，也不跑全稿 `--prompts-only`。若材料中带内部版本名，用 `preview_title` 写公开主题。精简的是设计指令，不是入选页的上屏文案。

Keep the design analysis internal. For a board, use its short direction and one numbered outline line per tile. For a standalone specimen or final slide, use **one short line + the exact on-screen outline for this page**. Avoid a placement recipe: no left/right instructions, coordinates, preset card counts, diagram-by-diagram directions or layout metadata unless the user or a required template explicitly constrains placement. Prefer a short art-direction phrase or an approved reference for continuity. Never send the entire report or visual-system JSON. Reconstruction of an existing image is a different task and still requires precise object/geometry instructions.

```text
设计一张16:9中文产品路演PPT内页，日系生活杂志插画风，多留白。只用以下文字：
导览的四项 AI 能力
智能问答：解答参观路线和开放时间的问题
语音助手：用一句话设置活动提醒
图像分析：识别展品并介绍细节
个性化推荐：根据兴趣和停留时间推荐路线
```

Use the actual language, occasion, content and style, not this example as a universal theme. For a bare outline experiment omit the style. Compile from the latest reviewed ledger; the layout plan is an internal, hash-bound record, not the prompt. Example from the skill root:

```bash
python scripts/slide_prompts.py /abs/layout-plan.json --preview --style "日系生活杂志插画风" --out-dir /abs/prompts/option-a
# Only when skipping previews and there is no approved visual source:
python scripts/slide_prompts.py /abs/layout-plan.json --style "日系生活杂志插画风" --out-dir /abs/prompts/no-reference
```

- Use a fresh output folder. Use the same plan with `--preview` and a different short style per direction. Read `preview.txt`; `--sample-only` extracts only the anchor for a separate single-page test. With neither flag the script writes all page prompts. `--context` overrides language and occasion, e.g. “英文课堂汇报”. Only use files actually needed. Each TXT is the full request; index.json binds page IDs, exact bytes and outline. Record any actual retry prompt separately. Legacy plans are checked against their old hashes, not reused as instructions.
- Put exact title, optional subtitle, body_copy, labels, chart_text/table_text, required_text and footer in display order. Use strings or lists of exact lines; supply units, denominators and caveats with the claims. Put any data needed for a displayed chart/table in verified plain-text rows as well as retaining the native data record internally. Set footer to an empty string if absent. Critical fields must already occur in that copy. Never add numbers from a chart file path, suggested examples, rationale, source IDs, speaker notes or a previous image. For a structural-only excerpt, review its real display copy before compiling; label the excerpt outside the image.
- Check the resulting prompt against the actual approved text and style. Fix an overfull page at outline level with permission, not by silently dropping details. If showing prompts only, return them without calling imagegen. For production, use one built-in call per page; copy project-bound results into the project.

### Prompts without generating images

For “只要逐页提示词”, use the existing `outline` phase and deliverable, including when starting from approved copy. Set `stop_after:"outline"`, `request_previews:false`; no preview selection, generation, OCR or image authorization is needed. Run `slide_prompts.py` as above with `--handout-only` instead of `--preview` to write only `prompts.md`. Register this as `--deliverable outline=/abs/prompts.md`. Verify state, then use `validate_delivery.py --outline /abs/prompts.md --prompts-only` plus the usual project state, slide-copy ledger, sources, claims and JSON report. This checks page-by-page copy without exposing private planning or speaking cues. Inspect the style line separately. For an actual narrative outline with prompts, keep purpose and speaker takeaways outside the prompt blocks; use ordinary outline QA, **not** `--prompts-only`.

## Correct and register each page

Treat generated output as visual production, never as factual authority:

1. Fully decode the file and normalize to exact 16:9 with non-distorting crop/pad.
2. Reconcile titles, names, dates, numbers, units, charts, and footers with `slide-copy-ledger.json` in both directions. Inspect illustrations for unapproved badges, age, pricing, speech bubbles, UI values or claims. Reject or correct invented extras even when every required line is present. A later explicit request to convert a particular mock-up faithfully may preserve its visible text as user-supplied illustration content; it does not become evidence for the report.
3. Compare to the selected artwork at equal size: main focus, grouping, breathing room, signature marks, contrast and relative emphasis. Then zoom in: check decimals, signs, formulas, row/column associations, charts against actual values and units, arrows and scope notes. Check bars against a common baseline and scale, not just rank or labels. OCR is an aid, never proof of visual accuracy.
   - If the whole layout drifted, first fix the source/role, not the word count. If just one value, glyph, or bar is wrong, edit that element on the best render and keep everything else unchanged. Recheck **all** text and geometry after each edit, not just the requested change.
   - Limit to two targeted retries per page before changing method. If a precise data graphic still fails, preserve the approved design and rebuild only the data graphic from verified inputs with a suitable chart tool when permitted, or report the blocker. Do not silently omit the figure, reflow the whole slide, or accept misleading geometry. Keep failed trials out of final manifests.
4. Add the accepted path/hash/dimensions/critical fields to `slide-manifest.json`.
5. Inspect a natural-order contact sheet for rhythm and every page at readable size.

AI typography may later be rebuilt as native editable objects, but the requested image deck must itself remain correct and readable.

## Reuse approved templates and unchanged pages

When the user supplies or approves an existing complete template package, reuse its
selected style ledger, visual system, and planned layout files after checking hashes,
geometry, readability, font availability, and suitability for this project. Preserve
its original provenance; do not claim old previews were generated for new content.
Do not invent two or three new choices when the user has already selected a style.
If a new overview is requested, compose the applicable validated layouts in plan order.

After accepting a raster deck, record a versioned per-page reuse index. The QA report
must bind the current copy ledger, slide manifest, and visual system:

```bash
python <skill-root>/scripts/page_reuse.py record \
  --ledger /abs/slide-copy-ledger.json --visual-system /abs/visual-system.json \
  --slide-manifest /abs/slide-manifest.json --qa-report /abs/qa-report.json \
  --index /abs/reuse-index-v1.json
python <skill-root>/scripts/page_reuse.py plan \
  --ledger /abs/slide-copy-ledger.json --visual-system /abs/visual-system.json \
  --index /abs/reuse-index-v1.json
```

The planner compares stable IDs and on-screen data, selected visual-system hash,
original QA hash and image bytes. Use numbering=overlay for separate native numbering,
none when unnumbered, baked for printed raster page numbers. Inspect every moved page
and refresh overlays; unknown numbering is not clearance to reuse an old printed page number.
Keep IDs stable across order changes. Reconcile metadata and notes separately; a
changed footer or data still invalidates the image. Only visually unchanged pages become
`reuse-candidate`; they are not automatically accepted. Regenerate changed pages,
reconcile reused pages to current sources/claims, refresh state checkpoints, and run
whole-deck final QA. Global design changes invalidate all pages. Never reuse a full
source-slide raster as an editable reconstruction artifact.
