"""One local selection per checkout. Never infer ownership from the files present."""
from datetime import date, datetime, timedelta
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
ACTIVE = ROOT / ".bodylab-active"
PROFILE_NAMES = ("身体数据", "训练总览", "睡眠记录", "动作进阶记录")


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
    return obj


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
    for folder in ("profile", "daily", "weekly", "食谱", "训练"):
        (path / folder).mkdir()
    for title in PROFILE_NAMES:
        content = f"# {title}\n"
        if title == "身体数据":
            content += "\n| 日期 | 晨重（kg） | 体脂率 | 肌肉量（kg） | 腰围（cm） | 来源与备注 |\n|---|---:|---:|---:|---:|---|\n"
        (path / "profile" / f"{title}.md").write_text(content, encoding="utf-8")
    (path / "settings.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return select(name)


def week_label(number):
    digits = "零一二三四五六七八九"
    if number >= 100:
        return str(number)
    tens, units = divmod(number, 10)
    return ((digits[tens] if tens > 1 else "") + ("十" if tens else "") +
            (digits[units] if units else ""))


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
        week = path / "weekly" / f"第{week_label(number)}周 {monday} to {monday + timedelta(days=6)}"
    return {
        "workspace": path.relative_to(ROOT).as_posix(), "git_scope": "public" if path.name == "owner" else "local",
        "timezone": config["timezone"], "today": str(today), "date": str(day), "start_date": str(start),
        "day_dir": (path / "daily" / str(day)).relative_to(ROOT).as_posix(),
        "week_start": str(monday), "week_dir": week.relative_to(ROOT).as_posix() if week else None,
        "nutrition": max(targets, key=lambda r: date.fromisoformat(r["from"]), default=None),
    }
