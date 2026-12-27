# Intake, routing, and preflight

## Refine the idea before generation

Read [idea-interview.md](idea-interview.md) for the default `grill-me` → `grilling` interview and its confirmation gate. Infer answered items from the prompt and inspect supplied files first. Build questions around material unresolved decisions, not a fixed questionnaire:

1. **范围与运行方式**：从哪一步开始、做到哪一步；具体要哪些交付物；访谈结束后关键节点确认、每步确认，还是全自动不中断？
2. **场景与目标**：给谁看、用在哪里、希望观众理解或采取什么行动；据此再讨论论点、深度、结构和必要的时长/页数。
3. **内容、视觉与隐私**：必须出现/避免什么；证据与反方观点；主文件、品牌、模板、来源/截止日；允许标准云端图片生成，还是素材必须留在本机？

Use the short first round in [idea-interview.md](idea-interview.md). For a new deck, resolve **both** the requested output and intermediate reviews before production. Do not infer automation from “做一版” or treat a recommendation as a user choice. Honor explicit delegation within scope.

Before confirmation, local input inspection and saving interview state are allowed. Targeted fact checks needed to frame a question follow the settled privacy policy; substantive report research/writing, style previews, rendering smoke artifacts, and deck generation wait for the production gate.

## Adapt every input before routing

For any supplied DOCX, Markdown, PDF, PPTX, image folder, or mixed set, run:

```bash
python <skill-root>/scripts/source_adapter.py <project-dir> \
  --input primary=/absolute/input/path \
  --source-policy faithful --data-handling standard
```

Inspect contents, preserve originals and adopt `source-manifest.json`. JSON outlines seed stable IDs and display copy only. Reconcile each draft against the source, including tables, units and footers; confirm scope, rebuild approvals and set `options.language` (slide language, independent of speech). Treat a logo or style reference as `template`, not pages to reconstruct.

If the request is only a topic or one sentence, save that exact wording to `sources/user-brief.md` and use it as the initial local source. For researched web/PDF authorities, create project-local evidence records containing title, canonical URL, retrieval time, and the relevant locator/summary; hash and append those records to `source-manifest.json`. A chat message, search result ID, or uncaptured URL is not a resumable source authority.

Choose one source policy:

- `faithful`: preserve the supplied story/copy; verify only where needed to identify a material error or risk, and disclose conflicts instead of silently rewriting.
- `verify-update`: verify unstable claims with current authoritative sources and update with citations and a cutoff.

## Infer the start phase

| Input or request | Default start |
|---|---|
| Brief topic or loose notes | `report` |
| Substantive DOCX/PDF/Markdown report | `outline` |
| Complete page-by-page outline | `style-options` after reading in preserve mode and checking visual needs; `outline` if optimization or restructuring was requested |
| Approved style/brand/template | `template` or `image-deck` |
| Slide images, scanned PDF, image-only PPTX | `editable-deck` |
| Existing editable PPTX plus revision | `deck-revision` |
| Existing PPTX plus script only | `speaker-notes` |
| Existing requested deliverable plus QA only | `qa-package` |

“从报告开始做 PPT” means the report is input, not permission to rewrite it. “只做报告” ends at `report`. A revision request is a real `deck-revision` phase, not an informal exception.

## Separate route from requested files

Record `targets` (execution phases) and `deliverables` (files) independently. If the user requests PNG slides but no image PPTX, target `image-deck` and request only `slide-images`. If the user supplies all content and asks only for a revised PPTX, target `deck-revision` only.

For existing deliverables plus QA only, import them with explicit validator roles;
do not request them as newly generated outputs or activate their production stages:

```bash
python <skill-root>/scripts/project_state.py init <project-dir> \
  --start-at qa-package --stop-after qa-package --source-policy faithful \
  --deliverable qa-report
python <skill-root>/scripts/project_state.py add-input <project-dir> \
  existing=/absolute/existing-report.docx --stage qa-package --artifact-role report
```

Register source/claim authorities and the usual render/evidence bundle, run `verify`,
then validate with `--report` and the full report gate. The imported artifact remains
untouched. For other kinds use the matching validator role (`image-pptx`,
`editable-pptx`, `speaker-notes`, etc.). An imported artifact needs the same substantive
QA as a generated one; missing evidence is not a reason to silently waive a gate.

## Run preflight before expensive work

Decide `data_handling` before any remote call, then run:

```bash
python <skill-root>/scripts/preflight.py \
  --project-dir <project-dir> --data-handling standard \
  --require-docx --require-pptx --require-editable
```

Use `local-only` when the user requires confidential/fully local processing. In that mode, do not call remote research or image generation and disable remote page-asset backends. Acknowledge any visual-fidelity tradeoff instead of violating privacy.

