from __future__ import annotations

import pytest_asyncio

from bot.config import Settings
from bot.db import Database
from bot.service import ChatService


@pytest_asyncio.fixture
async def env(tmp_path):
    settings = Settings(
        bot_token="123456:TEST-TOKEN",
        invite_reward_days=1,
        premium_stars_price=100,
        premium_days=30,
        db_path=tmp_path / "test.db",
    )
    db = Database(tmp_path / "test.db")
    await db.connect()
    service = ChatService(db, settings)
    try:
        yield db, service, settings
    finally:
        await db.close()


async def make_user(
    db: Database,
    user_id: int,
    *,
    gender: str = "boy",
    pref: str = "any",
    verified: bool = True,
    username: str | None = None,
    first_name: str | None = None,
    age: int | None = 20,
) -> dict:
    await db.upsert_user(
        user_id, username or f"user{user_id}", first_name or f"User {user_id}"
    )
    await db.accept_rules(user_id)
    if verified:
        await db.mark_verified(user_id)
        await db.set_gender(user_id, gender)
        await db.set_pref(user_id, pref)
        if age is not None:
            await db.set_age(user_id, age)
    user = await db.get_user(user_id)
    assert user is not None
    return user
