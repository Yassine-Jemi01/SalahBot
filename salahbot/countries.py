from __future__ import annotations

import logging
import time
import unicodedata
from typing import Any

import aiohttp
import discord
from discord import app_commands

REST_COUNTRIES_URL = "https://restcountries.com/v3.1/all"
_COUNTRY_CACHE: list[dict[str, Any]] | None = None
_COUNTRY_CACHE_AT = 0.0
_COUNTRY_CACHE_TTL = 60 * 60 * 24
_LOG = logging.getLogger(__name__)

# Used when the country service is unreachable. The full list is loaded
# and cached during startup whenever the service is available.
_FALLBACK_COUNTRIES = [
    {"name": {"common": "Algeria", "official": "People's Democratic Republic of Algeria"}, "capital": ["Algiers"], "altSpellings": ["DZ"], "translations": {"ara": {"common": "الجزائر"}, "fra": {"common": "Algérie"}}},
    {"name": {"common": "Canada", "official": "Canada"}, "capital": ["Ottawa"], "altSpellings": ["CA"], "translations": {"ara": {"common": "كندا"}, "fra": {"common": "Canada"}}},
    {"name": {"common": "Egypt", "official": "Arab Republic of Egypt"}, "capital": ["Cairo"], "altSpellings": ["EG", "Misr"], "translations": {"ara": {"common": "مصر"}, "fra": {"common": "Égypte"}}},
    {"name": {"common": "France", "official": "French Republic"}, "capital": ["Paris"], "altSpellings": ["FR"], "translations": {"ara": {"common": "فرنسا"}}},
    {"name": {"common": "Germany", "official": "Federal Republic of Germany"}, "capital": ["Berlin"], "altSpellings": ["DE", "Deutschland"], "translations": {"ara": {"common": "ألمانيا"}, "fra": {"common": "Allemagne"}}},
    {"name": {"common": "India", "official": "Republic of India"}, "capital": ["New Delhi"], "altSpellings": ["IN", "Bharat"], "translations": {"ara": {"common": "الهند"}, "fra": {"common": "Inde"}}},
    {"name": {"common": "Indonesia", "official": "Republic of Indonesia"}, "capital": ["Jakarta"], "altSpellings": ["ID"], "translations": {"ara": {"common": "إندونيسيا"}, "fra": {"common": "Indonésie"}}},
    {"name": {"common": "Italy", "official": "Italian Republic"}, "capital": ["Rome"], "altSpellings": ["IT"], "translations": {"ara": {"common": "إيطاليا"}, "fra": {"common": "Italie"}}},
    {"name": {"common": "Japan", "official": "Japan"}, "capital": ["Tokyo"], "altSpellings": ["JP"], "translations": {"ara": {"common": "اليابان"}, "fra": {"common": "Japon"}}},
    {"name": {"common": "Libya", "official": "State of Libya"}, "capital": ["Tripoli"], "altSpellings": ["LY"], "translations": {"ara": {"common": "ليبيا"}, "fra": {"common": "Libye"}}},
    {"name": {"common": "Malaysia", "official": "Malaysia"}, "capital": ["Kuala Lumpur"], "altSpellings": ["MY"], "translations": {"ara": {"common": "ماليزيا"}, "fra": {"common": "Malaisie"}}},
    {"name": {"common": "Morocco", "official": "Kingdom of Morocco"}, "capital": ["Rabat"], "altSpellings": ["MA", "Maroc"], "translations": {"ara": {"common": "المغرب"}, "fra": {"common": "Maroc"}}},
    {"name": {"common": "Netherlands", "official": "Kingdom of the Netherlands"}, "capital": ["Amsterdam"], "altSpellings": ["NL", "Holland"], "translations": {"ara": {"common": "هولندا"}, "fra": {"common": "Pays-Bas"}}},
    {"name": {"common": "Pakistan", "official": "Islamic Republic of Pakistan"}, "capital": ["Islamabad"], "altSpellings": ["PK"], "translations": {"ara": {"common": "باكستان"}, "fra": {"common": "Pakistan"}}},
    {"name": {"common": "Saudi Arabia", "official": "Kingdom of Saudi Arabia"}, "capital": ["Riyadh"], "altSpellings": ["SA", "KSA"], "translations": {"ara": {"common": "السعودية"}, "fra": {"common": "Arabie saoudite"}}},
    {"name": {"common": "Spain", "official": "Kingdom of Spain"}, "capital": ["Madrid"], "altSpellings": ["ES", "España"], "translations": {"ara": {"common": "إسبانيا"}, "fra": {"common": "Espagne"}}},
    {"name": {"common": "Tunisia", "official": "Tunisian Republic"}, "capital": ["Tunis"], "altSpellings": ["TN", "Tunisie"], "translations": {"ara": {"common": "تونس"}, "fra": {"common": "Tunisie"}}},
    {"name": {"common": "Turkey", "official": "Republic of Türkiye"}, "capital": ["Ankara"], "altSpellings": ["TR", "Türkiye"], "translations": {"ara": {"common": "تركيا"}, "fra": {"common": "Turquie"}}},
    {"name": {"common": "United Arab Emirates", "official": "United Arab Emirates"}, "capital": ["Abu Dhabi"], "altSpellings": ["AE", "UAE"], "translations": {"ara": {"common": "الإمارات"}, "fra": {"common": "Émirats arabes unis"}}},
    {"name": {"common": "United Kingdom", "official": "United Kingdom of Great Britain and Northern Ireland"}, "capital": ["London"], "altSpellings": ["GB", "UK", "Britain"], "translations": {"ara": {"common": "المملكة المتحدة"}, "fra": {"common": "Royaume-Uni"}}},
    {"name": {"common": "United States", "official": "United States of America"}, "capital": ["Washington, D.C."], "altSpellings": ["US", "USA", "America"], "translations": {"ara": {"common": "الولايات المتحدة"}, "fra": {"common": "États-Unis"}}},
]


