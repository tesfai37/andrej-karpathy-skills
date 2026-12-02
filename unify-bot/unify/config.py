"""Runtime config. Only the token / guild id / db path come from .env;
everything an admin might want to change lives in the settings table and is
edited in Discord with /config."""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

# The share of instant recordings that come back to an officer as a spot check.
# It lives here, not in the cog that uses it, because cogs are re-imported each
# time they are loaded and anything set on them from outside is lost.
SPOT_CHECK_RATE = 1 / 20

# Roles a member can hold achievements under.
ROLES = ("tank", "healer", "dps")
ALL_ROLES = ROLES + ("account",)
ROLE_EMOJI = {"tank": "🛡️", "healer": "💚", "dps": "⚔️", "account": "🏆"}
ROLE_LABEL = {"tank": "Tank", "healer": "Healer", "dps": "DPS", "account": "Account Wide"}

# Points used by /leaderboard points.
POINTS = {"clear": 1, "boss": 3, "hm": 5, "title": 10}

# Defaults for every /config key. `type` drives validation in the config cog.
SETTING_DEFAULTS: dict[str, tuple[str, object, str]] = {
    # key: (type, default, human description)
    "guild_name":           ("text",    "Unify", "Name shown on embeds and profile cards"),
    "brand_color":          ("color",   "#8B5CF6", "Accent colour for every embed"),
    "logo_url":             ("text",    "", "Guild logo shown as the embed thumbnail"),
    "submissions_channel":  ("channel", 0, "Channel the bot watches for achievement posts"),
    "audit_channel":        ("channel", 0, "Channel that receives the audit trail"),
    "welcome_channel":      ("channel", 0, "Channel for the welcome card when someone joins"),
    "reports_channel":      ("channel", 0, "Channel for scheduled exports and reports"),
    "admin_roles":          ("roles",   [], "Roles allowed to change data"),
    "viewer_roles":         ("roles",   [], "Roles allowed to look people up (empty = everyone)"),
    "submission_mode":      ("choice:review,trusted", "trusted",
                             "trusted = recorders apply instantly (never for themselves) "
                             "and everything else queues; review = everything queues"),
    "recorder_roles":       ("roles",   [],
                             "Roles trusted to record for OTHER people - never for themselves"),
    "registration":         ("bool",    True,
                             "Let members raise a roster claim with /register (an officer "
                             "still approves it)"),
    "member_submissions":   ("bool",    False,
                             "Let members raise score and parse requests with /submit "
                             "(an officer still approves, and proof is required)"),
    "activity_channel":     ("channel", 0, "Digest of routine recordings"),
    "problems_channel":     ("channel", 0, "Only things that need a human: errors, blocked posts"),
    "evidence_channel":     ("channel", 0,
                             "Where the bot keeps its own copy of the screenshot behind every "
                             "instant recording (empty = the admin log channel)"),
    "digest_minutes":       ("int",     15, "How often to post the activity digest (minutes)"),
    "briefing_hour":        ("int",     8, "Hour (0-23, UTC) for the morning briefing"),
    "audit_days":           ("int",     365, "How long to keep audit entries (0 = forever)"),
    "notify_dm":            ("bool",    True, "DM a member when they earn something"),
    "mark_label":           ("text",    "Legacy",
                             "Name for the 'L' marker: records from before ESO made "
                             "achievements account-wide"),
    "role_sync":            ("bool",    False,
                             "Give members the matching Discord role when they earn an achievement"),
    "report_day":           ("choice:mon,tue,wed,thu,fri,sat,sun,off", "sun",
                             "Weekly report day (off = disabled)"),
    "report_hour":          ("int",     18, "Hour (0-23, UTC) the weekly report is posted"),
}


@dataclass(frozen=True)
class Env:
    token: str
    guild_id: int
    db_path: str


def load_env() -> Env:
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or token == "paste-your-token-here":
        raise SystemExit(
            "DISCORD_TOKEN is missing.\n"
            "Copy .env.example to .env and paste your bot token into it."
        )
    guild_id = os.getenv("GUILD_ID", "").strip() or "0"
    if not guild_id.isdecimal():
        # Echo a short mistake back, never a long one: it may be the token, pasted on
        # the wrong line, and this message ends up in screenshots.
        shown = repr(guild_id) if len(guild_id) <= 24 else "a long piece of text"
        raise SystemExit(
            f"GUILD_ID in your .env file is {shown}, but it should be your server's ID: "
            "a long number like 123456789012345678.\n"
            "In Discord, right-click the server icon and choose Copy Server ID. If that "
            "option is missing, turn on Developer Mode under Settings, then Advanced."
        )
    return Env(
        token=token,
        guild_id=int(guild_id),
        db_path=os.getenv("DB_PATH", "data/unify.sqlite3"),
    )
