from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp
import discord
from discord.ext import tasks

from .database import Database
from .prayer_times import DISPLAY_NAMES, PRAYERS, PrayerDay, fetch_current_prayer_day

log = logging.getLogger(__name__)


class PrayerScheduler:
    def __init__(self, bot: discord.Client, database: Database, session: aiohttp.ClientSession, method: int):
        self.bot = bot
        self.database = database
        self.session = session
        self.method = method
        self._cache: dict[tuple[str, str, str], tuple[object, PrayerDay]] = {}

    async def start(self, interval: int) -> None:
        self._loop.change_interval(seconds=interval)
        if not self._loop.is_running():
            self._loop.start()

    async def stop(self) -> None:
        if self._loop.is_running():
            self._loop.cancel()

    @tasks.loop(seconds=30)
    async def _loop(self) -> None:
        users = self.database.list_enabled_users()
        for user in users:
            try:
                await self._check_user(user)
            except Exception:
                log.exception("Failed to check reminders for user %s", user["user_id"])

    @_loop.before_loop
    async def _before_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def _get_day(self, country: str, capital: str) -> PrayerDay:
        cache_key = (country, capital, "current")
        cached = self._cache.get(cache_key)
        if cached:
            cached_for_date, cached_day = cached
            if cached_for_date == cached_day.local_now().date():
                return cached_day
        day = await fetch_current_prayer_day(self.session, country, capital, self.method)
        self._cache[cache_key] = (day.local_now().date(), day)
        return day

    async def _check_user(self, user_row) -> None:
        user_id = int(user_row["user_id"])
        day = await self._get_day(user_row["country"], user_row["capital"])
        now = day.local_now()
        for prayer in PRAYERS:
            prayer_time = day.prayer_datetime(prayer, now.date())
            reminder_time = prayer_time - timedelta(minutes=int(user_row["reminder_offset"]))
            if reminder_time <= now < reminder_time + timedelta(minutes=5):
                try:
                    user = self.bot.get_user(user_id) or await self.bot.fetch_user(user_id)
                    await user.send(
                        f"حان وقت صلاة {DISPLAY_NAMES[prayer]}.\n\n"
                        "توقف قليلاً واستعد للصلاة. تقبّل الله منك."
                    )
                    self.database.mark_reminder_sent(user_id, now.date(), prayer)
                except (discord.Forbidden, discord.NotFound):
                    self.database.mark_reminder_sent(user_id, now.date(), prayer)
                    log.info("Could not DM user %s; their DMs may be closed.", user_id)
                except discord.HTTPException:
                    log.warning("Discord rejected a reminder DM for user %s; will retry.", user_id)
