---
name: ppt-gen
description: Create or continue an evidence-backed Word report, slide outline, image-first PPT, layered editable PPT or speaker notes. Also use for outline adaptation, style samples, image-to-PPT conversion, deck revision, PPTX font embedding, classroom playback PPT and PDF export from a final deck, or QA. Chinese-first, exact 16:9, offline OCR.
---

# Ppt Gen

Produce only requested outputs while keeping facts, page identity, and visual intent aligned. Chinese-first; otherwise follow the primary material. The established PPT route is intentionally image-first: approved slide images become the visual contract, then `image-to-editable-ppt` reconstructs editable objects. Do not silently replace it with a native-first authoring route.

## First response: agree on the stops before producing anything

Exception for a bounded read-only outline check (“能进排版吗 / 对一下有没有漏讲”): when inputs and scope are clear, follow [content review](references/content-review.md) only. Report findings and stop; never start design, ask for a style choice or change their files.

For a new or materially changed task, inspect what the user supplied, then **ask and wait**. Use [the opening round](references/idea-interview.md) in the user's language. For a new PPT, clarify the requested end product and intermediate review stops **separately**, then audience, length and key requirements as needed. Offer concrete choices with a recommendation. Do not generate even a cover, sample or full draft while awaiting answers. Never treat silence, a preselected option, "做一版 / 先做个初稿 / 试一下 / 继续" or a preferred aesthetic as permission to skip interview or style selection.

Unless already settled, recommend two **multi-layout template boards** (one image per direction, the same representative slides on both), then **stop for the user's choice** before producing the deck. “一版” counts final decks, not preview options. Explicit full automation, a supplied fixed design, a confirmed selection, a directly requested skip, faithful conversion or a non-design task follows its own route. Reuse settled answers on resume.

## Load the exact companion skills

Read each applicable companion skill completely before its stage. Before production, use `grill-me` → `grilling` for the default idea interview, following [references/idea-interview.md](references/idea-interview.md). Resolve these skills in the current environment, not through machine-specific paths. Then route the production companions in this order and record the implementation in state:

1. Use `documents:documents` for DOCX creation/editing/render QA.
2. Use `pdf:pdf` for PDF extraction/render/inspection.
3. Load `pptx` whenever any PPTX is input or output; it owns PPTX inspection, package/render QA, and presentation-tool routing.
4. Use `presentations:Presentations` for native PPT packaging/editing only when selected under the `pptx` workflow; it does not replace the image-to-editable reconstruction stage.
5. Use built-in `imagegen` for requested style previews, layout specimens when applicable, and new final slide images.
6. Use `image-to-editable-ppt` only for reconstruction from approved slide images/image-based material.

Companion validation is additive. This orchestration layer may tighten but never waive it.

## Phase graph and deliverables

Treat phases as resumable targets, not a mandatory chain:

| ID | Purpose | Typical output |
|---|---|---|
| `brief` | route, constraints, privacy, authority | project brief/state |
| `report` | research and synthesis | substantive DOCX |
| `outline` | evidence into slide story | slide-copy ledger/outline |
| `style-options` | 2–3 visual directions | one 16:9 template board per direction |
| `template` | lock visual system | outline-specific layouts + optional deterministic overview |
| `image-deck` | produce approved rasters | slide images and/or image PPTX |
| `editable-deck` | reconstruct objects | editable PPTX |
| `deck-revision` | revise an existing editable deck | versioned revised PPTX |
| `speaker-notes` | final-order talk track | notes JSON/DOCX/PPT notes |
| `qa-package` | delivery acceptance and final classroom export | QA evidence, classroom pack |

Read [references/deliverable-contracts.md](references/deliverable-contracts.md) before execution, [references/data-contracts.md](references/data-contracts.md) before writing ledgers/handoffs, and [references/quality-gates.md](references/quality-gates.md) before accepting artifacts.

Record exact file `deliverables` separately from phase `targets`. A phase can yield one requested file without its siblings. Do not synthesize omitted upstream artifacts merely because the full graph contains them.

## Intake, source adaptation, and privacy

For planning, group talks, and classroom review, read [references/workflow-options.md](references/workflow-options.md). Infer the scenario and read the actual rubric/materials **before** interviewing. Recommend the central question, not a generic questionnaire. Apply `scripts/brief_modes.py` to the agreed brief and again to the proposed outline. Don't run a slide planner for report-only or a precise edit. Respect per-run overrides. Saved preferences require opt-in and cannot authorize uploads, publishing or extra outputs.

