# SalahBot

A quiet Discord bot that sends private reminders for the five daily prayers. Each member configures their own location and reminder timing through one setup command.

## Features

- Private prayer reminders by DM; no public channel announcements.
- One-step setup: choose a country and reminder timing in `/setup`.
- Search country names in English, Arabic, French, and available alternate translations.
- Automatic capital and timezone lookup.
- Reminder timing at prayer time or 5, 10, or 15 minutes beforehand.
- Independent settings for each Discord user.
- SQLite persistence and duplicate-reminder protection.
- Pause and resume controls, today's prayer timetable, and next-prayer lookup.
- No ads, subscriptions, tracking, or message-content access.
- Plain, emoji-free messages and embeds.

## Commands

| Command | Description |
| --- | --- |
| `/setup country:<country> reminder:<timing>` | Configure or update your country and reminder timing |
| `/prayers` | Show today's five prayer times |
| `/next` | Show the next prayer |
| `/status` | Show your saved settings |
| `/pause` | Pause private reminders |
| `/resume` | Resume private reminders |
| `/help` | Show command help |

The reminder option in `/setup` is optional. If omitted, reminders are sent at prayer time. Run `/setup` again whenever you want to change your country or reminder timing.

Country search supports common names, official names, alternate spellings, and available translations, including Arabic and French. Suggestions appear as you type. If the country service is temporarily unavailable, a small offline list is used. The bot does not guess a country from a misspelling.

The bot currently uses each country's listed capital as its location. Prayer times may therefore differ from the member's exact city, especially in large countries.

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
| `DISCORD_TOKEN` | required | Discord application bot token |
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

SalahBot stores the Discord user ID, selected country and capital, reminder timing, reminder state, and reminder deduplication records. It does not read message content. DMs can fail when a member blocks server DMs; this does not stop reminders for other users. The scheduler polls periodically, so delivery can be delayed by up to the polling interval plus network latency. Run one bot instance per database.

Prayer timings are provided by [AlAdhan](https://aladhan.com/); country and capital data are resolved using [REST Countries](https://restcountries.com/).

## License

SalahBot is licensed under **GNU GPL-3.0-only**. See [LICENSE](LICENSE).
