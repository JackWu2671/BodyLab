# 每周复盘

每周的文字报告、汇总数据和图片保存在同一目录。复盘格式与统计规则见[周复盘技能](../.agents/skills/bodylab-weekly-review/SKILL.md)。

## 生成三张周总结图

在仓库根目录按[出图与交付](../.agents/skills/bodylab-weekly-review/SKILL.md#出图与交付)运行命令。以第二周为例，先设置两个变量。

```sh
start=2026-12-14
week_dir='weekly/第二周 2026-12-14 to 2026-12-20'
```

[生成脚本](../scripts/weekly_summary.py)仅汇总时只需 Python，绘图需安装 Pillow。默认使用 macOS 中文字体，其他环境可用 `--font` 指定字体文件。

## 旧版数据兼容

- 汇总时保留旧版绘图字段和手写饮食摘要。手动维护摘要时，在 `总结数据.json` 中设置 `food_note_auto` 为 `false` 并填写 `food_note`。恢复自动汇总时改为 `true`。
- 重绘首周旧版单图时，运行 `.venv/bin/python scripts/weekly_summary.py "$week_dir/总结数据.json" "$week_dir/首周总结.png"`，其中 `week_dir` 指向首周目录。
