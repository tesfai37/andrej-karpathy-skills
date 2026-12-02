# Unify Bot

A guild achievement tracker for Discord. Members look themselves up with menus;
officers run everything from slash commands. **Nothing is managed by editing
files** — after the one-time install, every day-to-day job happens inside Discord.

- Reads your achievement channel and records clears automatically
- Menu-driven profiles, leaderboards and stats
- Drag-and-drop spreadsheet import, one-click export
- Every change is logged and can be undone

---

## Part 1 — Install it once (about 10 minutes)

You only do this once, and only one person needs to.

### 1. Make the bot account

1. Go to <https://discord.com/developers/applications> → **New Application** → name it `Unify`.
2. Left menu → **Bot** → **Reset Token** → **Copy**. Keep that tab open.
3. Still on the Bot page, scroll to **Privileged Gateway Intents** and turn **on**:
   - **Server Members Intent**
   - **Message Content Intent**

   > Both are required. Without Message Content the bot cannot read your
   > achievement channel; without Server Members it cannot see who is who.

### 2. Invite it to your server

Left menu → **OAuth2** → **URL Generator**:

- **Scopes:** `bot`, `applications.commands`
- **Bot permissions:** View Channels, Send Messages, Send Messages in Threads,
  Embed Links, Attach Files, Read Message History, Add Reactions, Use External Emojis,
  **Manage Roles**

  > Manage Roles is only needed for `/sync` (handing out earned roles). Everything
  > else works without it. Discord also requires the bot's own role to sit **above**
  > any role it hands out — `/sync check` tells you if it doesn't.

Copy the URL at the bottom, open it, pick your server, **Authorise**.

### 3. Start it

```bash
cd unify-bot
pip install -r requirements.txt
cp .env.example .env
```

Open `.env` in any text editor and fill in two lines:

| Line | What to put there |
| --- | --- |
| `DISCORD_TOKEN=` | the token you copied in step 1 |
| `GUILD_ID=` | your server's ID — right-click the server icon → **Copy Server ID**<br>(if you don't see that, turn on Discord → Settings → Advanced → **Developer Mode**) |

Then:

```bash
python main.py
```

You should see `logged in as Unify#1234`. Leave it running.

> **Prefer Docker?** `docker compose up -d` does the same thing, and restarts the
> bot automatically if the machine reboots. To run it on a server of its own at
> AWS, follow [docs/SERVER.md](docs/SERVER.md).

### 4. Run `/setup` in Discord

Type `/setup` in any channel. One screen, all dropdowns:

1. **Submissions channel** — where people post their clears
2. **Admin log channel** — where the bot writes what changed
3. **Admin roles** — who is allowed to change data
4. **Recorder roles** — raid leads, who may record for *other* people
5. **Auto-map roles** — press it and the bot matches your existing Discord roles
   to achievements by name

Then type `/status`. It explains the whole setup in plain English and lists
anything that's quietly broken, like a missing channel or permission.

That's the install finished.

---

## Part 2 — Teaching the bot your roles

This is the part that makes the automatic channel reading work, so it's worth
five minutes.

**The idea:** your server already has roles like `vSS`, `vSS HM`, `Godslayer`.
The bot needs to know that the role `Godslayer` means the achievement
`vssgodslayer`. That link is called a **mapping**.

### The fast way

```
/map auto
```

The bot reads every role in your server, matches the ones whose names it
recognises, and shows you the list **before** saving anything. Read it, press
**Save all**. Wrong guesses can be fixed one at a time afterwards.

### The careful way — one role at a time, no typing

```
/map role  role: @vSS Ice HM
```

You get two dropdowns:

1. **Which trial?** → pick *Sunspire*
2. **Which achievement?** → pick *Lokkestiiz HM*

Done. Repeat for anything `/map auto` missed.

### Check your work

```
/map missing
```

Lists every achievement that still has no Discord role, plus a warning if
Tank / Healer / DPS roles aren't mapped yet.

```
/map list
```

Shows every mapping you have.

---

## Part 3 — How members post achievements

Once mapping is done, people post in the submissions channel exactly the way
they already do:

```
@BUDMAN008 dps @vSS Ice HM @vSS Fire HM
```

The bot reads it and works out:

