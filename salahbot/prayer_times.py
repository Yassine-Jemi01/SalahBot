from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiohttp

ALADHAN_URL = "https://api.aladhan.com/v1/timingsByCity/{day}"
PRAYERS = ("Fajr", "Dhuhr", "Asr", "Maghrib", "Isha")
DISPLAY_NAMES = {
    "Fajr": "الفجر",
    "Dhuhr": "الظهر",
    "Asr": "العصر",
    "Maghrib": "المغرب",
    "Isha": "العشاء",
}


@dataclass(frozen=True)
class PrayerDay:
    country: str
    city: str
    timezone: str
    timings: dict[str, str]

    def local_now(self) -> datetime:
        return datetime.now(ZoneInfo(self.timezone))

    def prayer_datetime(self, prayer: str, day: date) -> datetime:
        hour, minute = map(int, self.timings[prayer].split(":")[:2])
        return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(self.timezone))


class PrayerTimesError(RuntimeError):
    pass


def _clean_time(value: str) -> str:
    return value.strip().split()[0][:5]


async def fetch_prayer_day(
    session: aiohttp.ClientSession,
    country: str,
    city: str,
    day: date,
    method: int = 3,
) -> PrayerDay:
    url = ALADHAN_URL.format(day=day.strftime("%d-%m-%Y"))
    try:
        async with session.get(url, params={"city": city, "country": country, "method": method}) as response:
            response.raise_for_status()
            payload = await response.json()
    except (aiohttp.ClientError, TimeoutError) as exc:
        raise PrayerTimesError("Prayer times are temporarily unavailable. Please try again later.") from exc

    if payload.get("code") != 200 or not isinstance(payload.get("data"), dict):
        raise PrayerTimesError("The prayer-time service returned an unexpected response.")
    data = payload["data"]
    raw = data.get("timings", {})
    meta = data.get("meta", {})
    timezone_name = meta.get("timezone")
    if not timezone_name or any(name not in raw for name in PRAYERS):
        raise PrayerTimesError("The service did not return complete prayer times for this location.")
    try:
        ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise PrayerTimesError("The service returned an unsupported timezone.") from exc
    return PrayerDay(country, city, timezone_name, {name: _clean_time(raw[name]) for name in PRAYERS})


async def fetch_current_prayer_day(
    session: aiohttp.ClientSession, country: str, city: str, method: int = 3
) -> PrayerDay:
    """Fetch today's timings according to the capital's local calendar date."""
    utc_today = datetime.now(timezone.utc).date()
    day = await fetch_prayer_day(session, country, city, utc_today, method)
    local_today = day.local_now().date()
    if local_today != utc_today:
        day = await fetch_prayer_day(session, country, city, local_today, method)
    return day
