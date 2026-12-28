"""Run with python -m unittest discover -s tests. All data is synthetic."""
from datetime import date
import json
from pathlib import Path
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
| [01/04](../../daily/2027-01-04/复盘.md) | 1800 | 100 | 300 |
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
        self.assertFalse(list((local / "daily").iterdir()))
        self.assertEqual(json.loads(self.cli("use", "owner"))["git_scope"], "public")
        self.assertEqual(json.loads(self.cli("use", "local"))["git_scope"], "local")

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
        self.assertIn("第二周", second["week_dir"])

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
        day = local / "daily" / START
        day.mkdir()
        (day / "记录.md").write_text("## 饮食\n[加餐](小食.jpg)\n\n## 训练\n休息日", encoding="utf-8")
        Image.new("RGB", (16, 16)).save(day / "小食.jpg")
        self.cli("report", START)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["training_table"][0]["focus"], "休息")
        self.assertEqual(data["meal_photos"][0]["photos"][0]["label"], "加餐")
        self.assertEqual(len(list(folder.glob("*.png"))), 3)
        for f in folder.glob("*.png"):
            with Image.open(f) as im:
                im.verify()

    def test_clean_pack(self):
        self.cli("init", "--goal", "DO_NOT_EXPORT")
        (self.root / "scripts/notes.md").write_text("DO_NOT_EXPORT", encoding="utf-8")
        output = self.cli("pack").strip()
        with zipfile.ZipFile(output) as archive:
            self.assertIn("BodyLab/.agents/skills/bodylab-onboarding/SKILL.md", archive.namelist())
            self.assertTrue(all("/workspaces/" not in f and ".bodylab-active" not in f for f in archive.namelist()))
            for f in archive.namelist():
                if "/tests/" not in f:
                    self.assertNotIn(b"DO_NOT_EXPORT", archive.read(f))
            archive.extractall(self.root / "share")
        self.root = self.root / "share/BodyLab"
        self.assertIsNone(json.loads(self.cli("status"))["workspace"])
        self.assertEqual(json.loads(self.cli("init"))["workspace"], "workspaces/local")