| It sees | It understands |
| --- | --- |
| `@BUDMAN008` | which member |
| `dps` (typed, or a mapped @DPS role) | which role |
| `@vSS Ice HM` `@vSS Fire HM` | `vssice`, `vssfire` |

…then records `vss`, `vssice` and `vssfire` — because both hard modes require
the base clear, and the bot fills prerequisites in by itself.

A raid lead can post a **whole run** in one message, score included:

```
@vSS HM @Godslayer
vss score 257,498
tank: @a @b
healer: @c @d
dps: @e @f @g @h @i @j @k @l
```

A role on a line counts for everyone mentioned on that line, and a role on a
line of its own carries down to the lines below. Each person is handled on
their own, so one post can record eleven people while the poster's own line
waits for an officer. Two roles for one person is never guessed. The run's
score goes on everyone in it, and never lowers a better score someone already
has. An attached screenshot is copied onto the officer's card.

### Who causes a write

Nobody's word is taken for it. `submission_mode` decides who can record without
an officer looking:

| Mode | Applies immediately for |
| --- | --- |
| `review` | nobody — everything queues |
| `trusted` *(default)* | officers and holders of a **recorder role**, set with `/config roles key:recorder_roles` |

There is no mode where a member's own post records anything. These guards hold
in **both** modes:

- a poster can never record their **own** clear — that always queues
- an unknown member queues
- an unrecognised role queues
- a post with no role queues
- a post without a screenshot queues, even from a recorder
- anyone added by **editing** a post queues
- a run score that would be a new guild best for its trial queues

Everything else lands in `/queue`, where officers approve eight at a time.

**Every instant recording leaves evidence.** The bot posts its own copy of the
screenshot to an evidence channel, and every change it made links to that copy
in `/audit`, so nothing depends on the poster keeping their post. About one
instant recording in twenty also comes back to an officer as a **spot check**:
Approve if it looks right, Reject to undo everything that post recorded.

**Nothing is ever dropped silently.** If the bot doesn't recognise something it
says so in the channel:

- ❓ *"I don't know what @Some Role means yet"* → a **Map these roles** button,
  and the post is **held** so mapping the role replays it
- ❓ *"I couldn't tell who this is for"* → the poster @mentions them or types
  their exact gamertag
- ❓ *"Not on the roster"* → the bot names exactly who, records everyone else,
  and they can `/register` or an officer can `/member add` them
- ♻️ already recorded → the bot says so and does nothing

---

## Part 4 — Bringing your old data across

### From the old `database.db`

```bash
python tools/migrate_legacy.py /path/to/old/database.db
```

This has been run against the guild's real database — 2,736 members, 92,487
achievements, 7,053 scores and all 60 reference entries, in about 12 seconds.
Every `X` and `L` cell in the source was reconciled against the result.

It never touches the old file, and it reports rather than guesses:

- **Both markers are kept.** Cells reading `L` are stored as an `L` mark rather
  than being thrown away — see *The `L` marker* below.
- **Duplicate gamertags are merged** into one member each, and it says how many.
  Where two rows disagreed about the same cell, it says that too.
- **Cells that aren't `X`, `L` or blank** — notes like `banned` or `NA/EU` typed
  into an achievement column — are listed and skipped, never interpreted.
- **Unknown columns** are listed at the end.
- **CP builds, links and setups** come across into `/guide`.

Check it yourself afterwards — this reconciles every cell in the source against
the migrated rows and is read-only on both files:

```bash
python tools/verify_migration.py /path/to/old/database.db data/unify.sqlite3
```

Nobody is linked to a Discord account by the migration, because the old file
stored display names (`crow.man`, `A Sly Man#9733`) rather than account ids.
Run **`/member match`** before anyone posts — until then every post that
@mentions people comes back "not on the roster", and `/status` says so. It looks
every saved name up against your server and links the exact, unambiguous matches
in one confirmed batch. Looking people up by their old Discord name works
straight away either way.

Before matching, fold together any records that are one person twice — usually
the same gamertag with and without the trailing dot — with **`/member merge`**.
It shows what will move, keeps every clear and the better scores, and `/undo`
reverses it exactly. The officer guide has the full switching-over checklist,
starting with turning the old bot off.

### The `L` marker — legacy records

