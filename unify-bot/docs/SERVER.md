# Running the bot on an AWS server

This puts the bot on a small server of its own at Amazon Web Services (AWS). It
runs day and night, and starts itself again after a crash or a reboot. Setting it
up takes about 30 minutes, once. Every command below is meant to be copied and
pasted.

> **Only one copy of the bot, ever.** Two copies both read every post, so members
> get two answers and the records split into two databases that disagree. Before
> you start the bot here, turn off the old bot, and any copy you tried out on
> your own computer.

## What you need first

- **The bot account, invited to your server.** Follow *The bot account* and
  *Inviting it* under [1. Install](ADMIN_GUIDE.md#1-install-once-by-one-person)
  in the officer guide. Keep the bot token to hand.
- **Your server's ID.** In Discord, right-click the server icon, then
  **Copy Server ID**.
- **If you're moving from the old bot:** the newest copy of its `database.db`,
  taken *after* you turned the old bot off. Anything recorded after the copy was
  taken won't come across.
- **A quiet hour.** Posts made while no bot is running are never read, so tell
  members to hold their posts until you say the new bot is up.
- **An AWS account,** with multi-factor sign-in turned on. Whoever gets into the
  account gets the bot and every record.

---

## 1. Make the server

1. Sign in at <https://lightsail.aws.amazon.com> and press **Create instance**.
2. Pick a region near you, then **Linux/Unix**, then **OS Only**, then
   **Ubuntu 24.04 LTS**.
3. For the plan, keep **Dual-stack** selected, not IPv6-only: downloading the bot
   needs the older kind of address. Pick the plan with **2 GB** of memory.
4. Name it `unify-bot` and press **Create instance**. Wait until it says
   **Running**.
5. Open it, go to the **Snapshots** tab and turn on **Automatic snapshots**. AWS
   then keeps a copy of the whole server from each of the last 7 days.
6. On the **Networking** tab you can delete the **HTTP** rule. The bot needs no
   open ports: it calls Discord, and nothing calls it. Leave **SSH** alone.

## 2. Install Docker

On the server's page, press **Connect using SSH**. A terminal opens in your
browser. Paste each block below into it and press Enter. If pasting doesn't
work, use the clipboard icon at the bottom of that window.

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER
```

Close the terminal window and press **Connect using SSH** again, so the last line
takes effect. Then check:

```bash
docker ps
```

It should print a single line of headings, starting `CONTAINER ID`. If it says
*permission denied*, close the window and connect again.

## 3. Get the bot and give it its token

```bash
git clone --branch claude/unify-bot-rewrite-edx8o2 https://github.com/tesfai37/andrej-karpathy-skills.git unify
cd unify/unify-bot
mkdir -p data
cp .env.example .env
chmod 600 .env
nano .env
```

> Once the bot has been merged into the repository's main branch, leave out
> `--branch claude/unify-bot-rewrite-edx8o2`.

`nano` is a text editor. Fill in the two lines:

| Line | What to put there |
| --- | --- |
| `DISCORD_TOKEN=` | the bot token |
| `GUILD_ID=` | your server's ID |

To save and leave, press **Ctrl+X**, then **Y**, then **Enter**. The `chmod 600`
line made the file readable by you alone, because the token is the key to the bot.

## 4. Bring the old records across

Skip this step if you're starting with no records.

1. **Copy the old `database.db` to the server.** On the Lightsail **Account**
   page, under **SSH keys**, download the default key for your server's region.
   Put it in the same folder as `database.db` on your own computer. Open
   PowerShell (Windows) or Terminal (Mac) in that folder and run this, with your
   key's file name and your server's public IP address from its Lightsail page:

   ```bash
   scp -i LightsailDefaultKey-us-east-1.pem database.db ubuntu@203.0.113.10:unify/unify-bot/data/
   ```

   On a Mac, run `chmod 400 LightsailDefaultKey-us-east-1.pem` once first.

2. **Move the records and prove nothing was lost.** Back in the server's terminal:

   ```bash
   docker compose build
   docker compose run --rm unify-bot python tools/migrate_legacy.py data/database.db
   docker compose run --rm unify-bot python tools/verify_migration.py data/database.db data/unify.sqlite3
   ```

   The first command prints a report of what moved and what it skipped. The
   officer guide explains each line under
   [From the old database](ADMIN_GUIDE.md#from-the-old-database). The second
   must end with `OVERALL: every cell accounted for`. If it doesn't, stop here
   and don't start the bot.

## 5. Test it, then start it

```bash
docker compose build
docker compose run --rm unify-bot python tests/smoke.py -q
```

The last line must say `all … checks passed`. That tests the whole bot inside the
exact package that is about to run. Now start it, and watch it come up:

```bash
docker compose up -d
docker compose logs -f
```

Within a few seconds you should see `commands synced`, then
`logged in as Unify#1234`. Press **Ctrl+C** to stop watching. The bot keeps
running.

If the same few lines keep repeating instead, they say what's wrong in plain
words: the token, the two intents, the server ID, or an invite that was missing
`applications.commands`. Fix that, then run `docker compose up -d --force-recreate`.

## 6. Check it looks after itself

Do both of these now, before anything is set up, while nothing can be lost.

**It comes back after a reboot.**

```bash
sudo reboot
```

Wait a minute, press **Connect using SSH** again, and run:

```bash
cd ~/unify/unify-bot
docker compose ps
```

The bot's line should say **Up**.

**A backup really restores.** About a minute after its first start, the bot saves
its first daily copy into `data/backups`. Put it back with the steps under
[Restoring a backup](#restoring-a-backup), then run `docker compose ps` again.
Doing it once now means you've done it before on the day it matters.

## 7. Finish in Discord

1. Run `/setup`, then `/map auto`. The officer guide walks through both, in
   [2. Set it up](ADMIN_GUIDE.md#2-set-it-up--setup) and
   [3. Teach it your roles](ADMIN_GUIDE.md#3-teach-it-your-roles).
2. Run `/status` and fix anything it lists.
3. If you moved the old records, carry on with steps 5 to 8 of
   [Switching over from the old bot](ADMIN_GUIDE.md#switching-over-from-the-old-bot).
4. Choose a channel for the weekly Excel copy, so a copy of every record also
   lives outside the server:

   ```
   /config channel key:reports_channel channel:#bot-reports
   ```

That's it. The bot now keeps three kinds of copy: its own daily copy on the
server, the weekly Excel file in Discord, and AWS's daily snapshot of the whole
server.

---

## Updating the bot

```bash
cd ~/unify/unify-bot
git pull
docker compose build --pull
docker compose run --rm unify-bot python tests/smoke.py -q
```

Only if the last line says `all … checks passed`, switch to the new version:

```bash
docker compose up -d
docker image prune -f
```

The old version keeps running right up to the switch, and the bot is away for a
few seconds while it happens. If the checks fail, stop there: the running bot
hasn't been touched. The last line clears out the previous version, so old
versions don't slowly fill the disk.

Don't change any file on the server except `.env`, or `git pull` will refuse to
update.

## Restoring a backup

The bot saves a copy of its database every day, keeping the newest 14, and right
before every `/import`. They are all in `data/backups`:

```bash
cd ~/unify/unify-bot
ls data/backups
```

Each name ends with the date and time the copy was made (UTC), so the newest of
each kind is at the bottom. Put the one you want where `NAME` is, in the fourth
line:

```bash
docker compose stop
sudo cp data/unify.sqlite3 data/replaced-$(date +%Y-%m-%d-%H%M).sqlite3
sudo rm -f data/unify.sqlite3-wal data/unify.sqlite3-shm
sudo cp data/backups/NAME data/unify.sqlite3
docker compose start
```

- The second line keeps the database you're replacing, in case you picked the
  wrong copy.
- The third line matters. Those two files belong to the database you're
  replacing. Left in place, they quietly undo the restore.

A raw database from `/export` goes back the same way. Copy it into `data` first,
with `scp` as in step 4. Then, in the fourth line, write `data/` and its name
where it says `data/backups/NAME`.

## When something goes wrong

| What you see | What to do |
| --- | --- |
| A `docker` command says *permission denied* | Close the terminal and connect again (step 2). |
| `docker compose logs` repeats the same message | It says what to fix. Fix it, then `docker compose up -d --force-recreate`. |
| Every post gets two answers | Two copies of the bot are running. Turn the other one off: the old bot, or a copy on somebody's computer. |
| A post made while the bot was restarting got no answer | The bot doesn't read posts from while it was away. Ask the poster to post again. |
| `git pull` says the branch can't be found | The bot was merged into main. Run `git checkout main`, then update as usual. |
| The whole server is gone | On the **Snapshots** tab, create a new instance from the newest snapshot. The bot starts by itself, as it was on that day. If the old server is still running, delete it first, so only one copy runs. |
| Anything inside Discord | See [When something goes wrong](ADMIN_GUIDE.md#11-when-something-goes-wrong) in the officer guide. |

## Somewhere other than Lightsail

Any Linux machine with Docker runs the bot the same way, from step 2 on. On EC2,
a `t3.small` with Ubuntu 24.04 LTS does the job. Allow only SSH in its security
group. For the daily copy of the whole server, use Data Lifecycle Manager to
take EBS snapshots on a schedule.
