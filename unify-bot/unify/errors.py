"""One path for everything that breaks unexpectedly.

A failure gets a short reference code. The person who hit it is shown the code,
the officers get a card carrying the same code with the full traceback attached,
and the log line carries it too. "It said E-7F3A" is then enough for an officer,
a developer or a coding agent to find exactly what happened.

Nothing fails silently, and nothing fails over and over at full volume: the same
failure within the hour is counted on the next card rather than posted again."""
from __future__ import annotations

import io
import logging
import secrets
import time
import traceback
from typing import NamedTuple

import discord

from . import embeds

log = logging.getLogger("unify.errors")
QUIET_SECONDS = 3600        # the same failure is posted to officers once per this long


async def tell(interaction: discord.Interaction, embed: discord.Embed) -> None:
    """Answer privately, whether or not the interaction has been answered already."""
    try:
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)
    except discord.HTTPException:
        pass


class Reported(NamedTuple):
    ref: str        # the reference code
    told: bool      # whether the officers were actually shown it; False with no log channel


class ErrorReporter:
    def __init__(self, bot):
        self.bot = bot
        self.recent: dict[tuple, list] = {}     # failure -> [when, repeats since, Reported]

    async def report(self, where: str, error: BaseException, user=None,
                     link: str = "") -> Reported:
        """Log a failure, tell the officers, and return its reference code.

        `where` finishes the sentence "... failed": "/queue", "the “Approve” button".
        A failure with a `link` is about one particular post that somebody has to
        follow up, so it always gets its own card. Anything else is grouped."""
        error = getattr(error, "original", error)       # discord wraps what a command raised
        who = getattr(user, "id", "-")
        failure = (where, type(error).__name__, str(error)[:200])
        now = time.monotonic()
        seen = self.recent.get(failure)
        if seen and not link and now - seen[0] < QUIET_SECONDS:
            seen[1] += 1
            log.error("%s failed again [ref=%s user=%s]: %r", where, seen[2].ref, who, error)
            return seen[2]

        ref = "E-" + secrets.token_hex(2).upper()
        repeats = seen[1] if seen else 0
        self.recent = {k: v for k, v in self.recent.items() if now - v[0] < QUIET_SECONDS}
        entry = self.recent[failure] = [now, 0, Reported(ref, False)]
        log.error("%s failed [ref=%s user=%s]", where, ref, who, exc_info=error)

        lines = [f"```\n{type(error).__name__}: {str(error)[:600]}\n```"]
        if user is not None:
            lines.insert(0, f"For {user.mention}.")
        if link:
            lines.append(f"[Jump to it]({link})")
        if repeats:
            lines.append(f"It happened {repeats} more time{'s' if repeats != 1 else ''} "
                         "after I last reported it.")
        lines.append(f"Reference `{ref}`. The attached file has the full detail for "
                     "whoever maintains the bot.")
        trace = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        try:
            told = await self.bot.problem(
                f"{where[:1].upper()}{where[1:]} failed", "\n".join(lines),
                file=discord.File(io.BytesIO(trace.encode()), filename=f"{ref}.txt"))
            entry[2] = Reported(ref, bool(told))
        except Exception:       # reporting a failure must never become a second one
            log.exception("could not tell the officers about %s", ref)
        return entry[2]

    async def interaction_failed(self, interaction: discord.Interaction, error: BaseException,
                                 where: str) -> None:
        """What a person sees when a command, button, menu or form breaks."""
        reported = await self.report(where, error, interaction.user)
        await tell(interaction, embeds.error(
            "Something went wrong on my side"
            + (", and the officers have been told.\n" if reported.told else ".\n")
            + "If you were changing something, check whether it went through before "
              "trying again.\n"
            + (f"Reference `{reported.ref}`" if reported.told else
               f"Please tell an officer, and give them this reference: `{reported.ref}`")))