About 25,000 cells in the old sheet say `L` instead of `X`. **`L` means the
achievement was earned before ESO made achievements account-wide** (Update 33,
March 2022) — back when a clear belonged to one character rather than the whole
account. The data agrees: `L` stops dead at Dreadsail Reef, the first trial
released after that change, and never appears alongside `X` inside one member's
trial.

They are real clears, so the bot treats them as such:

- they count as "has this achievement" everywhere — profiles, `/find`,
  leaderboards, prerequisite chains
- the trial breakdown shows them as 🅛 rather than ✅, with the label in the footer
- `/find marked:` filters on one or the other, so you can ask for people whose
  record is a modern verified clear
- `/config set key:mark_label value:…` renames them (default **Legacy**)

### Numbers

Scores are written two ways in the sheet — `257,498` and `245,469k` — both
meaning about 250k. The importer treats a `k` as a multiplier only when the
number in front of it is small enough to have been meant that way, so `112k`
becomes 112,000 while `245,469k` stays 245,469.

### From a spreadsheet, inside Discord

```
/import   ← then drag your .xlsx or .csv onto Discord
```

The bot reads the file, tells you what it found (*"Tank — 87 people, 53
achievement columns → Tank"*), lists anything it will ignore, and waits for you
to press **Import**.

It already understands the layout you use: a sheet per role, a `GamerTag`
column, a `DiscordName` column, and `X` in an achievement column. `Score` and
`Parse` sheets are picked up too — `112k`, `98,400` and `1.2m` all parse
correctly.

> A bulk import is **not** covered by `/undo`, so the bot saves a full backup of
> the database right before every import. If it can't, the import doesn't run.

### Backups

`/export` gives you three shapes, and they are not interchangeable:

| Format | What it is |
| --- | --- |
| **Excel workbook** | The layout you already know — a sheet per role, `X` and `L` cells, plus Score, Parse and your `/guide` entries. This is the one `/import` reads back, so it is a working restore. |
| **CSV files** | A raw dump of every table, one file per table, zipped. For looking at, not for restoring. |
| **Raw database** | The live `.sqlite3` file. The most complete backup. It goes back the same way as the bot's own backups, below. |

The workbook round trip is covered by the test suite: export a database, read it
back into an empty one, and confirm the members, clears, legacy marks, Discord
links, scores, parses and guides all come back.

One thing changes on a re-import, by design: if a record ticks a hard mode
without the bosses it needs, the import fills those in. Your current file has
506 of them.

**The bot also backs itself up**, every day and right before every import, into
`data/backups` next to the database. It keeps the newest 14 daily and 10
pre-import copies, and `/status` says when the last one was made. To restore:
stop the bot, delete `unify.sqlite3-wal` and `unify.sqlite3-shm` from `data` if
they are there, copy a backup over `data/unify.sqlite3`, and start it again.
Skip the delete and the restore is quietly undone.

---

## Part 5 — Everyday use

### For members

| Command | What it does |
| --- | --- |
| `/me` | Your own achievement card, and anything of yours waiting on an officer |
| `/profile` | Look somebody up by gamertag or Discord name; **Scores & parses** and **Report a mistake** are buttons on the card |
| `/find` | Who has (and hasn't) cleared what — the group-building question |
| `/guide show` | CP builds, channel links, setups — leave the topic blank for everything |
| `/leaderboard` | Points, achievements, scores or parses |
| `/stats` | How the guild is doing overall |
| `/roster` | Everybody, paginated |
| `/register` | Ask to be linked, with a screenshot — or tap **Claim my gamertag** on the welcome card |
| `/help` | A menu, not a wall of text |

The profile card opens on a summary: a progress bar per trial you've actually
touched, everything untouched collapsed into one line, and your titles. Two
menus underneath switch role or open a single trial for the boss-by-boss list.

Members only see these commands in their `/` menu. Officer commands are hidden
from anyone without Manage Server; the officer guide says how to show them to an
officer role.

### For officers

| Command | What it does |
| --- | --- |
| `/status` | The whole setup in plain English, and anything broken |
| `/queue` | Everything waiting on an officer, approved in batches |
| `/member add` · `link` · `rename` · `merge` · `remove` | Roster; `merge` folds a duplicate record into the one to keep |
| `/achievement give` · `take` | Grant or remove — prerequisites handled |
| `/record score` · `/record parse` | Numbers |
| `/trial add` · `/achievement new` · `/achievement rename` | New content, no code |
| `/guide save` · `delete` | Edit CP builds, link lists and setups |
| `/import` · `/export` | Spreadsheets in and out |
| `/audit` | Every change, who made it, when |
| `/undo` | Reverse the last change (or `/undo 42` for a specific one) |
| `/sync check` · `all` · `member` | Hand out the Discord roles people have earned |
| `/config show` · `set` · `channel` · `roles` | Settings |

Still typing the old `!add_achievement [vcrgh][inkeddragonmami][healer]`? The bot
answers with the slash command filled in, here
`/achievement give member:inkeddragonmami role:healer achievements:vcrgh`, and
never runs it. Every old command is covered; the table is in the officer guide.

Every Monday the morning briefing adds who recorded what that week, and flags a
recorder whose work mostly went to the same few people.

---

## Building a group — `/find`

The question every raid lead asks on a Tuesday:

```
/find  has: vsshm  missing: vssgodslayer  role: DPS
```

> *"Every DPS who has cleared Sunspire hard mode but hasn't got Godslayer yet."*

- **has** — codes they must all have. Pick from the suggestions as you type; each
  pick is added to the line rather than replacing it.
- **missing** — codes they must *not* have yet
- **role** — only count clears done as Tank / Healer / DPS
- **min_parse** / **parse_label** — only people parsing above a number

Results lead with the most experienced, and a **Copy as @mentions** button gives
you the list as plain text you can paste into a ping. (It comes back in a code
block, so nobody gets pinged by accident.)

---

## Giving out roles automatically — `/sync`

Your Discord roles already say who has cleared what. Once mapping is done, the
bot can keep them that way by itself: earn Godslayer, get the Godslayer role.

It is **off** until you turn it on, because the first run can hand out a lot of
roles at once:

```
/sync check     ← always start here
/config set  key:role_sync  value:true
/sync all       ← shows a preview and waits for you to confirm
```

`/sync check` tells you the two things that actually go wrong:

1. Whether the bot has the **Manage Roles** permission
2. Which achievement roles sit **above** the bot in Server Settings → Roles

Discord will not let any bot hand out a role above its own. If `/sync check`
lists roles as *out of reach*, drag the bot's role above them and run it again.

After that, roles update by themselves whenever an achievement is recorded — from
the submissions channel, from `/achievement give`, and they come back off if an
achievement is removed. A bulk `/import` doesn't sync inline (that would be
thousands of role changes at once); it reminds you to run `/sync all` instead.

**Only roles that appear in `/map list` are ever touched.** Anything else a
member has — raid roles, colour roles, pings — the bot leaves completely alone.

---

## How the achievement chain works

Each achievement can require others. Grant the top one and everything below it
comes along:

```
godslayer  →  extinguisher  →  vssice + vssfire + vssnavi  →  vss
```

Removing works the other way: take away `vss` and everything that depended on it
goes too, so a record can never end up claiming a hard mode without the clear.

Points on the leaderboard follow the same idea — clear `1`, boss HM `3`,
full HM `5`, title `10`.

**New trial released?** No code, no restart:

```
/trial add        key:vnew  short:vNEW  name:The Next Trial  emoji:🗿
/achievement new  trial:vNEW  key:vnew    name:Veteran The Next Trial  kind:Trial clear
/achievement new  trial:vNEW  key:vnewhm  name:The Next Trial HM  kind:Full hard mode  requires:vnew
/map role         role:@vNEW HM
```

---

## Guild reference — `/guide`

The CP builds, channel directories and setups the old bot served with `!cp`,
`!link`, `!setup`, `!craft` and `!farming` all live here, and officers edit them
in Discord instead of writing SQL.

```
/guide show   topic: cp · 2100dps      ← one search box across every category
/guide show                            ← no topic: everything, grouped
/guide save   category: cp  topic: magcro    ← opens a text box for the build
/guide delete topic: cp · magcro
```

`/guide save` opens a proper multi-line text box, so a full CP build pastes in
as-is. Your 60 existing entries come across with the migration.

---

## Settings reference

`/config show` lists all of these with their current values, grouped by what
they're for.

| Key | What it controls |
| --- | --- |
| `guild_name`, `brand_color`, `logo_url` | Branding on every embed |
| `submissions_channel` | Channel the bot watches |
| `audit_channel` | Where changes are logged |
| `welcome_channel` | Welcome card when someone joins |
| `reports_channel` | Weekly report + backup |
| `admin_roles` | Who can change data |
| `viewer_roles` | Who can look people up (empty = everyone) |
| `submission_mode` | `review` or `trusted` |
| `notify_dm` | DM members when they earn something |
| `mark_label` | What the `L` marker from the old sheet means |
| `role_sync` | Hand out Discord roles automatically when achievements are earned |
| `recorder_roles` | May record for others, never for themselves |
| `registration` · `member_submissions` | What members may *request* (never write) |
| `activity_channel` · `problems_channel` | Digest log, and the log that needs a human |
| `evidence_channel` | The bot's copies of the screenshots behind instant recordings (empty = the admin log) |
| `digest_minutes` · `briefing_hour` · `audit_days` | Digest cadence, morning briefing, retention |
| `report_day`, `report_hour` | Weekly report schedule (UTC, `off` to disable) |

---

## If something goes wrong

Start with `/status` — it names most of these for you.

| Symptom | Fix |
| --- | --- |
| Slash commands don't appear | Check `GUILD_ID` in `.env`, then restart the bot. Without it commands take up to an hour to show up. |
| The bot ignores the submissions channel | `/status` — is `submissions_channel` set, and can the bot see and reply there? Is **Message Content Intent** on in the developer portal? |
| Every post says *"Not on the roster"* | Nobody is linked yet. Run `/member match`. |
| A raid lead's post waited anyway | The card says why: no screenshot, an edited post, their own line, or a new guild best. |
| A claim says it *matches 2 roster entries* | `/member merge` the two records, then approve the claim. |
| "I don't know what @X means yet" | `/map role` on that role, or press the button in the message. |
| "I couldn't tell who this is for" | `/member add` them, or `/member link` their gamertag to their Discord account. |
| Wrong data got in | `/undo`. For something older, `/audit` to find the number, then `/undo 42`. |
| The bot says *"Something went wrong on my side"* with a reference like `E-7F3A` | The officers' problems channel has a card with the same reference and a file attached. Pass that file to whoever maintains the bot. |
| The bot stops as soon as it starts | Read the last lines it printed: a missing or rejected token and the two intents each get a plain-English fix. |
| An achievement's name is wrong | `/achievement rename` — the seed names are a starting point, not gospel. |
| *"that Discord account is already X"* | Two gamertags are pointing at one Discord account. Nothing was overwritten — decide which is right, then `/member rename` or `/member link`. |
| An import skipped a column | It's listed in the preview under *Columns I'll ignore*. Add it with `/achievement new`, then import again. |

---

## Checking it still works after a change

```bash
pip install -r requirements-dev.txt        # once
python -m pyflakes unify tools tests main.py
python tests/smoke.py -q                   # every check, about 2 seconds
python tests/smoke.py -k merge             # only the tests with "merge" in their name
```

No Discord connection or token is needed. The suite covers the whole command
tree, the channel reader, the review queue, imports and exports, and the
migration from the old bot's database, and it checks that this README and both
guides only name commands and settings that exist. A
test that crashes or hangs is reported as a failure and the rest still run. The
same two commands run on every push.

**Changing the code, or asking a coding agent to?** Start with
[`CLAUDE.md`](CLAUDE.md): the rules the data depends on, where everything lives,
and what to update when you add a command, a setting or a button.

## Layout

```
main.py                  start here
CLAUDE.md                for developers and coding agents: rules, map, how to add things
unify/
  bot.py                 bot object, audit relay, error handling
  errors.py              one path for anything that breaks: reference codes
  db.py                  schema + query helpers
  store.py               members, grants, scores, audit/undo
  parsing.py             reads an achievement post
  importer.py            reads a spreadsheet
  rolesync.py            works out which Discord roles somebody should hold
  embeds.py  views.py    everything you see
  cogs/                  one file per area
  data/catalog.json      seed trials and achievements (edited in Discord after first run)
tools/migrate_legacy.py  old database.db -> new schema
tools/verify_migration.py  proves the migration lost nothing
tests/smoke.py           offline checks
requirements-dev.txt     what the checks need, on top of requirements.txt
```
