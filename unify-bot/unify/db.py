"""SQLite layer. One connection, WAL, plain helpers - no ORM needed at this size."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import aiosqlite

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS trials (
    key    TEXT PRIMARY KEY,
    name   TEXT NOT NULL,
    short  TEXT NOT NULL,
    emoji  TEXT NOT NULL DEFAULT '',
    sort   INTEGER NOT NULL DEFAULT 0,
    scored INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS achievements (
    key       TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    trial_key TEXT NOT NULL REFERENCES trials(key) ON DELETE CASCADE,
    kind      TEXT NOT NULL DEFAULT 'boss',   -- clear | boss | hm | title
    sort      INTEGER NOT NULL DEFAULT 0,
    requires  TEXT NOT NULL DEFAULT ''        -- space separated achievement keys
);

CREATE TABLE IF NOT EXISTS members (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    discord_id INTEGER UNIQUE,
    gamertag    TEXT NOT NULL COLLATE NOCASE UNIQUE,
    legacy_name TEXT NOT NULL DEFAULT '',   -- DiscordName as it appeared in the old sheet
    active      INTEGER NOT NULL DEFAULT 1,
    left_server INTEGER NOT NULL DEFAULT 0, -- 1 when leaving the server switched them off
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS member_achievements (
    member_id       INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    role            TEXT NOT NULL,            -- tank | healer | dps | account
    achievement_key TEXT NOT NULL REFERENCES achievements(key) ON DELETE CASCADE,
    mark            TEXT NOT NULL DEFAULT 'X',   -- 'X' cleared, 'L' legacy (pre account-wide)
    granted_at      TEXT NOT NULL DEFAULT (datetime('now')),
    granted_by      INTEGER,
    PRIMARY KEY (member_id, role, achievement_key)
);

CREATE TABLE IF NOT EXISTS scores (
    member_id   INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    trial_key   TEXT NOT NULL REFERENCES trials(key) ON DELETE CASCADE,
    score       INTEGER NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    recorded_by INTEGER,
    PRIMARY KEY (member_id, trial_key)
);

CREATE TABLE IF NOT EXISTS parses (
    member_id   INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    label       TEXT NOT NULL COLLATE NOCASE,
    dps         INTEGER NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    recorded_by INTEGER,
    PRIMARY KEY (member_id, label)
);

CREATE TABLE IF NOT EXISTS guides (
    category   TEXT NOT NULL COLLATE NOCASE,
    topic      TEXT NOT NULL COLLATE NOCASE,
    body       TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_by INTEGER,
    PRIMARY KEY (category, topic)
);

CREATE TABLE IF NOT EXISTS role_map (
    discord_role_id INTEGER PRIMARY KEY,
    kind            TEXT NOT NULL,   -- achievement | role
    value           TEXT NOT NULL,
    label           TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL DEFAULT (datetime('now')),
    actor_id   INTEGER,
    actor_name TEXT NOT NULL DEFAULT '',
    action     TEXT NOT NULL,
    summary    TEXT NOT NULL,
    undo       TEXT,
    undone     INTEGER NOT NULL DEFAULT 0,
    evidence   TEXT NOT NULL DEFAULT ''   -- link to the screenshot behind this change
);

CREATE TABLE IF NOT EXISTS pending_submissions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id   INTEGER UNIQUE,
    channel_id   INTEGER,
    source_url   TEXT NOT NULL DEFAULT '',
    submitter_id INTEGER,
    member_id    INTEGER REFERENCES members(id) ON DELETE CASCADE,
    role         TEXT NOT NULL DEFAULT '',
    keys         TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'pending',
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS requests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL,                          -- achievements|register|score|parse
    status       TEXT NOT NULL DEFAULT 'pending',        -- pending|approved|rejected
    requester_id INTEGER NOT NULL,                       -- who asked
    member_id    INTEGER REFERENCES members(id) ON DELETE CASCADE,
    subject      TEXT NOT NULL DEFAULT '',               -- gamertag, when no member row yet
    role         TEXT NOT NULL DEFAULT '',
    payload      TEXT NOT NULL DEFAULT '{}',             -- JSON, shaped by kind
    proof_url    TEXT NOT NULL DEFAULT '',
    source_url   TEXT NOT NULL DEFAULT '',
    message_id   INTEGER UNIQUE,                         -- the review card, once posted
    channel_id   INTEGER,
    note         TEXT NOT NULL DEFAULT '',               -- why it needs a human
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    decided_by   INTEGER,
    decided_at   TEXT
);

CREATE INDEX IF NOT EXISTS idx_req_status ON requests(status, id);
CREATE INDEX IF NOT EXISTS idx_ma_member ON member_achievements(member_id);
CREATE INDEX IF NOT EXISTS idx_ma_key    ON member_achievements(achievement_key);
CREATE INDEX IF NOT EXISTS idx_audit_ts  ON audit_log(ts DESC);
"""


