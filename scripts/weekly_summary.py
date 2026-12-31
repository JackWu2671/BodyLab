"""Collect weekly report data or render the existing weekly overview."""
import argparse
from datetime import date, timedelta
from functools import lru_cache
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


if __package__:
    from . import workspace
else:
    import workspace

FONT_CANDIDATES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)


def font_file(requested):
    try:
        from PIL import ImageFont
    except ImportError as exc:
        raise ValueError("绘图需要 Pillow，请先在项目根目录运行 python -m pip install .") from exc
    for name in ([requested] if requested else FONT_CANDIDATES):
        try:
            ImageFont.truetype(str(name), 22)
            return str(name)
        except OSError:
            continue
    raise ValueError("未找到可用中文字体，请用 --font 指定中文字体文件。")


def inside(root, path):
    # Both the input JSON and photo paths may have come from another checkout.
    full = path.resolve()
    if not full.is_relative_to(root) or full != path.absolute():
        raise ValueError(f"路径须位于当前档案中，且不能经过符号链接：{path}")
    return full


MEALS = ("早餐", "午餐", "晚餐")
DAY_LINK = re.escape(workspace.DAILY_DIR) + r"/(\d{4}-\d{2}-\d{2})/"


def read_markdown(path):
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def table_rows(markdown):
    for line in markdown.splitlines():
        if line.startswith("|") and line.endswith("|"):
            yield [cell.strip() for cell in line[1:-1].split("|")]


def section(markdown, heading):
    match = re.search(rf"^## {heading}[^\n]*\n(.*?)(?=^## |\Z)", markdown, re.M | re.S)
    return match.group(1).strip() if match else ""


def measurement(value, suffix="", *, signed=False):
    value = value.removesuffix(suffix).strip()
    pattern = (r"[+-]?" if signed else "") + r"[0-9]+(?:\.[0-9]+)?"
    value = value.replace("−", "-")
    return float(value) if re.fullmatch(pattern, value) else None


def collect_body_trends(end, root):
    trends = {"weight_kg": [], "body_fat_pct": [], "waist_cm": []}
    for row in table_rows(read_markdown(inside(root, root / "profile/身体数据.md"))):
        if len(row) < 6 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[0]):
            continue
        day, weight, fat, _, waist, notes = row[:6]
        measured = date.fromisoformat(day)
        if measured.weekday() != 0 or measured > end:
            continue
        for key, value in (
            ("weight_kg", measurement(weight)),
            ("body_fat_pct", measurement(fat, "%")),
            ("waist_cm", measurement(waist)),
        ):
            if value is None:
                continue
            point = {"date": day, "value": value}
            if key == "waist_cm":
                actual = re.search(r"实测于 [^]]+\]\([^)]*" + DAY_LINK, notes)
                if actual:
                    point["measured_on"] = actual.group(1)
                    if date.fromisoformat(point["measured_on"]) > end:
                        continue
                point["comparable"] = not any(flag in notes for flag in ("待确认", "未确认"))
                if not point["comparable"]:
                    point["note"] = "测量位置待确认"
            trends[key].append(point)
    return {key: sorted(points, key=lambda point: point["date"]) for key, points in trends.items()}


def training_overview(root):
    overview = {}
    for row in table_rows(read_markdown(inside(root, root / "profile/训练总览.md"))):
        if len(row) != 4:
            continue
        day = re.search(DAY_LINK, row[0])
        if day:
            overview[day.group(1)] = row[1:]
    return overview


def meal_photos(folder, markdown, root):
    photos = []
    seen = set()
    for line in section(markdown, "饮食").splitlines():
        for label, filename in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", line):
            path = folder / filename
            if path.parent != folder or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".heic"}:
                continue
            if inside(root, path).is_file() and path not in seen:
                photos.append({"label": label, "path": path.relative_to(root).as_posix()})
                seen.add(path)
    for meal in MEALS:
        path = folder / f"{meal}.jpg"
        if inside(root, path).is_file() and path not in seen:
            photos.append({"label": meal, "path": path.relative_to(root).as_posix()})
    return photos


