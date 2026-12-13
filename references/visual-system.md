# Visual direction and image generation

## Read the whole outline before choosing a look

Read [workflow-options.md](workflow-options.md) and [design-directions.md](design-directions.md). For a new design this is a required reasoning step even when skipping previews. Read **all** slides, including evidence tables, user constraints, ending and appendix. Do not treat slide titles or keyword matches as an outline. If only a topic exists, complete the authorized outline first. For a style-only exploration without an outline use an explicitly labelled fragment, never promise full-deck fit. Leave faithful conversions and fixed designs untouched.

1. For each page identify what the audience must understand, what proves it and how the eye should travel. Choose a structure from those needs, not a universal list. Prefer one primary visual and connected quiet space. Use native reference tables for multidimensional lookup, not an ornamental matrix.
2. Cluster repeated reading patterns into one family. Keep genuine outliers, e.g. one case transcript or decision matrix. Do not add filler sections, diagrams or end cards. Inspect density across adjacent slides and record where information-heavy pages must break the rhythm. Only split, remove or move copy with authority. Distinguish visual whitespace from evidence depth.
3. Before the first image, annotate the reviewed, ordered slide-copy ledger, e.g. `"layout":{"id":"voice-demo","focus":"语音指令","reason":"展示一次操作","composition":"原话与反馈构成一组对话","whitespace":"airy"}`. Record the reading relationship, not a drawing prescription. Use stable page IDs, contiguous page numbers, real title/purpose and reusable lowercase layout IDs. Optional per-page whitespace overrides the global default. For a standalone styling experiment mark any excerpt; never mistake that excerpt for complete production copy.
4. Run `brief_modes.py` again. Compile the annotated ledger, e.g. `python scripts/layout_plan.py /abs/slide-copy-ledger.json --sample-id voice --whitespace airy --output /abs/layout-plan.json`. Omit sample ID if previews are skipped. The script checks and binds the designer's decisions; it does **not** replace reading or assign roles by keyword. Give the user a short page → role → why summary, not an extra confirmation step.
5. Save the compiled object verbatim in `layout_plan` on style-options and visual-system. If applicable, pass the same ledger to validation. A new ledger requires recompiling and reconsidering affected material; preserve original selections and files, version the derived records.

## Generate comparable style previews

Prefer a representative **content** page that tests the dominant communication problem. For data-heavy decks prefer a challenging real page. For style-only selection, an identified excerpt is acceptable. Never compare unrelated content. Record comparison_content_id and exact copy. When no preview is requested, do not invent selections or paths.

Use built-in `imagegen`, one call per candidate, on identical representative content. Vary the whole system—not only colors:

- palette and contrast;
- Chinese typography and hierarchy;
- grid, density, whitespace, and rhythm;
- photo/illustration treatment;
- icon and shape language;
- chart styling and source footers;
- ease of object-level reconstruction.

Use real project titles and ledger-approved copy. Save exact prompts, prompt_sha256 and output hashes. Populate `style-options.json` after each candidate so a stop does not erase the decision context. Preview scores are reasoned assessments, not measured accuracy.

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

In a template run, validate a distinct exact-16:9 specimen per role. Reuse a valid final-copy preview if it fits. When an overview is requested use e.g. for a two-role plan:

```bash
python scripts/compose_template_overview.py --visual-system /abs/visual-system.json \
  --slide 'scene:情境=/abs/layouts/01.png' --slide 'decision:决策=/abs/layouts/02.png' \
  --output /abs/template-overview.png --json-out /abs/template-composer.json
```

The composer owns the 1920×1080 canvas and integer 16:9 thumbnails, centers short final rows, and never invents a page. A request for a six-tile view can use six actual role specimens if applicable. Only for a classic-six request or an old package without layout_plan, use cover / section / narrative / comparison / data-chart / conclusion and six legacy `--slide label=path` inputs. No fake chart data; use a clearly labeled structural placeholder only for explicitly requested empty templates, never for real evidence.

