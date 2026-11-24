import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.api import halloween
from app.auth.dependencies import User


class HalloweenTicketTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.data_patch = patch.object(halloween, "DATA_PATH", root / "tickets.json")
        self.lock_patch = patch.object(halloween, "LOCK_PATH", root / "tickets.lock")
        self.data_patch.start()
        self.lock_patch.start()
        halloween._cache.update({"data": None, "mtime_ns": -1})

    def tearDown(self):
        self.lock_patch.stop()
        self.data_patch.stop()
        self.temp.cleanup()
        halloween._cache.update({"data": None, "mtime_ns": -1})

    def _rows(self, each=80):
        rows = []
        for group in halloween.ALLOWED_GROUPS:
            for index in range(each):
                rows.append({
                    "name": f"{group} Person {index + 1}",
                    "group": group,
                    "submitted_at": f"2026-10-13T11:{index // 60:02d}:{index % 60:02d}",
                })
        return rows

    def test_per_group_first_78_receive_stable_qr(self):
        first = halloween.sync_from_rows(self._rows())
        data = halloween.load_data(force=True)
        self.assertEqual(first["eligible_count"], 78 * 4)
        self.assertEqual(first["waitlist_count"], 2 * 4)
        self.assertEqual(len(data["tokens"]), 78 * 4)
        for group in halloween.ALLOWED_GROUPS:
            group_entries = [entry for entry in data["source_entries"] if entry["group"] == group]
            self.assertTrue(group_entries[77]["eligible"])
            self.assertFalse(group_entries[78]["eligible"])
        before = set(data["tokens"])
        second = halloween.sync_from_rows(self._rows())
        self.assertEqual(second["created"], 0)
        self.assertEqual(before, set(halloween.load_data(force=True)["tokens"]))

    def test_group_leaders_do_not_consume_the_78_person_capacity(self):
        rows = [
            {
                "name": "오승윤",
                "group": "Group 1",
                "submitted_at": "2026-10-13T10:00:00",
            },
            {
                "name": "조윤현",
                "group": "Group 1",
                "submitted_at": "2026-10-13T10:01:00",
            },
        ]
        rows.extend({
            "name": f"Participant {index + 1}",
            "group": "Group 1",
            "submitted_at": f"2026-10-13T11:{index // 60:02d}:{index % 60:02d}",
        } for index in range(78))

        result = halloween.sync_from_rows(rows)
        data = halloween.load_data(force=True)
        group_entries = [entry for entry in data["source_entries"] if entry["group"] == "Group 1"]

        self.assertEqual(result["eligible_count"], 80)
        self.assertEqual(result["waitlist_count"], 0)
        self.assertEqual(len(data["tokens"]), 80)
        self.assertTrue(all(entry["eligible"] for entry in group_entries))
        self.assertEqual([entry["rank"] for entry in group_entries[:2]], [None, None])
        self.assertEqual([entry["rank"] for entry in group_entries[2:]], list(range(1, 79)))
        self.assertTrue(all(entry["is_leader"] for entry in group_entries[:2]))

    def test_korean_google_form_timestamp_parsing(self):
        morning = halloween.parse_timestamp("2026. 10. 13 오전 11:02:01")
        afternoon = halloween.parse_timestamp("2026. 10. 13 오후 1:02:01")
        self.assertEqual(morning.hour, 11)
        self.assertEqual(afternoon.hour, 13)

    def test_only_korean_accounts_can_scan(self):
        self.assertTrue(halloween.is_scanner(User(name="조원", group="1조", role="member")))
        self.assertTrue(halloween.is_scanner(User(name="관리자", group="운영진", role="admin")))
        self.assertFalse(halloween.is_scanner(User(name="Buddy", group="1조", role="buddy")))
        self.assertFalse(halloween.is_scanner(None))

    def test_scanner_stops_camera_before_checkin_result(self):
        template = Path("app/templates/halloween_scanner.html").read_text(encoding="utf-8")
        self.assertIn("busy=true;stopCamera();", template)
        self.assertIn("showCandidate(match[1])", template)
        self.assertIn("confirmPending", template)
        self.assertIn("loadStatus().finally(startCamera)", template)
        self.assertIn("now-lastFrame>=250", template)
        self.assertIn("inversionAttempts:'dontInvert'", template)
        self.assertIn("45000", template)

    def test_ticket_page_shows_admission_time_and_late_fee_rules(self):
        template = Path("app/templates/halloween.html").read_text(encoding="utf-8")
        self.assertIn("공지된 입장 시간을 반드시 지켜주세요.", template)
        self.assertIn("오후 10시 이후 입장 시 입장료는 20,000원입니다.", template)
        self.assertIn("Entry after 10:00 PM costs ₩20,000.", template)

    def test_ticket_page_maps_each_group_to_its_entry_time(self):
        template = Path("app/templates/halloween.html").read_text(encoding="utf-8")
        self.assertIn("'Group 1':'9:00 PM'", template)
        self.assertIn("'Group 6':'9:00 PM'", template)
        self.assertIn("'Group 4':'9:30 PM'", template)
        self.assertIn("'Group 7':'9:30 PM'", template)
        self.assertIn("YOUR ENTRY TIME", template)
        self.assertIn("October 31, 2026", template)

    def test_ticket_view_and_confirmation_states_are_recorded(self):
        halloween.sync_from_rows(self._rows(each=1))
        data = halloween.load_data(force=True)
        token = next(iter(data["tokens"]))

        viewed = halloween.record_ticket_views([token], "test")[token]
        self.assertTrue(viewed["first_viewed_at"])
        self.assertEqual(viewed["view_count"], 1)
        self.assertIsNone(viewed["confirmed_at"])

        snapshot = halloween.snapshot(halloween.load_data(force=True))
        self.assertEqual(snapshot["stats"]["viewed"], 1)
        self.assertEqual(snapshot["stats"]["confirmed"], 0)

        confirmed = asyncio.run(halloween.confirm_ticket(token))
        self.assertTrue(confirmed["success"])
        self.assertTrue(confirmed["confirmed_at"])
        confirmed_snapshot = halloween.snapshot(halloween.load_data(force=True))
        self.assertEqual(confirmed_snapshot["stats"]["confirmed"], 1)

        repeated = asyncio.run(halloween.confirm_ticket(token))
        self.assertTrue(repeated["already_confirmed"])

    def test_ticket_page_has_explicit_confirmation_button(self):
        template = Path("app/templates/halloween.html").read_text(encoding="utf-8")
        admin = Path("app/templates/halloween_admin.html").read_text(encoding="utf-8")
        self.assertIn("I HAVE CHECKED MY TICKET", template)
        self.assertIn("confirm/", template)
        self.assertIn("티켓 조회", admin)
        self.assertIn("확인 완료", admin)

    def test_admin_dashboard_supports_public_read_only_mode(self):
        from fastapi.testclient import TestClient
        from app.main import app

        admin = Path("app/templates/halloween_admin.html").read_text(encoding="utf-8")
        main = Path("app/main.py").read_text(encoding="utf-8")
        self.assertIn("공개 현황 · 읽기 전용", admin)
        self.assertIn("const canManage={{ can_manage|tojson }}", admin)
        self.assertNotIn('RedirectResponse(url="/login?goto=halloween/admin"', main)

        halloween.sync_from_rows(self._rows(each=1))
        with TestClient(app) as client:
            page = client.get("/halloween/admin", follow_redirects=False)
            roster = client.get("/api/halloween/roster")
        self.assertEqual(page.status_code, 200)
        self.assertIn("공개 현황", page.text)
        self.assertNotIn("시트 동기화", page.text)
        self.assertEqual(roster.status_code, 200)
        self.assertEqual(roster.json()["stats"]["total"], 4)

    def test_cancellation_requires_last_name_and_immediately_promotes_same_group(self):
        rows = self._rows(each=80)
        halloween.sync_from_rows(rows)
        data = halloween.load_data(force=True)
        original_token = data["entry_index"]["group 1|group 1 person 1"]

        wrong = asyncio.run(halloween.request_cancellation(
            original_token,
            halloween.CancellationRequestPayload(last_name="Else", consent=True),
        ))
        self.assertEqual(wrong.status_code, 400)

        no_consent = asyncio.run(halloween.request_cancellation(
            original_token,
            halloween.CancellationRequestPayload(last_name="1", consent=False),
        ))
        self.assertEqual(no_consent.status_code, 400)

        cancelled = asyncio.run(halloween.request_cancellation(
            original_token,
            halloween.CancellationRequestPayload(last_name="1", consent=True),
        ))
        self.assertTrue(cancelled["success"])
        self.assertEqual(cancelled["cancellation_status"], "cancelled")
        self.assertEqual(cancelled["replacement"]["name"], "Group 1 Person 79")
        self.assertEqual(cancelled["replacement"]["group"], "Group 1")
        self.assertTrue(cancelled["replacement"]["promoted_from_waitlist"])
        request_id = cancelled["request"]["id"]

        after = halloween.load_data(force=True)
        replacement_token = after["entry_index"]["group 1|group 1 person 79"]
        self.assertNotIn(original_token, after["tokens"])
        self.assertIn(original_token, after["cancelled_tickets"])
        self.assertEqual(len([x for x in after["tokens"].values() if x["group"] == "Group 1"]), 78)
        self.assertNotIn("group 4|group 4 person 79", after["entry_index"])
        self.assertEqual(after["cancellations"][0]["status"], "cancelled")

        halloween.sync_from_rows(rows)
        resynced = halloween.load_data(force=True)
        self.assertEqual(resynced["entry_index"]["group 1|group 1 person 79"], replacement_token)
        self.assertNotIn("group 1|group 1 person 1", resynced["entry_index"])

        restored = halloween._mutate(
            lambda current: halloween._restore_cancellation(current, request_id, "Operator")
        )
        self.assertTrue(restored["success"])
        self.assertTrue(restored["replacement_revoked"])
        current = halloween.load_data(force=True)
        self.assertIn(original_token, current["tokens"])
        self.assertNotIn("group 1|group 1 person 79", current["entry_index"])
        self.assertEqual(current["cancellations"][0]["status"], "restored")

    def test_last_name_candidates_support_korean_and_mixed_names(self):
        self.assertIn("김", halloween._last_name_candidates("김여원"))
        self.assertIn("kim", halloween._last_name_candidates("김다온 (Amy Kim)"))
        self.assertIn("김", halloween._last_name_candidates("김다온 (Amy Kim)"))
        self.assertIn("garcía", halloween._last_name_candidates("Karen Alexa Ramírez García"))
        self.assertIn("hwang", halloween._last_name_candidates("Hwang Jeong U"))

    def test_manual_roster_override_survives_sheet_sync_and_issues_replacements(self):
        rows = self._rows(each=80)
        halloween.sync_from_rows(rows)
        before = halloween.load_data(force=True)
        removed_token = before["entry_index"]["group 6|group 6 person 1"]

        def install_override(data):
            group_rows = [item for item in data["source_entries"] if item["group"] == "Group 6"]
            replacement = {
                "name": "Group 6 Replacement",
                "submitted_at": "2026-10-29T16:00:00",
                "roster_order": 78,
                "promoted_from_waitlist": True,
            }
            data["manual_rosters"]["Group 6"] = {
                "updated_at": "2026-10-29T16:00:00",
                "source": "test.xlsx",
                "entries": [
                    {
                        "name": item["name"],
                        "submitted_at": item["submitted_at"],
                        "roster_order": position,
                    }
                    for position, item in enumerate(group_rows[1:78], start=1)
                ] + [replacement],
            }

        halloween._mutate(lambda data: (install_override(data), {"ok": True})[1])
        halloween.sync_from_rows(rows)
        after = halloween.load_data(force=True)
        self.assertNotIn("group 6|group 6 person 1", after["entry_index"])
        self.assertIn("group 6|group 6 replacement", after["entry_index"])
        self.assertIn(removed_token, after["cancelled_tickets"])
        self.assertEqual(after["cancelled_tickets"][removed_token]["cancellation_status"], "roster_removed")

        replacement_token = after["entry_index"]["group 6|group 6 replacement"]
        halloween.sync_from_rows(rows)
        resynced = halloween.load_data(force=True)
        self.assertEqual(resynced["entry_index"]["group 6|group 6 replacement"], replacement_token)

    def test_ticket_and_admin_pages_expose_cancellation_workflow(self):
        ticket = Path("app/templates/halloween.html").read_text(encoding="utf-8")
        admin = Path("app/templates/halloween_admin.html").read_text(encoding="utf-8")
        self.assertIn("REQUEST CANCELLATION", ticket)
        self.assertIn("family / last name", ticket)
        self.assertIn("cancels your QR immediately", ticket)
        self.assertIn("cancel-request/", ticket)
        self.assertIn("Cancellation History", admin)
        self.assertIn("원래 티켓 복구", admin)


if __name__ == "__main__":
    unittest.main()
