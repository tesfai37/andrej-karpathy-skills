"""Start the bot:  python main.py"""
import asyncio
import logging

import discord

from unify.bot import UnifyBot
from unify.config import load_env

# The two ways a first start usually fails, answered in plain English.
STARTUP_HELP = {
    discord.LoginFailure:
        "Discord didn't accept the bot token in your .env file.\n"
        "At https://discord.com/developers/applications open your app, then Bot, then "
        "Reset Token. Paste the new token into .env as DISCORD_TOKEN and start again.",
    discord.PrivilegedIntentsRequired:
        "The bot isn't allowed to see members or read messages yet.\n"
        "At https://discord.com/developers/applications open your app, then Bot, and turn "
        "on both Server Members Intent and Message Content Intent. Then start again.",
}


async def main() -> None:
    env = load_env()
    bot = UnifyBot(env)
    async with bot:
        await bot.start(env.token)


def run() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except tuple(STARTUP_HELP) as exc:
        raise SystemExit(next(text for kind, text in STARTUP_HELP.items()
                              if isinstance(exc, kind))) from None


if __name__ == "__main__":
    run()