Follow [references/intake.md](references/intake.md) and, for a new or materially changed brief, [references/idea-interview.md](references/idea-interview.md). Default to a `grill-me`/`grilling` interview: resolve the idea in dependency-aware rounds, recommend answers, challenge material tradeoffs, and obtain confirmation of the agreed production brief before generating deliverables. Reuse supplied answers; do not cap the interview at three grouped questions or repeat it on every continuation.

“直接做” alone permits starting with assumptions; it does not delegate the later style choice. “全程不停 / 不用再问，全部你定” delegates unresolved choices. “先问清楚，再自动做完” requires the interview first. Explicit stops and privacy, authority and QA gates always win.

Before routing supplied files, run `scripts/source_adapter.py`. Inspect contents, preserve originals, hash authorities, and adopt `source-manifest.json`. Choose and record:

- `source_policy`: `faithful` or `verify-update`;
- `data_handling`: `standard` or `local-only`.

For a bare topic with no file, first persist the user's wording verbatim as a project-local `sources/user-brief.md` and adapt that file; do not fabricate a source manifest from memory. When web research adds authorities, save a small local evidence record for each source (title, URL, retrieval time, relevant locator/summary), hash it, and append it to the manifest so claim IDs never point to an unrecorded web result.

Decide `data_handling` before web research, image generation, OCR, or worker dispatch. `local-only` prohibits remote calls/uploads; do not promise identical visual fidelity if remote visual generation is unavailable.

Run `scripts/preflight.py` before expensive work. Check the actual required document/PPT/OCR/font tools and agent-only capabilities. For long runs, create/render a tiny Chinese DOCX/PPTX smoke artifact using the selected companions. Read [references/runtime.md](references/runtime.md) for runtime setup, offline preparation, caching, or sharing with another computer; preflight and execution share the same tool resolver.

## Initialize, resume, or retarget state

Use `scripts/project_state.py` for multi-phase, multi-page, or resumable work. Initialize with route, targets, deliverables, and mode; add authority inputs immediately. Example (confirm flags with `--help`):

```bash
python <skill-root>/scripts/project_state.py init <project-dir> --quality standard \
  --name "<project>" --mode guided --source-policy verify-update \
  --data-handling standard --start-at report --stop-after qa-package \
  --deliverable report-docx --deliverable slide-images --deliverable editable-pptx \
  --deliverable speaker-notes-docx --deliverable qa-report
python <skill-root>/scripts/project_state.py add-input <project-dir> primary=/absolute/input/path
python <skill-root>/scripts/project_state.py record <project-dir> --preference brief_status=confirmed --decision "<actual user answer or approved brief>"
python <skill-root>/scripts/project_state.py show <project-dir>
```

State rules (use `--help` for the exact subcommand syntax):

- `current_stage` is derived from unresolved requested targets; never point it to a skipped phase.
- A phase becomes `completed` only with an existing artifact, acceptable QA, and any required per-page checkpoints.
- `completed` run status is derived; no pending/stale/failed target may remain.
- On “继续”, run `verify` first. Missing or hash-changed inputs/artifacts make the owning phase and transitive consumers stale.
- On stop, persist page checkpoints and `pause`; on continuation `resume` from the first valid unresolved target.
- When the user extends/reduces scope, use `retarget`; never discard accepted earlier work.
- When the user edits/replaces an artifact, preserve it and `adopt` it as the new authority or make a versioned output.
- Before a revision, show the impact: regenerated pages, numbering-only changes, preserved manual edits, notes and appendix changes. Stable IDs survive reordering. Never replace a changed teammate deck with an earlier cache.
- For QA-only work, target `qa-package`, request only `qa-report`, and register each existing deliverable with `add-input --stage qa-package --artifact-role <validator-role>`. It remains an input, not a new production deliverable; see the example in `references/intake.md`.
- Record selected style, structured source/privacy/OCR policies, worker implementation, warnings, attempts, hashes, and validation evidence. Route implementation/attempt details through `record --preference worker_implementation=<name>` and `record --decision "attempt:<stage>:<summary>"`; route warnings and evidence through `set-stage --warning ... --artifact role=/absolute/path` (or page equivalents). Do not rely on chat memory. Keep state `policies` consistent with `source-manifest.json`, preflight, and `editable-handoff.json`.