class Database:
    def __init__(self, path: str):
        self.path = Path(path)
        self.conn: aiosqlite.Connection | None = None
        # One connection is shared by every command, so writes take a turn each -
        # otherwise two overlapping batches can commit half of each other's work.
        self._writing = asyncio.Lock()

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.executescript(SCHEMA)
        await self._add_missing_columns()
        await self._carry_over_pending()
        # `auto` let anyone's post apply and no longer exists. A server still on
        # it moves to `trusted`, so members' posts wait for an officer.
        await self.conn.execute(
            "UPDATE settings SET value = ? WHERE key = 'submission_mode' AND value = ?",
            (json.dumps("trusted"), json.dumps("auto")))
        await self.conn.commit()

    async def _carry_over_pending(self) -> None:
        """Submissions awaiting review used to live in their own table. Move any
        that are still waiting into the unified queue rather than dropping them."""
        if await self.val("SELECT value FROM settings WHERE key = '_pending_migrated'"):
            return
        rows = await self.all("SELECT * FROM pending_submissions WHERE status = 'pending'")
        for r in rows:
            await self.conn.execute(
                "INSERT OR IGNORE INTO requests"
                "(kind, requester_id, member_id, role, payload, source_url, "
                " message_id, channel_id, created_at) "
                "VALUES('achievements',?,?,?,?,?,?,?,?)",
                (r["submitter_id"], r["member_id"], r["role"], r["keys"] or "[]",
                 r["source_url"], r["message_id"], r["channel_id"], r["created_at"]))
        await self.conn.execute(
            "INSERT OR REPLACE INTO settings(key, value) VALUES('_pending_migrated', ?)",
            (json.dumps(len(rows)),))

    async def _add_missing_columns(self) -> None:
        """CREATE TABLE IF NOT EXISTS won't add a column to a database that
        already exists, so new columns are applied here instead."""
        for table, column, ddl in (
            ("member_achievements", "mark", "mark TEXT NOT NULL DEFAULT 'X'"),
            ("members", "legacy_name", "legacy_name TEXT NOT NULL DEFAULT ''"),
            ("members", "left_server", "left_server INTEGER NOT NULL DEFAULT 0"),
            ("audit_log", "evidence", "evidence TEXT NOT NULL DEFAULT ''"),
        ):
            have = {r[1] for r in await self.all(f"PRAGMA table_info({table})")}
            if column not in have:
                await self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()

    # --- tiny query helpers -------------------------------------------------
    async def all(self, sql: str, args: Sequence[Any] = ()) -> list[aiosqlite.Row]:
        async with self.conn.execute(sql, args) as cur:
            return list(await cur.fetchall())

    async def one(self, sql: str, args: Sequence[Any] = ()) -> aiosqlite.Row | None:
        async with self.conn.execute(sql, args) as cur:
            return await cur.fetchone()

    async def val(self, sql: str, args: Sequence[Any] = (), default: Any = None) -> Any:
        """No row, or a NULL in the first column, both mean `default`."""
        row = await self.one(sql, args)
        return default if row is None or row[0] is None else row[0]

    async def run(self, sql: str, args: Sequence[Any] = ()) -> aiosqlite.Cursor:
        async with self._writing:
            cur = await self.conn.execute(sql, args)
            await self.conn.commit()
            return cur

    async def run_many(self, statements: Iterable[tuple[str, Sequence[Any]]]) -> None:
        """All or nothing: a failure part-way through leaves no half-done change
        behind for the next write to commit."""
        async with self._writing:
            try:
                for sql, args in statements:
                    await self.conn.execute(sql, args)
            except Exception:
                await self.conn.rollback()
                raise
            await self.conn.commit()

    # --- backups ------------------------------------------------------------
    @property
    def backup_folder(self) -> Path:
        return self.path.parent / "backups"

    async def backup(self, label: str, keep: int) -> Path:
        """A full copy of the database in data/backups, consistent even while the bot
        is running. Only the newest `keep` copies with this label are kept.

        Restoring is: stop the bot, delete unify.sqlite3-wal and unify.sqlite3-shm
        if they exist (left in place, SQLite replays them over the copy and quietly
        undoes the restore), copy one over data/unify.sqlite3, start it."""
        folder = self.backup_folder
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S-%f")   # sorts by time
        target = folder / f"{label}-{stamp}.sqlite3"
        async with self._writing:          # never mid-way through somebody's change
            await self.conn.execute("VACUUM INTO ?", (str(target),))
        for old in sorted(folder.glob(f"{label}-*.sqlite3"))[:-keep]:
            old.unlink()
        return target

    # --- settings -----------------------------------------------------------
    async def get_setting(self, key: str, default: Any = None) -> Any:
        raw = await self.val("SELECT value FROM settings WHERE key = ?", (key,))
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    async def set_setting(self, key: str, value: Any) -> None:
        await self.run(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )

    async def seed_catalog(self, catalog: dict) -> None:
        """Insert catalog rows that don't exist yet. Never overwrites admin edits."""
        for t in catalog["trials"]:
            await self.conn.execute(
                "INSERT OR IGNORE INTO trials(key, name, short, emoji, sort, scored) "
                "VALUES(?,?,?,?,?,?)",
                (t["key"], t["name"], t["short"], t.get("emoji", ""), t.get("sort", 0),
                 t.get("scored", 1)),
            )
        for a in catalog["achievements"]:
            await self.conn.execute(
                "INSERT OR IGNORE INTO achievements(key, name, trial_key, kind, sort, requires) "
                "VALUES(?,?,?,?,?,?)",
                (a["key"], a["name"], a["trial"], a.get("kind", "boss"), a.get("sort", 0),
                 a.get("requires", "")),
            )
        await self.conn.commit()
