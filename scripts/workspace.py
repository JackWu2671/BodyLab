"""One local selection per checkout. Never infer ownership from the files present."""
from datetime import date, datetime, timedelta
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
ACTIVE = ROOT / ".bodylab-active"
DAILY_DIR = "daily-review"
WEEKLY_DIR = "weekly-review"
PROFILE_NAMES = ("身体数据", "训练总览", "睡眠记录", "动作进阶记录")
WEIGHT_LOSS_KCAL_PER_KG = 7700  # Static planning approximation, not the energy density of pure fat.


def workspace(name):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name):
        raise ValueError("档案名用小写英文字母开头，只用小写字母、数字、短横线或下划线，最多 40 个字符。")
    path = ROOT / "workspaces" / name
    if path.resolve() != path or (path / "settings.json").is_symlink():
        raise ValueError("档案目录和配置不能使用符号链接。")
    return path


def active():
    if not ACTIVE.exists():
        raise ValueError("尚未选择档案。新用户运行 python3 main.py init，已有档案运行 python3 main.py use 名称。")
    return workspace(ACTIVE.read_text(encoding="utf-8").strip())


def zone(name):
    if name == "system":
        return None
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("时区不可用，请检查 IANA 时区名或安装 tzdata。") from exc


def settings(path):
    config = path / "settings.json"
    if not config.is_file():
        raise ValueError(f"找不到 {config}，请确认档案名。")
    obj = json.loads(config.read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or not all(isinstance(obj.get(k), str) for k in ("timezone", "start_date")):
        raise ValueError("settings.json 缺少 timezone 或 start_date。")
    zone(obj["timezone"])
    date.fromisoformat(obj["start_date"])
    targets = obj.get("nutrition", [])
    if not isinstance(targets, list):
        raise ValueError("nutrition 应为按生效日记录的目标列表。")
    seen = set()
    for row in targets:
        if not isinstance(row, dict) or not isinstance(row.get("from"), str):
            raise ValueError("每组营养目标需要 from 生效日。")
        effective = date.fromisoformat(row["from"])
        if effective in seen:
            raise ValueError(f"营养目标生效日期重复：{effective}")
        seen.add(effective)
        for key in ("kcal", "protein_g", "carbs_g", "fat_g"):
            if key in row:
                value = row[key]
                if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                    raise ValueError(f"{key} 需填写非负数，未知时省略该字段。")
        if "basis" in row:
            validate_basis(row["basis"])
    return obj


def validate_basis(basis):
    if not isinstance(basis, dict):
        raise ValueError("nutrition 中的 basis 应为对象。")
    if "energy_reference_date" in basis:
        date.fromisoformat(str(basis["energy_reference_date"]))
    if "fat_loss_goal" in basis:
        goal = basis["fat_loss_goal"]
        if not isinstance(goal, dict):
            raise ValueError("fat_loss_goal 应为对象。")
        start = date.fromisoformat(str(goal.get("baseline_date", "")))
        end = date.fromisoformat(str(goal.get("target_date", "")))
        if end <= start or type(goal.get("days")) is not int or goal["days"] != (end - start).days:
            raise ValueError("减脂目标天数须等于目标日减基线日，且大于零。")
        for key in ("target_body_fat_pct", "fat_free_mass_kg", "estimated_target_weight_kg",
                    "estimated_weight_loss_kg", "kcal_per_kg", "estimated_total_deficit_kcal",
                    "estimated_deficit_kcal_per_day"):
            value = goal.get(key)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"fat_loss_goal.{key} 需要非负有限数值。")
        if not 0 < goal["target_body_fat_pct"] < 100 or goal["kcal_per_kg"] <= 0:
            raise ValueError("请核对目标体脂率和减重能量折算系数。")
    for key in ("resting_kcal_per_day", "non_training_activity_factor", "non_training_kcal_per_day",
                "weekly_exercise_kcal", "exercise_kcal_per_day", "tdee_kcal_per_day", "target_deficit_kcal_per_day"):
        if key not in basis:
            continue
        value = basis[key]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"basis.{key} 需要有限数值。")
        if key != "target_deficit_kcal_per_day" and value < 0:
            raise ValueError(f"basis.{key} 不能为负。")
    for key in ("tdee_range_kcal_per_day", "expected_deficit_range_kcal_per_day"):
        if key not in basis:
            continue
        bounds = basis[key]
        if (not isinstance(bounds, list) or len(bounds) != 2
                or any(type(x) not in (int, float) or not math.isfinite(x) for x in bounds)
                or bounds[0] > bounds[1] or (key == "tdee_range_kcal_per_day" and bounds[0] <= 0)):
            raise ValueError(f"basis.{key} 需要按下限、上限排列的两个有效数值。")


