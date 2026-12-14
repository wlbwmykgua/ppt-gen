# Idea interview: grill-me before production

Read this for a new brief, an unresolved inherited brief, or a material change of direction. The purpose is a better agreed plan, not a longer questionnaire. Apply it only to the user's requested outputs and unresolved decisions.

## Resolve the companion and the user's mode

- Load the installed `grill-me` skill completely, then its `grilling` implementation completely. The shim's “Skill tool” means the host's available skill-loading mechanism; if no literal Skill tool exists, read the resolved `SKILL.md` files. Do not invent a tool call or copy a personal absolute path into the workflow.
- If only `grilling` is installed, use it directly. If neither is available, disclose that briefly and use the rounds/confirmation procedure below as Ppt Gen's local fallback. Do not silently install anything or claim the companion ran.
- Default: interview first. “做一版、帮我做、先试试、按这个风格做” are not delegation. “直接做” can waive the opening interview without waiving style selection. “全程不停、全套自动完成、别再问了，全部你定” delegates all unresolved routine choices within scope. Record assumptions. A delegated answer to one question never cancels other review points.
- “先问清楚，再自动做完” means interview now, then `continuous` production after confirmation. A later instruction to stop asking can end the interview and delegate remaining nonessential choices. Privacy/authorization blockers still require resolution.
- On an unchanged resumed project, reuse the accepted brief; do not run a fresh interview just because the user says “继续”. Do not reinterpret an old confirmed brief as unapproved solely because this feature was added.

## 第一轮：先约好在哪里停

先读现有材料，第一次回复只问尚未解决、会改变方案的问题。通常一次 2–4 个，给简短选项和建议；已有答案直接沿用。支持交互选项时可用选项，提交问题后等待真实回答。以下是“帮我做一版课件”的示例，按场景改写，不机械照抄：

1. **这次想拿到什么？** 只要大纲 / 只看模板样图 / 图片版 PPT / 可编辑 PPT / 两版都要。还需要报告或讲稿吗？
2. **中途在哪里等你确认？** A. 看两套模板总览后我来选（推荐，每套一张图，通常含六种版式）；B. 先确认大纲，再选模板；C. 每步都等我；D. 全程自动。也可以指定其他节点，比如图片版完成后先给我看。
3. **讲给谁、讲多久？** 例如同学听的 8 分钟课堂展示。没有硬性要求可以按内容安排。
4. **有什么必须保留或避免的？** 例如公式严格照原稿、例题不变、留白多。已有要求不要重复问。

用户可用一句话或字母简答。第一轮问完就停，不要边等边出图。先说清选择会导致的下一步，例如“最终交付可编辑 PPT，先让你看大纲，再用封面、概念对比、例题和图表等页做两套模板总览，选完才做正稿”。如果已给的回答明确接受了这份具体方案，不再要求重复确认。对只做报告、只写讲稿、忠实转换、指定修订等任务，裁掉不适用的选项。只有新增关键歧义才继续追问。

“只看模板”是交付终点；“先选模板再做全稿”是中途暂停。“模板、选样、风格图”默认都指每个候选方向一张多版式总览，不是单页试色，也不是另外交付定稿后的全版式图册。用户说“做一版”仍可看两套总览；不能把未选样张当作定稿。选样等待期间，如果只说“继续”，请其选 A/B、提出调整，或明确授权代选。不要替用户猜。

## Work the decision tree in rounds

Extract existing answers and inspect supplied material before asking. Distinguish observed facts, user choices, unresolved choices, and explicitly delegated defaults. A recommendation is not an answer until accepted or delegated.

Prioritize the short opening round. Then resolve only material dependencies left open by the answers. Don't expand it into a generic questionnaire.

Use the companion's numbered question/recommendation format in the user's language, with a short reason or tradeoff:

```text
❓ **Q1** - **受众与效果**：这份介绍主要给谁看，希望他们看完改变哪一个认识？

➡️ 建议：如果是面向不了解该人物的同学，以“理解其独特之处”为目标，比罗列履历更容易记住；若你的用途不同，我们再调整。
```

Present the round, then wait for the user's answers. Do not start deliverable generation while waiting. If an answer is incomplete, keep only the material unresolved branch open; “不知道，你建议” is an opportunity to explain options, not to silently choose unless the user delegates.

