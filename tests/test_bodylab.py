"""Run with python -m unittest discover -s tests. All data is synthetic."""
from datetime import date
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from scripts import weekly_summary as weekly

ROOT = Path(__file__).resolve().parents[1]
START = "2027-01-04"
WEEK = """# 第一周

## 饮食与热量

| 日期 | 记录摄入（千卡） | 蛋白质（g） | 估算缺口（千卡） |
|---|---|---|---|
| [01/04](../../daily-review/2027-01-04/复盘.md) | 1800 | 100 | 300 |
| 2027-01-05 | 2200 | — | -100 |

## 睡眠

只记录了两天。
"""


class BodyLabTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for name in ("scripts", ".agents"):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("main.py", "pyproject.toml", "README.md", "AGENTS.md", "GEMINI.md", "CLAUDE.md", ".gitignore",
                     "tests/test_bodylab.py"):
            (self.root / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / name, self.root / name)
        self.owner = self.root / "workspaces/owner"
        self.owner.mkdir(parents=True)
        (self.owner / "settings.json").write_text(json.dumps({
            "timezone": "system", "start_date": START, "goal": "DO_NOT_EXPORT",
        }), encoding="utf-8")

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, "main.py", *args], cwd=self.root,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stdout

    def test_fresh_checkout_and_switch(self):
        self.assertIsNone(json.loads(self.cli("status"))["workspace"])
        self.cli("report", START, ok=False)
        self.cli("init", "owner", ok=False)
        self.cli("init", "../escape", ok=False)
        self.cli("init", "--start", START)
        self.cli("init", ok=False)
        self.cli("use", "missing", ok=False)
        ctx = json.loads(self.cli("status", START))
        self.assertEqual(ctx["workspace"], "workspaces/local")
        self.assertIsNone(ctx["nutrition"])
        local = self.root / ctx["workspace"]
        self.assertEqual(len(list((local / "profile").glob("*.md"))), 4)
        self.assertEqual({p.name for p in local.iterdir() if p.is_dir()},
                         {"profile", "daily-review", "weekly-review", "nutrition", "training"})
        self.assertEqual(ctx["day_dir"], "workspaces/local/daily-review/2027-01-04")
        self.assertFalse(list((local / "daily-review").iterdir()))
        self.assertEqual(json.loads(self.cli("use", "owner"))["git_scope"], "public")
        self.assertEqual(json.loads(self.cli("use", "local"))["git_scope"], "local")

    def test_initial_assessment_is_read_only(self):
        self.cli("assess", "--weight", "70", ok=False)
        self.cli("init", "--start", START)
        local = self.root / "workspaces/local"
        path = local / "settings.json"
        cfg = json.loads(path.read_text(encoding="utf-8"))
        cfg["profile"] = {"height_cm": 175, "age_at_start": 30, "sex": "女"}
        path.write_text(json.dumps(cfg), encoding="utf-8")
        before = {f: f.read_bytes() for f in local.rglob("*") if f.is_file()}
        args = ("assess", "--weight", "70", "--body-fat", "21", "--waist", "80")
        result = json.loads(self.cli(*args))
        self.assertEqual(result["workspace"], "workspaces/local")
        self.assertEqual(result["estimates"], {
            "bmi": 22.9, "waist_height_ratio": 0.457, "fat_mass_kg": 14.7, "fat_free_mass_kg": 55.3,
        })
        self.assertEqual(json.loads(self.cli(*args, "--resting"))["estimates"]["resting_kcal_per_day"], 1483)
        self.assertEqual(before, {f: f.read_bytes() for f in local.rglob("*") if f.is_file()})
        self.cli("init", "second")
        self.assertEqual(json.loads(self.cli(*args, "--resting"))["estimates"],
                         {"fat_mass_kg": 14.7, "fat_free_mass_kg": 55.3})

    def test_energy_uses_non_training_activity_only(self):
        self.cli("init")
        path = self.root / "workspaces/local/settings.json"
        cfg = json.loads(path.read_text(encoding="utf-8"))
        profile = cfg["profile"] = {"height_cm": 170, "sex": "男", "age_at_start": 35}

        def energy():
            path.write_text(json.dumps(cfg), encoding="utf-8")
            return json.loads(self.cli("assess", "--weight", "70", "--energy"))["estimates"]

        # 1592.5 * 1.2 = 1911; multiplying the rounded 1593 would give 1912.
        profile["activity"] = "久坐办公"
        result = energy()
        self.assertEqual(result["resting_kcal_per_day"], 1593)
        self.assertEqual(result["non_training_kcal_per_day"], 1911)
        self.assertEqual(result["non_training_activity_factor"], 1.2)
        self.assertEqual(json.loads(self.cli("assess", "--weight", "70", "--resting"))["estimates"], result)
        profile["activity"] = "每周训练三次"
        self.assertNotIn("non_training_kcal_per_day", energy())
        profile["activity"] = "久坐"
        profile["non_training_activity_factor"] = 1.4
        self.assertEqual(energy()["non_training_kcal_per_day"], 2230)
        profile["non_training_activity_factor"] = -1
        path.write_text(json.dumps(cfg), encoding="utf-8")
        self.cli("assess", "--weight", "70", "--energy", ok=False)

    def test_budget_preview_and_effective_basis(self):
        self.cli("init", "--start", START)
        path = self.root / "workspaces/local/settings.json"
        cfg = json.loads(path.read_text())
        cfg["profile"] = {"height_cm": 170, "sex": "男", "age_at_start": 35, "activity": "久坐"}
        path.write_text(json.dumps(cfg))
        before = path.read_bytes()
        args = ("assess", "--weight", "70", "--energy", "--weekly-exercise-kcal", "1050")
        estimate = json.loads(self.cli(*args))["nutrition_preview"]
        self.assertNotIn("kcal", estimate)
        self.assertEqual(estimate["basis"]["exercise_kcal_per_day"], 150)
        self.assertEqual(estimate["basis"]["tdee_kcal_per_day"], 1911 + 150)
        plan = json.loads(self.cli(*args, "--target-deficit-kcal", "200",
                                   "--protein-g", "110", "--fat-g", "55"))["nutrition_preview"]
        self.assertEqual(plan["kcal"], 1861)
        self.assertEqual(plan["carbs_g"], 231.5)
        self.assertEqual(plan["basis"]["target_deficit_kcal_per_day"], 200)
        for deficit in (0, -100):
            result = json.loads(self.cli(*args, "--target-deficit-kcal", str(deficit)))["nutrition_preview"]
            self.assertEqual(result["kcal"], 2061 - deficit)
            self.assertNotIn("carbs_g", result)
        self.assertEqual(before, path.read_bytes())

        plan["basis"]["energy_reference_date"] = START
        later = {"from": "2027-01-11", "kcal": 2000, "basis": {
            "tdee_range_kcal_per_day": [2100, 2300], "target_deficit_kcal_per_day": 200,
            "expected_deficit_range_kcal_per_day": [100, 300]}}
        cfg["nutrition"] = [{"from": START, **plan}, later]
        path.write_text(json.dumps(cfg))
        self.assertEqual(json.loads(self.cli("status", "2027-01-10"))["nutrition"]["basis"], plan["basis"])
        self.assertEqual(json.loads(self.cli("status", "2027-01-11"))["nutrition"], later)

    def test_fat_loss_goal_is_an_estimate_not_an_adopted_budget(self):
        self.cli("init", "--start", START)
        path = self.root / "workspaces/local/settings.json"
        cfg = json.loads(path.read_text())
        cfg["profile"] = {"height_cm": 170, "sex": "男", "age_at_start": 35, "activity": "久坐"}
        path.write_text(json.dumps(cfg))
        before = path.read_bytes()
        args = ("assess", "--weight", "70", "--body-fat", "24", "--baseline-date", START,
                "--target-body-fat", "21", "--goal-date", "2027-03-04")
        preview = json.loads(self.cli(*args))["nutrition_preview"]
        self.assertEqual(set(preview), {"basis"})
        self.assertEqual(set(preview["basis"]), {"fat_loss_goal"})
        goal = preview["basis"]["fat_loss_goal"]
        self.assertEqual(goal["days"], 59)
        self.assertEqual(goal["fat_free_mass_kg"], 53.2)
        self.assertEqual(goal["estimated_target_weight_kg"], 67.34)
        self.assertEqual(goal["estimated_weight_loss_kg"], 2.66)
        total = (70 - 53.2 / 0.79) * 7700
        self.assertEqual(goal["estimated_total_deficit_kcal"], round(total))
        self.assertEqual(goal["estimated_deficit_kcal_per_day"], round(total / 59))
        energy = (*args, "--energy", "--weekly-exercise-kcal", "1050")
        self.assertNotIn("kcal", json.loads(self.cli(*energy))["nutrition_preview"])
        plan = json.loads(self.cli(*energy, "--target-deficit-kcal", "300"))["nutrition_preview"]
        self.assertEqual(plan["basis"]["fat_loss_goal"], goal)
        self.assertEqual(plan["kcal"], 2061 - 300)
        self.assertEqual(path.read_bytes(), before)
        cfg["nutrition"] = [{"from": START, **plan}]
        path.write_text(json.dumps(cfg))
        self.assertEqual(json.loads(self.cli("status", START))["nutrition"]["basis"], plan["basis"])
        plan["basis"]["fat_loss_goal"]["days"] += 1
        path.write_text(json.dumps(cfg))
        self.cli("status", ok=False)

    def test_fat_loss_goal_invalid_or_missing_inputs(self):
        self.cli("init", "--start", START)
        path = self.root / "workspaces/local/settings.json"
        cfg = json.loads(path.read_text())
        args = ("assess", "--weight", "70", "--body-fat", "24", "--baseline-date", START)
        cfg["profile"] = {"age_at_start": 17}
        path.write_text(json.dumps(cfg))
        self.cli(*args, "--target-body-fat", "21", "--goal-date", "2027-04-01", ok=False)
        cfg["profile"]["age_at_start"] = 30
        path.write_text(json.dumps(cfg))
        self.cli(*args, "--target-body-fat", "21", ok=False)
        for target, end in [("21", START), ("21", "2026-12-30"), ("24", "2027-02-04"),
                            ("25", "2027-02-04"), ("nan", "2027-02-04"), ("0", "2027-02-04")]:
            self.cli(*args, "--target-body-fat", target, "--goal-date", end, ok=False)

    def test_budget_requires_supported_inputs(self):
        self.cli("init")
        path = self.root / "workspaces/local/settings.json"
        cfg = json.loads(path.read_text())
        args = ("assess", "--weight", "70", "--energy")
        self.cli(*args, "--weekly-exercise-kcal", "0", ok=False)
        cfg["profile"] = {"height_cm": 170, "sex": "男", "age_at_start": 35, "activity": "久坐"}
        path.write_text(json.dumps(cfg))
        self.cli(*args, "--target-deficit-kcal", "200", ok=False)
        self.cli(*args, "--weekly-exercise-kcal", "-1", ok=False)
        args += ("--weekly-exercise-kcal", "0", "--target-deficit-kcal")
        self.assertEqual(json.loads(self.cli(*args, "0"))["nutrition_preview"]["kcal"], 1911)
        for inputs in [("nan",), ("1911",), ("200", "--fat-g", "60"),
                       ("200", "--protein-g", "200", "--fat-g", "120")]:
            self.cli(*args, *inputs, ok=False)
        for basis in ([], {"target_deficit_kcal_per_day": True}, {"tdee_range_kcal_per_day": [2200, 2100]}):
            cfg["nutrition"] = [{"from": START, "basis": basis}]
            path.write_text(json.dumps(cfg))
            self.cli("status", ok=False)

    def test_assessment_partial_and_invalid_inputs(self):
        self.cli("init")
        self.assertEqual(json.loads(self.cli("assess", "--waist", "80"))["estimates"], {})
        for arg, value in [("--weight", "nan"), ("--waist", "-1"), ("--body-fat", "100"), ("--weight", "0")]:
            self.cli("assess", arg, value, ok=False)
        path = self.root / "workspaces/local/settings.json"
        cfg = json.loads(path.read_text(encoding="utf-8"))
        for age, sex, expected in [(30, "男", 1680), (17, "男", None), (79, "女", None), (32, "", None)]:
            cfg["profile"] = {"height_cm": 180, "age_at_start": age, "sex": sex}
            path.write_text(json.dumps(cfg), encoding="utf-8")
            result = json.loads(self.cli("assess", "--weight", "70", "--resting"))["estimates"]
            self.assertEqual(result["bmi"], 21.6)
            self.assertEqual(result.get("resting_kcal_per_day"), expected)

    def test_midweek_baseline_is_not_a_monday_reading(self):
        self.cli("init", "--start", "2026-12-31")
        local = self.root / "workspaces/local"
        path = local / "profile/身体数据.md"
        note = "## 初始评估\n\n[建档测量](../daily-review/2026-12-31/记录.md#建档测量) 体重 71 kg\n\n## 周一晨测\n\n"
        table = path.read_text(encoding="utf-8").replace("| 日期", note + "| 日期")
        path.write_text(table + "| 2027-01-04 | 70 | 20% | — | — | [晨测](../daily-review/2027-01-04/记录.md#晨测) |\n",
                        encoding="utf-8")
        self.assertEqual(weekly.collect_body_trends(date(2027, 1, 3), local)["weight_kg"], [])
        trends = weekly.collect_body_trends(date.fromisoformat(START), local)
        self.assertEqual(trends["weight_kg"], [{"date": START, "value": 70}])
        self.assertEqual(trends["body_fat_pct"], [{"date": START, "value": 20}])
        self.assertEqual(trends["waist_cm"], [])

    def test_daily_review_links_in_profile(self):
        self.cli("init", "--start", START)
        local = self.root / "workspaces/local"
        profile = local / "profile"
        (profile / "训练总览.md").write_text(
            "| [01/04](../daily-review/2027-01-04/记录.md#训练) | 背 | 划船 | — |\n", encoding="utf-8")
        self.assertEqual(weekly.training_overview(local)[START], ["背", "划船", "—"])
        (profile / "身体数据.md").write_text(
            "| 2027-01-04 | 70 | 20% | — | 80 | [实测于 01/05](../daily-review/2027-01-05/记录.md) |\n",
            encoding="utf-8")
        self.assertEqual(weekly.collect_body_trends(date.fromisoformat(START), local)["waist_cm"], [])
        waist = weekly.collect_body_trends(date(2027, 1, 5), local)["waist_cm"]
        self.assertEqual(waist[0]["measured_on"], "2027-01-05")

    def test_targets_and_weeks(self):
        self.cli("init", "--start", "2026-12-31")
        path = self.root / "workspaces/local/settings.json"
        settings = json.loads(path.read_text(encoding="utf-8"))
        settings["nutrition"] = [{"from": START, "kcal": 2100}, {"from": "2026-12-31", "kcal": 2000}]
        path.write_text(json.dumps(settings), encoding="utf-8")
        first = json.loads(self.cli("status", "2027-01-03"))
        second = json.loads(self.cli("status", START))
        self.assertEqual(first["nutrition"]["kcal"], 2000)
        self.assertEqual(first["week_start"], "2026-12-28")
        self.assertEqual(second["nutrition"]["kcal"], 2100)
        self.assertEqual(first["week_dir"], "workspaces/local/weekly-review/week-01_2026-12-28_to_2027-01-03")
        self.assertEqual(second["week_dir"], "workspaces/local/weekly-review/week-02_2027-01-04_to_2027-01-10")

    def test_invalid_config_does_not_select_another_person(self):
        self.cli("init", "--start", START)
        f = self.root / "workspaces/local/settings.json"
        cfg = json.loads(f.read_text(encoding="utf-8"))
        for rows in ([{"from": START}, {"from": START}], [{"from": START, "kcal": "unknown"}]):
            cfg["nutrition"] = rows
            f.write_text(json.dumps(cfg), encoding="utf-8")
            self.cli("status", ok=False)
            self.assertEqual((self.root / ".bodylab-active").read_text().strip(), "local")

    def test_git_visibility(self):
        if not shutil.which("git"):
            self.skipTest("Git unavailable")
        self.cli("init")
        self.cli("pack")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        for path, ignored in [(".bodylab-active", True), ("workspaces/local/settings.json", True),
                              ("workspaces/owner/settings.json", False), ("dist/BodyLab.zip", True)]:
            check = subprocess.run(["git", "check-ignore", "-q", path], cwd=self.root)
            self.assertEqual(check.returncode, 0 if ignored else 1, path)

    def test_signed_average(self):
        for sign in ("-", "−"):
            note = weekly.food_summary(WEEK.replace("-100", sign + "100"))
            self.assertIn("2 天估算日均缺口约 100 千卡", note)
            self.assertIn("1 天蛋白质均值约 100 g", note)
            self.assertIn("2 天日均记录约 2000 千卡", note)

    def test_isolated_week(self):
        self.cli("init", "--start", START)
        local = self.root / "workspaces/local"
        (self.owner / "profile").mkdir()
        (self.owner / "profile/身体数据.md").write_text("| 2027-01-04 | 75 | 20% | 50 | 80 | — |", encoding="utf-8")
        self.cli("report", START, ok=False)
        folder = self.root / json.loads(self.cli("status", START))["week_dir"]
        folder.mkdir(parents=True)
        (folder / "复盘.md").write_text(WEEK, encoding="utf-8")
        out = folder / "总结数据.json"
        weekly.collect(date.fromisoformat(START), out, local)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["body_trends"]["weight_kg"], [])
        self.assertEqual(len(data["training_table"]), 7)
        self.assertTrue(all(day["focus"] == "未记录" for day in data["training_table"]))
        with self.assertRaises(ValueError):
            weekly.collect(date.fromisoformat(START), self.owner / "wrong.json", local)
        with self.assertRaises(ValueError):
            weekly.inside(local, local / "../owner/settings.json")
        try:
            weekly.font_file(None)
        except ValueError as err:
            self.skipTest(str(err))
        from PIL import Image
        day = local / "daily-review" / START
        day.mkdir()
        (day / "记录.md").write_text("## 饮食\n[加餐](小食.jpg)\n\n## 训练\n休息日", encoding="utf-8")
        Image.new("RGB", (16, 16)).save(day / "小食.jpg")
        self.cli("report", START)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["training_table"][0]["focus"], "休息")
        self.assertEqual(data["meal_photos"][0]["photos"][0],
                         {"label": "加餐", "path": "daily-review/2027-01-04/小食.jpg"})
        self.assertEqual(len(list(folder.glob("*.png"))), 3)
        for f in folder.glob("*.png"):
            with Image.open(f) as im:
                im.verify()

    def test_clean_pack(self):
        self.cli("init", "--goal", "DO_NOT_EXPORT")
        (self.root / "scripts/notes.md").write_text("DO_NOT_EXPORT", encoding="utf-8")
        refs = Path(".agents/skills/bodylab-onboarding/references")
        (self.root / refs / "notes.md").write_text("DO_NOT_EXPORT", encoding="utf-8")
        output = self.cli("pack").strip()
        with zipfile.ZipFile(output) as archive:
            self.assertIn("BodyLab/.agents/skills/bodylab-onboarding/SKILL.md", archive.namelist())
            handbook = refs / "理论手册.md"
            method = refs / "评估方法.md"
            expected = {f"BodyLab/{p.as_posix()}": p for p in (handbook, method)}
            self.assertCountEqual([f for f in archive.namelist() if "/references/" in f], list(expected))
            for name, source in expected.items():
                self.assertEqual(archive.read(name), (self.root / source).read_bytes())
            self.assertTrue(all("/workspaces/" not in f and ".bodylab-active" not in f for f in archive.namelist()))
            for f in archive.namelist():
                if "/tests/" not in f:
                    self.assertNotIn(b"DO_NOT_EXPORT", archive.read(f))
            archive.extractall(self.root / "share")
        self.root = self.root / "share/BodyLab"
        book = self.root / handbook
        manual = book.read_text(encoding="utf-8")
        chapters = re.findall(r"^## (.+)$", manual, re.MULTILINE)
        self.assertEqual(len(chapters), 5)
        toc = re.findall(r"^\d+\. \[(.+?)\]\(#([^)]+)\)", manual, re.MULTILINE)
        self.assertEqual(toc, [(title, title) for title in chapters])
        headings = re.findall(r"^#{2,6} (.+)$", manual, re.MULTILINE)
        for section in re.findall(r"\]\(#([^)]+)\)", manual):
            self.assertEqual(headings.count(section), 1, section)

        for doc in [self.root / "README.md", self.root / "AGENTS.md", *self.root.glob(".agents/skills/*/SKILL.md")]:
            content = doc.read_text(encoding="utf-8")
            links = re.findall(r"\]\(([^)]*references/[^)]+)\)", content)
            targets = {book}
            if doc.name == "README.md" or doc.parent.name == "bodylab-onboarding":
                targets.add(self.root / method)
            for link in links:
                # PyCharm preview can resolve the file but miss cross-file heading fragments.
                self.assertNotIn("#", link, doc)
            self.assertEqual({(doc.parent / link).resolve() for link in links}, targets, doc)
            if doc.parent.name in ("bodylab-daily-review", "bodylab-weekly-review"):
                for chapter in chapters:
                    self.assertIn(f"「{chapter}」", content, doc)
        self.assertIn("](评估方法.md)", manual)
        self.assertIn("](理论手册.md)", (self.root / method).read_text(encoding="utf-8"))
        self.assertIsNone(json.loads(self.cli("status"))["workspace"])
        self.assertEqual(json.loads(self.cli("init"))["workspace"], "workspaces/local")
