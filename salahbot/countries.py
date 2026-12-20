from __future__ import annotations

from urllib.parse import quote

import aiohttp

REST_COUNTRIES_URL = "https://restcountries.com/v3.1/name/{country}"


class CountryLookupError(ValueError):
    """Raised when a country cannot be resolved to a capital city."""


async def resolve_country(session: aiohttp.ClientSession, country: str) -> tuple[str, str]:
    """Return canonical country name and its first listed capital."""
    query = country.strip()
    if not query:
        raise CountryLookupError("Please provide a country name.")
    url = REST_COUNTRIES_URL.format(country=quote(query, safe=""))
    try:
        async with session.get(url, params={"fields": "name,capital"}) as response:
            if response.status == 404:
                raise CountryLookupError(f"I couldn't find the country **{query}**. Try its English name.")
            response.raise_for_status()
            payload = await response.json()
    except aiohttp.ClientError as exc:
        raise CountryLookupError("The country service is temporarily unavailable. Please try again later.") from exc

    if not isinstance(payload, list) or not payload:
        raise CountryLookupError(f"I couldn't find the country **{query}**.")
    record = payload[0]
    capitals = record.get("capital") or []
    if not capitals:
        raise CountryLookupError("This territory has no capital listed, so automatic setup is not available yet.")
    return record["name"]["common"], capitals[0]