def food_summary(markdown):
    rows = list(table_rows(section(markdown, "饮食与热量") or section(markdown, "饮食")))
    for i, header in enumerate(rows):
        if header[0] != "日期":
            continue
        parts = []
        for key, label, unit in (("摄入", "日均记录", "千卡"), ("缺口", "估算日均缺口", "千卡"),
                                 ("蛋白质", "蛋白质均值", "g")):
            col = next((j for j, name in enumerate(header) if key in name), None)
            values = []
            if col is not None:
                for row in rows[i + 2:]:
                    if not re.search(r"\d{1,2}/\d{1,2}|\d{4}-\d{2}-\d{2}", row[0]):
                        break
                    if col < len(row) and (value := measurement(row[col], signed=key == "缺口")) is not None:
                        values.append(value)
            if values:
                parts.append(f"{len(values)} 天{label}约 {sum(values)/len(values):.0f} {unit}")
            else:
                parts.append(label + "暂无数据")
        return f"{parts[0]}，{parts[1]}。{parts[2]}。"
    return "本周暂无逐日饮食统计。"


def collect(start, output, root):
    output = inside(root, output)
    if start.weekday() != 0:
        raise ValueError("周起始日期必须是周一")

    # Preserve fields used by the existing PNG command and any manual notes.
    data = json.loads(output.read_text(encoding="utf-8")) if output.is_file() else {}
    if data.get("start", start.isoformat()) != start.isoformat():
        raise ValueError("输出文件已有其他周的数据")
    overview = training_overview(root)
    training, meals = [], []
    for offset in range(7):
        day = (start + timedelta(days=offset)).isoformat()
        folder = inside(root, root / workspace.DAILY_DIR / day)
        record = read_markdown(inside(root, folder / "记录.md"))
        details = section(record, "训练")
        focus, strength, cardio = overview.get(day, [
            "休息" if "休息日" in details else "见训练记录" if details else "未记录",
            "—",
            "—",
        ])
        training.append({
            "date": day, "focus": focus, "strength": strength,
            "cardio": cardio, "details_markdown": details,
        })
        meals.append({"date": day, "photos": meal_photos(folder, record, root)})

    end = start + timedelta(days=6)
    data.update({
        "start": start.isoformat(),
        "end": end.isoformat(),
        "body_trends": collect_body_trends(end + timedelta(days=1), root),
        "training_table": training,
        "meal_photos": meals,
        "review_markdown": read_markdown(inside(root, output.with_name("复盘.md"))).strip(),
    })
    if not data.get("food_note") or data.get("food_note_auto"):
        data["food_note"] = food_summary(data["review_markdown"])
        data["food_note_auto"] = True
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        temporary_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary_path.replace(output)
    finally:
        temporary_path.unlink(missing_ok=True)


def render(data, font_path, root):
    from PIL import Image, ImageDraw, ImageFont, ImageOps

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

    first_day = date.fromisoformat(workspace.settings(root)["start_date"])
    panel(32, 28, 1056, 99, "#15352f")
    text(55, 42, f"BodyLab  /  {start} — {dates[-1]:%m-%d}", 19, "#a9dac3")
    text(55, 70, "第一周复盘" if start == first_day - timedelta(days=first_day.weekday()) else "每周复盘", 34, "#ffffff")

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
            photo = inside(root, root / workspace.DAILY_DIR / day.isoformat() / filename)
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


