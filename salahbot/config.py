from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    discord_token: str
    database_path: Path
    prayer_method: int
    check_interval: int
    log_level: str


def load_settings() -> Settings:
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError("DISCORD_TOKEN is missing. Copy .env.example to .env and add your bot token.")
    return Settings(
        discord_token=token,
        database_path=Path(os.getenv("DATABASE_PATH", str(ROOT / "data" / "salahbot.sqlite3"))),
        prayer_method=int(os.getenv("PRAYER_METHOD", "3")),
        check_interval=max(15, int(os.getenv("CHECK_INTERVAL", "30"))),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
