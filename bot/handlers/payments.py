"""Premium access via Telegram Stars (XTR)."""

from __future__ import annotations

import time

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from ..config import Settings
from ..db import Database
from ..keyboards import premium_keyboard
from ..service import ChatService
from ..texts import (
    BANNED_TEXT,
    VERIFY_FIRST_TEXT,
    format_date,
    premium_text,
)

router = Router(name="premium")


@router.message(Command("premium"))
async def cmd_premium(
    message: Message, db: Database, service: ChatService, settings: Settings
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return
    user = await db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    if user["banned_at"]:
        await message.answer(BANNED_TEXT)
        return
    if not user["verified_at"]:
        await message.answer(VERIFY_FIRST_TEXT)
        return

    premium = service.premium_active(user)
    text = premium_text(
        user,
        premium=premium,
        price=settings.premium_stars_price,
        days=settings.premium_days,
    )
    keyboard = None if premium else premium_keyboard(settings.premium_stars_price)
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data == "premium:buy")
async def premium_buy(
    callback: CallbackQuery, db: Database, service: ChatService, settings: Settings
) -> None:
    if not settings.premium_enabled:
        await callback.answer("Premium purchases are not enabled.", show_alert=True)
        return

    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    if user["banned_at"]:
        await callback.answer("Your account is banned.", show_alert=True)
        return
    if service.premium_active(user):
        await callback.answer("You already have Premium.", show_alert=True)
        return

    await callback.answer()
    payload = f"premium:{user['user_id']}:{int(time.time())}"
    await callback.bot.send_invoice(
        chat_id=user["user_id"],
        title="Lanka Strangers Premium",
        description=(
            f"Unlimited searches, priority matching, profile boost and unlimited "
            f"messaging for {settings.premium_days} days."
        ),
        payload=payload,
        currency="XTR",
        prices=[
            LabeledPrice(
                label=f"Premium ({settings.premium_days} days)",
                amount=settings.premium_stars_price,
            )
        ],
    )


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery, settings: Settings) -> None:
    parts = (query.invoice_payload or "").split(":")
    if len(parts) != 3 or parts[0] != "premium" or not parts[1].isdigit():
        await query.answer(ok=False, error_message="Unknown invoice.")
        return
    if int(parts[1]) != query.from_user.id:
        await query.answer(ok=False, error_message="This invoice belongs to another user.")
        return
    if not settings.premium_enabled:
        await query.answer(ok=False, error_message="Premium is not available right now.")
        return
    if query.currency != "XTR" or query.total_amount != settings.premium_stars_price:
        await query.answer(
            ok=False, error_message="The invoice amount changed. Please try again."
        )
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(
    message: Message, db: Database, service: ChatService, settings: Settings
) -> None:
    payment = message.successful_payment
    tg_user = message.from_user
    if payment is None or tg_user is None:
        return

    parts = (payment.invoice_payload or "").split(":")
    if (
        len(parts) != 3
        or parts[0] != "premium"
        or not parts[1].isdigit()
        or int(parts[1]) != tg_user.id
    ):
        return

    if payment.currency != "XTR" or payment.total_amount != settings.premium_stars_price:
        return

    result = await service.grant_premium(
        tg_user.id,
        settings.premium_days,
        charge_id=payment.telegram_payment_charge_id,
        amount=payment.total_amount,
        currency=payment.currency,
    )
    if result["status"] == "ok":
        until = format_date(result["premium_until"])
        await message.answer(
            "⭐ <b>Premium activated!</b>\n\n"
            "🎲 Unlimited searches, ⚡ priority matching, 🚀 profile boost and 💬 unlimited "
            f"messaging are active until <b>{until}</b>.\n"
            "Thank you for supporting Lanka Strangers! 🇱🇰"
        )
