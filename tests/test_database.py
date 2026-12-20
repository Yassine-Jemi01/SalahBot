import tempfile
import unittest
from datetime import date
from pathlib import Path

from salahbot.database import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "test.sqlite3")

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_setup_and_pause_resume(self):
        self.db.set_user(123, "Tunisia", "Tunis")
        self.assertEqual(self.db.get_user(123)["country"], "Tunisia")
        self.assertTrue(self.db.set_enabled(123, False))
        self.assertEqual(self.db.get_user(123)["enabled"], 0)
        self.assertTrue(self.db.set_enabled(123, True))
        self.assertEqual(self.db.get_user(123)["enabled"], 1)
        self.assertEqual(self.db.get_user(123)["reminder_offset"], 0)
        self.assertTrue(self.db.set_reminder_offset(123, 10))
        self.assertEqual(self.db.get_user(123)["reminder_offset"], 10)
        with self.assertRaises(ValueError):
            self.db.set_reminder_offset(123, 7)

    def test_reminder_deduplication(self):
        self.db.set_user(123, "Tunisia", "Tunis")
        today = date(2026, 12, 20)
        self.assertTrue(self.db.mark_reminder_sent(123, today, "Fajr"))
        self.assertFalse(self.db.mark_reminder_sent(123, today, "Fajr"))
        self.assertTrue(self.db.mark_reminder_sent(123, today, "Dhuhr"))


if __name__ == "__main__":
    unittest.main()
