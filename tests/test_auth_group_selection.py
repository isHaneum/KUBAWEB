import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from starlette.requests import Request

from app.auth import routes


class BuddyGroupSelectionTests(unittest.TestCase):
    @staticmethod
    def empty_users():
        return pd.DataFrame(columns=[
            "이름", "buddy_id", "조", "역할", "직책", "대학교", "국적",
            "비밀번호해시", "솔트", "생성일",
        ])

    def test_registration_rejects_missing_group_before_write(self):
        with patch.object(routes, "update_csv") as update_csv:
            missing = asyncio.run(routes.register_unified(
                account_type="buddy", name="ALEX KIM", login_id="alexkim",
                password="Password1", group="", join_code="",
            ))
        self.assertEqual(missing.status_code, 400)
        update_csv.assert_not_called()

    def test_arbitrary_name_registration_creates_auto_login_cookie(self):
        written = {}

        def fake_update_csv(_name, updater):
            written["users"] = updater(self.empty_users())

        with (
            patch.object(routes, "update_csv", side_effect=fake_update_csv),
            patch.object(routes, "hash_password", return_value=("hash", "salt")),
            patch.object(routes, "create_access_token", return_value="signed-token"),
        ):
            response = asyncio.run(routes.register_unified(
                account_type="buddy", name="ANY DISPLAY NAME", login_id="alexkim",
                password="Password1", group="3조", join_code="",
            ))

        self.assertEqual(response.status_code, 200)
        self.assertIn('access_token="Bearer signed-token"', response.headers["set-cookie"])
        self.assertEqual(written["users"].iloc[0]["조"], "3조")
        self.assertEqual(written["users"].iloc[0]["이름"], "ANY DISPLAY NAME")

    def test_duplicate_id_and_same_group_name_are_rejected(self):
        existing = self.empty_users()
        existing.loc[0] = [
            "ALEX KIM", "alexkim", "3조", "buddy", "", "", "",
            "hash", "salt", "2026-08-26",
        ]

        def fake_update_csv(_name, updater):
            updater(existing.copy())

        with (
            patch.object(routes, "update_csv", side_effect=fake_update_csv),
            patch.object(routes, "hash_password", return_value=("hash", "salt")),
        ):
            duplicate_id = asyncio.run(routes.register_unified(
                account_type="buddy", name="DIFFERENT NAME", login_id="alexkim",
                password="Password1", group="4조", join_code="",
            ))
            duplicate_name = asyncio.run(routes.register_unified(
                account_type="buddy", name="alex kim", login_id="another_id",
                password="Password1", group="3조", join_code="",
            ))

        self.assertEqual(duplicate_id.status_code, 409)
        self.assertEqual(duplicate_name.status_code, 409)
        self.assertIn("아이디", json.loads(duplicate_id.body)["message"])
        self.assertIn("이름", json.loads(duplicate_name.body)["message"])

    def test_login_rejects_request_without_group(self):
        request = Request({"type": "http", "method": "POST", "path": "/auth/login", "headers": []})
        response = asyncio.run(routes.login(request, name="alexkim", group="", password="Password1"))
        self.assertEqual(response.status_code, 303)
        self.assertIn("error=group", response.headers["location"])

    def test_ui_has_no_preselected_group_and_defaults_to_english(self):
        template = Path("app/templates/login_unified.html").read_text(encoding="utf-8")
        self.assertIn("||'en'", template)
        self.assertNotIn("i===0?'checked'", template)
        self.assertIn("Please select your group before logging in.", template)
        self.assertIn("select your group (1–7)", template)
        self.assertNotIn("exactly as listed", template)
        self.assertNotIn("detected automatically", template)


if __name__ == "__main__":
    unittest.main()