def fat_loss_goal(path, weight, body_fat, target, baseline_date, target_date):
    """Estimate the average deficit for a stated goal without prescribing it."""
    if None in (weight, body_fat, target, baseline_date, target_date):
        raise ValueError("请同时提供 --weight、--body-fat、--target-body-fat、--baseline-date 和 --goal-date。")
    age = settings(path).get("profile", {}).get("age_at_start")
    if type(age) is not int or age < 18:
        raise ValueError("仅为已确认成年的档案估算减脂缺口。")
    days = (target_date - baseline_date).days
    if days <= 0:
        raise ValueError("目标日须晚于基线日。")
    if not 0 < target < body_fat < 100:
        raise ValueError("减脂目标体脂率应大于 0 且低于基线体脂率，已达标时无需反推缺口。")
    # Do not use the rounded fat-free mass displayed by assess().
    lean = weight * (1 - body_fat / 100)
    target_weight = lean / (1 - target / 100)
    loss = weight - target_weight
    total = loss * WEIGHT_LOSS_KCAL_PER_KG
    return {
        "baseline_date": baseline_date.isoformat(), "target_date": target_date.isoformat(), "days": days,
        "target_body_fat_pct": target, "assumption": "去脂体重保持不变，按每公斤减重的经验值粗估",
        "fat_free_mass_kg": round(lean, 2), "estimated_target_weight_kg": round(target_weight, 2),
        "estimated_weight_loss_kg": round(loss, 2), "kcal_per_kg": WEIGHT_LOSS_KCAL_PER_KG,
        "estimated_total_deficit_kcal": round(total), "estimated_deficit_kcal_per_day": round(total / days),
    }


def nutrition_preview(estimates, weekly_exercise, deficit=None, protein=None, fat=None):
    """Preview a plan from explicit inputs. Never infer exercise from an existing intake goal."""
    if "non_training_kcal_per_day" not in estimates:
        raise ValueError("需要 --energy 及足以估算不含训练的全天消耗的资料。")
    if weekly_exercise is None or not math.isfinite(weekly_exercise) or weekly_exercise < 0:
        raise ValueError("请提供非负的 --weekly-exercise-kcal，确认无运动时填 0。")
    basis = {key: estimates[key] for key in (
        "resting_kcal_per_day", "non_training_activity_factor", "non_training_kcal_per_day")}
    daily_extra = weekly_exercise / 7
    tdee = math.floor(basis["non_training_kcal_per_day"] + daily_extra + 0.5)
    basis.update(weekly_exercise_kcal=weekly_exercise, exercise_kcal_per_day=round(daily_extra, 2),
                 tdee_kcal_per_day=tdee)
    plan = {"basis": basis}
    if deficit is None:
        if protein is not None or fat is not None:
            raise ValueError("分配营养素前需要 --target-deficit-kcal。")
        return plan
    if not math.isfinite(deficit) or tdee - deficit <= 0:
        raise ValueError("目标缺口必须是有限数值，且摄入预算须为正。")
    basis["target_deficit_kcal_per_day"] = deficit
    plan["kcal"] = tdee - deficit
    if protein is None and fat is None:
        return plan
    if any(x is None or not math.isfinite(x) or x < 0 for x in (protein, fat)):
        raise ValueError("--protein-g 和 --fat-g 需要同时提供非负有限数值。")
    remaining = plan["kcal"] - 4 * protein - 9 * fat
    if remaining < 0:
        raise ValueError("蛋白质和脂肪供能已超过预算，请核对目标。")
    plan.update(protein_g=protein, fat_g=fat, carbs_g=remaining / 4)
    return plan


