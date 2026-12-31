# 每周复盘

每周的文字报告、汇总数据和图片保存在同一目录。复盘格式与统计规则见[周复盘技能](../../../.agents/skills/bodylab-weekly-review/SKILL.md)。

## 生成三张周总结图

在仓库根目录确认 `python3 main.py status` 显示当前档案为 owner，再按[出图与交付](../../../.agents/skills/bodylab-weekly-review/SKILL.md#出图与交付)运行。例如重绘第二周可执行 `python3 main.py report 2026-12-14`。

[生成脚本](../../../scripts/weekly_summary.py)仅汇总时只需 Python，绘图需安装 Pillow。自动探测常见中文字体，也可用 `--font` 指定字体文件。

## 旧版数据兼容

- 汇总时保留旧版绘图字段和手写饮食摘要。手动维护摘要时，在 `总结数据.json` 中设置 `food_note_auto` 为 `false` 并填写 `food_note`。恢复自动汇总时改为 `true`。
- 重绘首周旧版单图时，运行 `.venv/bin/python scripts/weekly_summary.py "$week_dir/总结数据.json" "$week_dir/首周总结.png"`，其中 `week_dir` 指向 `workspaces/owner/weekly-review/week-01_2026-12-07_to_2026-12-13`。
