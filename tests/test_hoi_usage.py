import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader

from app import config, database
from app.api import activity_recommend, hoi
from app.auth.dependencies import User


class HoiUsageTests(unittest.TestCase):
    def test_daily_limit_is_three_per_user(self):
        with tempfile.TemporaryDirectory() as tmp:
            usage_path = Path(tmp) / "hoi_usage.csv"
            database._csv_cache.clear()
            with patch.dict(config.FILES, {"hoi_usage": usage_path}, clear=True):
                user = User(name="테스트", group="7조", role="member")
                self.assertTrue(hoi._consume_usage(user)["allowed"])
                self.assertTrue(hoi._consume_usage(user)["allowed"])
                third = hoi._consume_usage(user)
                self.assertTrue(third["allowed"])
                self.assertEqual(third["remaining"], 0)
                fourth = hoi._consume_usage(user)
                self.assertFalse(fourth["allowed"])
                self.assertEqual(hoi._usage_values(user)["used"], 3)


class ActivityRecommendRestoreTests(unittest.TestCase):
    def test_missing_runtime_data_is_restored_from_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime_file = Path(tmp) / "activity_places.json"
            with patch.object(activity_recommend, "PLACES_FILE", runtime_file):
                data = activity_recommend.load_data()
            self.assertTrue(runtime_file.exists())
            self.assertEqual(len(data["activities"]), 14)
            self.assertEqual(len(data["places"]), 690)


class Group7TabVisibilityTests(unittest.TestCase):
    def test_group7_member_gets_embedded_tabs_only(self):
        template_dir = Path(__file__).resolve().parents[1] / "app" / "templates"
        env = Environment(loader=FileSystemLoader(template_dir))
        template = env.get_template("main.html")
        base_context = {
            "request": None,
            "actual_user": None,
            "can_switch_view": False,
            "admin_view_mode": "member",
            "year": 2026,
            "month": 8,
            "kakao_js_key": "",
        }
        group7 = template.render(user=User(name="김가현", group="7조", role="member"), **base_context)
        group6 = template.render(user=User(name="다른조", group="6조", role="member"), **base_context)
        self.assertNotIn('data-tab="group7-purchase"', group7)
        self.assertNotIn('data-tab="group7-afterparty"', group7)
        self.assertNotIn('data-tab="group7-purchase"', group6)
        self.assertNotIn('data-tab="group7-afterparty"', group6)
        leader = template.render(user=User(name="조장", group="7조", role="leader"), **base_context)
        self.assertIn('id="subtab-group-progress" class="sub-pane active"', leader)
        self.assertIn('<details id="tab-admin"', leader)
        self.assertNotIn('data-tab="admin"', leader)
        self.assertNotIn('data-tab="group-mt"', leader)


if __name__ == "__main__":
    unittest.main()
