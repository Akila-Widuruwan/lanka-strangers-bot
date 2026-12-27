"""SQLite persistence layer (aiosqlite)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiosqlite

from .media import MEDIA_KEYS

# A user counts as "online now" if they interacted with the bot within this window.
ONLINE_WINDOW_SECONDS = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    gender TEXT CHECK (gender IN ('girl', 'boy', 'other')),
    pref TEXT NOT NULL DEFAULT 'any' CHECK (pref IN ('any', 'girl', 'boy')),
    age INTEGER,
    age_pending INTEGER NOT NULL DEFAULT 0,
    searches_left INTEGER,
    searches_date TEXT,
    verified_at TEXT,
    rules_accepted_at TEXT,
    referred_by INTEGER,
    referral_rewarded INTEGER NOT NULL DEFAULT 0,
    premium_until TEXT,
    banned_at TEXT,
    ban_reason TEXT,
    last_seen_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS queue (
    user_id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_a INTEGER NOT NULL,
    user_b INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    ended_by INTEGER,
    end_reason TEXT
);

CREATE TABLE IF NOT EXISTS active_chats (
    user_id INTEGER PRIMARY KEY,
    partner_id INTEGER NOT NULL,
    session_id INTEGER NOT NULL,
    started_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS relayed_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    receiver_id INTEGER NOT NULL,
    sender_msg_id INTEGER NOT NULL,
    receiver_msg_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (sender_id, sender_msg_id)
);
CREATE INDEX IF NOT EXISTS idx_relayed_lookup
    ON relayed_messages (session_id, sender_id, id);

CREATE TABLE IF NOT EXISTS media_settings (
    user_id INTEGER PRIMARY KEY,
    stickers INTEGER NOT NULL DEFAULT 1,
    gifs INTEGER NOT NULL DEFAULT 1,
    photos INTEGER NOT NULL DEFAULT 1,
    videos INTEGER NOT NULL DEFAULT 1,
    voice INTEGER NOT NULL DEFAULT 1,
    round_videos INTEGER NOT NULL DEFAULT 1,
    audio INTEGER NOT NULL DEFAULT 1,
    files INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS blocks (
    blocker_id INTEGER NOT NULL,
    blocked_id INTEGER NOT NULL,
    blocked_username TEXT,
    blocked_name TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (blocker_id, blocked_id)
);

CREATE TABLE IF NOT EXISTS feedback (
    session_id INTEGER NOT NULL,
    rater_id INTEGER NOT NULL,
    partner_id INTEGER NOT NULL,
    rating TEXT NOT NULL CHECK (rating IN ('like', 'dislike')),
    created_at TEXT NOT NULL,
    PRIMARY KEY (session_id, rater_id)
);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter_id INTEGER NOT NULL,
    reported_id INTEGER NOT NULL,
    session_id INTEGER,
    reason TEXT NOT NULL,
    details TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    resolved_by INTEGER
);
CREATE INDEX IF NOT EXISTS idx_reports_status ON reports (status, created_at);

CREATE TABLE IF NOT EXISTS referrals (
    invited_id INTEGER PRIMARY KEY,
    inviter_id INTEGER NOT NULL,
    reward INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    charge_id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    currency TEXT NOT NULL,
    days INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

-- Ephemeral gate challenges from the old multiple-choice captcha are no longer used.
DROP TABLE IF EXISTS captcha_challenges;

CREATE TABLE IF NOT EXISTS gate_challenges (
    user_id INTEGER PRIMARY KEY,
    question TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    created_at TEXT NOT NULL
);
"""


