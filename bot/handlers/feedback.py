"""Post-chat feedback, blocking and reporting."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery

from ..config import Settings
from ..db import Database
from ..keyboards import (
    feedback_keyboard,
    report_done_keyboard,
    report_only_keyboard,
    report_reasons_keyboard,
    safety_keyboard,
)
from ..service import ChatService
from ..texts import (
    FEEDBACK_TEXT,
    REPORT_PROMPT_TEXT,
    REPORT_REASONS,
    REPORT_SENT_TEXT,
    dislike_feedback_text,
    like_feedback_text,
    report_log_text,
)
from .common import safe_edit, safe_send

router = Router(name="feedback")


@router.callback_query(F.data.startswith("fb:"))
async def on_feedback_button(
    callback: CallbackQuery, db: Database, service: ChatService
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not parts[2].isdigit():
        await callback.answer("Invalid button.", show_alert=True)
        return
    action, session_id = parts[1], int(parts[2])

    session = await db.get_session(session_id)
    if session is None:
        await callback.answer("This chat is no longer available.", show_alert=True)
        return
    user_id = callback.from_user.id
    if user_id not in (session["user_a"], session["user_b"]):
        await callback.answer("This isn't your chat.", show_alert=True)
        return
    if session["ended_at"] is None:
        await callback.answer("This chat is still active. Use /stop first.", show_alert=True)
        return
    partner_id = session["user_b"] if user_id == session["user_a"] else session["user_a"]

    if action in ("like", "dislike"):
        result = await service.rate_partner(session_id, user_id, action)
        status = result["status"]
        if status == "ok":
            left = int(result.get("searches_left", 0))
            delta = int(result.get("searches_delta", 0))
            unlimited = bool(result.get("unlimited"))
            if action == "like":
                text = like_feedback_text(delta, left, unlimited=unlimited)
            else:
                text = dislike_feedback_text(delta, left, unlimited=unlimited)
            await callback.answer("Thanks for your feedback!")
            if callback.message is not None:
                # Keep Block/Report available even after the chat has been rated.
                await safe_edit(
                    callback.message, text, reply_markup=safety_keyboard(session_id)
                )
        elif status == "duplicate":
            await callback.answer("You already rated this chat.", show_alert=True)
        else:
            await callback.answer("This chat is no longer available.", show_alert=True)
        return

    if action in ("block", "blockdone"):
        target = await service.block_user(user_id, partner_id)
        if target is None:
            await callback.answer("Unable to block this user.", show_alert=True)
            return
        await callback.answer("User blocked.")
        if callback.message is not None:
            # If the user came from a sent report, there is no need to offer reporting again.
            keyboard = None if action == "blockdone" else report_only_keyboard(session_id)
            await safe_edit(
                callback.message,
                "🚫 <b>User blocked.</b>\nYou won't be matched with them again.",
                reply_markup=keyboard,
            )
        return

    if action == "report":
        await callback.answer()
        if callback.message is not None:
            await safe_edit(
                callback.message,
                REPORT_PROMPT_TEXT,
                reply_markup=report_reasons_keyboard(session_id),
            )
        return

    await callback.answer("Unknown action.", show_alert=True)


@router.callback_query(F.data.startswith("rep:"))
async def on_report_reason(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
    service: ChatService,
    settings: Settings,
) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not parts[1].isdigit():
        await callback.answer("Invalid button.", show_alert=True)
        return
    session_id, code = int(parts[1]), parts[2]

    session = await db.get_session(session_id)
    if session is None:
        await callback.answer("This chat is no longer available.", show_alert=True)
        return
    user_id = callback.from_user.id
    if user_id not in (session["user_a"], session["user_b"]):
        await callback.answer("This isn't your chat.", show_alert=True)
        return

    if code == "back":
        await callback.answer()
        if callback.message is not None:
            await safe_edit(
                callback.message, FEEDBACK_TEXT, reply_markup=feedback_keyboard(session_id)
            )
        return

    if session["ended_at"] is None:
        await callback.answer("This chat is still active. Use /stop first.", show_alert=True)
        return
    if code not in REPORT_REASONS:
        await callback.answer("Invalid report reason.", show_alert=True)
        return

    partner_id = session["user_b"] if user_id == session["user_a"] else session["user_a"]
    reason = REPORT_REASONS[code]
    report_id = await service.report_user(user_id, partner_id, session_id, reason)
    if report_id is None:
        await callback.answer("Unable to send report.", show_alert=True)
        return

    await callback.answer("Report sent.")
    if callback.message is not None:
        await safe_edit(
            callback.message,
            REPORT_SENT_TEXT,
            reply_markup=report_done_keyboard(session_id),
        )

    if settings.admin_log_chat_id:
        reporter = await db.get_user(user_id)
        reported = await db.get_user(partner_id)
        if reporter is not None and reported is not None:
            await safe_send(
                bot,
                settings.admin_log_chat_id,
                report_log_text(report_id, reporter, reported, session_id, reason),
            )
