"""Bot object: owns the database handle, the brand, and the audit relay."""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from . import embeds, rolesync
from .checks import NotAllowed
from .config import Env, SETTING_DEFAULTS
from .db import Database
from .errors import ErrorReporter, tell

log = logging.getLogger("unify")

COGS = (
    "unify.cogs.profiles",
    "unify.cogs.find",
    "unify.cogs.guides",
    "unify.cogs.leaderboards",
    "unify.cogs.mapping",
    "unify.cogs.sync",
    "unify.cogs.submissions",
    "unify.cogs.reviewqueue",
    "unify.cogs.membership",
    "unify.cogs.logs",
    "unify.cogs.admin",
    "unify.cogs.dataio",
    "unify.cogs.settings",
    "unify.cogs.helpmenu",
    "unify.cogs.reports",
    "unify.cogs.welcome",
    "unify.cogs.oldcommands",
)


class UnifyBot(commands.Bot):
    def __init__(self, env: Env):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix="!!unused", intents=intents, help_command=None)
        self.env = env
        self.db = Database(env.db_path)
        self.brand = embeds.Brand()
        self.errors = ErrorReporter(self)
        # Routine recordings are batched into a digest rather than streamed one
        # message at a time; the logs cog drains this.
        self.activity_buffer: list[tuple[str, str]] = []

    # ------------------------------------------------------------------ setup
    async def setup_hook(self) -> None:
        await self.db.connect()
        catalog = json.loads(
            (Path(__file__).parent / "data" / "catalog.json").read_text(encoding="utf-8")
        )
        await self.db.seed_catalog(catalog)
        await self.refresh_brand()

        for cog in COGS:
            await self.load_extension(cog)

        self.tree.on_error = self.on_tree_error
        self.restrict_to_guilds()
        self.hide_officer_commands()

        if self.env.guild_id:
            guild = discord.Object(id=self.env.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            log.warning("GUILD_ID isn't set, so new or changed slash commands can take up "
                        "to an hour to appear. Put your server's ID in .env to make them "
                        "appear at once.")
            await self.tree.sync()
        log.info("commands synced")

    def restrict_to_guilds(self) -> None:
        """Every command reads guild state - roles, members, channels. Without
        this a global sync makes them all invocable in a DM, where
        interaction.guild is None and they raise instead of answering.

        NB: app_commands.AppCommandContext, not discord.AppCommandContext - the
        latter is an unrelated flags class of the same name that the payload
        builder raises on."""
        guild_only = app_commands.AppCommandContext(
            guild=True, dm_channel=False, private_channel=False)
        for command in self.tree.get_commands():
            command.allowed_contexts = guild_only

    def hide_officer_commands(self) -> None:
        """Members only see commands they can use. Discord hides a top-level command
        from anyone without Manage Server, so this applies where every subcommand is
        officer-only; /guide mixes both and stays visible. The officer check still
        runs on every use. A server owner can show them to an officer role under
        Server Settings > Integrations."""
        officer = discord.Permissions(manage_guild=True)
        for command in self.tree.get_commands():
            leaves = command.commands if isinstance(command, app_commands.Group) else [command]
            if leaves and all(any(getattr(check, "officer_only", False)
                                  for check in getattr(leaf, "checks", []))
                              for leaf in leaves):
                command.default_permissions = officer

    async def close(self) -> None:
        await self.db.close()
        await super().close()

    async def on_ready(self) -> None:
        log.info("logged in as %s (%s)", self.user, self.user.id)
        await self.change_presence(
            activity=discord.Activity(type=discord.ActivityType.watching, name="/help")
        )

    # ------------------------------------------------------------------ helpers
    async def setting(self, key: str):
        return await self.db.get_setting(key, SETTING_DEFAULTS[key][1])

    async def refresh_brand(self) -> None:
        self.brand = embeds.Brand.from_settings(
            await self.setting("guild_name"),
            await self.setting("brand_color"),
            await self.setting("logo_url"),
        )

    async def sync_roles(self, guild: discord.Guild | None, member, reason: str) -> None:
        """Give (or take back) the Discord roles that match somebody's record.
        Quietly does nothing unless an admin has turned role_sync on."""
        if guild is None or not await self.setting("role_sync"):
            return
        plan = await rolesync.plan_member(self.db, guild, member)
        if plan.changes:
            problem = await rolesync.apply_plan(guild, plan, reason)
            if problem:
                log.warning("role sync for %s: %s", member.gamertag, problem)

    async def channel_for(self, setting: str, fallback: str = "") -> discord.abc.Messageable | None:
        for key in (setting, fallback):
            if not key:
                continue
            channel_id = await self.setting(key)
            if channel_id:
                channel = self.get_channel(int(channel_id))
                if channel is not None:
                    return channel
        return None

    async def activity(self, action: str, detail: str) -> None:
        """Routine, high-volume, and only interesting in aggregate."""
        self.activity_buffer.append((action, detail))

    async def problem(self, title: str, detail: str, file: discord.File | None = None) -> bool:
        """Something a human has to look at. Goes out immediately, and is the only
        log an officer should ever need to watch. Returns whether it reached a
        channel, so nothing claims the officers were told when they weren't."""
        log.warning("%s: %s", title, detail)
        channel = await self.channel_for("problems_channel", "audit_channel")
        if channel is None:
            return False
        e = discord.Embed(title=f"⚠️  {title}", description=detail[:4000],
                          color=0xF59E0B, timestamp=discord.utils.utcnow())
        try:
            await channel.send(embed=e, **({"file": file} if file else {}))
        except discord.HTTPException:
            log.warning("could not write to the problems channel")
            return False
        return True

    async def audit(self, actor: discord.abc.User, action: str, summary: str,
                    entry_id: int | None = None) -> None:
        """Mirror an admin action into the audit channel, if one is configured."""
        channel = await self.channel_for("audit_channel")
        if channel is None:
            return
        e = discord.Embed(
            description=f"**{action}** — {summary}",
            color=self.brand.color,
            timestamp=discord.utils.utcnow(),
        )
        e.set_author(name=str(actor), icon_url=getattr(actor.display_avatar, "url", None))
        if entry_id:
            e.set_footer(text=f"audit #{entry_id} • /undo {entry_id} to reverse")
        try:
            await channel.send(embed=e)
        except discord.HTTPException:
            log.warning("could not write to the audit channel")

    async def on_tree_error(self, interaction: discord.Interaction, error: Exception) -> None:
        """A slash command didn't finish. Being refused is an answer; anything else
        is a failure and goes through the one error path (errors.py)."""
        if isinstance(error, NotAllowed):
            await tell(interaction, embeds.error(error.message))
        elif isinstance(error, discord.app_commands.CommandOnCooldown):
            await tell(interaction, embeds.error(
                f"Slow down a moment — try again in {error.retry_after:.0f}s."))
        elif isinstance(error, discord.app_commands.CommandNotFound):
            # Discord can show a command for a while after an update removed it.
            await tell(interaction, embeds.warn(
                "That command has changed since Discord last refreshed its list. "
                "Type `/` to see the current commands, or `/help` for the menu."))
        else:
            command = getattr(interaction.command, "qualified_name", "unknown")
            await self.errors.interaction_failed(interaction, error, f"/{command}")

    async def on_error(self, event_method: str, /, *args, **kwargs) -> None:
        """A listener raised (somebody joining, a message arriving). discord.py would
        only log it; the officers need to hear about it too."""
        error = sys.exc_info()[1]
        if error is not None:
            await self.errors.report(f"the {event_method} handler", error)
