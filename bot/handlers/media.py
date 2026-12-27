"""Per-user media preferences: /media toggles which incoming media types are delivered."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from ..db import Database
from ..keyboards import media_keyboard
from ..media import MEDIA_KEYS, MEDIA_LABELS
from ..texts import BANNED_TEXT, VERIFY_FIRST_TEXT, media_settings_text
from .common import safe_edit

router = Router(name="media")


@router.message(Command("media"))
async def cmd_media(message: Message, db: Database) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return
    user = await db.get_user(tg_user.id)
    if user is None or not user["verified_at"]:
        await message.answer(VERIFY_FIRST_TEXT)
        return
    if user["banned_at"]:
        await message.answer(BANNED_TEXT)
        return
    settings = await db.get_media_settings(tg_user.id)
    await message.answer(media_settings_text(), reply_markup=media_keyboard(settings))


@router.callback_query(F.data.startswith("media:"))
async def on_media_button(callback: CallbackQuery, db: Database) -> None:
    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    if user["banned_at"]:
        await callback.answer("Your account is banned.", show_alert=True)
        return

    parts = (callback.data or "").split(":")
    if len(parts) == 3 and parts[1] == "toggle" and parts[2] in MEDIA_KEYS:
        key = parts[2]
        current = await db.get_media_settings(callback.from_user.id)
        settings = await db.set_media_setting(callback.from_user.id, key, not current[key])
        state = "enabled" if settings[key] else "disabled"
        await callback.answer(f"{MEDIA_LABELS[key]} {state}.")
    elif len(parts) == 3 and parts[1] == "all" and parts[2] in ("on", "off"):
        enabled = parts[2] == "on"
        settings = await db.set_all_media(callback.from_user.id, enabled)
        await callback.answer("All media enabled." if enabled else "All media disabled.")
    else:
        await callback.answer("Unknown action.", show_alert=True)
        return

    if callback.message is not None:
        await safe_edit(
            callback.message, media_settings_text(), reply_markup=media_keyboard(settings)
        )
