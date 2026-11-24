import asyncio
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from app.api import group_mt as mt
from app.auth.dependencies import User


class GroupMTTests(unittest.TestCase):
    def results(self, user, group=None):
        surveys = [{"id": g, "group": g, "title": g, "questions": [{"text": g + " question", "max_rank": 3, "responses": [{"ranked": [g + " member"]}]}]} for g in ("6조", "7조")]
        with patch.object(mt, "get_current_user", return_value=user), patch.object(mt, "_load_surveys", return_value={"surveys": surveys}):
            return asyncio.run(mt.group_mt_survey_results(None, group))

    def test_each_leader_and_deputy_imports_only_own_group(self):
        for group in ("6조", "7조"):
            for role, position in (("leader", ""), ("member", "기획부장")):
                user = User(name="Operator", group=group, role=role, position=position)
                result = self.results(user)
                self.assertEqual(result["group"], group)
                self.assertEqual(result["questions"][0]["o"], [group + " member"])
                with self.assertRaises(HTTPException) as error:
                    self.results(user, "7조" if group == "6조" else "6조")
                self.assertEqual(error.exception.status_code, 403)

    def test_member_blocked_and_owner_can_choose_group(self):
        self.assertEqual(self.results(User(name="Member", group="6조", role="member")).status_code, 403)
        self.assertEqual(self.results(User(name="유한음", group="7조", role="admin"), "6조")["group"], "6조")


if __name__ == "__main__":
    unittest.main()
