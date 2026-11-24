import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from app.api import hangang as h
from app.auth.dependencies import User


class HangangTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.paths = patch.object(h, "DB_PATH", Path(self.temp.name) / "event.sqlite3")
        self.source = patch.object(h, "source_roster", return_value={"alice": {"name": "Alice", "korean_buddy": "김가나"}})
        self.paths.start()
        self.source.start()

    def tearDown(self):
        self.source.stop()
        self.paths.stop()
        self.temp.cleanup()

    def test_consent_duplicate_cancel_and_new_qr(self):
        self.assertIsNone(h.lookup("Alice")["registration"])
        with self.assertRaises(HTTPException):
            h.register(h.Registration(name="Alice", vegetarian=False, agreed=False))
        ticket = h.register(h.Registration(name="Alice", vegetarian=True, agreed=True))
        updated = h.register(h.Registration(name="Alice", vegetarian=False, agreed=True))
        self.assertEqual(ticket["token"], updated["token"])
        self.assertFalse(updated["vegetarian"])
        with self.assertRaises(HTTPException):
            h.cancel(h.Cancellation(name="Alice", confirmation_name="Bob"))
        h.cancel(h.Cancellation(name="Alice", confirmation_name="Alice"))
        with self.assertRaises(HTTPException):
            h.ticket(ticket["token"])
        new = h.register(h.Registration(name="Alice", vegetarian=True, agreed=True))
        self.assertNotEqual(ticket["token"], new["token"])

    def test_staff_permissions_and_idempotent_checkin(self):
        staff = User(name="김가나", group="7조", role="member")
        for user in (None, User(name="Alice", group="7조", role="buddy"), User(name="타조원", group="6조", role="leader")):
            with self.assertRaises(HTTPException):
                h.require_staff(user)
        self.assertEqual(h.require_staff(staff), staff)
        token = h.register(h.Registration(name="Alice", vegetarian=True, agreed=True))["token"]
        self.assertFalse(h.checkin(token, staff)["already_checked_in"])
        self.assertTrue(h.checkin(token, staff)["already_checked_in"])
        self.assertEqual(h.roster(staff)["stats"], {"submitted": 1, "vegetarian": 1, "checked_in": 1, "total_won": 15000})

    def test_unlisted_registration_and_english_name(self):
        self.assertTrue(h.lookup("New Buddy")["unlisted"])
        row = h.register(h.Registration(name="New Buddy", korean_buddy="김가나", vegetarian=False, agreed=True))
        self.assertEqual(row["korean_buddy"], "김가나")
        self.assertEqual(h.lookup("new buddy")["registration"]["token"], row["token"])
        self.assertFalse(any('가' <= c <= '힣' for c in row["korean_buddy_en"]))
        with self.assertRaises(HTTPException):
            h.register(h.Registration(name="Other", korean_buddy="unknown", vegetarian=False, agreed=True))


if __name__ == "__main__":
    unittest.main()
