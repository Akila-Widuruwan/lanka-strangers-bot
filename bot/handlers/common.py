"""Shared helpers used by multiple handler modules."""

from __future__ import annotations

from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import Message

from ..keyboards import feedback_keyboard
from ..service import ChatService
from ..texts import CONNECT_FAILED_TEXT, FEEDBACK_TEXT, match_text


async def safe_send(bot: Bot, chat_id: int, text: str, **kwargs: Any) -> bool:
    """Send a message and swallow Telegram delivery errors (blocked bot, etc.)."""
    try:
        await bot.send_message(chat_id, text, **kwargs)
        return True
    except TelegramAPIError:
        return False


async def safe_edit(message: Message, text: str, **kwargs: Any) -> bool:
    """Edit an inline message, ignoring 'message is not modified' and similar errors."""
    try:
        await message.edit_text(text, **kwargs)
        return True
    except (TelegramBadRequest, AttributeError):
        return False


async def send_feedback_prompt(bot: Bot, session_id: int, user_id: int) -> bool:
    return await safe_send(
        bot, user_id, FEEDBACK_TEXT, reply_markup=feedback_keyboard(session_id)
    )


async def notify_chat_ended(
    bot: Bot,
    ended: dict[str, Any],
    *,
    leaver_text: str,
    partner_text: str,
    feedback_to_leaver: bool = True,
    feedback_to_partner: bool = True,
) -> None:
    """Notify both participants after a chat session has ended."""
    leaver_id = int(ended["user_id"])
    partner_id = int(ended["partner_id"])
    session_id = int(ended["session_id"])

    await safe_send(bot, leaver_id, leaver_text)
    if feedback_to_leaver:
        await send_feedback_prompt(bot, session_id, leaver_id)

    if partner_id != leaver_id:
        await safe_send(bot, partner_id, partner_text)
        if feedback_to_partner:
            await send_feedback_prompt(bot, session_id, partner_id)


async def announce_match(
    bot: Bot, service: ChatService, result: dict[str, Any]
) -> bool:
    """Tell both users about a new match. Rolls the match back if either is unreachable."""
    session = result["session"]
    user = result["user"]
    partner = result["partner"]
    session_id = int(session["id"])
    user_id = int(user["user_id"])
    partner_id = int(partner["user_id"])

    sent_user = await safe_send(bot, user_id, match_text())
    sent_partner = await safe_send(bot, partner_id, match_text())
    if sent_user and sent_partner:
        return True

    # At least one side is unreachable (e.g. they blocked the bot while queued).
    # Undo the match so nobody is left in a chat with a missing partner.
    await service.abort_match(session_id)
    if sent_user:
        await safe_send(bot, user_id, CONNECT_FAILED_TEXT)
    if sent_partner:
        await safe_send(bot, partner_id, CONNECT_FAILED_TEXT)
    return False
