"""Render a weekly overview and meal contact sheet using Pillow."""
import argparse
from datetime import date, timedelta
from functools import lru_cache
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]
MAC_FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
MEALS = ("早餐", "午餐", "晚餐")


def render(data, font_path):
    start = date.fromisoformat(data["start"])
    days = data["days"]
    if len(days) != 7:
        raise ValueError("周总结需要 7 天的数据")
    dates = [start + timedelta(days=i) for i in range(7)]
    next_week = data.get("next_week", [])
    section_height = 70 + 34 * len(next_week) if next_week else 0
    image = Image.new("RGB", (1120, 2150 + section_height), "#eff4ef")
    draw = ImageDraw.Draw(image)

    @lru_cache
    def font(size):
        return ImageFont.truetype(font_path, size)

    def text(x, y, value, size=24, fill="#15352f"):
        draw.text((x, y), value, font=font(size), fill=fill)

    def panel(x, y, width, height, fill="#ffffff"):
        draw.rounded_rectangle((x, y, x + width, y + height), 18, fill=fill)

    panel(32, 28, 1056, 99, "#15352f")
    text(55, 42, f"BodyLab  /  {start} — {dates[-1]:%m-%d}", 19, "#a9dac3")
    text(55, 70, "第一周复盘" if start == date(2026, 12, 7) else "每周复盘", 34, "#ffffff")

    panel(32, 142, 1056, 211)
    text(55, 157, "身体数据", 28)
    columns = (55, 320, 570, 820)
    for x, label in zip(columns, ("晨测日期", "体重", "体脂率", "秤上肌肉量")):
        text(x, 204, label, 19, "#56736a")
    for row, values in enumerate(data["body"]):
        for x, value in zip(columns, values):
            text(x, 234 + row * 32, value, 23)
    text(55, 316, data["body_note"], 18, "#56736a")

    panel(32, 368, 1056, 132)
    text(55, 380, "训练时间线", 28)
    draw.line((59, 440, 1054, 440), fill="#bbd6c8", width=3)
    for i, (day, entry) in enumerate(zip(dates, days)):
        x = 57 + i * 144
        focus = entry["training"]
        text(x, 412, day.strftime("%m/%d"), 17)
        draw.ellipse((x, 434, x + 12, 446), fill="#9aa9a1" if focus == "休息" else "#08654e")
        text(x, 454, focus, 17)

    text(40, 518, "每日饮食", 30)
    text(40, 563, data["food_note"], 19, "#56736a")
    for row, (day, entry) in enumerate(zip(dates, days)):
        y = 603 + row * 216
        panel(32, y, 1056, 202)
        text(53, y + 20, day.strftime("%m/%d"), 27)
        for col, meal in enumerate(MEALS):
            x = 161 + 302 * col
            filename, label = entry.get("meals", {}).get(meal, [meal + ".jpg", meal])
            photo = ROOT / "daily" / day.isoformat() / filename
            text(x, y + 10, label, 19)
            if filename and photo.is_file():
                with Image.open(photo) as source:
                    fitted = ImageOps.contain(ImageOps.exif_transpose(source).convert("RGB"), (286, 145))
                panel(x, y + 42, 286, 148, "#e5ece7")
                image.paste(fitted, (x + (286 - fitted.width) // 2, y + 42 + (148 - fitted.height) // 2))
            else:
                panel(x, y + 42, 286, 148, "#e5ece7")
                text(x + 17, y + 102, "无照片" if filename else label, 21, "#56736a")
    if next_week:
        panel(32, 2130, 1056, section_height, "#d7ebde")
        text(55, 2146, "下周调整", 28)
        for i, item in enumerate(next_week):
            text(55, 2191 + i * 34, item, 20)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", default=MAC_FONT, help="支持中文的字体路径")
    args = parser.parse_args()
    data = json.loads(args.data.read_text(encoding="utf-8"))
    render(data, args.font).save(args.output, optimize=True)


if __name__ == "__main__":
    main()
