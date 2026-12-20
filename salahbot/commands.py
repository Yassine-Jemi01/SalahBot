from __future__ import annotations

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from .countries import CountryLookupError, country_autocomplete, resolve_country
from .database import Database
from .prayer_times import DISPLAY_NAMES, PRAYERS, PrayerTimesError, fetch_current_prayer_day


class SalahCommands(commands.Cog):
    def __init__(self, bot: commands.Bot, database: Database, session: aiohttp.ClientSession, method: int):
        self.bot = bot
        self.database = database
        self.session = session
        self.method = method

    async def _send_error(self, interaction: discord.Interaction, message: str) -> None:
        await interaction.response.send_message(f"⚠️ {message}", ephemeral=True)

    async def _country_suggestions(
        self, interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        return await country_autocomplete(interaction, current)

    @app_commands.command(name="setup", description="Set up private prayer reminders using your country")
    @app_commands.describe(country="Type and select your country from the suggestions")
    @app_commands.autocomplete(country=_country_suggestions)
    async def setup(self, interaction: discord.Interaction, country: str) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            canonical, capital = await resolve_country(self.session, country)
            day = await fetch_current_prayer_day(self.session, canonical, capital, self.method)
        except (CountryLookupError, PrayerTimesError) as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return
        self.database.set_user(interaction.user.id, canonical, capital)
        embed = discord.Embed(
            title="🌙 SalahBot is ready",
            description=(f"Private prayer reminders are now enabled.\n\n"
                         f"**Country:** {canonical}\n**Capital:** {capital}\n**Timezone:** {day.timezone}\n\n"
                         "Use /reminder to choose at prayer time or 5, 10, or 15 minutes before."),
            color=discord.Color.from_rgb(35, 130, 100),
        )
        embed.add_field(name="Today's prayer times", value="\n".join(
            f"**{DISPLAY_NAMES[p]}:** {day.timings[p]}" for p in PRAYERS
        ), inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)
        try:
            await interaction.user.send("🌙 **تم تفعيل تذكيرات الصلاة!**\nسأرسل لك تذكيراً خاصاً بالصلاة حسب التوقيت الذي اخترته. 🤍")
        except discord.Forbidden:
            await interaction.followup.send(
                "Your setup is saved, but I couldn't send a test DM. Enable direct messages from server members to receive reminders.",
                ephemeral=True,
            )

    @app_commands.command(name="reminder", description="Choose when you receive prayer reminders")
    @app_commands.describe(minutes="0 = at prayer time; otherwise minutes before")
    @app_commands.choices(minutes=[
        app_commands.Choice(name="At prayer time", value=0),
        app_commands.Choice(name="5 minutes before", value=5),
        app_commands.Choice(name="10 minutes before", value=10),
        app_commands.Choice(name="15 minutes before", value=15),
    ])
    async def reminder(self, interaction: discord.Interaction, minutes: app_commands.Choice[int]) -> None:
        if not self.database.set_reminder_offset(interaction.user.id, minutes.value):
            await self._send_error(interaction, "Use /setup first to configure your prayer reminders.")
            return
        if minutes.value == 0:
            message = "🔔 You'll be reminded when each prayer time begins."
        else:
            message = f"🔔 You'll be reminded {minutes.value} minutes before each prayer time."
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="prayers", description="Show today's five prayer times")
    async def prayers(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        user = self.database.get_user(interaction.user.id)
        if not user:
            await interaction.followup.send("Use `/setup` first and select your country from the suggestions.", ephemeral=True)
            return
        try:
            day = await fetch_current_prayer_day(self.session, user["country"], user["capital"], self.method)
        except PrayerTimesError as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return
        embed = discord.Embed(title=f"🕌 Prayer times — {day.city}, {day.country}", color=discord.Color.blurple())
        embed.description = "\n".join(f"**{DISPLAY_NAMES[p]}:** `{day.timings[p]}`" for p in PRAYERS)
        embed.set_footer(text=f"Timezone: {day.timezone} · Times are local to your capital")
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="next", description="Show the next prayer and remaining time")
    async def next_prayer(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        user = self.database.get_user(interaction.user.id)
        if not user:
            await interaction.followup.send("Use `/setup` first.", ephemeral=True)
            return
        try:
            day = await fetch_current_prayer_day(self.session, user["country"], user["capital"], self.method)
        except PrayerTimesError as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return
        now = day.local_now()
        upcoming = [(day.prayer_datetime(p, now.date()), p) for p in PRAYERS]
        future = [(when, p) for when, p in upcoming if when > now]
        if not future:
            await interaction.followup.send("You've completed today's prayer schedule. The next prayer is Fajr tomorrow, insha'Allah.", ephemeral=True)
            return
        when, prayer = min(future)
        remaining = when - now
        hours, rem = divmod(int(remaining.total_seconds()), 3600)
        minutes = rem // 60
        await interaction.followup.send(
            f"🕌 **Next prayer: {DISPLAY_NAMES[prayer]}** at `{day.timings[prayer]}`\n"
            f"Time remaining: **{hours}h {minutes}m** ({day.city}, {day.country}).",
            ephemeral=True,
        )

    @app_commands.command(name="pause", description="Pause your private prayer reminders")
    async def pause(self, interaction: discord.Interaction) -> None:
        if not self.database.set_enabled(interaction.user.id, False):
            await self._send_error(interaction, "You haven't set up SalahBot yet. Use `/setup` first.")
            return
        await interaction.response.send_message("🔕 Your prayer reminders are paused. Use `/resume` to enable them again.", ephemeral=True)

    @app_commands.command(name="resume", description="Resume your private prayer reminders")
    async def resume(self, interaction: discord.Interaction) -> None:
        if not self.database.set_enabled(interaction.user.id, True):
            await self._send_error(interaction, "You haven't set up SalahBot yet. Use `/setup` first.")
            return
        await interaction.response.send_message("🔔 Your prayer reminders are enabled again.", ephemeral=True)

    @app_commands.command(name="country", description="Change the country used for your prayer times")
    @app_commands.describe(country="Type and select your new country from the suggestions")
    @app_commands.autocomplete(country=_country_suggestions)
    async def change_country(self, interaction: discord.Interaction, country: str) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            canonical, capital = await resolve_country(self.session, country)
            await fetch_current_prayer_day(self.session, canonical, capital, self.method)
        except (CountryLookupError, PrayerTimesError) as exc:
            await interaction.followup.send(f"⚠️ {exc}", ephemeral=True)
            return
        self.database.set_user(interaction.user.id, canonical, capital)
        await interaction.followup.send(
            f"✅ Your country is now **{canonical}** (capital: **{capital}**). Reminders are enabled.", ephemeral=True
        )

    @app_commands.command(name="status", description="Show your SalahBot settings")
    async def status(self, interaction: discord.Interaction) -> None:
        user = self.database.get_user(interaction.user.id)
        if not user:
            await self._send_error(interaction, "Use `/setup` first.")
            return
        state = "Enabled 🔔" if user["enabled"] else "Paused 🔕"
        await interaction.response.send_message(
            f"**SalahBot settings**\nCountry: {user['country']}\nCapital: {user['capital']}\nReminders: {state}\nReminder timing: {'At prayer time' if user['reminder_offset'] == 0 else str(user['reminder_offset']) + ' minutes before'}",
            ephemeral=True,
        )

    @app_commands.command(name="help", description="Show SalahBot commands and setup instructions")
    async def help_command(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(title="🌙 SalahBot help", description="Private prayer reminders, simple and quiet.", color=discord.Color.blurple())
        embed.add_field(name="Getting started", value="`/setup` — type and select your country from the suggestions.", inline=False)
        embed.add_field(name="Prayer times", value="`/prayers` · `/next` · `/status`", inline=False)
        embed.add_field(name="Reminders", value="`/pause` · `/resume` · `/country` · `/reminder`", inline=False)
        embed.set_footer(text="DMs must be open to receive reminders.")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup_commands(bot: commands.Bot, database: Database, session: aiohttp.ClientSession, method: int) -> None:
    await bot.add_cog(SalahCommands(bot, database, session, method))
