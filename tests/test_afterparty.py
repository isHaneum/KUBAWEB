import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.api import afterparty
from app.auth.dependencies import User


class AfterpartyRosterTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.path_patch = patch.object(afterparty, "TICKET_DATA_PATH", root / "tickets.json")
        self.lock_patch = patch.object(afterparty, "LOCK_PATH", root / "tickets.lock")
        self.path_patch.start()
        self.lock_patch.start()
        afterparty._cache.update({"data": None, "mtime_ns": -1})

    def tearDown(self):
        self.lock_patch.stop()
        self.path_patch.stop()
        self.tempdir.cleanup()
        afterparty._cache.update({"data": None, "mtime_ns": -1})

    def test_group7_roster_sync_creates_only_named_group7_buddies(self):
        source = {
            "김가현": [
                {"name": "ROMINA BEHREND", "matched_group": "7조"},
                {"name": "", "matched_group": "7조"},
            ],
            "강태욱": [
                {"name": "KAISHIN LI", "matched_group": "7조"},
                {"name": "GROUP FIVE", "matched_group": "5조"},
            ],
        }
        with patch.object(afterparty, "load_buddy_data", return_value=source):
            first = afterparty.sync_group7_roster()
            before_tokens = set(afterparty.load_tickets(force=True)["tokens"])
            second = afterparty.sync_group7_roster()
            after_tokens = set(afterparty.load_tickets(force=True)["tokens"])

        self.assertEqual(first["source_count"], 2)
        self.assertEqual(first["created"], 2)
        self.assertEqual(second["created"], 0)
        self.assertEqual(before_tokens, after_tokens)
        entries = list(afterparty.load_tickets(force=True)["tokens"].values())
        self.assertEqual({entry["korean_buddy"] for entry in entries}, {"김가현", "강태욱"})

    def test_only_logged_in_korean_accounts_can_scan(self):
        self.assertTrue(afterparty.is_korean_scanner(User(name="조원", group="7조", role="member")))
        self.assertTrue(afterparty.is_korean_scanner(User(name="관리자", group="7조", role="admin")))
        self.assertFalse(afterparty.is_korean_scanner(User(name="다른조", group="6조", role="member")))
        self.assertFalse(afterparty.is_korean_scanner(User(name="Buddy", group="7조", role="buddy")))
        self.assertFalse(afterparty.is_korean_scanner(None))

    def test_group7_tab_exposes_camera_scanner_to_members(self):
        template = Path("app/templates/components/afterparty_group7_tab.html").read_text(encoding="utf-8")
        self.assertIn('href="/afterparty/scanner"', template)
        self.assertIn("QR 스캐너 열기", template)

    def test_member_snapshot_contains_all_group7_buddies(self):
        source = {
            "김가현": [{"name": "ROMINA", "matched_group": "7조"}],
            "강태욱": [{"name": "KAISHIN", "matched_group": "7조"}],
        }
        with patch.object(afterparty, "load_buddy_data", return_value=source):
            afterparty.sync_group7_roster()
        member = User(name="김가현", group="7조", role="member")
        snapshot = afterparty._snapshot(afterparty.load_tickets(force=True), include_tickets=True, user=member)
        self.assertEqual([entry["name"] for entry in snapshot["tickets"]], ["KAISHIN", "ROMINA"])
        self.assertEqual(snapshot["stats"]["total"], 2)

    def test_reset_preserves_roster_qr_and_audit_and_rejects_members(self):
        class Request:
            async def json(self):
                return {"confirmation": "RESET_CHECKINS"}
        token, entry = afterparty._new_entry("ROMINA", "김가현")
        entry.update(checked_in=True, checked_in_at="2026-09-17T12:00:00", checked_in_by="김가현")
        data = afterparty._default_data()
        data["tokens"][token] = entry
        data["name_index"][afterparty._index_key("ROMINA")] = token
        afterparty._write_disk(data)
        member = User(name="김가현", group="7조", role="member")
        denied = asyncio.run(afterparty.reset_checkins(Request(), member))
        self.assertEqual(denied.status_code, 403)
        self.assertTrue(afterparty.load_tickets()["tokens"][token]["checked_in"])
        leader = User(name="유한음", group="7조", role="admin")
        result = asyncio.run(afterparty.reset_checkins(Request(), leader))
        self.assertEqual(result["reset_count"], 1)
        saved = afterparty.load_tickets(force=True)
        self.assertEqual(saved["name_index"][afterparty._index_key("ROMINA")], token)
        self.assertFalse(saved["tokens"][token]["checked_in"])
        self.assertIsNone(saved["tokens"][token]["checked_in_at"])
        self.assertIsNone(saved["tokens"][token]["checked_in_by"])
        self.assertEqual(saved["audit"][-1]["previous"][0]["token"], token)

    def test_reset_requires_confirmation(self):
        class Request:
            async def json(self):
                return {}
        leader = User(name="유한음", group="7조", role="admin")
        result = asyncio.run(afterparty.reset_checkins(Request(), leader))
        self.assertEqual(result.status_code, 400)


if __name__ == "__main__":
    unittest.main()
