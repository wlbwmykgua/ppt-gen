# 安装与环境

## 选择安装方式

使用 [README 的命令](../README.md#安装) 将整个仓库放进当前 Codex 用户的 Skills 目录。保留 `SKILL.md`、`scripts/`、`references/` 和 `agents/` 的相对位置；不要只复制入口文件。

如果只是开发，可克隆到任意目录，并让 Codex 读取该目录中的 `SKILL.md`。不要把私人项目材料放进 Skill 仓库。

已有安装需要更新时，先在 Skill 目录运行 `git status --short`。确认工作区干净后再运行 `git pull --ff-only`；本地有修改时先保存并比较，不能强制覆盖。拉取后用安装时的 Python 环境更新依赖，例如 `.venv/bin/python -m pip install -r requirements.txt`，再开一个 Codex 对话。

## Python 与配套工具

辅助脚本要求 Python 3.10+，运行时依赖见 [requirements.txt](../requirements.txt)。虚拟环境只给本仓库脚本使用，不修改系统 Python。

完整流程还依赖宿主提供的模型、图像生成与配套 Skills。实际制作 DOCX / PPTX 的 Python 或 JavaScript 库由相应 Skill 的运行时管理，不要把本仓库的最小依赖当成完整制作环境。

| 工具 | 用途 | 是否必需 |
| --- | --- | --- |
| Python + Pillow | 图片读取、结构校验、状态和来源管理 | 执行对应辅助脚本时需要 |
| python-pptx | 图文分组、对象关系修订与副本实改检查 | 由 `requirements.txt` 安装 |
| LibreOffice (`soffice`) | DOCX / PPTX 转 PDF 并渲染验收 | 需要相应交付验收时 |
| Poppler（`pdftoppm`、`pdfinfo`、`pdffonts`） | PDF 页面转图、页面尺寸与字体核查 | 渲染验收、[课堂放映包](../references/classroom.md) |
| Swift + Apple Vision | 本地文字识别 | 图片页验收与可编辑重建路线 |
| `editppt` | 可编辑重建任务准备 | 使用该重建路线时 |

请保留整个 `assets/` 目录及其索引和许可。内置字体的每个子目录都有 OFL.txt，图标许可见 [Lucide LICENSE](../assets/icons/lucide/LICENSE)。[本地预览](../assets/preview.html)可直接读取字体文件，不代表 Office 已能调用它们。
| 中文字体 | 避免字形缺失和换行差异 | 中文文档与演示稿 |

完整路线已面向 macOS 验证。Linux / Windows 可以运行部分辅助脚本，但 Apple Vision 不可用时依赖它的阶段会停止；不会自动切换到在线 OCR。

## 先做预检

以下命令在仓库根目录执行；`../my-presentation` 是独立的工作目录，可以替换：

```bash
.venv/bin/python scripts/preflight.py \
  --project-dir ../my-presentation \
  --target editable-deck \
  --data-handling standard \
  --require-editable \
  --json-out ../my-presentation/preflight.json
```

预检输出包括实际解释器、工具路径、字体与资料处理模式。退出码 `0` 为通过，`2` 为带警告通过，`1` 为失败。阅读具体问题后再继续；不要忽略必需工具缺失。

预检不能确认 Codex 是否提供图像生成或工作代理能力，也不代替真实中文文档 / PPT 的小样渲染。正式制作前仍需按所选配套 Skill 检查实际输出。

## 工具路径覆盖

通常从 PATH 和标准安装位置发现工具。必要时可以设置以下变量，值必须指向真实可执行文件：

- `PPT_GEN_LIBREOFFICE`
- `PPT_GEN_PDFTOPPM`
- `PPT_GEN_SWIFTC`
- `PPT_GEN_EDITPPT`

错误覆盖值会直接失败，不会悄悄退回另一个工具。缓存、离线准备的参数和隐私边界见 [references/runtime.md](../references/runtime.md)。

## 常见问题

**安装后没有自动生成 PPT？**

本仓库提供 Codex 工作流与辅助脚本。请在具备配套能力的 Codex 对话中调用 `$ppt-gen`；单独运行 Python 预检不会生成演示稿。

**只有报告，还需要把所有阶段做一遍吗？**

不需要。可以直接从现有报告开始做大纲、PPT，或仅对已有交付物进行 QA。

**离线 OCR 是否表示全部资料都不会联网？**

不是。OCR 始终离线；只有 `local-only` 模式禁止所有远程图像生成与材料上传。普通模式的视觉生成仍可能使用宿主服务，应在开始前确定资料处理范围。

**可编辑 PPT 是否保证每个像素都是矢量对象？**

不保证。文字、简单形状、表格和已知数据图表应作为独立对象；照片、复杂纹理或插画可保留为图片。以逐页重建记录与源图 / 成品对照验收为准。