Use `--stop-after` for the endpoint, repeat `--pause-after` for intermediate reviews (see [intake](references/intake.md)). In `guided`, wait at style selection and agreed reviews; `stepwise` pauses after every accepted phase. Use `continuous` only when delegated. Check project state **before** any downstream production, not just when recording its result.

## Build source and copy authority

For bare-topic factual work, research enough for a substantive report under the chosen source policy. Prefer current primary/authoritative sources, retain locators/cutoff, and distinguish fact, user authority, and analysis in `claim-ledger.json`.

Before **creating or consuming** an outline, follow the editorial modes in [references/workflow-options.md](references/workflow-options.md). Read the entire source first. Use 智能优化 (`smart`) for new narratives, 保留原稿 (`preserve`) for supplied page-by-page outlines unless authorized otherwise, and 自由重构 (`rebuild`) only when requested. Don't infer rewrite permission from auto-run, a design change, or a quality tier. Never restructure a conversion, notes-only run or bounded edit.

Before adapting content or designing slides, follow [content review](references/content-review.md). Freeze the agreed source requirements independently of the display copy; never reconstruct acceptance criteria from the finished deck. Use the same review for structural revisions. No extra interview, deliverable or stop. A faithful conversion, notes-only job or bounded edit does not authorize a rewrite.

Lock the chosen version in `slide-copy-ledger.json` **before** designing. It is the exact authority for titles, body text, values, units, charts, sources, and page identity. Keep rationale, source mapping and speaker cues separate from approved on-slide text. Never retype critical content from memory. Markdown versions may aid review but are derived views.

Before generating a raster, persist each module's identity, content, relationships, layout intent, independent asset paths/hashes and verified chart/table records in that ledger. See [references/semantic-objects.md](references/semantic-objects.md). During conversion read positions and visual styling from the approved image, and semantics and values from those records. Never estimate missing year-by-year figures from pixels.

## Report and outline

Create a rich report rather than a stretched outline. Render the DOCX and inspect all pages. Convert the accepted report/authority into a page-by-page story with one judgment per slide, evidence, source, visual intent, and speaker takeaway. Use comparison + data + charts only when reliable evidence exists.