Useful branches (not a mandatory form):

- **Outcome → audience → angle:** What should this audience understand, decide, or do? What do they already know? Which single thesis or question organizes the material?
- **Scope → content → evidence:** What is in/out; which examples, comparisons, counterarguments, or misconceptions matter? What counts as convincing evidence, and what source/cutoff constraints apply? Frame proposed claims as hypotheses until checked.
- **Deliverables → depth → structure:** Which outputs, start/end points, and acceptance criteria? Only then resolve appropriate length, information density, slide sequence, or speaking time. Surface conflicts such as “全面深入” versus “三分钟”, and offer a concrete tradeoff.
- **Audience/usage → tone and visual direction:** Formal, teaching, analytical, narrative, etc.; brand/template and dislikes. Set direction now, but keep the actual 2–3 generated style previews and selection at `style-options` after the outline. Do not generate sample images during the interview.
- **Sources/privacy → feasible route:** Preserve supplied work, decide whether updating it is allowed, and settle confidentiality before remote operations. Offline OCR remains the existing default, not a recurring token question.

Challenge weak assumptions respectfully: identify the tension, explain how it affects this audience, offer alternatives, then let the user decide. Avoid manufactured objections, unsupported factual claims, and aesthetic trivia that will be resolved by the later previews.

Look up discoverable facts rather than asking the user to do research. Follow `grilling`'s fact-exploration delegation when available and authorized; any standing requirement for approval before a new subagent still applies. State the subtask and write scope before seeking that approval. If delegation is unavailable or not authorized, disclose the limitation and use permitted read-only checks yourself. While a fact is unresolved, defer only its dependent questions; ask the rest of the frontier. Never upload confidential material to answer a question.

## Respect arbitrary entry and exit points

- Report-only: discuss purpose, depth, structure, evidence, and writing tone; no slide count, speaking duration, palette, or extra deck.
- Existing report/outline: use the [editorial modes](workflow-options.md) to distinguish permission to structure a report for presentation from permission to change an existing page sequence. When useful, recommend one concrete change and ask about its scope. Never silently rewrite source claims.
- Faithful image-to-editable conversion: settle page scope, fidelity/editability tradeoffs, and privacy; skip topic-development and redesign questions.
- Script-only: use the actual deck order and content. Ask only material delivery/audience questions; if no duration was requested, propose a natural estimate without making a time choice mandatory.
- Bounded revisions or QA-only: do not expand a precise task into a new presentation strategy. If the request already specifies and authorizes the complete plan, record that as confirmation and proceed; do not ask for duplicate approval.

## Close the interview and persist it

Stop when all material branches for this scope are settled or explicitly delegated. Summarize a compact **制作方案**: goal/audience, thesis and structure, evidence/source policy, requested files and range, constraints/design direction where relevant, assumptions, and production mode. Ask for confirmation before substantive research/writing, generated previews, or deck production. Do not keep inventing branches after agreement.

An explicit confirmation of this summary (including “按这个继续”) opens the production gate. A bare “继续” in the middle of unanswered rounds does not silently select every recommendation; continue the interview or clarify whether the user is delegating. A fully delegated automatic run needs no extra summary-confirmation turn: state assumptions briefly and proceed. This does not replace the later style-choice gate in guided/stepwise runs.

For resumable work, save `sources/production-brief.md` with the current summary, decision dependencies, answers and their provenance, open frontier, confirmation/delegation evidence, and latest round. Preserve `sources/user-brief.md` verbatim. Before state exists, the saved brief is enough; do not initialize invented production targets merely to store questions.

Once the route is settled, initialize or reuse normal project state. Record `brief_status=interviewing|awaiting_confirmation|confirmed|delegated` via `record --preference`. The first two block production until the brief is settled. Record material answers with `--decision`, delegated defaults with `--assumption`, and optionally `intake_mode` and `production_brief_path` as preferences. Use dedicated flags for privacy and sources.

When awaiting answers, persist the brief and `pause` an initialized run with a reason; do not mark a production phase complete or add a mandatory `brief` target. At confirmation/delegation, register the production brief as an authority input owned by the earliest requested phase it affects, then `verify` and `resume`. On a later scope change, revisit only affected decisions, version the brief, and register its changed authority so dependent work is invalidated. Unaffected accepted work remains reusable.