class CountryLookupError(ValueError):
    """Raised when a country cannot be resolved unambiguously."""


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).casefold()
    return "".join(char for char in value if char.isalnum())


def _aliases(item: dict[str, Any]) -> list[str]:
    names = item.get("name") or {}
    aliases = [names.get("common", ""), names.get("official", "")]
    aliases.extend(item.get("altSpellings") or [])
    for translation in (item.get("translations") or {}).values():
        if isinstance(translation, dict):
            aliases.extend([translation.get("common", ""), translation.get("official", "")])
    return [alias for alias in aliases if isinstance(alias, str) and alias.strip()]


async def _load_countries(session: aiohttp.ClientSession) -> list[dict[str, Any]]:
    global _COUNTRY_CACHE, _COUNTRY_CACHE_AT, _COUNTRY_CACHE_TTL
    if _COUNTRY_CACHE is not None and time.monotonic() - _COUNTRY_CACHE_AT < _COUNTRY_CACHE_TTL:
        return _COUNTRY_CACHE

    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with session.get(
            REST_COUNTRIES_URL,
            params={"fields": "name,capital,cca2,altSpellings,translations"},
            timeout=timeout,
        ) as response:
            response.raise_for_status()
            payload = await response.json()
        if not isinstance(payload, list) or not payload:
            raise ValueError("Empty or invalid country response")
        countries = [
            item for item in payload
            if isinstance(item, dict)
            and isinstance(item.get("name"), dict)
            and item["name"].get("common")
            and item.get("capital")
        ]
        if not countries:
            raise ValueError("No usable countries in response")
        countries.sort(key=lambda item: item["name"]["common"].casefold())
        _COUNTRY_CACHE = countries
        _COUNTRY_CACHE_AT = time.monotonic()
        _COUNTRY_CACHE_TTL = 60 * 60 * 24
        _LOG.info("Loaded %d countries for autocomplete.", len(countries))
        return countries
    except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
        _LOG.warning("Could not load country list; using offline fallback: %s", exc)
        _COUNTRY_CACHE = _FALLBACK_COUNTRIES
        _COUNTRY_CACHE_AT = time.monotonic()
        _COUNTRY_CACHE_TTL = 60 * 5
        return _COUNTRY_CACHE


def _choice_name(common: str, matched_alias: str | None = None) -> str:
    if matched_alias and _normalize(matched_alias) != _normalize(common):
        label = f"{common} — {matched_alias}"
    else:
        label = common
    return label[:100]


async def country_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    """Return suggestions from the startup cache without waiting for network I/O."""
    countries = _COUNTRY_CACHE or _FALLBACK_COUNTRIES
    query = _normalize(current.strip())
    if not query:
        return [
            app_commands.Choice(name=item["name"]["common"][:100], value=item["name"]["common"])
            for item in countries[:25]
        ]

    ranked: list[tuple[int, str, str, str]] = []
    for item in countries:
        common = item["name"]["common"]
        aliases = _aliases(item)
        normalized = [(_normalize(alias), alias) for alias in aliases]
        scores = []
        for alias, original in normalized:
            if alias == query:
                scores.append((0, original))
            elif alias.startswith(query):
                scores.append((1, original))
            elif query in alias:
                scores.append((2, original))
        if scores:
            score, matched = min(scores, key=lambda result: result[0])
            ranked.append((score, common.casefold(), common, matched))

    ranked.sort()
    return [
        app_commands.Choice(name=_choice_name(common, matched), value=common)
        for _, _, common, matched in ranked[:25]
    ]


async def resolve_country(session: aiohttp.ClientSession, country: str) -> tuple[str, str]:
    """Resolve an exact canonical name or known translated/alternate name."""
    query = _normalize(country.strip())
    if not query:
        raise CountryLookupError("Please select a country from the suggestions.")

    countries = await _load_countries(session)
    matches = [
        item for item in countries
        if any(_normalize(alias) == query for alias in _aliases(item))
    ]

    if len(matches) != 1:
        raise CountryLookupError(
            "Country not recognized. Please choose one of the suggested countries, or type its name in English, Arabic, or French."
        )

    record = matches[0]
    capitals = record.get("capital") or []
    if not capitals:
        raise CountryLookupError("This country has no capital listed, so automatic setup is unavailable.")
    return record["name"]["common"], capitals[0]


async def country_autocomplete_callback(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    return await country_autocomplete(interaction, current)
