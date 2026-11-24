import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.api import fortune
from app.auth.dependencies import User


class FortunePreferenceTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.file_patch = patch.object(fortune, "PREFERENCE_FILE", root / "preferences.json")
        self.lock_patch = patch.object(fortune, "PREFERENCE_LOCK_FILE", root / "preferences.lock")
        self.file_patch.start()
        self.lock_patch.start()

    def tearDown(self):
        self.lock_patch.stop()
        self.file_patch.stop()
        self.tempdir.cleanup()

    def test_sign_is_saved_per_account(self):
        buddy = User(name="Buddy One", group="7조", role="buddy")
        other_group = User(name="Buddy One", group="5조", role="buddy")

        fortune.save_sign(buddy, "leo")

        self.assertEqual(fortune.get_saved_sign(buddy), "leo")
        self.assertIsNone(fortune.get_saved_sign(other_group))

    def test_sign_can_be_changed(self):
        buddy = User(name="Buddy Two", group="7조", role="buddy")
        fortune.save_sign(buddy, "aries")
        fortune.save_sign(buddy, "pisces")
        self.assertEqual(fortune.get_saved_sign(buddy), "pisces")

    def test_invalid_sign_is_rejected(self):
        buddy = User(name="Buddy Three", group="7조", role="buddy")
        with self.assertRaises(ValueError):
            fortune.save_sign(buddy, "not-a-sign")

    def test_fortune_ui_uses_account_preference(self):
        template = Path("app/templates/components/fortune.html").read_text(encoding="utf-8")
        self.assertIn("What is your zodiac sign?", template)
        self.assertIn("/api/fortune/preference", template)
        self.assertIn("Change zodiac sign", template)


if __name__ == "__main__":
    unittest.main()
