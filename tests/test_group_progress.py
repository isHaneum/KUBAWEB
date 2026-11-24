import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from app.api import admin
from app.auth.dependencies import User, get_current_user
from app.main import app


class GroupProgressTests(unittest.TestCase):
    def test_group_scope_and_single_cell_updates(self):
        users = pd.DataFrame([
            {"이름": "한조원", "조": "7조", "역할": "member"},
            {"이름": "다른조원", "조": "6조", "역할": "member"},
            {"이름": "버디", "조": "7조", "역할": "buddy"},
        ])
        attendance = pd.DataFrame([{
            "이름": "한조원", "조": "7조", "일정명": "주말조모임1", "상태": "출석",
        }])

        def update_csv(key, updater):
            nonlocal attendance
            self.assertEqual(key, "attendance")
            attendance = updater(attendance)

        viewer = User(name="조장", group="7조", role="leader")
        url = "/api/admin/group-progress"
        with tempfile.TemporaryDirectory() as directory:
            missions = Path(directory) / "mission_data.json"
            langex = Path(directory) / "langex_data.json"
            missions.write_text(json.dumps({"9": {"다른조원": "참여"}}), encoding="utf-8")
            app.dependency_overrides[get_current_user] = lambda: viewer
            self.addCleanup(app.dependency_overrides.pop, get_current_user, None)
            client = TestClient(app)
            with (
                patch.object(admin, "MISSION_FILE", missions),
                patch.object(admin, "LANGEX_FILE", langex),
                patch.object(admin, "load_csv", side_effect=lambda key: users if key == "users" else attendance),
                patch.object(admin, "update_csv", side_effect=update_csv),
                patch.object(admin, "_write_admin_log"),
                patch.object(admin, "_revert_activity_for_attendance"),
            ):
                rows = client.get(url).json()["members"]
                self.assertEqual([row["name"] for row in rows], ["한조원"])
                self.assertEqual(rows[0]["weekends"]["주말 조모임 1"], "출석")
                mission = {"kind": "mission", "month": 9, "value": "불참"}
                self.assertEqual(client.patch(url, json={**mission, "name": "다른조원", "group": "6조"}).status_code, 403)
                own = {"name": "한조원", "group": "7조"}
                self.assertTrue(client.patch(url, json={**own, **mission}).json()["success"])
                self.assertEqual(json.loads(missions.read_text(encoding="utf-8"))["9"], {"다른조원": "참여", "한조원": "불참"})
                self.assertTrue(client.patch(url, json={**own, "kind": "langex", "value": 2}).json()["success"])
                weekend = {**own, "kind": "weekend", "event": "주말 조모임 1"}
                self.assertTrue(client.patch(url, json={**weekend, "value": "공결"}).json()["success"])
                self.assertEqual(len(attendance), 1)
                self.assertTrue(client.patch(url, json={**weekend, "value": ""}).json()["success"])
                self.assertTrue(attendance.empty)
                self.assertEqual(client.get(url).json()["members"][0]["langex"], 2)
                viewer = User(name="관리자", group="7조", role="admin")
                self.assertEqual(len(client.get(url).json()["members"]), 2)
                viewer = User(name="조원", group="7조", role="member")
                self.assertEqual(client.get(url).status_code, 403)

    def test_retired_event_routes_are_unavailable(self):
        client = TestClient(app)
        routes = (
            "/afterparty", "/afterparty/scanner", "/api/afterparty/roster",
            "/group-mt", "/api/group-mt/survey-results",
            "/halloween", "/halloween/scanner", "/halloween/admin", "/api/halloween/lookup",
            "/hangang", "/hangang/manage",
        )
        for route in routes:
            self.assertEqual(client.get(route).status_code, 404, route)