def render_week(data, font_path, root):
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    width = 1240
    ink, muted, accent = "#182e2a", "#516660", "#14786a"
    paper, white, rule = "#edf2ee", "#ffffff", "#d9e4dd"

    @lru_cache
    def font(size):
        return ImageFont.truetype(font_path, size)

    def wrap(value, size, limit):
        lines, line = [], ""
        for char in value:
            if line and font(size).getlength(line + char) > limit:
                lines.append(line)
                line = ""
            line += char
        return lines + [line]

    def canvas(height, title):
        image = Image.new("RGB", (width, height), paper)
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, width, 158), fill="#153c34")
        draw.text((48, 27), f"BODYLAB   /   {data['start']} — {data['end']}", "#bddbd0", font=font(23))
        draw.text((48, 67), title, white, font=font(51))
        return image, draw

    def heading(draw, y, title):
        draw.text((48, y), title, ink, font=font(33))

    def card(draw, box):
        draw.rounded_rectangle(box, radius=18, fill=white)

    def text_lines(draw, x, y, lines, size=24, color=ink):
        for index, line in enumerate(lines):
            draw.text((x, y + index * (size + 9)), line, color, font=font(size))

    table = [
        [wrap(row[key], 24, limit) for key, limit in
         (("focus", 165), ("strength", 490), ("cardio", 300))]
        for row in data["training_table"]
    ]
    heights = [max(72, max(map(len, row)) * 33 + 28) for row in table]
    training_image, draw = canvas(690 + sum(heights) + 48, "身体趋势与训练")
    heading(draw, 190, "身体趋势")
    caption = "仅比较周一晨测。"
    waist = data["body_trends"]["waist_cm"]
    for point in waist:
        if point.get("measured_on"):
            day = date.fromisoformat(point["date"])
            measured = date.fromisoformat(point["measured_on"])
            caption += f"{day:%m/%d} 栏的腰围基线实测于 {measured:%m/%d}。"
    if any(not p.get("comparable", True) for p in waist):
        caption += "空心点表示腰围测量位置待确认。"
    draw.text((49, 240), caption, muted, font=font(22))

    for index, (key, label, unit) in enumerate((
        ("weight_kg", "晨重", "kg"),
        ("body_fat_pct", "体脂率", "%"),
        ("waist_cm", "腰围", "cm"),
    )):
        x = 48 + 386 * index
        card(draw, (x, 287, x + 372, 556))
        draw.text((x + 22, 305), f"{label} / {unit}", ink, font=font(25))
        points = data["body_trends"][key]
        if not points:
            draw.text((x + 24, 398), "暂无测量", muted, font=font(25))
            continue
        dates = [date.fromisoformat(point["date"]) for point in points]
        values = [point["value"] for point in points]
        duration = max(1, (dates[-1] - dates[0]).days)
        low, high = min(values), max(values)
        span = high - low
        draw.line((x + 49, 502, x + 323, 502), fill=rule, width=2)
        coordinates = [
            (x + 51 + 270 * (day - dates[0]).days / duration,
             462 - 83 * (value - low) / span if span else 420)
            for day, value in zip(dates, values)
        ]
        comparable = [xy for xy, p in zip(coordinates, points) if p.get("comparable", True)]
        if len(comparable) > 1:
            draw.line(comparable, fill=accent, width=4, joint="curve")
        for index, ((px, py), point, day) in enumerate(zip(coordinates, points, dates)):
            draw.ellipse((px-5, py-5, px+5, py+5), fill=accent if point.get("comparable", True) else white,
                         outline=accent, width=2)
            if len(points) <= 4 or index in (0, len(points) - 1):
                draw.text((px, py-12), f"{point['value']:g}", ink, font=font(20), anchor="mb")
                if index in (0, len(points)-1) or all(
                    abs(px - other[0]) >= 56 for j, other in enumerate(coordinates) if j != index
                ):
                    draw.text((px, 514), day.strftime("%m/%d"), muted, font=font(17), anchor="mt")

    heading(draw, 585, "本周训练")
    card(draw, (48, 636, 1192, 690 + sum(heights)))
    columns = (70, 175, 360, 872)
    for x, label in zip(columns, ("日期", "部位 / 状态", "力量动作", "有氧")):
        draw.text((x, 651), label, accent, font=font(23))
    y = 690
    for entry, cells, height in zip(data["training_table"], table, heights):
        draw.line((65, y, 1175, y), fill=rule, width=1)
        draw.text((columns[0], y+16), entry["date"][5:].replace("-", "/"), muted, font=font(23))
        for x, lines in zip(columns[1:], cells):
            text_lines(draw, x, y+15, lines)
        y += height

    review = []
    for line in data["review_markdown"].splitlines():
        if not line.strip() or line.startswith(("# ", "|")):
            continue
        size = 27 if line.startswith("##") else 23
        clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        clean = clean.replace("**", "").lstrip("# ").strip()
        review.append((size, wrap(clean, size, 1060)))
    gallery_height = sum(58 + max(1, (len(day["photos"]) + 2) // 3) * 280 for day in data["meal_photos"])
    review_height = sum(len(lines) * (size + 9) + 10 for size, lines in review)
    note = wrap(data.get("food_note") or food_summary(data["review_markdown"]), 22, 1120)
    extra = (len(note) - 1) * 31
    food_image, draw = canvas(334 + gallery_height + extra, "本周饮食照片")
    heading(draw, 190, "本周饮食")
    text_lines(draw, 49, 239, note, 22, muted)
    y = 290 + extra
    for day in data["meal_photos"]:
        draw.text((48, y), day["date"][5:].replace("-", "/"), accent, font=font(28))
        y += 58
        if not day["photos"]:
            draw.text((60, y+16), "无饮食照片", muted, font=font(24))
        for index, photo in enumerate(day["photos"]):
            x = 48 + index % 3 * 386
            top = y + index // 3 * 280
            card(draw, (x, top, x+372, top+263))
            with Image.open(inside(root, root / photo["path"])) as source:
                fitted = ImageOps.contain(ImageOps.exif_transpose(source).convert("RGB"), (352, 214))
            food_image.paste(fitted, (x + (372-fitted.width)//2, top + 10 + (214-fitted.height)//2))
            draw.text((x+14, top+228), photo["label"], ink, font=font(21))
        y += max(1, (len(day["photos"]) + 2) // 3) * 280
    review_image, draw = canvas(246 + review_height + 52, "本周复盘")
    y = 190
    card(draw, (48, y, 1192, y + review_height + 52))
    y += 24
    for size, lines in review:
        text_lines(draw, 76, y, lines, size, accent if size == 27 else ink)
        y += len(lines) * (size + 9) + 10
    return training_image, food_image, review_image


def report(source, output, root, font=None):
    data = json.loads(inside(root, source).read_text(encoding="utf-8"))
    output = inside(root, output)
    required = {"body_trends", "training_table", "meal_photos", "review_markdown"}
    if not required.issubset(data):
        raise ValueError("请先用 --collect 生成完整的总结数据")
    images = render_week(data, font_file(font), root)
    output.mkdir(parents=True, exist_ok=True)
    for image, name in zip(images, ("身体趋势与训练.png", "饮食照片.png", "复盘总结.png")):
        image.save(inside(root, output / name), optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", help="绘图输入 JSON，汇总时省略")
    parser.add_argument("output", type=Path)
    parser.add_argument("--collect", type=date.fromisoformat, metavar="YYYY-MM-DD", help="汇总指定周一开始的一周并输出 JSON")
    parser.add_argument("--report", action="store_true", help="生成三张周总结图，输出路径为目录")
    parser.add_argument("--font", help="支持中文的字体路径")
    args = parser.parse_args()
    try:
        root = workspace.active()
        if args.collect:
            if args.data is not None or args.report:
                parser.error("汇总模式只需要输出路径")
            collect(args.collect, args.output, root)
        elif args.data is None:
            parser.error("绘图需要输入 JSON")
        elif args.report:
            report(args.data, args.output, root, args.font)
        else:
            data = json.loads(inside(root, args.data).read_text(encoding="utf-8"))
            render(data, font_file(args.font), root).save(inside(root, args.output), optimize=True)
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
