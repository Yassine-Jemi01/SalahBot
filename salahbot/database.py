from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self._initialize()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                country TEXT NOT NULL,
                capital TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS sent_reminders (
                user_id INTEGER NOT NULL,
                local_date TEXT NOT NULL,
                prayer TEXT NOT NULL,
                sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, local_date, prayer),
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
            """
        )
        columns = {row["name"] for row in self.connection.execute("PRAGMA table_info(users)")}
        if "reminder_offset" not in columns:
            self.connection.execute(
                "ALTER TABLE users ADD COLUMN reminder_offset INTEGER NOT NULL DEFAULT 0 "
                "CHECK(reminder_offset IN (0, 5, 10, 15))"
            )
        self.connection.commit()

    def set_reminder_offset(self, user_id: int, minutes: int) -> bool:
        if minutes not in (0, 5, 10, 15):
            raise ValueError("Reminder offset must be 0, 5, 10, or 15 minutes.")
        cursor = self.connection.execute(
            "UPDATE users SET reminder_offset=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?",
            (minutes, user_id),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    def set_user(self, user_id: int, country: str, capital: str) -> None:
        self.connection.execute(
            """INSERT INTO users(user_id, country, capital, enabled) VALUES (?, ?, ?, 1)
               ON CONFLICT(user_id) DO UPDATE SET country=excluded.country, capital=excluded.capital,
               enabled=1, updated_at=CURRENT_TIMESTAMP""",
            (user_id, country, capital),
        )
        self.connection.commit()

    def get_user(self, user_id: int):
        return self.connection.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

    def list_enabled_users(self):
        return self.connection.execute("SELECT * FROM users WHERE enabled=1").fetchall()

    def set_enabled(self, user_id: int, enabled: bool) -> bool:
        cursor = self.connection.execute(
            "UPDATE users SET enabled=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?",
            (int(enabled), user_id),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    def mark_reminder_sent(self, user_id: int, local_date: date, prayer: str) -> bool:
        cursor = self.connection.execute(
            "INSERT OR IGNORE INTO sent_reminders(user_id, local_date, prayer) VALUES (?, ?, ?)",
            (user_id, local_date.isoformat(), prayer),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def close(self) -> None:
        self.connection.close()
