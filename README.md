# Ppt Gen

[![Local regression tests](https://github.com/wlbwmykgua/ppt-gen/actions/workflows/tests.yml/badge.svg)](https://github.com/wlbwmykgua/ppt-gen/actions/workflows/tests.yml)

**从一个想法或一份现有材料，做到有来源、可续做、可检查的报告、PPT 与逐页讲稿。**

Ppt Gen 是一个面向 Codex 的工作流 Skill：先厘清用途与内容，再按需生成 Word 报告、大纲、风格方案、图片版 PPT、可编辑 PPT 或讲稿。你可以从任意阶段开始，也可以只取其中一项交付物。

An evidence-backed, resumable Codex skill for reports, image-first slide decks, offline-OCR editable reconstruction, deck revisions, and speaker notes. Chinese-first, with explicit source tracking and delivery checks.

## 能做什么

| 你的起点 | 可以交付 | 关键行为 |
| --- | --- | --- |
| 一个主题、几句想法 | Word 报告、演示大纲 | 先补齐受众与目标，区分来源事实和分析 |
| 现有报告或材料 | 大纲、风格预览、逐页图片 | 保留原件，以材料和文案账本为准 |
| 已确认的逐页图片 | 图片版或对象级可编辑 PPTX | 先确认视觉，再用离线 OCR 辅助重建 |
| 现有 PPTX | 修订版 PPTX | 保留原稿，记录改动页和对象 |
| 已保存的可编辑定稿 | [课堂放映包](references/classroom.md) | 尝试嵌入获准字体，并从同一份定稿导出静态放映版和备用 PDF |
| 最终 PPT | 逐页讲稿、PPT 原生备注 | 对齐最终页序，估算讲述时长 |
| 已完成的文件 | QA 报告 | 检查内容、结构、渲染和证据，不额外生成其他成品 |

### 核心工作方式

- **按需交付**：只要大纲就停在大纲；只要图片就不额外打包 PPTX。
- **按需调整大纲**：新主题和报告默认「智能优化」，已有逐页大纲默认「保留原稿」。明确要求「自由重构」时可以换一条叙事主线，并对照原页说明取舍。
- **排版前核对内容**：先从原始材料锁定必讲点，再检查正文、口播和备答各自的内容，提示概念顺序、案例条件与连续问句等问题。也可以[单独做内容审查](references/content-review.md)，不生成模板。
- **按需收集[真实素材](references/real-assets.md)**：读完大纲、设计模板前，先从你提供的材料中挑选原始图表、截图或实拍。允许联网时再按需补充并核对出处。选样时就能看到原图，可编辑版中每张原图都能独立替换。默认自动筛选，想自己挑可以说「先让我选素材」。
- **改稿后按内容复核**：拆页、合并或调序后按稳定 ID 追溯原页，检查新增页、关键数据和讲者备注。语义和公式显示仍需结合原文与实际渲染复核。
- **按内容设计版式**：先读完整大纲，标准模式默认给两套风格总览。每套通常用相同的六张完整 16:9 幻灯片对比不同版式，短稿用实际页数。选定风格后再继续制作。
- **字体兼容性提醒**：交付前检查最终文件，遇到未嵌入、字形不全或目标设备尚未验证的特殊字体，提示相关字体、页码和放映建议。内置 10 款字体和 64 个独立 SVG，下载后可在浏览器打开 [assets/preview.html](assets/preview.html) 试用；不会自动安装系统字体。
- **先视觉、后可编辑**：图片是视觉依据；文字、简单形状、表格和已知数据图表重建为独立对象，复杂图片可保留为栅格素材。
- **可编辑稿的[语言复核](references/language-review.md)**：生成后逐页对读画面和已有备注，检查连续设问、同义反复、过多的免责声明和口播错位。新写且未锁定的文案会按需润色，保留数据和必要限制，改后重新检查版式。忠实转换、锁定的原文或只要求检查时只提建议。
- **可暂停、可续做**：项目状态、输入哈希和逐页检查点落盘；材料改变时标记受影响阶段，避免直接沿用旧结果。
- **来源可追溯**：来源清单 → 主张账本 → 逐页文案 → 成品与验收证据。
- **离线 OCR**：不索取 OCR token。图像生成是否联网由资料处理模式决定。
- **验收区分通过、带警告通过和失败**：结构检查不能代替实际渲染与视觉检查。

## 安装

### 方法一 · 把这段话发给 Codex

在准备使用 Ppt Gen 的电脑上打开 Codex，复制下面这段话。最后一句可改成你最先想做的事。

```text
请使用 $skill-installer 从 GitHub 仓库 wlbwmykgua/ppt-gen 安装 Ppt Gen。
SKILL.md 在仓库根目录，请用路径 .，安装名 ppt-gen。
检查 Python 3.10 或更高版本，在独立虚拟环境里安装仓库 requirements.txt 的依赖。
我先想把现有报告做成 PPT 大纲。请告诉我怎样调用，以及这一步还缺什么。
```

### 方法二 · 自己在终端安装

以下命令适用于装有 Git 和 Python 3.10+ 的 macOS 或 Linux。首次安装时，依次执行：

```bash
PPT_GEN_SKILL_DIR="${CODEX_HOME:-$HOME/.codex}/skills/ppt-gen"
git clone https://github.com/wlbwmykgua/ppt-gen.git "$PPT_GEN_SKILL_DIR" &&
python3 -m venv "$PPT_GEN_SKILL_DIR/.venv" &&
"$PPT_GEN_SKILL_DIR/.venv/bin/python" -m pip install -r "$PPT_GEN_SKILL_DIR/requirements.txt"
```

如果该目录已经存在，先检查本地改动。通过 Git 安装的副本可按[更新步骤](docs/installation.md#选择安装方式)升级。执行辅助脚本时使用上面的虚拟环境 Python，或 Codex 提供的兼容 Python。

### 试一下是否安装成功

打开一个新的 Codex 对话，输入 `$ppt-gen`，选中 **Ppt Gen**，再发出一个小任务：

> 使用 $ppt-gen。给我一份面向大学新生的 3 页 PPT 大纲，主题是“怎样开始听说唱”。每页给一个标题和两个要点。直接做到大纲就停。

成功时，你会得到三页大纲。如果技能列表里找不到 Ppt Gen，重启 Codex，再检查安装目录第一层是否有 `SKILL.md`。这次试用只验证技能发现和大纲流程。

## 按任务配置配套 Skill

Ppt Gen 安排工作流程，具体的文档读写、绘图和 PPTX 重建由下表中的能力完成。已有的能力可以直接使用。附件格式和想拿到的成品共同决定要配哪些技能。

| 想做什么 | 需要什么 | 去哪里找 |
| --- | --- | --- |
| 先讨论想法 | 内置访谈即可开始。可选 `grilling` 做分轮追问，`grill-me` 是调用它的快捷入口 | [grilling](https://github.com/mattpocock/skills/tree/main/skills/productivity/grilling) · [grill-me](https://github.com/mattpocock/skills/tree/main/skills/productivity/grill-me) |
| 读写 Word 报告或 Word 讲稿，读取 PDF 材料 | DOCX 用 `documents:documents`，PDF 用 `pdf:pdf` | 在 Codex 的插件或技能列表中查看 Documents、PDF |
| 生成风格预览和逐页图片 | Codex 原生 `imagegen` 及可调用的图像生成工具 | 在 Codex 中检查图像生成能力 |
| 打包图片版 PPTX、读取已有 PPTX、修改页面或写入备注 | `pptx`，按制作方式调用 `presentations:Presentations` | [pptx 源目录](https://github.com/anthropics/skills/tree/main/skills/pptx)；Presentations 在 Codex 插件中查看 |
| 把整页图片拆成可编辑 PPTX | 在 PPTX 能力上增加 `image-to-editable-ppt` 和 `editppt` 命令行工具 | [重建技能源目录](https://github.com/ningzimu/image-to-editable-ppt-skill/tree/main/skills/image-to-editable-ppt) · [CLI 安装步骤](https://github.com/ningzimu/image-to-editable-ppt-skill/blob/main/skills/image-to-editable-ppt/references/cli-helper.md#pre-run-check) |

例如，手头有 Word 报告，只想要逐页图片，就用 Documents 读材料，用 imagegen 出图。还想拿到能在 PowerPoint 里逐项修改文字和表格的文件，再配置最后两行。安装第三方技能时，可以把表中的 GitHub 源目录链接发给 Codex，说“用 $skill-installer 安装这个目录里的技能”。

**本机工具。** 正式检查 Word 和 PPTX 排版需要 LibreOffice、Poppler 的 `pdftoppm` 及文档使用的字体。逐页图片验收和可编辑重建使用 macOS 的 Apple Vision 与 Xcode Command Line Tools。安装重建技能后，运行 `editppt prepare --help`，确认输出含 `--no-text-hints`。Ppt Gen 使用本机 OCR，无需填写 OCR token。完整配置和分阶段预检命令见[环境与平台说明](docs/installation.md#先做预检)。

## 开始使用

有现成材料时，先把文件附到 Codex 对话里。做图片重建时，建议用 `01.png`、`02.png` 这样的文件名标明页序。

**从一个主题开始，只做 Word 报告**

```text
使用 $ppt-gen。我想给第一次听中文说唱的同学介绍李佳隆，只交付一份 Word 报告。
先问我想重点讲音乐风格、代表作品还是生涯经历。我确认后再写，关键事实附来源。
```

**从现有报告开始，先看大纲和风格再选**

```text
使用 $ppt-gen。根据这份报告做 8 页中文汇报，面向没有技术背景的老师，
总时长 6 分钟。先给我大纲和两种风格方向，选定后再做可编辑 PPT 与逐页讲稿。
保留报告原件，不补造数据。
```

**直接从最终稿打包，带去教室放映**

```text
使用 $ppt-gen。这是最后保存的可编辑 PPT，帮我打一个课堂放映包。
保留原稿，给我可编辑版、课堂放映版和备用 PDF。若字体可能不兼容，告诉我影响哪些页。
```

放映版逐页使用 1920×1080 图片，不依赖教室电脑的字体。动画、音视频和交互请用可编辑版提前试播。修改定稿后需要重新打包；若只需嵌入字体，可明确说「只给我可编辑版」。

**把逐页图片转成可编辑 PPT**

```text
使用 $ppt-gen。把这些逐页图片转成可编辑 PPT，忠实保留版式与文字，
OCR 全部离线。按功能组合插画、标题和说明，在副本上试改文字、移动组合。
只交付原文不变的可编辑 PPT 和验收报告。
```

**比较两种讲法，只看大纲和逐页提示词**

```text
使用 $ppt-gen。读完我提供的整份大纲，分别做一版智能优化和自由重构，
对照原页说明哪些内容合并了、移到了哪里。用留白多的手绘风，
给出每页的简短生图提示词，先不要生成图片。
```

**先选真实素材，再看模板**

```text
使用 $ppt-gen。根据这份校园调研大纲和照片做课堂汇报，只用我提供的材料。
先按页列出候选照片、出处和推荐理由，等我选图。再用选中的照片做两套模板总览。
```

**只检查现有 PPT 的语言**

```text
使用 $ppt-gen。对照这份 PPT 的画面和演讲备注，找出不自然、重复或过度辩解的地方。
按页码列出原句和建议改法，保留实验条件和局限。先不要改文件。
```

**修改现有 PPT 的指定页面**

```text
使用 $ppt-gen。修改这份现有 PPT：第 3 页缩短标题，第 5 页调整图表配色。
保留原稿，只交付修订版，其他内容保持不变。
```

**从主题开始，全套自动完成**

```text
使用 $ppt-gen。为大学新生做一场 6 分钟的“校园旧书交换”介绍，重点讲如何参与。
直接做完，风格和页数你定。请交付 Word 报告、图片版 PPTX、可编辑版 PPTX 和逐页讲稿。
```

默认先澄清关键要求。说“直接做，其他你定”可以委托常规选择；说“继续”则从项目状态检查后恢复。更多可复制提示词和无需模型调用的脚本示例见 [examples/README.md](examples/README.md)。

## 资料与隐私

| 模式 | OCR | 远程图像生成 / 上传 |
| --- | --- | --- |
| `standard` | 离线 | 按已确定的材料处理范围使用可用工具 |
| `local-only` | 离线 | 禁止 |

`local-only` 不等于完整生成链路自动可用：当前受保护的 `editppt` 准备流程无法确认图像后端完全禁用，因此会在该模式下停止，要求采用明确允许的本地实现。详见 [运行时说明](references/runtime.md)。

请把自己的材料、项目状态、输出与 OCR 缓存放在独立工作目录中。仓库只包含 Skill、脚本、合成测试与示例，不需要上传你的真实报告或凭据。

## 开发与验证

在仓库根目录执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest discover -s tests -v
```

默认测试使用本地合成素材，不调用模型或图像生成服务。真实 Office 渲染、Apple Vision 和 `editppt` 集成检查需要额外工具，按 [开发说明](docs/development.md) 显式开启；跳过的集成检查不算通过。

GitHub Actions 在 Linux 和 macOS 上运行默认回归测试。它验证状态管理和校验工具，不代表完整生成链路支持所有平台，也不代表任何实际交付文件已通过验收。

## 仓库导航

| 路径 | 内容 |
| --- | --- |
| [SKILL.md](SKILL.md) | Codex 入口与完整工作流 |
| [agents/openai.yaml](agents/openai.yaml) | Skill 名称、说明与默认提示词 |
| [scripts/](scripts/) | 状态、来源适配、环境检查、离线准备和验收工具 |
| [references/](references/) | 数据约定、交付约定、视觉流程和质量门禁 |
| [docs/installation.md](docs/installation.md) | 安装、依赖、预检和常见问题 |
| [docs/development.md](docs/development.md) | 测试、贡献和变更验收 |
| [examples/](examples/) | 提示词、合成 brief 和最小脚本流程 |
| [tests/](tests/) | 回归测试与可选的真实工具集成测试 |
