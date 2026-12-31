# BodyLab

用日常对话和照片记录饮食、训练、睡眠与身体变化。Agent 整理日记并写复盘，Python 汇总周报、计算饮食摘要、绘制三张图。记录用 Markdown 和本地图片保存，可以换 Agent 继续使用。

**这个公开仓库同时存放维护者的真实记录。** 克隆仓库会下载这些文件和 Git 历史。新用户建议使用维护者提供的 `BodyLab.zip`，其中不含档案、照片或 Git 历史。GitHub 的源码下载与这个分享包不同。

## 第一次使用

1. 解压分享包，用支持文件读写和终端的 Agent 打开包含 `main.py` 的目录。照片识别需要 Agent 具备看图能力。
2. 发送下面这句话。可以跳过暂时不想填写的信息，先记录第一餐。
3. 之后直接发餐照、运动组次或睡眠时间。说“复盘今天”可更新当天总结，说“总结上周”可生成周报。

> 读 AGENTS.md，帮我建档并做初始评估。我想记录饮食和力量训练。先用设备时区，营养目标之后再定。

技能入口见 [AGENTS.md](AGENTS.md)。项目附带 [CLAUDE.md](CLAUDE.md) 和 [GEMINI.md](GEMINI.md) 入口。若工具没有自动加载规则，直接让它读取 AGENTS.md。程序不会自行联网调用模型或定时推送。你选用的 Agent 如何处理文字和照片，取决于该工具的配置。

三个技能共用[《BodyLab 理论手册》](.agents/skills/bodylab-onboarding/references/理论手册.md)。建档与初始评估要求 Agent 先通读全书，每日记录和周复盘按需查阅相关章节。个人目标与执行安排保存在各自档案中。

[《热量缺口与碳蛋脂配比评估方法》](.agents/skills/bodylab-onboarding/references/评估方法.md)用一个完整算例说明如何从目标体脂率和期限算到每日热量预算、三项克数与供能占比。

## 本地命令

在项目根目录执行，要求 Python 3.9+。建档、切换、查询和打包仅用标准库。Windows 可将 `python3` 换成 `py`。默认使用设备时区，指定 IANA 时区需要系统时区库或 tzdata。

```sh
python3 main.py status
python3 main.py init
python3 main.py status
```

`init` 新建并选中 local，不覆盖已有档案。可用 `python3 main.py init alex --timezone Asia/Shanghai --start 2027-01-04` 创建另一个独立档案，使用 `python3 main.py use local` 切回。时区、起始日、个人偏好和分期营养目标都在各档案的 `settings.json`。用 `status YYYY-MM-DD` 查询某日有效目标、日记和周报目录。

`python3 main.py assess --help` 可查看只读评估、按目标体脂率和期限反推日均缺口、预览摄入预算的参数。确认计划后，Agent 将推算依据和实际采用的目标分开保存到当期 `nutrition` 条目的 `basis` 中，可用 `status YYYY-MM-DD` 回查。

| 档案内路径 | 内容 |
|---|---|
| profile/ | 初始评估与周一晨测、睡眠、训练总览及动作进阶 |
| daily-review/YYYY-MM-DD/ | 每日记录、原图与单日复盘 |
| weekly-review/week-01_YYYY-MM-DD_to_YYYY-MM-DD/ | 每周复盘正文、汇总 JSON 和三张图，周次从 01 起算 |
| nutrition/ | 个人饮食安排、常吃餐与营养资料 |
| training/ | 训练计划与器械资料 |

## 生成周报

第一次绘图时安装依赖。下列命令用于 macOS 或 Linux，Windows 可使用 `.venv\Scripts\python.exe`。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
```

由 [周复盘技能](.agents/skills/bodylab-weekly-review/SKILL.md) 整理当周记录并写好 `week_dir/复盘.md` 后，可用 `.venv/bin/python main.py report YYYY-MM-DD` 重绘日期所在周。会更新当前档案该周的汇总 JSON、身体趋势与训练、饮食照片、复盘总结。脚本会尝试常见中文字体，未找到时在命令后加 `--font "中文字体文件路径"`。

## 数据与分享

- 新克隆不会选择现有档案。维护者在新设备上可明确执行 `python3 main.py use owner` 恢复公开档案。仓库中的 `workspaces/owner/README.md` 汇总了日记、周报、个人计划和理论手册的入口。公开档案下的新增文件可以随 Git 提交公开，上传前请核对照片和记录。
- 其他档案在 `workspaces/<名称>/`，与本机选择文件 `.bodylab-active` 一起默认忽略。请自行备份。目录分开能避免日常混用，不能提供加密或多用户访问控制。共享电脑请使用独立系统账户。
- 运行 `python3 main.py pack` 生成 `dist/BodyLab.zip`。只包含明确列出的程序、技能、通用参考资料、使用说明和测试。给朋友发送这个文件即可，无需新建仓库。
- 在已安装绘图依赖的环境运行 `python3 -m unittest discover -s tests` 验证工作流。
