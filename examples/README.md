# 使用示例

以下提示词可直接放入具备配套能力的 Codex 对话。用自己的文件路径替换说明文字；不要把私人材料提交到本仓库。

## 只要报告

```text
使用 $ppt-gen。根据我提供的三份资料，写一份中文 Word 调研报告。
受众是课程老师，要有问题、证据、分析与局限。只交付报告和 QA 记录，
不生成大纲或 PPT。保留原材料；资料中的事实与补充分析分开表述。
```

## 从想法到汇报

```text
使用 $ppt-gen。我想做一个校园失物招领工具，需要 6 页、5 分钟的项目介绍。
先帮我确认受众、问题与范围，再给大纲和两种视觉方向。
我选定后，交付可编辑 PPT、逐页讲稿和 QA 报告。
没有实际调查数据，请不要编造用户数、市场规模或效果指标。
```

## 忠实重建图片

```text
使用 $ppt-gen。以这些逐页图片作为原稿，忠实重建为可编辑 PPT。
文字、简单形状和表格应独立可编辑，复杂图片允许保留为图片。
OCR 使用离线方式，不索取 token；请给出每页源图与成品对照检查。
```

## 修订现有 PPT

```text
使用 $ppt-gen。只修改现有 PPT 的第 2、4 页：第 2 页拆成三个要点，
第 4 页用原数据改成柱状图。保留原文件，交付另一个修订版。
若原图没有可读取的数据，先指出缺失，不估造数值。
```

## 继续项目

```text
使用 $ppt-gen 继续这个项目。先检查项目状态和输入哈希。
沿用已确认的风格与未变化的页面，只重做受最新文案影响的部分。
```

## 最小脚本流程（不调用模型）

下面的命令在仓库根目录运行，使用合成 [sample-brief.md](sample-brief.md)。它只创建来源清单、账本草稿和未完成的项目状态，不生成成品，也不代表完成 QA。

```bash
PPT_GEN_DEMO_DIR="$(mktemp -d -t ppt-gen-demo.XXXXXX)"
.venv/bin/python scripts/source_adapter.py "$PPT_GEN_DEMO_DIR" \
  brief=examples/sample-brief.md \
  --goal slides --source-policy faithful --data-handling local-only
.venv/bin/python scripts/project_state.py init "$PPT_GEN_DEMO_DIR" \
  --name "校园失物招领概念汇报" \
  --mode stepwise --source-policy faithful --data-handling local-only \
  --target outline --deliverable outline
.venv/bin/python scripts/project_state.py add-input "$PPT_GEN_DEMO_DIR" \
  brief=examples/sample-brief.md
.venv/bin/python scripts/project_state.py show "$PPT_GEN_DEMO_DIR"
```

继续实际制作时，把输出的工作目录交给 Codex。来源清单中使用绝对路径和哈希；移动文件后须重新适配或登记，不能沿用失效路径。

更多脚本参数：

```bash
.venv/bin/python scripts/source_adapter.py --help
.venv/bin/python scripts/project_state.py --help
.venv/bin/python scripts/preflight.py --help
.venv/bin/python scripts/validate_delivery.py --help
```