## Short prompts for previews, specimens and final slides

Keep the design analysis internal. The real image request is **one short line + the exact on-screen outline for this page**. Avoid a placement recipe: no left/right instructions, coordinates, preset card counts, diagram-by-diagram directions or layout metadata unless the user or a required template explicitly constrains placement. Prefer a short art-direction phrase or an approved reference for continuity. Never send the entire report or visual-system JSON. Reconstruction of an existing image is a different task and still requires precise object/geometry instructions.

```text
设计一张16:9中文产品路演PPT内页，日系生活杂志插画风，多留白。只用以下文字：
校园旧书交换的四个步骤
登记：填写书名和书况
查找：搜索想读的书
预约：和同学商量交换时间
交接：见面确认书况，完成交换
```

Use the actual language, occasion, content and style, not this example as a universal theme. For a bare outline experiment omit the style. Compile from the latest reviewed ledger; the layout plan is an internal, hash-bound record, not the prompt. Example from the skill root:

```bash
python scripts/slide_prompts.py /abs/layout-plan.json --sample-only --style "日系生活杂志插画风" --out-dir /abs/prompts/option-a
python scripts/slide_prompts.py /abs/layout-plan.json --style "日系生活杂志插画风" --out-dir /abs/prompts/final
```

- Use a fresh output folder. For each preview direction use the same `--sample-id` from layout planning, `--sample-only` and a different short style; without that flag the script writes all pages, not all images. `--context` overrides language and occasion, e.g. “英文课堂汇报”. Only use files actually needed. Each TXT is the full request; index.json binds page IDs, exact bytes and outline. Record any actual retry prompt separately. Legacy plans are checked against their old hashes, not reused as instructions.
- Put exact title, optional subtitle, body_copy, labels, chart_text/table_text, required_text and footer in display order. Use strings or lists of exact lines; supply units, denominators and caveats with the claims. Put any data needed for a displayed chart/table in verified plain-text rows as well as retaining the native data record internally. Set footer to an empty string if absent. Critical fields must already occur in that copy. Never add numbers from a chart file path, suggested examples, rationale, source IDs, speaker notes or a previous image. For a structural-only excerpt, review its real display copy before compiling; label the excerpt outside the image.
- Check the resulting prompt against the actual approved text and style. Fix an overfull page at outline level with permission, not by silently dropping details. If showing prompts only, return them without calling imagegen. For production, use one built-in call per page; copy project-bound results into the project.

### Prompts without generating images

For “只要逐页提示词”, use the existing `outline` phase and deliverable, including when starting from approved copy. Set `stop_after:"outline"`, `request_previews:false`; no preview selection, generation, OCR or image authorization is needed. Run `slide_prompts.py` as above with `--handout-only` instead of `--sample-only` to write only `prompts.md`. Register this as `--deliverable outline=/abs/prompts.md`. Verify state, then use `validate_delivery.py --outline /abs/prompts.md --prompts-only` plus the usual project state, slide-copy ledger, sources, claims and JSON report. This checks page-by-page copy without exposing private planning or speaking cues. Inspect the style line separately. For an actual narrative outline with prompts, keep purpose and speaker takeaways outside the prompt blocks; use ordinary outline QA, **not** `--prompts-only`.

## Correct and register each page

Treat generated output as visual production, never as factual authority:

1. Fully decode the file and normalize to exact 16:9 with non-distorting crop/pad.
2. Reconcile titles, names, dates, numbers, units, charts, and footers with `slide-copy-ledger.json` in both directions. Inspect illustrations for unapproved badges, age, pricing, speech bubbles, UI values or claims. Reject or correct invented extras even when every required line is present. A later explicit request to convert a particular mock-up faithfully may preserve its visible text as user-supplied illustration content; it does not become evidence for the report.
3. Regenerate/edit any false, garbled, clipped, or unreadable critical content.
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
