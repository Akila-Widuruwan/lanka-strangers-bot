"""Update middlewares."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import Update

log = logging.getLogger("lanka-strangers")


class PrivateOnlyMiddleware(BaseMiddleware):
    """Ignore messages and callbacks that do not come from a private chat."""

    async def __call__(
        self,
        handler: Callable[[Update, dict[str, Any]], Awaitable[Any]],
        event: Update,
        data: dict[str, Any],
    ) -> Any:
        if event.message is not None and event.message.chat.type != "private":
            return None
        if event.callback_query is not None:
            message = event.callback_query.message
            if message is None or getattr(message, "chat", None) is None:
                return None
            if message.chat.type != "private":
                return None
        return await handler(event, data)


class ActivityMiddleware(BaseMiddleware):
    """Record when each user was last active, so admins can see who is online."""

    def __init__(self, db: Any):
        self.db = db

    async def __call__(
        self,
        handler: Callable[[Update, dict[str, Any]], Awaitable[Any]],
        event: Update,
        data: dict[str, Any],
    ) -> Any:
        user = None
        if event.message is not None:
            user = event.message.from_user
        elif event.callback_query is not None:
            user = event.callback_query.from_user
        if user is not None and not getattr(user, "is_bot", False):
            try:
                await self.db.touch_user(user.id)
            except Exception:
                # Activity tracking must never break the actual update.
                log.warning("Could not update last_seen_at for user %s", user.id, exc_info=True)
        return await handler(event, data)
