# SalahBot 🌙

A Discord bot that sends private DM reminders when the five daily prayers begin. Members run `/setup` and provide their **country**; the bot resolves the capital and timezone and calculates local prayer times.

## Features

- Private reminders by DM; no public channel announcements.
- Country-only setup with automatic capital and timezone lookup.
- Independent settings for each Discord user, including reminder timing (at prayer time or 5/10/15 minutes before).
- SQLite persistence and duplicate-reminder protection.
- Pause/resume controls, today's prayer timetable, and next-prayer lookup.
- No ads, subscriptions, tracking, or message-content access.

## Commands

| Command | Description |
| --- | --- |
| `/setup country:<country>` | Configure your country and enable reminders |
| `/prayers` | Show today's five prayer times |
| `/next` | Show the next prayer |\n| `/reminder` | Choose at prayer time or 5, 10, or 15 minutes before |
| `/status` | Show your saved settings |
| `/country country:<country>` | Change your country |
| `/pause` | Pause reminders |
| `/resume` | Resume reminders |
| `/help` | Show command help |

In `/setup` and `/country`, select a country from Discord autocomplete. Search supports common names, official names, alternate spellings, and available translations (including Arabic and French). Suggestions are shown even before typing; if the country service is temporarily unavailable, a small offline list is provided. The bot never guesses a country from a misspelling. It uses the country's capital, so timings may differ from the member's exact city, especially in large countries.

## Run locally

Requirements: Python 3.10+, a Discord application token, and outbound HTTPS access.

```bash
git clone https://github.com/Yassine-Jemi01/SalahBot.git
cd SalahBot
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `DISCORD_TOKEN` in `.env`, then run:

```bash
python bot.py
```

Create a bot in the [Discord Developer Portal](https://discord.com/developers/applications), invite it with the `bot` and `applications.commands` scopes, and allow it to send messages. Members must allow DMs from server members and run `/setup` themselves. No privileged message-content intent is required.

## Configuration

| Variable | Default | Description |
| --- | --- | --- |
| `DISCORD_TOKEN` | required | Discord bot token |
| `PRAYER_METHOD` | `3` | AlAdhan calculation method (3 = Muslim World League) |
| `CHECK_INTERVAL` | `30` | Scheduler polling interval in seconds |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `DATABASE_PATH` | `data/salahbot.sqlite3` | SQLite database path |

Prayer calculation methods vary by local authority. Set `PRAYER_METHOD` to the method you follow.

## Docker

```bash
cp .env.example .env
# Set DISCORD_TOKEN in .env
docker compose up -d --build
```

## Privacy and limitations

SalahBot stores the Discord user ID, selected country and capital, reminder state, and reminder deduplication records. It does not read message content. DMs can fail when a member blocks server DMs; this does not stop reminders for other users. The scheduler polls periodically, so delivery can be delayed by up to the polling interval plus network latency. Run one bot instance per database.

Prayer timings are provided by [AlAdhan](https://aladhan.com/); country and capital data are resolved using [REST Countries](https://restcountries.com/).

## License

SalahBot is licensed under **GNU GPL-3.0-only**. See [LICENSE](LICENSE).
