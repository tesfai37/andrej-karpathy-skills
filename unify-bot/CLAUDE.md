# Unify bot: notes for developers and coding agents

A Discord bot that tracks an Elder Scrolls Online guild's trial achievements,
scores and parses. About 10,000 members, two officers. Other guilds treat its
records as the source of truth, so a wrong record is the worst thing it can do.

## The owner's rule for every change

Every change must leave all three of these better off, or untouched, and break
nothing:

- **UX**: members and officers, inside Discord. Plain words, short messages, and
  a way forward in every answer. The owner's bar is "easy for a fifth grader".
- **DX**: whoever maintains the code. One command proves a change is safe.
- **AX**: a coding agent working here. What it needs is in this file, and the
  tests tell it what it forgot.

If a change helps one at another's cost, find the version that doesn't. "Break
nothing" means the checks below pass, and no command, setting or stored record
changes meaning without the owner asking for it.

## Commands

```bash
python3 -m pip install -r requirements-dev.txt   # once, with the interpreter that runs the bot
python3 -m pyflakes unify tools tests main.py    # lint
python3 tests/smoke.py -q                        # every check: offline, about 2 seconds
python3 tests/smoke.py -k merge                  # only tests with "merge" in the name
python3 tests/smoke.py --list                    # the test names
python3 main.py                                  # run the bot (needs .env; see .env.example)
```

Run lint and the full suite before every commit. CI runs the same two on every
push (`.github/workflows/unify-bot.yml` at the repository root). The suite needs
no token and no network. A crashing or hanging test is reported as a failure; it
cannot hang the run.

## Map

```
main.py              entry point; plain-English answers for the usual startup failures
unify/bot.py         UnifyBot: settings, channels, activity/problem/audit relays, error hooks
unify/errors.py      the one path for unexpected failures (reference codes)
unify/db.py          schema, upgrades on connect, backups
unify/store.py       every write to guild data, each with its own undo
unify/reviews.py     who may record what (route/decide) and the request queue
unify/parsing.py     reads an achievement post
unify/views.py       SafeView/SafeModal bases, pager, confirm, profile card
unify/embeds.py      everything that turns rows into text
unify/cogs/          one file per feature; each file's docstring says what it owns
unify/data/catalog.json   seed trials and achievements
tools/               one-off migration from the old database, and its verifier (both
                     run by the suite against a small database in the old layout)
tests/smoke.py       every check, plus the fake Discord objects they use
docs/                MEMBER_GUIDE.md, ADMIN_GUIDE.md and SERVER.md (the AWS runbook):
                     part of the product, tested. handbook.html shows all three as
                     the published handbook (see "The handbook" below)
Dockerfile, docker-compose.yml, .dockerignore   how the server runs it
```

## Rules the data depends on

1. **Members never write.** A member's command or post only opens a request
   (`reviews.open_request`). Data changes when an officer approves it, or when a
   recorder posts for somebody else. Nobody records their own clear: that check
   sits above the trust check in `reviews.route`, and must stay there.
2. **Every write goes through `store.py` and logs its own undo**
   (`store.log_action(..., undo=[...])`). `/undo` replays those statements. A bulk
   import is the one exception, so it backs the database up first.
3. **Identity is exact.** `store.find_member` decides whose record changes.
   `store.lookup_member` is forgiving and only for a name somebody typed into a
   lookup. `store.same_gamertag` forgives a trailing dot and nothing else.
4. **Never guess.** An unclear role, an unknown person, an unmapped role or an
   unreadable score is reported or queued for an officer.
5. **Nothing fails silently.** Unexpected failures go through `bot.errors`
   (`errors.py`): the person sees a reference code, officers get a card with the
   traceback attached, and the log line carries the same code. Don't write a bare
   `log.exception` for something an officer should hear about.
6. **A post is never dropped without an answer.** The channel reader
   (`cogs/submissions.py`) reacts or replies on every path, including its own crash.