def utcnow() -> str:
    """Current UTC time as a sortable ISO-8601 string."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def _parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self.conn: aiosqlite.Connection | None = None

    @property
    def db(self) -> aiosqlite.Connection:
        if self.conn is None:
            raise RuntimeError("Database.connect() must be awaited first.")
        return self.conn

    async def connect(self) -> None:
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA foreign_keys = ON")
        await self.conn.execute("PRAGMA busy_timeout = 5000")
        if self.path != ":memory:":
            # Fetch and close the cursor: an open pragma statement keeps a schema
            # lock that makes DROP TABLE in SCHEMA fail with "table is locked".
            async with self.conn.execute("PRAGMA journal_mode = WAL") as cur:
                await cur.fetchone()
        await self.conn.executescript(SCHEMA)
        await self.conn.commit()
        await self._ensure_columns()

    async def _ensure_columns(self) -> None:
        """Add columns introduced after the first release to existing databases."""
        async with self.db.execute("PRAGMA table_info(users)") as cur:
            columns = {row["name"] for row in await cur.fetchall()}
        additions = {
            "last_seen_at": "TEXT",
            "age": "INTEGER",
            "age_pending": "INTEGER NOT NULL DEFAULT 0",
            "searches_left": "INTEGER",
            "searches_date": "TEXT",
        }
        changed = False
        for name, ddl in additions.items():
            if name not in columns:
                await self.db.execute(f"ALTER TABLE users ADD COLUMN {name} {ddl}")
                changed = True
        if changed:
            await self.db.commit()

    async def close(self) -> None:
        if self.conn is not None:
            await self.conn.close()
            self.conn = None

    async def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        async with self.db.execute(sql, params) as cur:
            row = await cur.fetchone()
        return dict(row) if row is not None else None

    async def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        async with self.db.execute(sql, params) as cur:
            rows = await cur.fetchall()
        return [dict(row) for row in rows]

    async def _execute(
        self, sql: str, params: tuple[Any, ...] = (), *, commit: bool = True
    ) -> tuple[int, int | None]:
        cur = await self.db.execute(sql, params)
        try:
            rowcount = cur.rowcount
            lastrowid = cur.lastrowid
        finally:
            await cur.close()
        if commit:
            await self.db.commit()
        return rowcount, lastrowid

    # ------------------------------------------------------------------ users
    async def upsert_user(
        self, user_id: int, username: str | None, first_name: str | None
    ) -> dict[str, Any]:
        now = utcnow()
        await self._execute(
            """
            INSERT INTO users (user_id, username, first_name, last_seen_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_seen_at = excluded.last_seen_at,
                updated_at = excluded.updated_at
            """,
            (user_id, username, first_name, now, now, now),
        )
        user = await self.get_user(user_id)
        assert user is not None
        return user

    async def touch_user(self, user_id: int, now: str | None = None) -> None:
        """Record that a user was just active (drives the admin online counter)."""
        await self._execute(
            "UPDATE users SET last_seen_at = ? WHERE user_id = ?",
            (now or utcnow(), user_id),
        )

    async def get_user(self, user_id: int) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))

    async def accept_rules(self, user_id: int) -> None:
        now = utcnow()
        await self._execute(
            """
            UPDATE users
            SET rules_accepted_at = COALESCE(rules_accepted_at, ?), updated_at = ?
            WHERE user_id = ?
            """,
            (now, now, user_id),
        )

    async def set_referred_by(self, invitee_id: int, inviter_id: int) -> bool:
        rowcount, _ = await self._execute(
            """
            UPDATE users
            SET referred_by = ?, updated_at = ?
            WHERE user_id = ? AND referred_by IS NULL AND verified_at IS NULL
            """,
            (inviter_id, utcnow(), invitee_id),
        )
        return rowcount > 0

    async def mark_verified(self, user_id: int) -> None:
        """Mark a user as having passed the AI Sri Lanka check."""
        now = utcnow()
        await self._execute(
            "UPDATE users SET verified_at = ?, updated_at = ? WHERE user_id = ?",
            (now, now, user_id),
        )

    async def save_gate_challenge(
        self, user_id: int, question: str, *, attempts: int = 0
    ) -> None:
        """Store the open question the user must answer next."""
        await self._execute(
            """
            INSERT INTO gate_challenges (user_id, question, attempts, locked_until, created_at)
            VALUES (?, ?, ?, NULL, ?)
            ON CONFLICT (user_id) DO UPDATE SET
                question = excluded.question,
                attempts = excluded.attempts,
                locked_until = NULL,
                created_at = excluded.created_at
            """,
            (user_id, question, attempts, utcnow()),
        )

    async def get_gate_challenge(self, user_id: int) -> dict[str, Any] | None:
        return await self._fetchone(
            "SELECT * FROM gate_challenges WHERE user_id = ?", (user_id,)
        )

    async def lock_gate(self, user_id: int, until: str) -> None:
        """Temporarily block further gate attempts until the given UTC timestamp."""
        await self._execute(
            "UPDATE gate_challenges SET locked_until = ?, created_at = ? WHERE user_id = ?",
            (until, utcnow(), user_id),
        )

    async def delete_gate_challenge(self, user_id: int) -> None:
        await self._execute("DELETE FROM gate_challenges WHERE user_id = ?", (user_id,))

    async def set_gender(self, user_id: int, gender: str) -> None:
        await self._execute(
            "UPDATE users SET gender = ?, updated_at = ? WHERE user_id = ?",
            (gender, utcnow(), user_id),
        )

    async def set_pref(self, user_id: int, pref: str) -> None:
        await self._execute(
            "UPDATE users SET pref = ?, updated_at = ? WHERE user_id = ?",
            (pref, utcnow(), user_id),
        )

    async def set_age(self, user_id: int, age: int) -> None:
        """Save the user's age and clear the 'waiting for age' flag."""
        await self._execute(
            "UPDATE users SET age = ?, age_pending = 0, updated_at = ? WHERE user_id = ?",
            (int(age), utcnow(), user_id),
        )

    async def set_age_pending(self, user_id: int, pending: bool) -> None:
        """Remember whether the bot is waiting for this user to send their age."""
        await self._execute(
            "UPDATE users SET age_pending = ? WHERE user_id = ?",
            (int(pending), user_id),
        )

    # ------------------------------------------------------- daily searches
    async def get_daily_searches(self, user_id: int, day: str, limit: int) -> int:
        """Remaining searches for `day`, resetting to `limit` when the day changes."""
        user = await self.get_user(user_id)
        if user is None:
            return 0
        if user.get("searches_date") == day and user.get("searches_left") is not None:
            return int(user["searches_left"])
        await self._execute(
            "UPDATE users SET searches_left = ?, searches_date = ? WHERE user_id = ?",
            (limit, day, user_id),
        )
        return limit

    async def spend_search(self, user_id: int, day: str, limit: int) -> int | None:
        """Spend one search for `day`; returns the remaining count or None if empty."""
        left = await self.get_daily_searches(user_id, day, limit)
        if left <= 0:
            return None
        new_left = left - 1
        await self._execute(
            "UPDATE users SET searches_left = ?, searches_date = ? WHERE user_id = ?",
            (new_left, day, user_id),
        )
        return new_left

    async def adjust_searches(self, user_id: int, day: str, limit: int, delta: int) -> int:
        """Add or subtract searches for `day` (never below 0); returns the new count."""
        left = await self.get_daily_searches(user_id, day, limit)
        new_left = max(0, left + delta)
        await self._execute(
            "UPDATE users SET searches_left = ?, searches_date = ? WHERE user_id = ?",
            (new_left, day, user_id),
        )
        return new_left

    async def ban_user(self, user_id: int, reason: str | None) -> bool:
        now = utcnow()
        rowcount, _ = await self._execute(
            "UPDATE users SET banned_at = ?, ban_reason = ?, updated_at = ? WHERE user_id = ?",
            (now, reason, now, user_id),
        )
        return rowcount > 0

    async def unban_user(self, user_id: int) -> bool:
        now = utcnow()
        rowcount, _ = await self._execute(
            "UPDATE users SET banned_at = NULL, ban_reason = NULL, updated_at = ? WHERE user_id = ?",
            (now, user_id),
        )
        return rowcount > 0

    # ------------------------------------------------------------------ queue
    async def add_to_queue(self, user_id: int, now: str | None = None) -> bool:
        rowcount, _ = await self._execute(
            "INSERT OR IGNORE INTO queue (user_id, created_at) VALUES (?, ?)",
            (user_id, now or utcnow()),
        )
        return rowcount > 0

    async def remove_from_queue(self, user_id: int) -> bool:
        rowcount, _ = await self._execute("DELETE FROM queue WHERE user_id = ?", (user_id,))
        return rowcount > 0

    async def is_queued(self, user_id: int) -> bool:
        row = await self._fetchone("SELECT 1 AS ok FROM queue WHERE user_id = ?", (user_id,))
        return row is not None

    async def queue_count(self) -> int:
        row = await self._fetchone("SELECT COUNT(*) AS c FROM queue")
        return int(row["c"]) if row else 0

    async def list_queue_candidates(self, user_id: int, now: str) -> list[dict[str, Any]]:
        return await self._fetchall(
            """
            SELECT q.user_id, q.created_at AS queued_at,
                   u.username, u.first_name, u.gender, u.pref,
                   u.premium_until, u.verified_at, u.banned_at
            FROM queue q
            JOIN users u ON u.user_id = q.user_id
            WHERE q.user_id != ?
              AND u.verified_at IS NOT NULL
              AND u.banned_at IS NULL
              AND NOT EXISTS (SELECT 1 FROM active_chats ac WHERE ac.user_id = q.user_id)
              AND NOT EXISTS (
                  SELECT 1 FROM blocks b
                  WHERE (b.blocker_id = ? AND b.blocked_id = q.user_id)
                     OR (b.blocker_id = q.user_id AND b.blocked_id = ?)
              )
            ORDER BY
                CASE WHEN u.premium_until IS NOT NULL AND u.premium_until > ? THEN 0 ELSE 1 END,
                q.created_at ASC,
                q.user_id ASC
            """,
            (user_id, user_id, user_id, now),
        )

    # ------------------------------------------------------- chats and sessions
    async def get_active_chat(self, user_id: int) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM active_chats WHERE user_id = ?", (user_id,))

    async def get_session(self, session_id: int) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM chat_sessions WHERE id = ?", (session_id,))

    async def create_match(self, user_a: int, user_b: int, now: str) -> dict[str, Any]:
        try:
            _, session_id = await self._execute(
                "INSERT INTO chat_sessions (user_a, user_b, started_at) VALUES (?, ?, ?)",
                (user_a, user_b, now),
                commit=False,
            )
            assert session_id is not None
            await self._execute(
                "INSERT INTO active_chats (user_id, partner_id, session_id, started_at) VALUES (?, ?, ?, ?)",
                (user_a, user_b, session_id, now),
                commit=False,
            )
            await self._execute(
                "INSERT INTO active_chats (user_id, partner_id, session_id, started_at) VALUES (?, ?, ?, ?)",
                (user_b, user_a, session_id, now),
                commit=False,
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return {
            "id": session_id,
            "user_a": user_a,
            "user_b": user_b,
            "started_at": now,
            "ended_at": None,
            "ended_by": None,
            "end_reason": None,
        }

    async def end_chat(
        self, user_id: int, ended_by: int | None, reason: str, now: str | None = None
    ) -> dict[str, Any] | None:
        active = await self.get_active_chat(user_id)
        if active is None:
            return None
        now = now or utcnow()
        session_id = int(active["session_id"])
        try:
            await self._execute(
                """
                UPDATE chat_sessions
                SET ended_at = COALESCE(ended_at, ?), ended_by = COALESCE(ended_by, ?),
                    end_reason = COALESCE(end_reason, ?)
                WHERE id = ?
                """,
                (now, ended_by, reason, session_id),
                commit=False,
            )
            await self._execute(
                "DELETE FROM active_chats WHERE session_id = ?", (session_id,), commit=False
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return {
            "session_id": session_id,
            "user_id": user_id,
            "partner_id": int(active["partner_id"]),
        }

    async def abort_match(self, session_id: int, now: str | None = None) -> dict[str, Any] | None:
        """Undo a freshly created match that could not be announced."""
        session = await self.get_session(session_id)
        if session is None or session["ended_at"] is not None:
            return None
        now = now or utcnow()
        try:
            await self._execute(
                "UPDATE chat_sessions SET ended_at = ?, ended_by = NULL, end_reason = 'connect_failed' WHERE id = ?",
                (now, session_id),
                commit=False,
            )
            await self._execute(
                "DELETE FROM active_chats WHERE session_id = ?", (session_id,), commit=False
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return session

    # ------------------------------------------------------ relayed messages
    async def add_relayed_message(
        self,
        session_id: int,
        sender_id: int,
        receiver_id: int,
        sender_msg_id: int,
        receiver_msg_id: int,
    ) -> None:
        await self._execute(
            """
            INSERT INTO relayed_messages
                (session_id, sender_id, receiver_id, sender_msg_id, receiver_msg_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (sender_id, sender_msg_id) DO UPDATE SET
                session_id = excluded.session_id,
                receiver_id = excluded.receiver_id,
                receiver_msg_id = excluded.receiver_msg_id,
                created_at = excluded.created_at
            """,
            (session_id, sender_id, receiver_id, sender_msg_id, receiver_msg_id, utcnow()),
        )

    async def get_relayed_message(
        self, session_id: int, sender_id: int, sender_msg_id: int
    ) -> dict[str, Any] | None:
        return await self._fetchone(
            """
            SELECT * FROM relayed_messages
            WHERE session_id = ? AND sender_id = ? AND sender_msg_id = ?
            """,
            (session_id, sender_id, sender_msg_id),
        )

    async def get_latest_relayed_message(
        self, session_id: int, sender_id: int
    ) -> dict[str, Any] | None:
        return await self._fetchone(
            """
            SELECT * FROM relayed_messages
            WHERE session_id = ? AND sender_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (session_id, sender_id),
        )

    async def delete_relayed_message(self, row_id: int) -> None:
        await self._execute("DELETE FROM relayed_messages WHERE id = ?", (row_id,))

    # ---------------------------------------------------------- media settings
    async def get_media_settings(self, user_id: int) -> dict[str, bool]:
        """Return which media types a user accepts. Defaults to everything on."""
        row = await self._fetchone(
            "SELECT * FROM media_settings WHERE user_id = ?", (user_id,)
        )
        if row is None:
            return dict.fromkeys(MEDIA_KEYS, True)
        return {key: bool(row[key]) for key in MEDIA_KEYS}

    async def set_media_setting(self, user_id: int, key: str, enabled: bool) -> dict[str, bool]:
        if key not in MEDIA_KEYS:
            raise ValueError(f"Unknown media type: {key}")
        await self._execute(
            "INSERT OR IGNORE INTO media_settings (user_id) VALUES (?)", (user_id,)
        )
        await self._execute(
            f"UPDATE media_settings SET {key} = ? WHERE user_id = ?", (int(enabled), user_id)
        )
        return await self.get_media_settings(user_id)

    async def set_all_media(self, user_id: int, enabled: bool) -> dict[str, bool]:
        value = int(enabled)
        columns = ", ".join(MEDIA_KEYS)
        placeholders = ", ".join("?" for _ in MEDIA_KEYS)
        updates = ", ".join(f"{key} = excluded.{key}" for key in MEDIA_KEYS)
        await self._execute(
            f"INSERT INTO media_settings (user_id, {columns}) VALUES (?, {placeholders}) "
            f"ON CONFLICT(user_id) DO UPDATE SET {updates}",
            (user_id, *([value] * len(MEDIA_KEYS))),
        )
        return await self.get_media_settings(user_id)

    # ----------------------------------------------------------------- blocks
    async def block_user(
        self,
        blocker_id: int,
        blocked_id: int,
        blocked_username: str | None,
        blocked_name: str | None,
    ) -> None:
        await self._execute(
            """
            INSERT INTO blocks (blocker_id, blocked_id, blocked_username, blocked_name, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (blocker_id, blocked_id) DO UPDATE SET
                blocked_username = excluded.blocked_username,
                blocked_name = excluded.blocked_name,
                created_at = excluded.created_at
            """,
            (blocker_id, blocked_id, blocked_username, blocked_name, utcnow()),
        )

    async def unblock_user(self, blocker_id: int, blocked_id: int) -> bool:
        rowcount, _ = await self._execute(
            "DELETE FROM blocks WHERE blocker_id = ? AND blocked_id = ?",
            (blocker_id, blocked_id),
        )
        return rowcount > 0

    async def list_blocks(self, blocker_id: int) -> list[dict[str, Any]]:
        return await self._fetchall(
            "SELECT * FROM blocks WHERE blocker_id = ? ORDER BY created_at DESC", (blocker_id,)
        )

    async def count_blocks(self, blocker_id: int) -> int:
        row = await self._fetchone(
            "SELECT COUNT(*) AS c FROM blocks WHERE blocker_id = ?", (blocker_id,)
        )
        return int(row["c"]) if row else 0

    async def is_blocked_either(self, user_a: int, user_b: int) -> bool:
        row = await self._fetchone(
            """
            SELECT 1 AS ok FROM blocks
            WHERE (blocker_id = ? AND blocked_id = ?) OR (blocker_id = ? AND blocked_id = ?)
            """,
            (user_a, user_b, user_b, user_a),
        )
        return row is not None

    # --------------------------------------------------------------- feedback
    async def get_feedback(self, session_id: int, rater_id: int) -> dict[str, Any] | None:
        return await self._fetchone(
            "SELECT * FROM feedback WHERE session_id = ? AND rater_id = ?",
            (session_id, rater_id),
        )

    async def add_feedback(
        self, session_id: int, rater_id: int, partner_id: int, rating: str
    ) -> bool:
        rowcount, _ = await self._execute(
            """
            INSERT OR IGNORE INTO feedback (session_id, rater_id, partner_id, rating, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, rater_id, partner_id, rating, utcnow()),
        )
        return rowcount > 0

    # ---------------------------------------------------------------- reports
    async def add_report(
        self,
        reporter_id: int,
        reported_id: int,
        session_id: int | None,
        reason: str,
        details: str | None = None,
    ) -> int:
        _, report_id = await self._execute(
            """
            INSERT INTO reports (reporter_id, reported_id, session_id, reason, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (reporter_id, reported_id, session_id, reason, details, utcnow()),
        )
        assert report_id is not None
        return int(report_id)

    async def list_reports(
        self, status: str | None = "open", limit: int = 20
    ) -> list[dict[str, Any]]:
        return await self._fetchall(
            """
            SELECT r.*,
                   ru.username AS reporter_username, ru.first_name AS reporter_name,
                   tu.username AS reported_username, tu.first_name AS reported_name
            FROM reports r
            LEFT JOIN users ru ON ru.user_id = r.reporter_id
            LEFT JOIN users tu ON tu.user_id = r.reported_id
            WHERE (? IS NULL OR r.status = ?)
            ORDER BY r.id DESC
            LIMIT ?
            """,
            (status, status, limit),
        )

    async def resolve_report(self, report_id: int, admin_id: int) -> bool:
        now = utcnow()
        rowcount, _ = await self._execute(
            """
            UPDATE reports
            SET status = 'resolved', resolved_at = ?, resolved_by = ?
            WHERE id = ? AND status = 'open'
            """,
            (now, admin_id, report_id),
        )
        return rowcount > 0

    async def count_open_reports(self) -> int:
        row = await self._fetchone("SELECT COUNT(*) AS c FROM reports WHERE status = 'open'")
        return int(row["c"]) if row else 0

    # -------------------------------------------------------------- referrals
    async def reward_referral(
        self, invited_id: int, inviter_id: int, reward_days: int
    ) -> dict[str, Any] | None:
        """Grant a referral reward once: extend the inviter's Premium by reward_days.

        Returns None if this invite was already rewarded.
        """
        now = utcnow()
        try:
            rowcount, _ = await self._execute(
                """
                INSERT OR IGNORE INTO referrals (invited_id, inviter_id, reward, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (invited_id, inviter_id, reward_days, now),
                commit=False,
            )
            if rowcount == 0:
                await self._execute(
                    "UPDATE users SET referral_rewarded = 1, updated_at = ? WHERE user_id = ?",
                    (now, invited_id),
                    commit=False,
                )
                await self.db.commit()
                return None
            inviter = await self.get_user(inviter_id)
            base = _parse_dt(now)
            existing = inviter.get("premium_until") if inviter else None
            if existing:
                base = max(base, _parse_dt(existing))
            new_until = (base + timedelta(days=reward_days)).isoformat(timespec="seconds")
            await self._execute(
                "UPDATE users SET premium_until = ?, updated_at = ? WHERE user_id = ?",
                (new_until, now, inviter_id),
                commit=False,
            )
            await self._execute(
                "UPDATE users SET referral_rewarded = 1, updated_at = ? WHERE user_id = ?",
                (now, invited_id),
                commit=False,
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return {
            "inviter_id": inviter_id,
            "reward_days": reward_days,
            "premium_until": new_until,
        }

    async def count_referrals(self, inviter_id: int) -> int:
        row = await self._fetchone(
            "SELECT COUNT(*) AS c FROM referrals WHERE inviter_id = ?", (inviter_id,)
        )
        return int(row["c"]) if row else 0

    # ------------------------------------------------------- premium/payments
    async def get_payment(self, charge_id: str) -> dict[str, Any] | None:
        return await self._fetchone("SELECT * FROM payments WHERE charge_id = ?", (charge_id,))

    async def grant_premium(
        self,
        user_id: int,
        days: int,
        *,
        charge_id: str | None = None,
        amount: int = 0,
        currency: str = "XTR",
    ) -> dict[str, Any] | None:
        """Extend premium access. With charge_id, the payment is recorded idempotently."""
        user = await self.get_user(user_id)
        if user is None:
            return None
        now = utcnow()
        try:
            if charge_id is not None:
                rowcount, _ = await self._execute(
                    """
                    INSERT OR IGNORE INTO payments (charge_id, user_id, amount, currency, days, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (charge_id, user_id, amount, currency, days, now),
                    commit=False,
                )
                if rowcount == 0:
                    await self.db.rollback()
                    return None
            base = _parse_dt(now)
            existing = user.get("premium_until")
            if existing:
                existing_dt = _parse_dt(existing)
                base = max(base, existing_dt)
            new_until = (base + timedelta(days=days)).isoformat(timespec="seconds")
            await self._execute(
                "UPDATE users SET premium_until = ?, updated_at = ? WHERE user_id = ?",
                (new_until, now, user_id),
                commit=False,
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return {"user_id": user_id, "premium_until": new_until, "days": days}

    async def revoke_premium(self, user_id: int) -> bool:
        rowcount, _ = await self._execute(
            "UPDATE users SET premium_until = NULL, updated_at = ? WHERE user_id = ?",
            (utcnow(), user_id),
        )
        return rowcount > 0

    # ------------------------------------------------------------------- stats
    async def reset_all_verification(self) -> dict[str, int]:
        """Send every user back through onboarding and clear all live chat state.

        Verification, rules acceptance and pending gate questions are cleared;
        active chats are closed and the search queue is emptied. Profiles,
        Premium status, gender/filter, blocks, reports, referrals and bans are kept.
        """
        now = utcnow()
        try:
            users_reset, _ = await self._execute(
                "UPDATE users SET verified_at = NULL, rules_accepted_at = NULL, updated_at = ?",
                (now,),
                commit=False,
            )
            chats_ended, _ = await self._execute(
                "UPDATE chat_sessions SET ended_at = ?, ended_by = NULL, end_reason = 'reset' "
                "WHERE ended_at IS NULL",
                (now,),
                commit=False,
            )
            await self._execute("DELETE FROM active_chats", (), commit=False)
            queue_cleared, _ = await self._execute("DELETE FROM queue", (), commit=False)
            challenges_cleared, _ = await self._execute(
                "DELETE FROM gate_challenges", (), commit=False
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return {
            "users_reset": users_reset,
            "chats_ended": chats_ended,
            "queue_cleared": queue_cleared,
            "challenges_cleared": challenges_cleared,
        }

    async def get_stats(self, online_window_seconds: int = ONLINE_WINDOW_SECONDS) -> dict[str, int]:
        now = utcnow()
        online_since = (datetime.now(UTC) - timedelta(seconds=online_window_seconds)).isoformat(
            timespec="seconds"
        )
        row = await self._fetchone(
            """
            SELECT
                (SELECT COUNT(*) FROM users) AS users_total,
                (SELECT COUNT(*) FROM users WHERE verified_at IS NOT NULL) AS users_verified,
                (SELECT COUNT(*) FROM users WHERE banned_at IS NOT NULL) AS users_banned,
                (SELECT COUNT(DISTINCT session_id) FROM active_chats) AS active_chats,
                (SELECT COUNT(*) FROM queue) AS queue_size,
                (SELECT COUNT(*) FROM reports WHERE status = 'open') AS open_reports,
                (SELECT COUNT(*) FROM users
                    WHERE premium_until IS NOT NULL AND premium_until > ?) AS premium_users,
                (SELECT COUNT(*) FROM chat_sessions) AS total_chats,
                (SELECT COUNT(*) FROM users
                    WHERE banned_at IS NULL
                      AND last_seen_at IS NOT NULL
                      AND last_seen_at >= ?) AS online_now
            """,
            (now, online_since),
        )
        return {k: int(v) for k, v in (row or {}).items()}
