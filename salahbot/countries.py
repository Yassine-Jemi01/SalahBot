from __future__ import annotations

import time
import unicodedata

import aiohttp
import discord
from discord import app_commands

REST_COUNTRIES_URL = "https://restcountries.com/v3.1/all"
_COUNTRY_CACHE: list[dict] | None = None
_COUNTRY_CACHE_AT = 0.0
_COUNTRY_CACHE_TTL = 60 * 60 * 24


class CountryLookupError(ValueError):
    """Raised when a country cannot be resolved unambiguously."""


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).casefold()
    return "".join(char for char in value if char.isalnum())


async def _load_countries(session: aiohttp.ClientSession) -> list[dict]:
    global _COUNTRY_CACHE, _COUNTRY_CACHE_AT
    if _COUNTRY_CACHE is not None and time.monotonic() - _COUNTRY_CACHE_AT < _COUNTRY_CACHE_TTL:
        return _COUNTRY_CACHE

    try:
        async with session.get(
            REST_COUNTRIES_URL,
            params={"fields": "name,capital,cca2,altSpellings"},
        ) as response:
            response.raise_for_status()
            payload = await response.json()
    except (aiohttp.ClientError, TimeoutError) as exc:
        raise CountryLookupError(
            "The country list is temporarily unavailable. Please try again in a moment."
        ) from exc

    if not isinstance(payload, list):
        raise CountryLookupError("The country service returned an invalid country list.")

    countries = [
        item for item in payload
        if isinstance(item, dict)
        and isinstance(item.get("name"), dict)
        and item["name"].get("common")
        and item.get("capital")
    ]
    countries.sort(key=lambda item: item["name"]["common"].casefold())
    _COUNTRY_CACHE = countries
    _COUNTRY_CACHE_AT = time.monotonic()
    return countries


async def country_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    """Suggest canonical country names while the user types."""
    query = _normalize(current.strip())
    if not query:
        return []

    try:
        countries = await _load_countries(interaction.client.http_session)
    except CountryLookupError:
        return []

    matches = []
    for item in countries:
        common = item["name"]["common"]
        aliases = [common, item["name"].get("official", ""), *item.get("altSpellings", [])]
        normalized_aliases = [_normalize(alias) for alias in aliases if alias]
        if any(alias.startswith(query) for alias in normalized_aliases):
            matches.append(common)

    return [app_commands.Choice(name=name, value=name) for name in matches[:25]]


async def resolve_country(session: aiohttp.ClientSession, country: str) -> tuple[str, str]:
    """Resolve only an exact country name or known alias; never guess."""
    query = country.strip()
    normalized_query = _normalize(query)
    if not normalized_query:
        raise CountryLookupError("Please choose a country from the suggestions.")

    countries = await _load_countries(session)
    matches = []
    for item in countries:
        aliases = [
            item["name"]["common"],
            item["name"].get("official", ""),
            *item.get("altSpellings", []),
        ]
        if any(_normalize(alias) == normalized_query for alias in aliases if alias):
            matches.append(item)

    if len(matches) != 1:
        raise CountryLookupError(
            "I couldn't match that to one country. Please select a country from the autocomplete suggestions."
        )

    record = matches[0]
    capitals = record.get("capital") or []
    if not capitals:
        raise CountryLookupError(
            "This country has no capital listed, so automatic setup is not available yet."
        )
    return record["name"]["common"], capitals[0]