def assess(path, weight=None, body_fat=None, waist=None, resting=False):
    """Derive only supported estimates from one baseline, without persisting measurements."""
    profile = settings(path).get("profile", {})
    if not isinstance(profile, dict):
        raise ValueError("profile 应为对象。")
    height = profile.get("height_cm")
    for name, value in (("height_cm", height), ("weight", weight), ("body-fat", body_fat), ("waist", waist)):
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value <= 0):
            raise ValueError(f"{name} 需为正数，未知时省略。")
    if body_fat is not None and body_fat >= 100:
        raise ValueError("体脂率应小于 100%，按百分数输入。")

    estimates = {}
    if height and weight:
        estimates["bmi"] = round(weight / (height / 100) ** 2, 1)
    if height and waist:
        estimates["waist_height_ratio"] = round(waist / height, 3)
    if weight and body_fat:
        fat = weight * body_fat / 100
        estimates["fat_mass_kg"] = round(fat, 1)
        estimates["fat_free_mass_kg"] = round(weight - fat, 1)
    if resting and height and weight:
        # Simplified Mifflin-St Jeor equation, within the study age range (PMID 2305711).
        age, sex = profile.get("age_at_start"), profile.get("sex")
        if type(age) is int and 19 <= age <= 78 and sex in ("男", "女"):
            offset = 5 if sex == "男" else -161
            ree = 10 * weight + 6.25 * height - 5 * age + offset
            if ree <= 0:
                raise ValueError("静息消耗估算异常，请核对体重、身高及单位。")
            estimates["resting_kcal_per_day"] = math.floor(ree + 0.5)
            # Use only a non-training factor; workouts are accounted for separately in daily reviews.
            factor = profile.get("non_training_activity_factor")
            if factor is None and profile.get("activity") in ("久坐", "久坐办公", "久坐为主"):
                factor = 1.2
            if factor is not None:
                if type(factor) not in (int, float) or not math.isfinite(factor) or factor < 1:
                    raise ValueError("non_training_activity_factor 需为不小于 1 的有限数值。")
                estimates["non_training_activity_factor"] = factor
                estimates["non_training_kcal_per_day"] = math.floor(ree * factor + 0.5)
    return estimates


def select(name):
    path = workspace(name)
    settings(path)
    ACTIVE.write_text(name + "\n", encoding="utf-8")
    return path


def initialize(name, timezone, start=None, goal=""):
    if name == "owner":
        raise ValueError("owner 为随仓库发布的保留目录，不能用作新档案。")
    path = workspace(name)
    today = datetime.now(zone(timezone)).date()
    config = dict(timezone=timezone, start_date=(start or today).isoformat(),
                  goal=goal, profile={}, nutrition=[], preferences={})
    if path.exists():
        raise ValueError(f"{name} 已存在，未覆盖。使用 use 切换到此档案。")
    path.mkdir(parents=True)
    for folder in ("profile", DAILY_DIR, WEEKLY_DIR, "nutrition", "training"):
        (path / folder).mkdir()
    for title in PROFILE_NAMES:
        content = f"# {title}\n"
        if title == "身体数据":
            content += "\n| 日期 | 晨重（kg） | 体脂率 | 肌肉量（kg） | 腰围（cm） | 来源与备注 |\n|---|---:|---:|---:|---:|---|\n"
        (path / "profile" / f"{title}.md").write_text(content, encoding="utf-8")
    (path / "settings.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return select(name)


def context(path, day=None):
    config = settings(path)
    today = datetime.now(zone(config["timezone"])).date()
    day = day or today
    start = date.fromisoformat(config["start_date"])
    monday = day - timedelta(days=day.weekday())
    number = (monday - (start - timedelta(days=start.weekday()))).days // 7 + 1
    targets = [r for r in config.get("nutrition", []) if date.fromisoformat(r["from"]) <= day]
    week = None
    if number > 0:
        week = path / WEEKLY_DIR / f"week-{number:02d}_{monday}_to_{monday + timedelta(days=6)}"
    return {
        "workspace": path.relative_to(ROOT).as_posix(), "git_scope": "public" if path.name == "owner" else "local",
        "timezone": config["timezone"], "today": str(today), "date": str(day), "start_date": str(start),
        "day_dir": (path / DAILY_DIR / str(day)).relative_to(ROOT).as_posix(),
        "week_start": str(monday), "week_dir": week.relative_to(ROOT).as_posix() if week else None,
        "nutrition": max(targets, key=lambda r: date.fromisoformat(r["from"]), default=None),
    }
