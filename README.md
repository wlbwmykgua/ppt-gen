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
| 最终 PPT | 逐页讲稿、PPT 原生备注 | 对齐最终页序，估算讲述时长 |
| 已完成的文件 | QA 报告 | 检查内容、结构、渲染和证据，不额外生成其他成品 |

### 核心工作方式

- **按需交付**：只要大纲就停在大纲；只要图片就不额外打包 PPTX。
- **先视觉、后可编辑**：图片是视觉依据；文字、简单形状、表格和已知数据图表重建为独立对象，复杂图片可保留为栅格素材。
- **可暂停、可续做**：项目状态、输入哈希和逐页检查点落盘；材料改变时标记受影响阶段，避免直接沿用旧结果。
- **来源可追溯**：来源清单 → 主张账本 → 逐页文案 → 成品与验收证据。
- **离线 OCR**：不索取 OCR token。图像生成是否联网由资料处理模式决定。
- **验收区分通过、带警告通过和失败**：结构检查不能代替实际渲染与视觉检查。

## 安装

需要可加载本地 Skills 的 Codex 环境，以及 **Python 3.10+**。完整的 Apple Vision OCR 路线目前面向 **macOS + Xcode Command Line Tools**。

首次安装到用户 Skills 目录：

```bash
PPT_GEN_SKILL_DIR="${CODEX_HOME:-$HOME/.codex}/skills/ppt-gen"
git clone https://github.com/wlbwmykgua/ppt-gen.git "$PPT_GEN_SKILL_DIR"
python3 -m venv "$PPT_GEN_SKILL_DIR/.venv"
"$PPT_GEN_SKILL_DIR/.venv/bin/python" -m pip install -r "$PPT_GEN_SKILL_DIR/requirements.txt"
```

如果该目录已经存在，先检查本地改动，不要覆盖原安装。安装后在新对话中使用 `$ppt-gen`；执行辅助脚本时使用上面的虚拟环境 Python，或当前环境提供的兼容 Python。

**这个仓库是工作流和校验工具，不是独立的一键生成程序。** 文档制作、图像生成和可编辑重建由所在 Codex 环境的工具与配套 Skills 提供；安装 Python 依赖不会自动安装它们。

| 需要的阶段 | 配套能力 |
| --- | --- |
| 想法访谈 | `grill-me` 或 `grilling`；没有时使用仓库中的限定访谈流程 |
| Word / PDF | `documents:documents` / `pdf:pdf` |
| PPTX 检查、打包与修改 | `pptx`；按其路由使用 `presentations:Presentations` |
| 风格预览、逐页图片 | Codex 原生 `imagegen` |
| 对象级可编辑重建 | `image-to-editable-ppt`、支持 `prepare --no-text-hints` 的 `editppt` |
| 本地渲染与离线识别 | LibreOffice、Poppler、Swift / Apple Vision，以及所需中文字体 |

配套能力按所选阶段配置，不需要为“只写大纲”准备完整重建环境。详见 [环境与平台边界](docs/installation.md)。

## 开始使用

在 Codex 对话中提供材料和要求，例如：

```text
使用 $ppt-gen。根据这份报告做 8 页中文汇报，面向没有技术背景的老师，
总时长 6 分钟。先给我大纲和两种风格方向，选定后再做可编辑 PPT 与逐页讲稿。
保留报告原件，不补造数据。
```

```text
使用 $ppt-gen。把这些逐页图片转成可编辑 PPT，忠实保留版式与文字，
OCR 全部离线，不要问我要 OCR token。只交付可编辑 PPT 和验收报告。
```

```text
使用 $ppt-gen。修改这份现有 PPT：第 3 页缩短标题，第 5 页调整图表配色。
保留原稿，只交付修订版，其他内容保持不变。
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
