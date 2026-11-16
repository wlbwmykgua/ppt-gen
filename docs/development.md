# 开发与验证

## 默认回归测试

在仓库根目录执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest discover -s tests -v
```

默认测试不访问模型 API，不需要 API key。覆盖项目状态与失效传播、文件完整性、来源适配、内容与交付约定、缓存和离线准备保护。测试素材由测试代码合成，不使用真实用户材料。

CI 在 `ubuntu-latest` 和 `macos-latest` 上运行同一默认套件。macOS 专属的真实 OCR / Office 渲染属于下一节的可选集成检查；CI 通过不代表这些可选能力已验证。

## 可选集成检查

先按 [安装说明](installation.md) 配齐 LibreOffice、Poppler、Swift / Apple Vision、`editppt`，再执行：

```bash
.venv/bin/python -m pip install -r tests/requirements.txt
PPT_GEN_RUN_INTEGRATION=1 .venv/bin/python -B -m unittest discover -s tests -v
```

集成检查使用真实本地工具处理合成 DOCX / PPTX / 图片。可设置 `PPT_GEN_TEST_ARTIFACTS_DIR` 指向独立临时目录，以保留用于视觉检查的产物。跳过的测试必须在验证结果中单独列出。

## 提交变更

1. 描述触发问题的具体输入，以及变更后的行为。
2. 修改脚本或数据约定时，加入能够复现问题的检查；文档修改应实际运行新增命令。
3. 运行默认测试以及变更所需的集成检查，最后运行 `git diff --check`。
4. 核对 `SKILL.md` 与相关 reference 是否一致，避免说明与脚本的参数或退出码脱节。
5. 不提交真实用户材料、缓存、模型凭据或本机绝对路径。示例使用合成内容。

## 可复现的小样

[examples/README.md](../examples/README.md#最小脚本流程不调用模型) 演示来源适配与项目初始化。它验证脚本能创建来源清单与项目状态，不会把尚未制作的报告或 PPT 标记为完成。

实际交付前仍按 `SKILL.md` 和 [quality-gates.md](../references/quality-gates.md) 做内容、结构、渲染和视觉验收。默认测试通过与实际交付验收是两个不同结论。