7. **Instant recordings need evidence.** A recorder's post records straight away
   only with a screenshot, unedited, for somebody else, and the bot keeps its own
   copy of that screenshot.

## When you add something

| Adding | Also do | Held to it by |
| --- | --- | --- |
| A slash command | Add it to `SECTIONS` in `cogs/helpmenu.py` and to the guide its users read. Officer commands take `@admin_only()`. | `test_command_tree`, `test_docs_match_the_bot` |
| A setting | `SETTING_DEFAULTS` in `config.py`, `GROUPS` in `cogs/settings.py`, the settings table in `docs/ADMIN_GUIDE.md` | `test_settings_screen`, `test_docs_match_the_bot` |
| A button, menu or form | Build it on `views.SafeView`, `views.OwnedView` or `views.SafeModal` | `test_every_view_and_form_is_safe` |
| A database column | Add it to the `CREATE TABLE` and to `db._add_missing_columns`, so existing databases get it on the next start | |
| A kind of request | `KINDS`, `KIND_LABEL`, `KIND_EMOJI` and `apply` in `reviews.py`; `describe` and `card` in `cogs/reviewqueue.py` | |
| Anything that changes guild data | A function in `store.py` that calls `log_action` with its undo | |
| A test | Write `async def test_...` in `tests/smoke.py`. It is found by name; there is nothing to register. | |
| A page in `docs/` | Add it to `DOCS` in `tests/smoke.py`, so its commands, settings and links are checked, and give it a tab in `docs/handbook.html` | `test_docs_match_the_bot` |

## The handbook

The Unify Bot Handbook is an artifact on the owner's claude.ai account; the
Artifact tool's `list` finds it. Its page is `docs/handbook.html`, which fetches
the guides published beside it and renders them, so it always says what the tested
guides say. After a guide changes, republish it: `file_path` docs/handbook.html,
`url` the handbook, and `files` mapping `MEMBER_GUIDE.md`, `ADMIN_GUIDE.md` and
`SERVER.md` to the files in `docs/`, each with contentType `text/markdown`.

Tests use `FakeBot`, `FakeMember`, `FakePost`, `FakeInteraction` and
`FakeChannel` from `tests/smoke.py`, or `loaded_bot()` for the real bot with every
cog loaded. A check's label is a sentence about behaviour, because the output is
read by people.

## Deliberate, not mistakes

- `command_prefix="!!unused"`: there are no prefix commands. Old `!` commands are
  answered with their slash equivalent by `cogs/oldcommands.py` and never run.
- `/guide save` and `/guide delete` show in members' menus. Discord hides whole
  top-level commands only, and members use `/guide show`. Members who try them
  are refused.
- A score from a post only ever raises (`store.raise_score`). `/record score`
  sets it exactly, because that is an officer's correction.
- The test run turns random spot checks off (`config.SPOT_CHECK_RATE = 0`) so
  every run is repeatable; the spot check test turns them on for itself. The
  switch lives in `config.py` because loading a cog re-imports its module, which
  silently resets anything set on it from outside. Keep tunables out of cogs.
- Test values never look like real secrets. GitHub refuses a push containing
  anything shaped like a Discord token, even a made-up one in a test.
- `data/` is git-ignored. Guild data, backups and `.env` never go in a commit.
  `.dockerignore` keeps them out of the image too: compose passes `.env` in when
  the bot starts and mounts `data/`, so a copy baked in would only hand the token
  and every record to whoever gets the image.
- `STOPSIGNAL SIGINT` in the Dockerfile. A container's first process ignores
  Docker's usual SIGTERM, so Docker would wait 10 seconds and kill the bot with
  its database open. That leaves a `-wal` file behind, and SQLite replays it over
  any backup restored next to it, quietly undoing the restore. SIGINT closes the
  database properly at once (`test_stopping_the_bot_closes_its_database`). Every
  restore instruction still says to delete `-wal` and `-shm` first, for the times
  the bot was killed some other way.
