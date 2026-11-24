import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import group7_purchases as purchases
from app.auth.dependencies import User


class Group7PurchaseTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.path_patch = patch.object(purchases, "DATA_PATH", root / "purchases.json")
        self.lock_patch = patch.object(purchases, "LOCK_PATH", root / "purchases.lock")
        self.path_patch.start()
        self.lock_patch.start()
        purchases._cache.update({"data": None, "mtime_ns": -1})

    def tearDown(self):
        self.lock_patch.stop()
        self.path_patch.stop()
        self.tempdir.cleanup()
        purchases._cache.update({"data": None, "mtime_ns": -1})

    def test_sheet_seed_creates_all_group7_orders_without_overwriting_edits(self):
        first = purchases.sync_seed_orders()
        self.assertEqual(first["source_count"], 82)
        self.assertEqual(first["created"], 82)
        data = purchases.load_data(force=True)
        order = next(iter(data["orders"].values()))
        order_id = order["id"]

        def edit(payload):
            payload["orders"][order_id]["tshirt_size"] = "4XL"
            payload["orders"][order_id]["updated_by"] = "buddy:self"

        purchases._mutate(edit)
        purchases.sync_seed_orders()
        self.assertEqual(purchases.load_data(force=True)["orders"][order_id]["tshirt_size"], "4XL")

    def test_claim_token_is_scoped_and_tamper_evident(self):
        token = purchases._encode_claim("order-123")
        self.assertEqual(purchases._decode_claim(token), "order-123")
        self.assertIsNone(purchases._decode_claim(token + "x"))

    def test_buddy_can_claim_order_with_name_only(self):
        purchases.sync_seed_orders()
        order = next(iter(purchases.load_data(force=True)["orders"].values()))
        app = FastAPI()
        app.include_router(purchases.router)
        with TestClient(app) as client:
            response = client.post("/api/group7-purchases/claim", json={
                "name": order["name"],
                "korean_buddy": "전혀 다른 이름",
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["order"]["name"], order["name"])
        self.assertTrue(response.json()["edit_token"])

    def test_group7_permissions_and_member_scope(self):
        member = User(name="이채영", group="7조", role="member")
        outsider = User(name="다른조", group="6조", role="member")
        admin = User(name="유한음", group="7조", role="admin")
        self.assertTrue(purchases.is_group7_member(member))
        self.assertFalse(purchases.is_group7_member(outsider))
        self.assertTrue(purchases.is_group7_admin(admin))
        self.assertFalse(purchases.is_group7_admin(member))

        purchases.sync_seed_orders()
        scoped = purchases._orders_for_user(purchases.load_data(force=True), member)
        self.assertTrue(scoped)
        self.assertTrue(all(purchases._normalize_buddy_name(order["korean_buddy"]) == "이채영" for order in scoped))
        self.assertEqual(len(purchases._orders_for_user(purchases.load_data(force=True), admin)), 82)


if __name__ == "__main__":
    unittest.main()
