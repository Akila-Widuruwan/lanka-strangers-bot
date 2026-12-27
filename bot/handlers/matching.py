"""Matching, stopping, message relay, /link, /invite and /del."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
)
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from ..config import Settings
from ..db import Database
from ..keyboards import (
    gender_keyboard,
    main_menu,
    premium_keyboard,
    premium_offer_keyboard,
)
from ..media import MEDIA_LABELS, media_kind
from ..service import ChatService
from ..texts import (
    AGE_PROMPT_TEXT,
    ALREADY_SEARCHING_TEXT,
    BANNED_TEXT,
    BTN_FIND_BOY,
    BTN_FIND_GIRL,
    BTN_NEXT,
    BTN_STOP,
    DEL_DONE_TEXT,
    DEL_NO_TARGET_TEXT,
    DEL_NOT_YOURS_TEXT,
    DEL_PARTIAL_TEXT,
    GENDER_REQUIRED_TEXT,
    LINK_NOT_IN_CHAT_TEXT,
    LINK_SHARED_TO_USER_TEXT,
    NO_ACTIVE_CHAT_FOR_DEL_TEXT,
    NOT_IN_CHAT_TEXT,
    NOTHING_TO_STOP_TEXT,
    PARTNER_LEFT_TEXT,
    PARTNER_UNAVAILABLE_TEXT,
    SEARCH_CANCELLED_TEXT,
    SEARCHING_TEXT,
    STOPPED_CHAT_TEXT,
    UNSUPPORTED_MESSAGE_TEXT,
    VERIFY_FIRST_TEXT,
    invite_text,
    media_blocked_text,
    premium_required_text,
    profile_link_html,
    search_limit_reached_text,
)
from .common import (
    announce_match,
    notify_chat_ended,
    safe_send,
    send_feedback_prompt,
)
from .onboarding import handle_gate_answer

router = Router(name="matching")


async def _premium_offer(
    reply: Message, user: dict, settings: Settings, *, premium: bool = False
) -> None:
    """Show the Premium Benefits + Status screen (Find Girl / Find Boy gate)."""
    await reply.answer(
        premium_required_text(user, premium=premium),
        reply_markup=premium_offer_keyboard(settings.premium_stars_price),
    )


async def _limit_reached(reply: Message, settings: Settings) -> None:
    """Tell a free user their daily searches are used up (Premium = unlimited)."""
    await reply.answer(
        search_limit_reached_text(settings.daily_search_limit),
        reply_markup=premium_keyboard(settings.premium_stars_price),
    )


async def _run_search(
    tg_user,
    reply: Message,
    bot: Bot,
    db: Database,
    service: ChatService,
    settings: Settings,
    *,
    pref: str | None = None,
) -> None:
    user = await db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    if user["banned_at"]:
        await reply.answer(BANNED_TEXT)
        return
    if not user["verified_at"]:
        await reply.answer(VERIFY_FIRST_TEXT)
        return
    if not user.get("age"):
        await db.set_age_pending(tg_user.id, True)
        await reply.answer(AGE_PROMPT_TEXT)
        return
    if not user["gender"]:
        await reply.answer(GENDER_REQUIRED_TEXT, reply_markup=gender_keyboard("onboard"))
        return
    if user.get("age_pending"):
        await db.set_age_pending(tg_user.id, False)

    # Gender-wise search (Find Girl / Find Boy, or Next while such a filter is
    # saved) is Premium-only. Check before touching the saved filter or the
    # current chat so nothing changes when the offer screen is shown.
    target_pref = pref if pref is not None else (user["pref"] or "any")
    if target_pref != "any" and not service.premium_active(user):
        await _premium_offer(reply, user, settings)
        return

    if pref is not None and pref != user["pref"]:
        await db.set_pref(tg_user.id, pref)
        user["pref"] = pref

    # Free users get settings.daily_search_limit searches per day (Premium is
    # unlimited). Check before ending the current chat so nothing is lost when
    # the limit is already used up.
    if not service.premium_active(user) and not await db.is_queued(tg_user.id):
        quota = await service.search_quota(tg_user.id)
        if quota["searches_left"] <= 0:
            await _limit_reached(reply, settings)
            return

    # /next (or Find Girl/Boy) in an active chat leaves the current partner first.
    ended = await service.end_chat(tg_user.id, reason="next")
    if ended is not None:
        await notify_chat_ended(
            bot,
            ended,
            leaver_text=STOPPED_CHAT_TEXT,
            partner_text=PARTNER_LEFT_TEXT,
        )

    result = await service.start_search(tg_user.id)
    status = result["status"]
    if status == "matched":
        await announce_match(bot, service, result)
    elif status == "in_chat":
        # A waiting user can be matched in the tiny window after /next was pressed.
        # Do not throw that new match away; let the user decide what to do next.
        await reply.answer(
            "🎉 You were just matched with a partner! Check the message above, or tap "
            "🎲 Next again if you want someone new.",
            reply_markup=main_menu(),
        )
    elif status == "searching":
        text = ALREADY_SEARCHING_TEXT if result.get("already_searching") else SEARCHING_TEXT
        await reply.answer(text, reply_markup=main_menu())
    elif status == "premium_required":
        await _premium_offer(reply, user, settings)
    elif status == "limit_reached":
        await _limit_reached(reply, settings)
    elif status == "no_age":
        await db.set_age_pending(tg_user.id, True)
        await reply.answer(AGE_PROMPT_TEXT)
    elif status == "no_gender":
        await reply.answer(GENDER_REQUIRED_TEXT, reply_markup=gender_keyboard("onboard"))
    elif status == "banned":
        await reply.answer(BANNED_TEXT)
    else:
        await reply.answer(VERIFY_FIRST_TEXT)


async def _start_search(
    message: Message,
    bot: Bot,
    db: Database,
    service: ChatService,
    settings: Settings,
    *,
    pref: str | None = None,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return
    await _run_search(tg_user, message, bot, db, service, settings, pref=pref)


@router.message(Command("next"))
async def cmd_next(
    message: Message, bot: Bot, db: Database, service: ChatService, settings: Settings
) -> None:
    await _start_search(message, bot, db, service, settings)


@router.message(F.text == BTN_NEXT)
async def btn_next(
    message: Message, bot: Bot, db: Database, service: ChatService, settings: Settings
) -> None:
    await _start_search(message, bot, db, service, settings)


@router.message(F.text == BTN_FIND_GIRL)
async def btn_find_girl(
    message: Message, bot: Bot, db: Database, service: ChatService, settings: Settings
) -> None:
    await _start_search(message, bot, db, service, settings, pref="girl")


@router.message(F.text == BTN_FIND_BOY)
async def btn_find_boy(
    message: Message, bot: Bot, db: Database, service: ChatService, settings: Settings
) -> None:
    await _start_search(message, bot, db, service, settings, pref="boy")


@router.callback_query(F.data == "search:any")
async def on_search_any(
    callback: CallbackQuery,
    bot: Bot,
    db: Database,
    service: ChatService,
    settings: Settings,
) -> None:
    """Fallback button on the Premium screen: switch to free random search."""
    await callback.answer()
    if callback.message is not None:
        await _run_search(
            callback.from_user, callback.message, bot, db, service, settings, pref="any"
        )


@router.message(Command("stop"))
async def cmd_stop(
    message: Message, bot: Bot, db: Database, service: ChatService, settings: Settings
) -> None:
    await _stop(message, bot, db, service)


@router.message(F.text == BTN_STOP)
async def btn_stop(
    message: Message, bot: Bot, db: Database, service: ChatService, settings: Settings
) -> None:
    await _stop(message, bot, db, service)


async def _stop(message: Message, bot: Bot, db: Database, service: ChatService) -> None:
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

    ended = await service.end_chat(tg_user.id, reason="left")
    if ended is not None:
        await notify_chat_ended(
            bot,
            ended,
            leaver_text=STOPPED_CHAT_TEXT,
            partner_text=PARTNER_LEFT_TEXT,
        )
        return

    if await service.cancel_search(tg_user.id):
        await message.answer(SEARCH_CANCELLED_TEXT, reply_markup=main_menu())
        return

    await message.answer(NOTHING_TO_STOP_TEXT, reply_markup=main_menu())


@router.message(Command("link"))
async def cmd_link(
    message: Message, bot: Bot, db: Database, service: ChatService, settings: Settings
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return
    user = await db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    if not user["verified_at"]:
        await message.answer(VERIFY_FIRST_TEXT)
        return
    if user["banned_at"]:
        await message.answer(BANNED_TEXT)
        return

    active = await db.get_active_chat(tg_user.id)
    if active is None:
        await message.answer(LINK_NOT_IN_CHAT_TEXT)
        return

    partner_id = int(active["partner_id"])
    link_html = profile_link_html(user)
    delivered = await safe_send(
        bot,
        partner_id,
        f"🔗 Your partner shared their Telegram profile:\n{link_html}",
    )
    if not delivered:
        ended = await service.end_chat(tg_user.id, reason="partner_unreachable")
        await message.answer(PARTNER_UNAVAILABLE_TEXT)
        if ended is not None:
            await send_feedback_prompt(bot, int(ended["session_id"]), tg_user.id)
        return
    await message.answer(LINK_SHARED_TO_USER_TEXT)


@router.message(Command("invite"))
async def cmd_invite(
    message: Message, bot: Bot, db: Database, settings: Settings
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return
    user = await db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    if not user["verified_at"]:
        await message.answer(VERIFY_FIRST_TEXT)
        return
    if user["banned_at"]:
        await message.answer(BANNED_TEXT)
        return

    me = await bot.me()
    if not me.username:
        await message.answer("⚠️ Invite links are unavailable right now. Please try again later.")
        return
    link = f"https://t.me/{me.username}?start=ref_{tg_user.id}"
    invited_count = await db.count_referrals(tg_user.id)
    await message.answer(invite_text(link, invited_count, settings.invite_reward_days))


@router.message(Command("del"))
async def cmd_del(
    message: Message, bot: Bot, db: Database, service: ChatService
) -> None:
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

    active = await db.get_active_chat(tg_user.id)
    if active is None:
        await message.answer(NO_ACTIVE_CHAT_FOR_DEL_TEXT)
        return

    session_id = int(active["session_id"])
    partner_id = int(active["partner_id"])

    if message.reply_to_message is not None:
        row = await db.get_relayed_message(
            session_id, tg_user.id, message.reply_to_message.message_id
        )
        if row is None:
            await message.answer(DEL_NOT_YOURS_TEXT)
            return
    else:
        row = await db.get_latest_relayed_message(session_id, tg_user.id)
        if row is None:
            await message.answer(DEL_NO_TARGET_TEXT)
            return

    async def _try_delete(chat_id: int, message_id: int) -> bool:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
            return True
        except TelegramAPIError:
            return False

    own_ok = await _try_delete(tg_user.id, int(row["sender_msg_id"]))
    partner_ok = await _try_delete(partner_id, int(row["receiver_msg_id"]))
    await db.delete_relayed_message(int(row["id"]))

    if own_ok and partner_ok:
        await message.answer(DEL_DONE_TEXT)
    elif own_ok:
        await message.answer(DEL_PARTIAL_TEXT)
    elif partner_ok:
        await message.answer(
            "🗑 Deleted from your partner's chat, but it was too old to delete from yours."
        )
    else:
        await message.answer(
            "⚠️ Couldn't delete that message — Telegram only allows deleting messages within 48 hours."
        )


async def _end_unreachable(
    message: Message, bot: Bot, db: Database, service: ChatService, user_id: int
) -> None:
    ended = await service.end_chat(user_id, reason="partner_unreachable")
    await message.answer(PARTNER_UNAVAILABLE_TEXT)
    if ended is not None:
        await send_feedback_prompt(bot, int(ended["session_id"]), user_id)


@router.message(F.chat.type == "private")
async def relay_message(
    message: Message,
    bot: Bot,
    db: Database,
    service: ChatService,
    settings: Settings,
) -> None:
    """Catch-all: relay every message (including shared contacts) anonymously."""
    tg_user = message.from_user
    if tg_user is None:
        return

    user = await db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    if user["banned_at"]:
        await message.answer(BANNED_TEXT)
        return
    if not user["verified_at"]:
        # Unverified users are answering the Sri Lanka check, not chatting yet.
        await handle_gate_answer(message, bot, db, service)
        return

    active = await db.get_active_chat(tg_user.id)
    if active is None:
        if await db.is_queued(tg_user.id):
            await message.answer(ALREADY_SEARCHING_TEXT, reply_markup=main_menu())
        else:
            await message.answer(NOT_IN_CHAT_TEXT, reply_markup=main_menu())
        return

    partner_id = int(active["partner_id"])
    session_id = int(active["session_id"])

    # Respect the recipient's /media preferences: disabled types are not delivered.
    kind = media_kind(message)
    if kind is not None:
        partner_media = await db.get_media_settings(partner_id)
        if not partner_media.get(kind, True):
            await message.answer(media_blocked_text(MEDIA_LABELS[kind]))
            return

    try:
        copied = await bot.copy_message(
            chat_id=partner_id,
            from_chat_id=tg_user.id,
            message_id=message.message_id,
        )
    except TelegramForbiddenError:
        await _end_unreachable(message, bot, db, service, tg_user.id)
        return
    except TelegramBadRequest as exc:
        error_text = str(exc).lower()
        if any(
            token in error_text
            for token in ("blocked", "chat not found", "user is deactivated", "bot can't initiate")
        ):
            await _end_unreachable(message, bot, db, service, tg_user.id)
        else:
            await message.answer(UNSUPPORTED_MESSAGE_TEXT)
        return
    except TelegramAPIError:
        await message.answer("⚠️ Couldn't deliver that message. Please try again.")
        return

    if copied is None:
        await message.answer(UNSUPPORTED_MESSAGE_TEXT)
        return

    await db.add_relayed_message(
        session_id=session_id,
        sender_id=tg_user.id,
        receiver_id=partner_id,
        sender_msg_id=message.message_id,
        receiver_msg_id=copied.message_id,
    )
