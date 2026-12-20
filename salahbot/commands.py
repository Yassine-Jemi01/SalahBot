from __future__ import annotations

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from .countries import CountryLookupError, country_autocomplete_callback, resolve_country
from .database import Database
from .prayer_times import DISPLAY_NAMES, PRAYERS, PrayerTimesError, fetch_current_prayer_day


class SalahCommands(commands.Cog):
    def __init__(self, bot: commands.Bot, database: Database, session: aiohttp.ClientSession, method: int):
        self.bot = bot
        self.database = database
        self.session = session
        self.method = method

    async def _send_error(self, interaction: discord.Interaction, message: str) -> None:
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="setup", description="Configure your private prayer reminders")
    @app_commands.describe(
        country="Search for and select your country",
        reminder="Choose when you want to be reminded",
    )
    @app_commands.autocomplete(country=country_autocomplete_callback)
    @app_commands.choices(reminder=[
        app_commands.Choice(name="At prayer time", value=0),
        app_commands.Choice(name="5 minutes before", value=5),
        app_commands.Choice(name="10 minutes before", value=10),
        app_commands.Choice(name="15 minutes before", value=15),
    ])
    async def setup(
        self,
        interaction: discord.Interaction,
        country: str,
        reminder: app_commands.Choice[int] | None = None,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        reminder_minutes = reminder.value if reminder is not None else 0
        try:
            canonical, capital = await resolve_country(self.session, country)
            day = await fetch_current_prayer_day(self.session, canonical, capital, self.method)
        except (CountryLookupError, PrayerTimesError) as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return

        self.database.set_user(interaction.user.id, canonical, capital)
        self.database.set_reminder_offset(interaction.user.id, reminder_minutes)

        timing = "at prayer time" if reminder_minutes == 0 else f"{reminder_minutes} minutes before prayer time"
        embed = discord.Embed(
            title="SalahBot is ready",
            description="Your private prayer reminders are configured.",
            color=discord.Color.from_rgb(45, 75, 68),
        )
        embed.add_field(name="Location", value=f"{day.city}, {day.country}", inline=True)
        embed.add_field(name="Timezone", value=day.timezone, inline=True)
        embed.add_field(name="Reminder", value=timing, inline=False)
        embed.add_field(
            name="Today's prayer times",
            value="\n".join(f"**{DISPLAY_NAMES[p]}:** {day.timings[p]}" for p in PRAYERS),
            inline=False,
        )
        embed.set_footer(text="You can run /setup again to change these settings.")
        await interaction.followup.send(embed=embed, ephemeral=True)

        try:
            await interaction.user.send(
                "SalahBot is now set up. You will receive private prayer reminders "
                f"{timing}. You can change your settings at any time with /setup."
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "Your settings were saved, but I couldn't send a test message. "
                "Allow direct messages from server members to receive reminders.",
                ephemeral=True,
            )

    @app_commands.command(name="prayers", description="Show today's five prayer times")
    async def prayers(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        user = self.database.get_user(interaction.user.id)
        if not user:
            await interaction.followup.send("Run /setup first to configure your reminders.", ephemeral=True)
            return
        try:
            day = await fetch_current_prayer_day(self.session, user["country"], user["capital"], self.method)
        except PrayerTimesError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        embed = discord.Embed(
            title=f"Prayer times — {day.city}, {day.country}",
            color=discord.Color.from_rgb(45, 75, 68),
        )
        embed.description = "\n".join(f"**{DISPLAY_NAMES[p]}:** {day.timings[p]}" for p in PRAYERS)
        embed.set_footer(text=f"Timezone: {day.timezone}")
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="next", description="Show the next prayer and remaining time")
    async def next_prayer(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        user = self.database.get_user(interaction.user.id)
        if not user:
            await interaction.followup.send("Run /setup first.", ephemeral=True)
            return
        try:
            day = await fetch_current_prayer_day(self.session, user["country"], user["capital"], self.method)
        except PrayerTimesError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return
        now = day.local_now()
        upcoming = [(day.prayer_datetime(p, now.date()), p) for p in PRAYERS]
        future = [(when, p) for when, p in upcoming if when > now]
        if not future:
            await interaction.followup.send(
                "Today's prayer schedule is complete. The next prayer is Fajr tomorrow.",
                ephemeral=True,
            )
            return
        when, prayer = min(future)
        remaining = when - now
        hours, rem = divmod(int(remaining.total_seconds()), 3600)
        minutes = rem // 60
        await interaction.followup.send(
            f"**Next prayer: {DISPLAY_NAMES[prayer]}** at {day.timings[prayer]}\n"
            f"Time remaining: **{hours}h {minutes}m**\n"
            f"{day.city}, {day.country}",
            ephemeral=True,
        )

    @app_commands.command(name="pause", description="Pause your private prayer reminders")
    async def pause(self, interaction: discord.Interaction) -> None:
        if not self.database.set_enabled(interaction.user.id, False):
            await self._send_error(interaction, "Run /setup first to configure your reminders.")
            return
        await interaction.response.send_message(
            "Your prayer reminders are paused. Run /resume to enable them again.",
            ephemeral=True,
        )

    @app_commands.command(name="resume", description="Resume your private prayer reminders")
    async def resume(self, interaction: discord.Interaction) -> None:
        if not self.database.set_enabled(interaction.user.id, True):
            await self._send_error(interaction, "Run /setup first to configure your reminders.")
            return
        await interaction.response.send_message("Your prayer reminders are enabled.", ephemeral=True)

    @app_commands.command(name="status", description="Show your saved SalahBot settings")
    async def status(self, interaction: discord.Interaction) -> None:
        user = self.database.get_user(interaction.user.id)
        if not user:
            await self._send_error(interaction, "Run /setup first to configure your reminders.")
            return
        state = "Enabled" if user["enabled"] else "Paused"
        offset = user["reminder_offset"]
        timing = "At prayer time" if offset == 0 else f"{offset} minutes before"
        embed = discord.Embed(
            title="Your settings",
            color=discord.Color.from_rgb(45, 75, 68),
        )
        embed.add_field(name="Country", value=user["country"], inline=True)
        embed.add_field(name="Capital", value=user["capital"], inline=True)
        embed.add_field(name="Reminders", value=state, inline=True)
        embed.add_field(name="Timing", value=timing, inline=True)
        embed.set_footer(text="Run /setup to change your location or reminder timing.")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="help", description="Show SalahBot commands")
    async def help_command(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="SalahBot",
            description="A quiet, private way to keep track of the five daily prayers.",
            color=discord.Color.from_rgb(45, 75, 68),
        )
        embed.add_field(
            name="Setup",
            value="/setup — choose your country and reminder timing. Run it again whenever you need to make a change.",
            inline=False,
        )
        embed.add_field(name="Prayer times", value="/prayers — today's timetable\n/next — next prayer", inline=False)
        embed.add_field(name="Reminders", value="/pause — pause reminders\n/resume — enable reminders", inline=False)
        embed.add_field(name="Settings", value="/status — view your saved settings", inline=False)
        embed.set_footer(text="Reminders are sent privately. Direct messages must be enabled.")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup_commands(bot: commands.Bot, database: Database, session: aiohttp.ClientSession, method: int) -> None:
    await bot.add_cog(SalahCommands(bot, database, session, method))
