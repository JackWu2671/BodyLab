# 每周复盘

按北京时间以周一到周日为一周。每周复盘放在包含周次和起止日期的目录里。第一周的路径为 `weekly/第一周 2026-12-07 to 2026-12-13/复盘.md`。

复盘汇总每日饮食、训练和恢复情况。计算周平均摄入和热量缺口时，注明纳入的天数及缺失数据，并记录下一周要调整的事项。

## 生成周总结图

安装 Pillow 后，从仓库根目录运行：

```sh
python3 -m pip install Pillow
python3 scripts/weekly_summary.py "weekly/第一周 2026-12-07 to 2026-12-13/总结数据.json" "weekly/第一周 2026-12-07 to 2026-12-13/首周总结.png"
```

每周的 `总结数据.json` 记录晨测读数、每日训练部位和需要自定义的餐照。脚本按日期从 `daily/` 读取照片。默认使用 macOS 的中文字体，其他环境可加 `--font` 指定中文字体路径。

## 自动汇总 JSON

在仓库根目录运行以下命令。汇总模式只需要 Python，Pillow 用于绘图。

```sh
python3 scripts/weekly_summary.py --collect 2026-12-07 "weekly/第一周 2026-12-07 to 2026-12-13/总结数据.json"
python3 scripts/weekly_summary.py --collect 2026-12-14 "weekly/第二周 2026-12-14 to 2026-12-20/总结数据.json"
```

- `body_trends` 读取身体数据表的历次体重、体脂和腰围，截止到周后周一晨测。没有读数的日期省略，测量位置待确认的腰围标记为不可直接比较。
- `training_table` 逐日读取训练总览的部位、动作和有氧，附上每日记录的训练原文。训练总览缺项时，仍保留当天原文。
- `meal_photos` 收录每日记录「饮食」段落中链接的当天本地图片，保留原顺序，并补收未链接的标准早餐、午餐和晚餐照片。加餐照片也在对应段落链接，用于纳入汇总。
- `review_markdown` 读取同目录下已写好的 `复盘.md`。需要更新复盘文字时，先编辑 Markdown，再重新汇总。

已有 JSON 的旧版绘图字段会保留。

## 生成三张周总结图

在仓库根目录运行。先更新第二周的总结数据，再用一条 `--report` 命令生成三张图。

```sh
week_dir='weekly/第二周 2026-12-14 to 2026-12-20'
.venv/bin/python scripts/weekly_summary.py --collect 2026-12-14 "$week_dir/总结数据.json"
.venv/bin/python scripts/weekly_summary.py --report "$week_dir/总结数据.json" "$week_dir"
```

如果使用其他已安装 Pillow 的 Python 环境，将 `.venv/bin/python` 换成对应的 Python 命令即可。

输出为 `身体趋势与训练.png` 、`饮食照片.png` 和 `复盘总结.png`。复盘图呈现文字和饮食摘要，完整数据表见当周 `复盘.md`。
