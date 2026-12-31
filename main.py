"""BodyLab workspace and report commands."""
import argparse
from datetime import date
import json
from pathlib import Path
import zipfile

from scripts import workspace as ws
from scripts import weekly_summary as weekly


def pack():
    # Explicit distribution list. Never walk user directories or Git history.
    files = ["main.py", "pyproject.toml", "README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md",
             ".gitignore", "scripts/workspace.py", "scripts/weekly_summary.py",
             "tests/test_bodylab.py"]
    for skill in ("onboarding", "daily-review", "weekly-review"):
        files.append(f".agents/skills/bodylab-{skill}/SKILL.md")
    for reference in ("理论手册.md", "评估方法.md"):
        files.append(f".agents/skills/bodylab-onboarding/references/{reference}")
    output = ws.ROOT / "dist" / "BodyLab.zip"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            source = ws.ROOT / name
            if source.resolve() != source:
                raise ValueError(f"拒绝打包符号链接 {name}")
            archive.write(source, "BodyLab/" + name)
    return output


def main():
    parser = argparse.ArgumentParser(description="管理 BodyLab 档案和周报。命令不会执行 Git 同步。")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="新建并选中本地档案，不覆盖已有数据")
    init.add_argument("name", nargs="?", default="local")
    init.add_argument("--timezone", default="system", help="IANA 时区，默认使用设备时区")
    init.add_argument("--start", type=date.fromisoformat, help="开始日期 YYYY-MM-DD")
    init.add_argument("--goal", default="")
    sub.add_parser("use", help="切换本机档案").add_argument("name")
    sub.add_parser("status", help="查看当前档案、指定日期的目录和目标").add_argument("day", nargs="?", type=date.fromisoformat)
    assess = sub.add_parser("assess", help="根据当前档案和一次建档测量估算指标，只读")
    assess.add_argument("--weight", type=float, help="体重（kg）")
    assess.add_argument("--body-fat", type=float, help="体脂率（百分数，例如 20）")
    assess.add_argument("--target-body-fat", type=float, help="目标体脂率（百分数），按去脂体重不变粗估减脂缺口")
    assess.add_argument("--baseline-date", type=date.fromisoformat, help="同次体重和体脂率的测量日 YYYY-MM-DD")
    assess.add_argument("--goal-date", type=date.fromisoformat, help="减脂目标日期 YYYY-MM-DD")
    assess.add_argument("--waist", type=float, help="腰围（cm）")
    assess.add_argument("--energy", "--resting", action="store_true",
                        help="适用时估算建档时的静息消耗与日常全天消耗（不含训练）")
    assess.add_argument("--weekly-exercise-kcal", type=float, help="计划一周运动的额外消耗合计（千卡），配合 --energy")
    assess.add_argument("--target-deficit-kcal", type=float, help="目标日均缺口（千卡），维持填 0，盈余填负数")
    assess.add_argument("--protein-g", type=float, help="计划每日蛋白质克数，和 --fat-g 一起用于计算碳水")
    assess.add_argument("--fat-g", type=float, help="计划每日脂肪克数")
    report = sub.add_parser("report", help="根据已有复盘生成指定日期所在周的三张图")
    report.add_argument("day", type=date.fromisoformat)
    report.add_argument("--font", type=Path)
    sub.add_parser("pack", help="只打包程序、说明和技能，不含档案及 Git 历史")
    args = parser.parse_args()
    try:
        if args.command == "pack":
            print(pack())
            return
        if args.command == "init":
            path = ws.initialize(args.name, args.timezone, args.start, args.goal)
        elif args.command == "use":
            path = ws.select(args.name)
        elif not ws.ACTIVE.exists() and args.command == "status":
            print(json.dumps({"workspace": None, "next": "init / use"}))
            return
        else:
            path = ws.active()
        ctx = ws.context(path, getattr(args, "day", None))
        if args.command == "assess":
            metrics = ws.assess(path, args.weight, args.body_fat, args.waist, resting=args.energy)
            result = {"workspace": ctx["workspace"], "estimates": metrics}
            inputs = (args.weekly_exercise_kcal, args.target_deficit_kcal, args.protein_g, args.fat_g)
            if any(value is not None for value in inputs):
                result["nutrition_preview"] = ws.nutrition_preview(metrics, *inputs)
            goal_inputs = (args.target_body_fat, args.baseline_date, args.goal_date)
            if any(value is not None for value in goal_inputs):
                goal = ws.fat_loss_goal(path, args.weight, args.body_fat, *goal_inputs)
                # A deadline alone never sets the intake budget or the adopted deficit.
                preview = result.setdefault("nutrition_preview", {"basis": {}})
                preview["basis"]["fat_loss_goal"] = goal
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return
        if args.command != "report":
            print(json.dumps(ctx, ensure_ascii=False, indent=2))
            return
        if not ctx["week_dir"]:
            raise ValueError("日期早于档案起始周。")
        folder = weekly.inside(path, ws.ROOT / ctx["week_dir"])
        if not weekly.read_markdown(weekly.inside(path, folder / "复盘.md")).strip():
            raise ValueError(f"请先按周复盘技能写入 {folder}/复盘.md")
        output = folder / "总结数据.json"
        weekly.collect(date.fromisoformat(ctx["week_start"]), output, path)
        weekly.report(output, folder, path, args.font)
        print(ctx["week_dir"])
    except (OSError, ValueError, ImportError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
