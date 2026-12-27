from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from bot.db import Database


async def test_connect_migrates_legacy_captcha_table_and_manages_gate_challenges(tmp_path):
    # A database created by the earlier multiple-choice captcha version.
    path = tmp_path / "legacy.db"
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE captcha_challenges ("
        "user_id INTEGER PRIMARY KEY, challenge_id TEXT NOT NULL, options_json TEXT NOT NULL, "
        "answer_index INTEGER NOT NULL, created_at TEXT NOT NULL)"
    )
    con.execute(
        "INSERT INTO captcha_challenges VALUES (1, 'abc', '[]', 0, '2026-01-01T00:00:00+00:00')"
    )
    con.commit()
    con.close()

    db = Database(path)
    # Must not raise "database table is locked" while dropping the old table.
    await db.connect()
    try:
        rows = await db._fetchall("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row["name"] for row in rows}
        assert "gate_challenges" in tables
        assert "captcha_challenges" not in tables

        await db.save_gate_challenge(5, "Question?", attempts=2)
        row = await db.get_gate_challenge(5)
        assert row["question"] == "Question?"
        assert row["attempts"] == 2
        assert row["locked_until"] is None

        await db.lock_gate(5, "2099-01-01T00:00:00+00:00")
        locked = await db.get_gate_challenge(5)
        assert locked["locked_until"] == "2099-01-01T00:00:00+00:00"

        # Saving a fresh question clears the lock and resets the attempt count.
        await db.save_gate_challenge(5, "Next question?")
        fresh = await db.get_gate_challenge(5)
        assert fresh["question"] == "Next question?"
        assert fresh["attempts"] == 0
        assert fresh["locked_until"] is None

        await db.delete_gate_challenge(5)
        assert await db.get_gate_challenge(5) is None
    finally:
        await db.close()


async def test_connect_keeps_legacy_token_era_database_working(tmp_path):
    # A live database from the filter-token era still has users.tokens,
    # chat_sessions.charged_a/charged_b and the token_payments table.
    path = tmp_path / "legacy_tokens.db"
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            gender TEXT CHECK (gender IN ('girl', 'boy', 'other')),
            pref TEXT NOT NULL DEFAULT 'any' CHECK (pref IN ('any', 'girl', 'boy')),
            tokens INTEGER NOT NULL DEFAULT 0,
            verified_at TEXT,
            rules_accepted_at TEXT,
            referred_by INTEGER,
            referral_rewarded INTEGER NOT NULL DEFAULT 0,
            premium_until TEXT,
            banned_at TEXT,
            ban_reason TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE chat_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_a INTEGER NOT NULL,
            user_b INTEGER NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            ended_by INTEGER,
            end_reason TEXT,
            charged_a INTEGER NOT NULL DEFAULT 0,
            charged_b INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE token_payments (
            charge_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            tokens INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            currency TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        INSERT INTO users (user_id, username, first_name, tokens, created_at, updated_at)
        VALUES (7, 'legacy', 'Legacy', 17, '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00');
        """
    )
    con.commit()
    con.close()

    db = Database(path)
    await db.connect()
    try:
        # Existing rows and the old extra columns are kept.
        assert (await db.get_user(7))["tokens"] == 17
        # The new last_seen_at / age / search-quota columns are added to the legacy table.
        legacy_user = await db.get_user(7)
        assert legacy_user["last_seen_at"] is None
        assert legacy_user["age"] is None
        assert legacy_user["age_pending"] == 0
        assert legacy_user["searches_left"] is None
        assert legacy_user["searches_date"] is None
        updated = await db.upsert_user(7, "legacy", "Legacy Renamed")
        assert updated["first_name"] == "Legacy Renamed"
        assert updated["last_seen_at"] is not None
        # New users get the old column's default value.
        created = await db.upsert_user(8, "newbie", "Newbie")
        assert created["tokens"] == 0
        assert created["pref"] == "any"

        # Matching works without writing the legacy charge columns.
        session = await db.create_match(7, 8, "2026-01-01T00:00:00+00:00")
        assert session["user_a"] == 7 and session["user_b"] == 8
        old_session = await db.get_session(session["id"])
        assert old_session["charged_a"] == 0 and old_session["charged_b"] == 0

        # Referral rewards now extend Premium instead of adding tokens.
        referral = await db.reward_referral(8, 7, 1)
        assert referral["inviter_id"] == 7
        assert referral["reward_days"] == 1
        inviter = await db.get_user(7)
        assert inviter["premium_until"] == referral["premium_until"]
        assert inviter["tokens"] == 17
        assert await db.reward_referral(8, 7, 1) is None
    finally:
        await db.close()


async def test_upsert_and_touch_track_last_seen_for_online_stats(tmp_path):
    db = Database(tmp_path / "online.db")
    await db.connect()
    try:
        now = datetime.now(UTC)
        created = await db.upsert_user(1, "fresh", "Fresh")
        assert created["last_seen_at"] is not None
        await db.upsert_user(2, "idle", "Idle")
        await db.upsert_user(3, "banned", "Banned")

        # User 2 was last active 30 minutes ago; user 3 is banned.
        old = (now - timedelta(minutes=30)).isoformat(timespec="seconds")
        await db.touch_user(2, old)
        await db.ban_user(3, "spam")

        stats = await db.get_stats()
        assert stats["users_total"] == 3
        assert stats["users_verified"] == 0
        assert stats["users_banned"] == 1
        assert stats["online_now"] == 1

        # A wider window picks up the idle user, but never the banned one.
        wider = await db.get_stats(online_window_seconds=3600)
        assert wider["online_now"] == 2
    finally:
        await db.close()


async def test_set_age_saves_age_and_clears_the_pending_flag(tmp_path):
    db = Database(tmp_path / "age.db")
    await db.connect()
    try:
        await db.upsert_user(1, "a", "A")
        assert (await db.get_user(1))["age"] is None
        await db.set_age_pending(1, True)
        assert (await db.get_user(1))["age_pending"] == 1

        await db.set_age(1, 23)
        user = await db.get_user(1)
        assert user["age"] == 23
        assert user["age_pending"] == 0

        # A pending request without saving leaves the saved age untouched.
        await db.set_age_pending(1, True)
        assert (await db.get_user(1))["age"] == 23
        await db.set_age_pending(1, False)
        assert (await db.get_user(1))["age_pending"] == 0
    finally:
        await db.close()


async def test_daily_search_counter_rolls_over_and_adjusts(tmp_path):
    db = Database(tmp_path / "searches.db")
    await db.connect()
    try:
        await db.upsert_user(1, "a", "A")
        assert await db.get_daily_searches(1, "2026-12-27", 50) == 50
        assert await db.spend_search(1, "2026-12-27", 50) == 49
        assert await db.get_daily_searches(1, "2026-12-27", 50) == 49

        # A new day resets the counter to the limit.
        assert await db.get_daily_searches(1, "2026-12-28", 50) == 50

        # Like adds, dislike subtracts, and the counter never goes below zero.
        assert await db.adjust_searches(1, "2026-12-28", 50, 2) == 52
        assert await db.adjust_searches(1, "2026-12-28", 50, -2) == 50
        assert await db.adjust_searches(1, "2026-12-28", 50, -2) == 48
        assert await db.adjust_searches(1, "2026-12-28", 50, -100) == 0
        assert await db.spend_search(1, "2026-12-28", 50) is None
        assert (await db.get_user(1))["searches_date"] == "2026-12-28"
        assert (await db.get_user(1))["searches_left"] == 0
    finally:
        await db.close()
