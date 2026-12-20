from __future__ import annotations

import logging

import aiohttp
import discord
from discord.ext import commands

from .commands import setup_commands
from .config import load_settings
from .countries import _load_countries
from .database import Database
from .scheduler import PrayerScheduler


class SalahBot(commands.Bot):
    def __init__(self, settings):
        intents = discord.Intents.none()
        intents.guilds = True
        super().__init__(command_prefix="!", intents=intents)
        self.settings = settings
        self.database = Database(settings.database_path)
        self.http_session: aiohttp.ClientSession | None = None
        self.prayer_scheduler: PrayerScheduler | None = None

    async def setup_hook(self) -> None:
        timeout = aiohttp.ClientTimeout(total=15)
        self.http_session = aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": "SalahBot/0.1.0"})

        # Warm the country cache before Discord receives autocomplete requests.
        # The autocomplete callback then responds from memory instead of waiting
        # for an external HTTP request inside Discord's short interaction window.
        await _load_countries(self.http_session)

        await setup_commands(self, self.database, self.http_session, self.settings.prayer_method)
        self.prayer_scheduler = PrayerScheduler(self, self.database, self.http_session, self.settings.prayer_method)
        await self.prayer_scheduler.start(self.settings.check_interval)
        synced = await self.tree.sync()
        logging.getLogger(__name__).info("Synced %d application commands", len(synced))

    async def close(self) -> None:
        if self.prayer_scheduler:
            await self.prayer_scheduler.stop()
        if self.http_session:
            await self.http_session.close()
        self.database.close()
        await super().close()

    async def on_ready(self) -> None:
        logging.getLogger(__name__).info("Logged in as %s (%s)", self.user, self.user.id if self.user else "unknown")


def main() -> None:
    settings = load_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    bot = SalahBot(settings)
    bot.run(settings.discord_token, log_handler=None)
