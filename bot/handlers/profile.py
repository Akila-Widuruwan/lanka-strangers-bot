"""Profile viewing/editing and the block list."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from ..config import Settings
from ..db import Database
from ..keyboards import (
    blocklist_keyboard,
    gender_keyboard,
    pref_keyboard,
    profile_age_keyboard,
    profile_keyboard,
    profile_premium_keyboard,
)
from ..service import GENDERS, PREFS, ChatService
from ..texts import (
    BTN_PROFILE,
    PROFILE_AGE_PROMPT_TEXT,
    PROFILE_CLOSED_TEXT,
    PROFILE_GENDER_PROMPT_TEXT,
    PROFILE_PREF_PROMPT_TEXT,
    VERIFY_FIRST_TEXT,
    esc,
    premium_text,
    profile_text,
)
from .common import safe_edit

router = Router(name="profile")


def _blocklist_text(blocks: list[dict]) -> str:
    if not blocks:
        return "🚫 <b>Blocked users</b>\n\nYou haven't blocked anyone."
    lines = ["🚫 <b>Blocked users</b>", "", "These users will never be matched with you:"]
    for block in blocks[:30]:
        name = (block.get("blocked_name") or "Stranger").strip() or "Stranger"
        username = block.get("blocked_username")
        handle = f" (@{esc(username)})" if username else ""
        lines.append(f"• {esc(name)}{handle} — <code>{int(block['blocked_id'])}</code>")
    if len(blocks) > 30:
        lines.append(f"…and {len(blocks) - 30} more.")
    lines.append("")
    lines.append("Tap a button below to unblock someone.")
    return "\n".join(lines)


async def _profile_payload(
    db: Database, service: ChatService, user_id: int
) -> tuple[str, InlineKeyboardMarkup] | None:
    user = await db.get_user(user_id)
    if user is None or not user["verified_at"]:
        return None
    premium = service.premium_active(user)
    quota = await service.search_quota(user_id)
    text = profile_text(
        user,
        premium,
        searches_left=quota["searches_left"],
        search_limit=quota["limit"],
    )
    return text, profile_keyboard()


@router.message(Command("profile"))
async def cmd_profile(message: Message, db: Database, service: ChatService) -> None:
    if message.from_user is None:
        return
    await db.set_age_pending(message.from_user.id, False)
    payload = await _profile_payload(db, service, message.from_user.id)
    if payload is None:
        await message.answer(VERIFY_FIRST_TEXT)
        return
    text, keyboard = payload
    await message.answer(text, reply_markup=keyboard)


@router.message(F.text == BTN_PROFILE)
async def btn_profile(message: Message, db: Database, service: ChatService) -> None:
    await cmd_profile(message, db, service)


@router.callback_query(F.data == "profile:view")
async def profile_view(callback: CallbackQuery, db: Database, service: ChatService) -> None:
    await db.set_age_pending(callback.from_user.id, False)
    payload = await _profile_payload(db, service, callback.from_user.id)
    if payload is None:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        text, keyboard = payload
        await safe_edit(callback.message, text, reply_markup=keyboard)


@router.callback_query(F.data == "profile:close")
async def profile_close(callback: CallbackQuery, db: Database) -> None:
    await db.set_age_pending(callback.from_user.id, False)
    await callback.answer()
    if callback.message is not None:
        await safe_edit(callback.message, PROFILE_CLOSED_TEXT, reply_markup=None)


@router.callback_query(F.data == "profile:edit_age")
async def profile_edit_age(callback: CallbackQuery, db: Database) -> None:
    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    await db.set_age_pending(callback.from_user.id, True)
    await callback.answer()
    if callback.message is not None:
        await safe_edit(
            callback.message, PROFILE_AGE_PROMPT_TEXT, reply_markup=profile_age_keyboard()
        )


@router.callback_query(F.data == "profile:premium")
async def profile_premium(
    callback: CallbackQuery, db: Database, service: ChatService, settings: Settings
) -> None:
    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    premium = service.premium_active(user)
    await callback.answer()
    if callback.message is not None:
        await safe_edit(
            callback.message,
            premium_text(
                user,
                premium=premium,
                price=settings.premium_stars_price,
                days=settings.premium_days,
            ),
            reply_markup=profile_premium_keyboard(
                settings.premium_stars_price, premium=premium
            ),
        )


@router.callback_query(F.data == "profile:edit_gender")
async def profile_edit_gender(callback: CallbackQuery, db: Database) -> None:
    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        await safe_edit(
            callback.message, PROFILE_GENDER_PROMPT_TEXT, reply_markup=gender_keyboard("profile")
        )


@router.callback_query(F.data.startswith("profile:gender:"))
async def profile_set_gender(callback: CallbackQuery, db: Database, service: ChatService) -> None:
    value = (callback.data or "").rsplit(":", 1)[-1]
    if value not in GENDERS:
        await callback.answer("Invalid choice.", show_alert=True)
        return
    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    await db.set_gender(callback.from_user.id, value)
    await callback.answer("Gender updated.")
    if callback.message is not None:
        payload = await _profile_payload(db, service, callback.from_user.id)
        if payload is not None:
            text, keyboard = payload
            await safe_edit(callback.message, text, reply_markup=keyboard)


@router.callback_query(F.data == "profile:edit_pref")
async def profile_edit_pref(callback: CallbackQuery, db: Database) -> None:
    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    await callback.answer()
    if callback.message is not None:
        await safe_edit(
            callback.message, PROFILE_PREF_PROMPT_TEXT, reply_markup=pref_keyboard("profile")
        )


@router.callback_query(F.data.startswith("profile:pref:"))
async def profile_set_pref(
    callback: CallbackQuery, db: Database, service: ChatService
) -> None:
    value = (callback.data or "").rsplit(":", 1)[-1]
    if value not in PREFS:
        await callback.answer("Invalid choice.", show_alert=True)
        return
    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    if value != "any" and not service.premium_active(user):
        await callback.answer(
            "⭐ Gender-wise search is a Premium feature. Upgrade with /premium.",
            show_alert=True,
        )
        return
    await db.set_pref(callback.from_user.id, value)
    await callback.answer("Filter updated.")
    if callback.message is not None:
        payload = await _profile_payload(db, service, callback.from_user.id)
        if payload is not None:
            text, keyboard = payload
            await safe_edit(callback.message, text, reply_markup=keyboard)


@router.message(Command("blocklist"))
async def cmd_blocklist(message: Message, db: Database) -> None:
    if message.from_user is None:
        return
    user = await db.get_user(message.from_user.id)
    if user is None or not user["verified_at"]:
        await message.answer(VERIFY_FIRST_TEXT)
        return
    blocks = await db.list_blocks(message.from_user.id)
    await message.answer(_blocklist_text(blocks), reply_markup=blocklist_keyboard(blocks[:30]))


@router.callback_query(F.data.startswith("unblock:"))
async def unblock_user(callback: CallbackQuery, db: Database) -> None:
    raw = (callback.data or "").rsplit(":", 1)[-1]
    if not raw.isdigit():
        await callback.answer("Invalid user.", show_alert=True)
        return
    target_id = int(raw)
    removed = await db.unblock_user(callback.from_user.id, target_id)
    await callback.answer("Unblocked." if removed else "That user is not in your block list.")
    if callback.message is not None:
        blocks = await db.list_blocks(callback.from_user.id)
        await safe_edit(
            callback.message, _blocklist_text(blocks), reply_markup=blocklist_keyboard(blocks[:30])
        )
