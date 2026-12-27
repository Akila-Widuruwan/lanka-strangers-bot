from types import SimpleNamespace

from aiogram import Dispatcher
from aiogram.types import Update

from bot.__main__ import COMMANDS
from bot.handlers import build_router
from bot.middlewares import ActivityMiddleware, PrivateOnlyMiddleware


class _FakeDb:
    def __init__(self):
        self.touched: list[int] = []

    async def touch_user(self, user_id: int):
        self.touched.append(user_id)


async def test_private_only_middleware_ignores_group_messages_and_callbacks():
    middleware = PrivateOnlyMiddleware()
    calls: list[str] = []

    async def handler(event, data):
        calls.append("called")
        return "ok"

    group_message = Update.model_construct(
        update_id=1, message=SimpleNamespace(chat=SimpleNamespace(type="group"))
    )
    assert await middleware(handler, group_message, {}) is None
    assert calls == []

    group_callback = Update.model_construct(
        update_id=2,
        callback_query=SimpleNamespace(
            message=SimpleNamespace(chat=SimpleNamespace(type="supergroup"))
        ),
    )
    assert await middleware(handler, group_callback, {}) is None
    assert calls == []

    private_message = Update.model_construct(
        update_id=3, message=SimpleNamespace(chat=SimpleNamespace(type="private"))
    )
    assert await middleware(handler, private_message, {}) == "ok"
    assert calls == ["called"]


async def test_activity_middleware_records_last_seen_for_human_updates():
    db = _FakeDb()
    middleware = ActivityMiddleware(db)
    calls: list[str] = []

    async def handler(event, data):
        calls.append("called")
        return "ok"

    message_update = Update.model_construct(
        update_id=1,
        message=SimpleNamespace(
            from_user=SimpleNamespace(id=42, is_bot=False),
            chat=SimpleNamespace(type="private"),
        ),
    )
    assert await middleware(handler, message_update, {}) == "ok"
    assert db.touched == [42]

    callback_update = Update.model_construct(
        update_id=2,
        callback_query=SimpleNamespace(
            from_user=SimpleNamespace(id=43, is_bot=False),
            message=SimpleNamespace(chat=SimpleNamespace(type="private")),
        ),
    )
    assert await middleware(handler, callback_update, {}) == "ok"
    assert db.touched == [42, 43]

    # Bot accounts are ignored, but the update still reaches the handler.
    bot_update = Update.model_construct(
        update_id=3,
        message=SimpleNamespace(from_user=SimpleNamespace(id=44, is_bot=True)),
    )
    assert await middleware(handler, bot_update, {}) == "ok"
    assert db.touched == [42, 43]
    assert calls == ["called", "called", "called"]


async def test_activity_middleware_never_blocks_updates_when_db_fails():
    class _BrokenDb:
        async def touch_user(self, user_id: int):
            raise RuntimeError("db down")

    middleware = ActivityMiddleware(_BrokenDb())

    async def handler(event, data):
        return "still handled"

    update = Update.model_construct(
        update_id=5,
        message=SimpleNamespace(
            from_user=SimpleNamespace(id=50, is_bot=False),
            chat=SimpleNamespace(type="private"),
        ),
    )
    assert await middleware(handler, update, {}) == "still handled"


def test_dispatcher_wiring_and_command_menu_are_valid():
    dp = Dispatcher()
    dp["db"] = _FakeDb()
    dp["service"] = object()
    dp["settings"] = object()
    dp.update.outer_middleware(PrivateOnlyMiddleware())
    dp.update.outer_middleware(ActivityMiddleware(dp["db"]))
    dp.include_router(build_router())

    assert {"db", "service", "settings"} <= set(dp.workflow_data)
    assert len(dp.sub_routers) == 1
    assert len(dp.sub_routers[0].sub_routers) == 7

    command_names = [command.command for command in COMMANDS]
    assert len(command_names) == len(set(command_names))
    assert {
        "start",
        "next",
        "stop",
        "link",
        "rules",
        "profile",
        "media",
        "premium",
        "invite",
        "blocklist",
        "del",
        "help",
    } <= set(command_names)
    assert all(1 <= len(command.description) <= 256 for command in COMMANDS)