Default classroom presentations, paper explanations and project defenses to **详解型**. Follow [content density](references/workflow-options.md#课堂内页的信息密度) when writing the outline: show the evidence and the reasoning needed to explain the result, not just a large headline. Carry the resolved scene, density and whitespace into the reviewed ledger. Respect explicit overrides, approved copy, quiet pages and faithful conversions.

## Visual decision and deterministic template

Before the first layout or preview, run `scripts/content_review.py LEDGER --source-manifest MANIFEST` on the full story. Inspect its `checks`, prerequisite, pacing, title and case warnings using [the review guide](references/content-review.md). A slide should answer one question; its title need not be a question. Resolve omissions before imagegen. Keep review metadata out of prompts.

For new designs, exclude **深色科技风** and **瑞士海报风** from suggestions, prompts and automatic picks. Apply the [visual criteria](references/design-directions.md) to the rendered results too, including retries and runs without previews. A technical topic does not imply either aesthetic. Preserve faithful conversions and explicitly mandated designs.

Read [references/visual-system.md](references/visual-system.md) and [references/design-directions.md](references/design-directions.md). For new design **before any preview**, read the complete outline including dense and closing pages. Group pages by what the audience needs to understand. Compile internal focus, reason and reading structure with `scripts/layout_plan.py`. Offer a short page → role → reason map without an extra stop. “动态模板” means adapting to this outline, not animation.

For a new design, use the [direction library](references/design-directions.md) **after** reading the full outline. Shortlist by audience, main task, evidence and available assets. Test each direction against the central example and the hardest page. Explain each choice with a concrete page, not a generic style label. When skipping previews, use the same fit test for one direction without generating options.

For `style-options`, use `scripts/slide_prompts.py --preview --style "<one tailored phrase>"` once per direction. Each candidate is **one 16:9 board of complete, independently readable preview slides**, normally six in a 3×2 grid. Each frame is exact 16:9. Hide the external captions: the slide itself must still tell the story with the approved title, body, evidence and qualifications, not just a heading, icons or one metric. Preserve intentional sparse covers. Include comparison, case/example and chart layouts where supported. Use all pages on shorter decks. Single-slide selection is only for one-page material or an explicit request. Keep individual preview PNGs and check their pixels against the board per [visual-system.md](references/visual-system.md). Do not make the final slides yet. For “先看模板提示词”, show just the board prompts (one per option) and wait before image generation; this does not complete style selection.

Default new multi-page previews to [board-first review and selective repair](references/visual-system.md#hybrid-preview). Choose a visual theme for each direction; translate each page's relationship into its own composition. Inspect the actual board, record `preview_review`, run `scripts/preview_review.py` and redraw only rejected tiles with built-in imagegen. Recheck the assembled board **before** showing or selecting it. Do not turn a design motif into a repeated illustration column. Keep the same rhythm check for new pages outside the preview.

For template specimens and final pages, use `scripts/slide_prompts.py` on the current plan: **one short direction + this page's complete approved text**. With a selected board, use [reference routing](references/visual-system.md#reference-routing) and `--style-options`; preserve the actual chosen artwork separately from any corrected/typeset preview. Without a reference use the occasion, optional style and whitespace. Keep coordinates, placement recipes, OCR and layer instructions out. “只看全稿逐页提示词” is an `outline` deliverable: use `--handout-only`, validate with `--outline …/prompts.md --prompts-only`, then stop. A requested comparison uses separate versioned outlines and page mappings; don't render all variants by default.

- Quick skips optional previews/specimens, not planning; standard compares two directions; premium compares three and samples the actual layout set if continuing to template. Test the hardest editable page when requested. Explicit targets/stop points win. Keep content depth, whitespace and art direction independent. For “留白多/元素少”, remove ornamental elements first; keep required evidence, units and readable type.
- When previewing in guided/stepwise mode: show the actual A/B (or A/B/C) boards with matching page order and different designs, persist `style-options.json`, then wait for selection.
- Continuous: hard-gate, score, select, and record the reason automatically.
- Skip for faithful reconstruction, supplied fixed design, or a run ending before visuals.

Lock `visual-system.json` even without previews. Never use a board or its cropped thumbnails as final slides. At the separate post-selection template stage validate one exact-16:9 specimen per planned role. Compose a final template catalog only when requested with `scripts/compose_template_overview.py`. Six fixed roles remain for explicit classic-six requests and old packages only. Never make a data chart to fill a slot.

For a hand-drawn or distinctive design that will be editable, check the [local type and icon kit](references/typography.md) against actual titles before committing to a look. Keep the prompt short; do not promise the image model will reproduce a typeface.

## Generate and register slide images

After board selection, run `scripts/slide_references.py INDEX --id SLIDE_ID` and inspect its inputs. **Same page: redraw the original tile. Unshown page: borrow style from a compatible interior sample and compose for its own content.** Never substitute a reflowed proof, a previous generated page or the board alone. Use the returned short prompt and ordered image paths in one built-in `imagegen` call per page. Respect local-only restrictions. For a supplied fixed design use the user's actual source; when skipping previews without a source, establish a consistent look on a representative requested page first.

Inspect the first difficult page before scaling up. Compare at equal size with the actual chosen artwork for hierarchy and visual drift; check copy, data geometry and stray text at full resolution. Follow [targeted repair](references/visual-system.md#correct-and-register-each-page), then inspect natural-order contact sheet and register accepted project-bound files in `slide-manifest.json`. Do not sacrifice design for anticipated OCR or editability.

On revision/resume, use `scripts/page_reuse.py` to identify unchanged accepted rasters. Regenerate affected pages only; reuse is a candidate decision, never an automatic QA pass. Refresh state/page evidence and verify the final whole-deck order, copy, geometry, and visual consistency.

If `slide-images` is requested, deliver them. If `image-pptx` is requested, package the same manifest pages in exact manifest order as one full-canvas image per slide. Produce neither sibling unless requested.

## Build the editable deck with offline OCR

Read [references/typography.md](references/typography.md) with the object rules below. Check the original face first. For missing, handwritten or stylized text, run `scripts/font_match.py` on the actual copy, compare strokes and widths, and pass the reviewed font/preview pair plus availability to the worker. Audit manifests using bundled fonts before acceptance. Keep text native; never replace original artwork with stock SVGs in faithful mode.

Read [references/semantic-objects.md](references/semantic-objects.md) before dispatch. Use the companion as the reconstruction base. Group related text and artwork by meaning, keeping shared backgrounds separate. Use a versioned object-level pass for missing grouping, relationships, table contents, native chart data or corrections. Test representative edits on disposable copies with `scripts/edit_probe.py` for illustrated groups and appropriate native checks for other objects. Keep upstream and downstream acceptance evidence separate.

Before dispatch, write `editable-handoff.json`. It must include absolute paths to authority ledgers/source images, hashes, `ocr_policy: offline`, `ask_for_ocr_token: false`, `data_handling`, allowed image backend, worker implementation, and a prompt tail.

The user's offline selection overrides companion default intake: do not ask for or use a PaddleOCR token. Append the handoff path and policy tail to every page-worker prompt. Use ledger text to correct OCR. “Offline” describes OCR/text hints; if `standard`, the companion may use an allowed built-in visual backend for isolated assets. If `local-only`, disable remote image generation/uploads.

For prepare, use `scripts/offline_prepare.py` as documented in `references/runtime.md`. It forces `editppt prepare --no-text-hints`, then runs local page geometry hints and Apple Vision recognition, producing `offline-preparation.json`. Never use unguarded prepare or `editppt run hints`; clearing the token environment alone does not disable a configured token. Include the execution report and each page's `offline-recognition.json` path in the worker handoff.

Then follow `image-to-editable-ppt` per-page reconstruction/dispatch → record → finalize. Rebuild text, simple shapes, tables, and known-data charts as independent editable objects; reserve PNG assets for complex photography/texture/illustration. Require each page's `validation.json` and rendered source/editable comparison. Never accept a source-slide screenshot with empty, tiny, hidden, or unrelated overlays as editable.

## Revise an existing deck

Adopt the latest user-saved version. Follow [revision checks](references/content-review.md#revision) even for hand edits. Compare by content ID, not position. For insertion, split, merge, deletion or reorder, use [revision v2](references/data-contracts.md#deck-revision-authority) and recheck the full content baseline; never park new pages outside validation. Report rather than fix unrelated manual changes.

For `deck-revision`, preserve the original and inspect real slide order, masters/layouts, native text, notes, relationships, and media. Record page/object requests in `revision-checkpoints.json`. Use the presentation tools selected by `pptx`, render every changed page and a whole-deck contact sheet, confirm requested edits and unchanged critical content, then save a distinct versioned `revised-pptx`. Final QA binds the original PPTX, revised PPTX, and revision checkpoints together; never validate the revised deck alone or overwrite the original.

## Write speaker notes

Apply [references/workflow-options.md](references/workflow-options.md) for strict/approximate timing, speaker allocation, demo fallback, transitions, cuts and questions. Tie every section to the actual accepted deck. Reserve demo and transition time when outlining; validate the script itself. A notes-only change must not trigger new slide images.

Derive `speaker-notes.json` from the final accepted reference deck order, not an old outline. Without a requested duration, choose a natural total (normally 20–40 seconds for cover, 45–90 seconds per content page). Include exact page/title, target time, goal, spoken script, cue, transition, and claim/source cautions. Render only requested notes formats. Final QA reconciles the notes ledger and rendered output against both `slide-copy-ledger.json` and the reference deck. If `ppt-notes` is requested, inspect the delivered PPTX's native embedded notes and slide-to-notes relationships; a matching JSON or DOCX alone is insufficient.

If the user specifies a duration, persist `requested_duration_seconds` with state `record --preference`. Use `scripts/speech_timing.py` to estimate the actual spoken text before rendering. Record language/rate assumptions and explicit demo pauses in the notes ledger; time labels must fit both the script and the user's target. Estimates are not a timed rehearsal.

## Portable delivery

For classroom talks, defenses, off-device presentations and full multi-format runs, default to **课堂放映包** as a single `classroom-pack` deliverable at `qa-package`. Include it in the agreed brief; respect explicit subsets, review stops and opt-outs. Read [classroom delivery](references/classroom.md). An existing saved final PPTX can start here directly without redesign, reconstruction or a fresh interview when scope is clear. For an editable-only output, run the font-only step before binding the final version to its ordinary QA. No extra static siblings when only an editable file was requested.

Use `scripts/classroom_pack.py build` after all edits and embedded notes are saved. Supply that exact PPTX, not the earlier image deck. Verify font payloads and cross-check the newly rendered static PPTX and PDF. Rebuild into a **new** directory after later edits. Disclose missing/unsupported fonts, static-only limitations and viewers not tested. Do not assume local font installation travels with the deck.

## Validate and deliver

Before verification register the requested deliverable itself, not just evidence. Example for an options-only run: `project_state.py set-stage PROJECT style-options --status running --deliverable style-options=/absolute/style-options.json`. Verify and validate with the corresponding flags, then attach the resulting QA report with `--artifact qa-report=/absolute/qa-report.json`. A preview-only stop with no selection is accepted with a warning; never infer a selection from preview scores in guided mode.

Recheck content, explanations, transitions, evidence scope and on-screen readability independently after the last save. For coursework, challenge each central conclusion against the rubric and include evidence-backed responses in requested notes where appropriate. Summarize only material issues, pending off-screen content and the verified handoff checklist in [references/workflow-options.md](references/workflow-options.md).

Run state `verify` immediately before accepting each deliverable phase, then run `scripts/validate_delivery.py` without `--structural-only`, passing `--project-state`, `source-manifest.json`, and `claim-ledger.json` plus that phase's complete hard-gate bundle. This permits an accepted report to feed a later deck; the final `qa-package` confirms that every requested deliverable still has current hash-bound QA. The verify checkpoint revision must equal the state revision at validation time. Editable output includes the handoff, slide/source manifests, copy ledger, and hash-bound source/editable/comparison renders; deck revision includes original, revised, object-level checkpoints, and hash-bound visual evidence; speaker notes include the notes ledger, slide-copy ledger, reference deck, and rendered DOCX evidence; report and image-PPTX delivery likewise pass their render-evidence JSON manifests defined in `references/data-contracts.md` (a naked PNG or render directory is not accepted). Requested `ppt-notes` includes native embedded-notes validation. An image-only reference deck also passes its approved `slide-manifest.json`; the validator binds the actual embedded page images and order as well as titles. `--structural-only` is diagnostic only and never counts as final-delivery QA, phase completion, or delivery authority. Perform the visual/open/render QA required by document/PPT skills. The validator must fail closed on malformed/empty packages, missing media/relationships, corrupt images, missing authorities/evidence, page/order/critical-copy mismatch, fake editability, OCR/privacy handoff mismatch, incomplete revision checkpoints, or notes mapping/embedding errors.

Editable final QA additionally passes `--offline-preparation`; the execution record must bind the current handoff, ordered source images, and local recognition outputs. Reuse of OCR/render cache never waives source hashes, semantic checks, final visual inspection, or companion QA.

Write `qa-report.json` with tri-state results and evidence. Deliver only requested artifacts, with absolute clickable paths, plus concise assumptions, selected style, source policy/cutoff, data handling, expected duration, QA status, and any warnings. Never call a warning-free Boolean pass when warnings remain.

### Automatic font reminder at handoff

After the **last save**, check the actual user-facing PPTX. For every editable, revised or notes-bearing deck and classroom pack, read `font_reminder` from the final QA or `classroom_pack.py` output. If present, put **one concise Chinese reminder beside the final links**, even in continuous mode. Do not leave it only in logs. Name affected fonts and pages, distinguish a missing face/glyph from an embedded custom font on an untested device, and recommend a verified playback file only if it was actually delivered. Recheck after edits; omit stale or duplicate notices. Follow [classroom delivery](references/classroom.md). No font reminder for fixed images alone, or when no relevant risk remains. This is not a request to add slides, install fonts or schedule a reminder.

## Common invocations

- “我只有一个想法，先用 grill-me 帮我问清楚，再开始做。”
- “先把方案问清楚，我确认后你就不停下全部做完。”
- “介绍一个主题，只做到 Word 报告。”
- “我有报告，从大纲开始；风格图让我选。”
- “通读我这份大纲，智能优化和自由重构各做一版，对照原页，只给我大纲和逐页提示词。”
- “先通读大纲，按内容配版式。证据保留，多留白，给我三套不同风格的多版式总览，选完再做。”
- “只生成 PPT 图片，不要打包 PPTX。”
- “把这些图片离线转为可编辑 PPT，不要问 OCR token。”
- “修改这份现有 PPTX，只交付新版 PPT。”
- “这是我最后改过的 PPT，打个教室放映包，保留可编辑版。”
- “根据最终 PPT 写逐页讲稿，时间你定。”
- “从主题开始全部做完，不要停，细节你决定。”