The preflight JSON must record app/CLI/font availability, OCR and image-backend policy, agent-only checks still required, warnings, and overall tri-state. Before a long production run, make and render a tiny Chinese DOCX/PPTX smoke artifact with the selected companion tools. Verify that `imagegen` and worker dispatch are actually callable when required; a successful CLI check alone is insufficient.

## Defaults

- Language: follow the user and primary material.
- Canvas: exact 16:9.
- Length: content-driven, commonly 10–12 slides and 12–15 minutes if unspecified; do not pad.
- Report: substantive and evidence-backed.
- Story grammar: comparison + data + charts only when reliable data supports them; otherwise timeline, matrix, flow, or qualitative framework.
- Source policy: `faithful` for supplied substantive material; `verify-update` for a bare topic requiring research.
- Data handling: ask or infer `standard`; never infer `local-only` away from an explicit confidentiality request.
- Multi-layout template boards: two in standard, three in premium, none by default in quick; explicit requests override defaults. See [workflow-options.md](workflow-options.md).
- New design only: use [scene defaults](workflow-options.md#课堂内页的信息密度), including 详解型 for teaching and defenses, without adding a required question. Ask about density only if unresolved and material. “留白多” means more connected quiet space, not less evidence. Read the full outline and compile the layout plan before any content-specific previews. Never ask users to name layout IDs or choose a fixed set of page types.
- Editable conversion: `image-to-editable-ppt`, offline OCR/hints, no PaddleOCR token.
- Speaker notes: 45–90 seconds per content page and 20–40 seconds for a cover when time is unspecified.
- Files: isolated project directory, absolute paths, versioned outputs, no original overwrite.

## Skip irrelevant questions and phases

- Report-only: no questions about slide count, duration, or palette.
- Existing report → PPT: read it; interview only unresolved presentation decisions (audience, emphasis, narrative, length, hard constraints, privacy). Do not reopen accepted report claims or rewrite its argument without permission.
- Existing outline → PPT: no new report or factual expansion unless requested. [Collect visual sources](real-assets.md) only within scope; honor supplied-only, confidentiality and explicit asset review stops separately from style choice.
- Faithful image → editable PPT: skip style previews.
- Script-only: no palette question; infer duration from deck density.
- Supplied page count supersedes duration; supplied duration allows page count inference.
- Supplied template/brand is the highest visual constraint.

## Run-mode behavior

For a new design, put `run_mode`, `brief_status` and `pause_after` in the top-level planner request. `awaiting_brief:true` means ask and wait. After the user's reply record the agreed route. For example, “最后要可编辑 PPT，大纲先给我看，再让我选模板”:

```bash
python scripts/project_state.py init PROJECT --start-at outline --stop-after editable-deck --mode guided --pause-after outline --pause-after style-options --deliverable editable-pptx
python scripts/project_state.py record PROJECT --preference brief_status=confirmed --decision "用户确认先看大纲，再选模板"
```

- Set the final endpoint with `--stop-after`, not the first review. Use `--pause-after` once per additional review; keep those stages in explicit targets. This never adds a requested file. Use `retarget --pause-after …` to replace extra reviews. Use `--clear-pauses` only if asked. Do not drop style previews from a new design to avoid waiting.
- For an existing state during intake, record `brief_status=interviewing` or `awaiting_confirmation`; only change to `confirmed` or `delegated` with evidence. Before work, inspect `show`; stop on a pending review, unresolved interview, or paused run. Resume an accepted intermediate review only after the actual user response and a clean verify.
- When `style_decision=ask-user`, show the actual multi-layout boards with the same content, save the unselected candidates, then `set-stage PROJECT style-options --status waiting_user --artifact style-options=/abs/options-v1.json` and end the turn. After an actual choice, record it and its reason in a versioned options file and set `--selected-style` on the style stage. Rebind and validate before completing it. The choice itself counts as this stop. If asked to pick automatically, record that delegation. “继续” alone is not a selection.

Interview depth and production run mode are separate. An explicit request for an interview followed by automatic production uses the interview gate first, then `continuous`. A plain request for uninterrupted automatic production delegates intake decisions as described in `idea-interview.md`.

- `guided`: pause at style choice and any material ambiguity.
- `stepwise`: persist and pause after every requested phase.
- `continuous`: record assumptions and proceed; never skip gates.

On a user stop, finish only the current atomic file write, persist page/checkpoint state, mark the run paused, and report the last accepted artifact plus next action. On “继续”, run `verify` first; changed/missing authorities become stale before resuming. If the user extends the endpoint, use `retarget` instead of reinitializing the project.
