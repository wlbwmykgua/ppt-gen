# 课堂放映包

课堂汇报、答辩、换电脑放映或整套多格式交付，默认在约定交付物中列出 `classroom-pack`。已有定稿且只需打包时从 `qa-package` 开始。明确“只要可编辑版 / 只到选样 / 不导出”等要求优先。用原有制作流程验收的底稿作为输入，不为了打包重新生图、转换或覆盖原稿。

## 输入与输出

对现有定稿运行 `source_adapter.py PROJECT primary=定稿.pptx --goal classroom-pack`；只嵌入字体用 `--goal embed-fonts`，不沿用 auto 模式的讲稿建议。若仅见图片版或有多个候选定稿，先确认可编辑源文件。

先确认**最后保存**的 16:9 可编辑 PPTX；多版无法判断时问用户。已嵌讲稿优先于改稿，改稿优先于初版；用户指定的手改稿优先。工具只在运行时同步，不监听文件。命令从 Skill 根目录运行，使用同一 Python 3.10+ 环境、Pillow、python-pptx、LibreOffice 和 Poppler（pdftoppm、pdfinfo、pdffonts）；Mac 可用 Swift 获取字体本地名称。

```sh
python scripts/classroom_pack.py build "/绝对路径/定稿.pptx" "/绝对路径/课堂包-v1"
python scripts/classroom_pack.py verify "/绝对路径/定稿.pptx" "/绝对路径/课堂包-v1"
```

- `01-可编辑版.pptx`：保留原文、分组、备注等，只添加核准字体和必要的包引用。自动匹配内置静态 TTF。授权明确的外部字体逐个加 `--font /绝对路径/字体.ttf`，复核时重复。禁止自动打包全机字体或绕过授权位。母版、图表、备注和主题继承不承诺全面覆盖；按报告说明未嵌入、缺字、模拟字重和既有嵌入情况。
- `02-课堂放映版.pptx`：每页一张完整的 1920×1080 PNG，现场优先打开，**不是**生图阶段的 `image-pptx`。
- `03-备用.pdf`：同一次最终稿渲染，备用。两份静态文件不包含演讲者备注，不能替代动画、音视频或交互；有此需求时提前在目标设备试播可编辑版。隐藏页、外链素材按报错先确认处理，不擅自公开或抓取。
- `classroom.json`：内部核验记录，含源哈希、三文件哈希、页序与逐页图像哈希、字体及风险。仅交付三份成品，记录留项目目录。用新版本号另存；如之后手改，重新选定最新稿并重跑。

**只交付可编辑稿**时，用 `python scripts/classroom_pack.py embed 底稿.pptx 新版.pptx`，不生成静态文件。先执行再绑定交付稿的哈希、证据和 QA；不能覆盖已验收的上游运行目录或沿用旧验证。该步骤只复核嵌入，仍需实际渲染和正常工作流验收。

## 完成后自动提醒

在交付回复中显示一次最终文件的 `font_reminder.message`，不用用户再问。以最终质检或 build / verify / embed 的命令输出为准，不拿旧底稿的警告替代新稿检查。多项时合并页码，优先说风险最高的项，完整位置见 `items`。

- `warning`：未嵌入、字重不全、缺字或无法核实。指出实际影响；若本机已出现缺字或跑版，仍需修正再交付。
- `advisory`：特殊字体已嵌入，但尚未验证目标设备。简短提示即可，不说成字体缺失。若已在指定设备核验通过，不重复该提示。
- 没有放映包就建议提前试播，不编造备用文件。需要动画时提醒提前试播可编辑稿。提醒不写入幻灯片或已封存的清单。

## 项目验收

1. 按通常流程准备来源与事实记录。交付目标为 `qa-package`，声明 `--deliverable classroom-pack`。现成或手改稿用 `project_state.py add-input PROJECT classroom-source=/绝对路径/定稿.pptx --stage qa-package`；本项目生成的定稿可直接使用当前已注册的最终 PPTX。旧输入有变化时先核实并 adopt，勿用过时稿。
2. `project_state.py set-stage PROJECT qa-package --status running --deliverable classroom-pack=/绝对路径/课堂包-v1`，运行 state verify。正式 `validate_delivery.py` 除项目状态、来源、事实和原有交付物证据，传 `--classroom-source 定稿.pptx --classroom-pack 课堂包-v1`，有额外字体时重复 `--classroom-font`。QA 报告另存到包外，再按常规完成阶段。
3. 逐页比较静态画面与可编辑版的数字、行距。脚本核对字体字节、PDF 字体、页序和重渲染像素。Mac 仅在 CoreText 精确匹配字体家族或已核准的 PostScript 名后才对临时副本使用本地别名，不代表字体已嵌入或可分发。字形漂移时用 `pdftohtml -xml -i -stdout 文件.pdf` 查具体文本的字体，整份字体清单不能证明每处用字。报告本机实测范围、所有警告和未验证设备；不保证教室 Windows PowerPoint/WPS 一定兼容。
