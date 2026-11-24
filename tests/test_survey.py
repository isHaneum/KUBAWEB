import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import survey
from app.auth.utils import create_access_token


class SurveyTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.file_patch = patch.object(survey, "SURVEY_FILE", root / "surveys.json")
        self.lock_patch = patch.object(survey, "SURVEY_LOCK_FILE", root / "surveys.lock")
        self.users_patch = patch.object(
            survey,
            "load_csv",
            return_value=pd.DataFrame(
                [
                    {"이름": "유한음", "조": "7조", "역할": "admin"},
                    {"이름": "조원A", "조": "7조", "역할": "member"},
                    {"이름": "조원B", "조": "7조", "역할": "member"},
                    {"이름": "박상훈", "조": "7조", "역할": "leader"},
                    {"이름": "Buddy A", "조": "7조", "역할": "buddy"},
                    {"이름": "육조원", "조": "6조", "역할": "member"},
                    {"이름": "육조장", "조": "6조", "역할": "leader"},
                    {"이름": "외부인", "조": "5조", "역할": "member"},
                ]
            ),
        )
        self.file_patch.start()
        self.lock_patch.start()
        self.users_patch.start()
        app = FastAPI()
        app.include_router(survey.router)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.users_patch.stop()
        self.lock_patch.stop()
        self.file_patch.stop()
        self.tempdir.cleanup()

    def login(self, name, group, role):
        token = create_access_token({"name": name, "group": group, "role": role})
        self.client.cookies.set("access_token", token)

    def test_only_group7_korean_members_can_access(self):
        self.login("외부인", "5조", "member")
        self.assertEqual(self.client.get("/api/survey/list").status_code, 403)

        self.login("Buddy A", "7조", "buddy")
        self.assertEqual(self.client.get("/api/survey/list").status_code, 403)

        self.login("조원A", "7조", "member")
        self.assertEqual(self.client.get("/api/survey/list?group=6조").status_code, 403)
        members = self.client.get("/api/survey/members")
        self.assertEqual(members.status_code, 200)
        self.assertEqual(members.json()["members"], ["조원A", "조원B"])

        self.login("육조원", "6조", "member")
        group6 = self.client.get("/api/survey/members")
        self.assertEqual(group6.status_code, 200)
        self.assertEqual(group6.json()["group"], "6조")
        self.assertEqual(group6.json()["members"], ["육조원", "육조장"])

    def test_owner_can_manage_group6_without_exposing_it_to_other_groups(self):
        self.login("유한음", "7조", "admin")
        created = self.client.post(
            "/api/survey/create?group=6조",
            json={"title": "6조 전용", "questions": [{"text": "6조 질문", "max_rank": 1}]},
        )
        self.assertEqual(created.status_code, 200)
        survey_id = created.json()["id"]

        self.login("조원A", "7조", "member")
        self.assertEqual(self.client.get("/api/survey/list").json()["surveys"], [])
        self.assertEqual(self.client.get("/api/survey/list?group=6조").status_code, 403)

        self.login("육조원", "6조", "member")
        self.assertEqual(self.client.get("/api/survey/list").json()["surveys"], [])

        self.login("유한음", "7조", "admin")
        self.assertEqual(self.client.post(f"/api/survey/open/{survey_id}?group=6조").status_code, 200)

        self.login("육조원", "6조", "member")
        visible = self.client.get("/api/survey/list").json()["surveys"]
        self.assertEqual([item["title"] for item in visible], ["6조 전용"])

        self.login("육조장", "6조", "leader")
        self.assertEqual(self.client.get(f"/api/survey/status/{survey_id}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/survey/votes/{survey_id}").status_code, 403)

    def test_manager_creates_and_edits_while_member_answers(self):
        self.login("유한음", "7조", "admin")
        created = self.client.post(
            "/api/survey/create",
            json={"title": "새 앙케이트", "questions": [{"text": "첫 질문", "max_rank": 1}]},
        )
        self.assertEqual(created.status_code, 200)
        survey_id = created.json()["id"]

        self.login("조원A", "7조", "member")
        self.assertEqual(self.client.get("/api/survey/list").json()["surveys"], [])
        self.assertEqual(self.client.get(f"/api/survey/detail/{survey_id}").status_code, 404)
        self.assertEqual(
            self.client.post(
                f"/api/survey/answer/{survey_id}",
                json={"question_index": 0, "ranked_names": ["조원B"]},
            ).status_code,
            403,
        )
        forbidden = self.client.post(
            "/api/survey/create",
            json={"title": "권한 없음", "questions": [{"text": "질문", "max_rank": 1}]},
        )
        self.assertEqual(forbidden.status_code, 403)

        self.login("박상훈", "7조", "leader")
        self.assertEqual(self.client.post(f"/api/survey/open/{survey_id}").status_code, 403)
        self.assertEqual(self.client.get(f"/api/survey/votes/{survey_id}").status_code, 403)

        self.login("유한음", "7조", "admin")
        self.assertEqual(self.client.post(f"/api/survey/open/{survey_id}").status_code, 200)

        self.login("조원A", "7조", "member")
        answered = self.client.post(
            f"/api/survey/answer/{survey_id}",
            json={"question_index": 0, "ranked_names": ["조원B"]},
        )
        self.assertEqual(answered.status_code, 200)
        excluded_target = self.client.post(
            f"/api/survey/answer/{survey_id}",
            json={"question_index": 0, "ranked_names": ["유한음"]},
        )
        self.assertEqual(excluded_target.status_code, 400)

        self.login("유한음", "7조", "admin")
        edited = self.client.put(
            f"/api/survey/edit/{survey_id}",
            json={
                "title": "수정된 앙케이트",
                "questions": [
                    {"text": "첫 질문", "max_rank": 1},
                    {"text": "새 질문", "max_rank": 2},
                ],
            },
        )
        self.assertEqual(edited.status_code, 200)

        self.login("유한음", "7조", "admin")
        detail = self.client.get(f"/api/survey/detail/{survey_id}").json()
        self.assertEqual(detail["title"], "수정된 앙케이트")
        self.assertFalse(detail["is_open"])
        self.assertEqual(detail["questions"][0]["response_count"], 1)
        self.assertIsNone(detail["questions"][1]["my_response"])

    def test_repository_starts_without_historical_responses(self):
        self.login("유한음", "7조", "admin")
        response = self.client.get("/api/survey/list")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["surveys"], [])

    def test_ui_saves_immediately_without_a_separate_save_button(self):
        html = (Path(__file__).parents[1] / "app" / "templates" / "components" / "survey.html").read_text(encoding="utf-8")
        self.assertIn("_saveQueue = _saveQueue", html)
        self.assertNotIn("setTimeout(function() {\n        _autoSaveTimer", html)
        self.assertIn("선택하면 바로 저장됩니다", html)
        self.assertIn('<button type="button" class="\' + cls + \'" onclick="surveyToggleMember', html)

    def test_survey_writes_do_not_trigger_global_page_reload(self):
        main_source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
        app_source = (Path(__file__).parents[1] / "app" / "static" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn('path.name == "surveys.json"', main_source)
        self.assertIn('"survey_backups" in path.parts', main_source)
        for pane in ("survey", "group", "admin", "activities", "buddy", "profile"):
            self.assertIn(f"'#tab-{pane}.active'", app_source)
        # 다른 사람의 변경은 사용자가 조작을 멈췄을 때만 새로고침으로 반영한다.
        self.assertIn("RELOAD_IDLE_MS", app_source)
        self.assertIn("if (isUserEditing()) return;", app_source)


if __name__ == "__main__":
    unittest.main()
