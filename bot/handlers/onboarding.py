"""Onboarding: rules acceptance and the AI-judged Sri Lanka community check."""

from __future__ import annotations

import asyncio
import math
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import BaseFilter, Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message

from ..ai_gate import GateUnavailable, new_question
from ..config import Settings
from ..db import Database
from ..keyboards import agree_keyboard, gender_keyboard, main_menu, profile_keyboard
from ..service import AGE_MAX, AGE_MIN, GENDERS, ChatService
from ..texts import (
    AGE_INVALID_TEXT,
    AGE_PROMPT_TEXT,
    AGE_UNDERAGE_TEXT,
    BANNED_TEXT,
    BTN_FIND_BOY,
    BTN_FIND_GIRL,
    BTN_NEXT,
    BTN_PROFILE,
    BTN_STOP,
    GATE_EXPIRED_TEXT,
    GATE_LOADING_FRAMES,
    GATE_RULES_FIRST_TEXT,
    GATE_TEXT_ONLY_TEXT,
    GATE_UNAVAILABLE_TEXT,
    GENDER_PROMPT_TEXT,
    GENDER_SAVED_TEXT,
    HELP_TEXT,
    PRIVACY_TEXT,
    RULES_TEXT,
    VERIFIED_TEXT,
    VERIFY_FIRST_TEXT,
    WELCOME_TEXT,
    age_saved_text,
    format_date,
    gate_locked_text,
    gate_question_text,
    gender_label,
    profile_text,
    welcome_back_text,
)
from .common import safe_edit, safe_send

router = Router(name="onboarding")

GATE_TTL = timedelta(minutes=10)
GATE_LOCK = timedelta(minutes=10)
MAX_GATE_ATTEMPTS = 10
LOADING_INTERVAL = 0.8

# Reply-keyboard labels: while waiting for an age these should still reach their
# own handlers instead of being read as an age answer.
MENU_TEXTS = frozenset({BTN_NEXT, BTN_STOP, BTN_FIND_GIRL, BTN_FIND_BOY, BTN_PROFILE})


async def _animate_loading(loading: Message, bot: Bot, chat_id: int) -> None:
    """Cycle the loading frames in place and keep the Telegram 'typing' status alive."""
    frame = 1
    while True:
        with suppress(TelegramAPIError, AttributeError):
            await bot.send_chat_action(chat_id, "typing")
        await asyncio.sleep(LOADING_INTERVAL)
        await safe_edit(loading, GATE_LOADING_FRAMES[frame % len(GATE_LOADING_FRAMES)])
        frame += 1


async def _stop_animator(task: asyncio.Task[None]) -> None:
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


async def _finish_loading(loading: Message, text: str, reply_markup=None) -> None:
    """Replace the loading animation with the final outcome (send it if editing fails)."""
    if not await safe_edit(loading, text, reply_markup=reply_markup):
        await loading.answer(text, reply_markup=reply_markup)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _is_expired(created_at: str) -> bool:
    created = _parse_dt(created_at)
    if created is None:
        return True
    return datetime.now(UTC) - created > GATE_TTL


async def _issue_question(
    db: Database, user_id: int, *, attempts: int = 0, reason: str | None = None
) -> str:
    """Pick a fresh question, persist it for this user and render the prompt."""
    previous = await db.get_gate_challenge(user_id)
    question = new_question(exclude=previous["question"] if previous else None)
    await db.save_gate_challenge(user_id, question, attempts=attempts)
    return gate_question_text(question, reason=reason)


class AgeAnswerFilter(BaseFilter):
    """Matches a verified user's text reply while the bot is waiting for their age."""

    async def __call__(self, message: Message, db: Database) -> bool:
        if message.from_user is None or getattr(message.from_user, "is_bot", False):
            return False
        text = (message.text or "").strip()
        if not text or text.startswith("/") or text in MENU_TEXTS:
            return False
        user = await db.get_user(message.from_user.id)
        if user is None or not user["verified_at"] or user["banned_at"]:
            return False
        if not user.get("age_pending"):
            return False
        return await db.get_active_chat(message.from_user.id) is None


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    db: Database,
    service: ChatService,
    settings: Settings,
) -> None:
    tg_user = message.from_user
    if tg_user is None:
        return

    user = await db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    if user["banned_at"]:
        await message.answer(BANNED_TEXT)
        return

    payload = (command.args or "").strip()
    if payload == "rules":
        # Deep link from the bot description ("Rules").
        await message.answer(RULES_TEXT)
    elif payload == "privacy":
        # Deep link from the bot description ("Privacy Policy").
        await message.answer(PRIVACY_TEXT)
    elif not user["verified_at"] and payload.startswith("ref_"):
        raw_inviter = payload[4:]
        if raw_inviter.isdigit():
            inviter_id = int(raw_inviter)
            if inviter_id != tg_user.id:
                inviter = await db.get_user(inviter_id)
                if inviter is not None and inviter["verified_at"] and not inviter["banned_at"]:
                    await db.set_referred_by(tg_user.id, inviter_id)
                    user = await db.get_user(tg_user.id) or user

    if user["verified_at"]:
        if user.get("age") is None:
            await db.set_age_pending(tg_user.id, True)
            await message.answer(AGE_PROMPT_TEXT)
        elif not user["gender"]:
            await db.set_age_pending(tg_user.id, False)
            await message.answer(GENDER_PROMPT_TEXT, reply_markup=gender_keyboard("onboard"))
        else:
            await db.set_age_pending(tg_user.id, False)
            await message.answer(
                welcome_back_text(user, service.premium_active(user)),
                reply_markup=main_menu(),
            )
        return

    if user["rules_accepted_at"]:
        # Rules are already accepted (e.g. the previous question expired): ask a new one.
        await message.answer(await _issue_question(db, tg_user.id))
        return

    await message.answer(WELCOME_TEXT, reply_markup=agree_keyboard())


@router.callback_query(F.data == "agree_rules")
async def on_agree_rules(
    callback: CallbackQuery, db: Database, service: ChatService, settings: Settings
) -> None:
    tg_user = callback.from_user
    user = await db.get_user(tg_user.id)
    if user is None:
        user = await db.upsert_user(tg_user.id, tg_user.username, tg_user.first_name)
    if user["banned_at"]:
        await callback.answer("Your account is banned.", show_alert=True)
        return
    if user["verified_at"]:
        await callback.answer("You're already verified.")
        if callback.message is not None:
            if user.get("age") is None:
                await db.set_age_pending(tg_user.id, True)
                await safe_edit(callback.message, AGE_PROMPT_TEXT, reply_markup=None)
            else:
                await db.set_age_pending(tg_user.id, False)
                await safe_edit(
                    callback.message,
                    welcome_back_text(user, service.premium_active(user)),
                    reply_markup=None,
                )
        return

    await db.accept_rules(tg_user.id)
    await callback.answer()
    if callback.message is not None:
        await safe_edit(
            callback.message, await _issue_question(db, tg_user.id), reply_markup=None
        )


async def handle_gate_answer(
    message: Message, bot: Bot, db: Database, service: ChatService
) -> None:
    """Judge an unverified user's message as their answer to the current question."""
    tg_user = message.from_user
    if tg_user is None:
        return

    user = await db.get_user(tg_user.id)
    if user is None or not user["rules_accepted_at"]:
        await message.answer(GATE_RULES_FIRST_TEXT)
        return
    if user["banned_at"]:
        await message.answer(BANNED_TEXT)
        return

    answer = (message.text or message.caption or "").strip()
    if not answer:
        await message.answer(GATE_TEXT_ONLY_TEXT)
        return
    if answer.startswith("/"):
        await message.answer(VERIFY_FIRST_TEXT)
        return

    now = datetime.now(UTC)
    challenge = await db.get_gate_challenge(tg_user.id)

    if challenge is not None and challenge["locked_until"]:
        locked_until = _parse_dt(challenge["locked_until"])
        if locked_until is not None and locked_until > now:
            minutes = max(1, math.ceil((locked_until - now).total_seconds() / 60))
            await message.answer(gate_locked_text(minutes))
            return
        # Lock has expired: start over with a clean question.
        await message.answer(await _issue_question(db, tg_user.id))
        return

    if challenge is None or _is_expired(challenge["created_at"]):
        text = await _issue_question(db, tg_user.id)
        if challenge is not None:
            text = GATE_EXPIRED_TEXT + text
        await message.answer(text)
        return

    loading = await message.answer(GATE_LOADING_FRAMES[0])
    animator = asyncio.create_task(_animate_loading(loading, bot, tg_user.id))
    try:
        try:
            verdict = await service.judge_gate(challenge["question"], answer)
        except GateUnavailable:
            verdict = None
    finally:
        await _stop_animator(animator)

    if verdict is None:
        # Never punish the user for an API hiccup; keep the same question.
        await _finish_loading(loading, GATE_UNAVAILABLE_TEXT)
        return

    if not verdict.passed:
        attempts = int(challenge["attempts"]) + 1
        if attempts >= MAX_GATE_ATTEMPTS:
            until = (now + GATE_LOCK).isoformat(timespec="seconds")
            await db.lock_gate(tg_user.id, until)
            await _finish_loading(loading, gate_locked_text(int(GATE_LOCK.total_seconds() // 60)))
            return
        reason = verdict.reason or "Try another one!"
        text = await _issue_question(db, tg_user.id, attempts=attempts, reason=reason)
        await _finish_loading(loading, text)
        return

    result = await service.pass_gate(tg_user.id)
    status = result["status"]
    if status == "banned":
        await db.delete_gate_challenge(tg_user.id)
        await _finish_loading(loading, BANNED_TEXT)
        return
    if status == "already_verified":
        await db.delete_gate_challenge(tg_user.id)
        verified_user = result["user"]
        if verified_user.get("age") is None:
            await db.set_age_pending(tg_user.id, True)
            await _finish_loading(loading, AGE_PROMPT_TEXT)
        elif not verified_user["gender"]:
            await db.set_age_pending(tg_user.id, False)
            await _finish_loading(
                loading, GENDER_PROMPT_TEXT, reply_markup=gender_keyboard("onboard")
            )
        else:
            await db.set_age_pending(tg_user.id, False)
            await _finish_loading(
                loading,
                welcome_back_text(verified_user, service.premium_active(verified_user)),
                reply_markup=main_menu(),
            )
        return
    if status != "ok":
        await _finish_loading(loading, VERIFY_FIRST_TEXT)
        return

    await db.delete_gate_challenge(tg_user.id)
    await _finish_loading(loading, VERIFIED_TEXT)
    updated = result["user"]
    if updated.get("age") is None:
        # New users tell us their age right after verification.
        await db.set_age_pending(tg_user.id, True)
        await message.answer(AGE_PROMPT_TEXT)
    elif updated["gender"]:
        # Returning users (e.g. after /resetbot) keep their saved age and gender.
        await db.set_age_pending(tg_user.id, False)
        await message.answer(
            welcome_back_text(updated, service.premium_active(updated)),
            reply_markup=main_menu(),
        )
    else:
        await db.set_age_pending(tg_user.id, False)
        await message.answer(GENDER_PROMPT_TEXT, reply_markup=gender_keyboard("onboard"))

    referral = result.get("referral")
    if referral:
        days = int(referral["reward_days"])
        day_word = "day" if days == 1 else "days"
        until = format_date(referral.get("premium_until"))
        await safe_send(
            bot,
            int(referral["inviter_id"]),
            "🎉 <b>New verified friend!</b>\n"
            "Someone joined with your invite link.\n"
            f"⭐ +{days} {day_word} of Premium added — active until <b>{until}</b>.",
        )


@router.callback_query(F.data.startswith("onboard:gender:"))
async def onboard_gender(
    callback: CallbackQuery, db: Database, service: ChatService
) -> None:
    value = (callback.data or "").rsplit(":", 1)[-1]
    if value not in GENDERS:
        await callback.answer("Invalid choice.", show_alert=True)
        return

    user = await db.get_user(callback.from_user.id)
    if user is None or not user["verified_at"]:
        await callback.answer("Pass the quick Sri Lanka check first.", show_alert=True)
        return
    if user["banned_at"]:
        await callback.answer("Your account is banned.", show_alert=True)
        return

    await db.set_gender(callback.from_user.id, value)
    updated = await db.get_user(callback.from_user.id) or user
    await callback.answer(GENDER_SAVED_TEXT)

    if callback.message is not None:
        await safe_edit(
            callback.message,
            f"✅ Gender saved: <b>{gender_label(value)}</b>",
            reply_markup=None,
        )
        if updated.get("age") is None:
            await db.set_age_pending(callback.from_user.id, True)
            await callback.message.answer(AGE_PROMPT_TEXT)
        else:
            await callback.message.answer(
                welcome_back_text(updated, service.premium_active(updated)),
                reply_markup=main_menu(),
            )


@router.message(AgeAnswerFilter())
async def handle_age_answer(message: Message, db: Database, service: ChatService) -> None:
    """Save the age the user sends while the bot is waiting for it."""
    tg_user = message.from_user
    if tg_user is None:
        return
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer(AGE_INVALID_TEXT)
        return
    age = int(text)
    if age < AGE_MIN:
        await message.answer(AGE_UNDERAGE_TEXT)
        return
    if age > AGE_MAX:
        await message.answer(AGE_INVALID_TEXT)
        return

    await db.set_age(tg_user.id, age)
    user = await db.get_user(tg_user.id)
    await message.answer(age_saved_text(age))
    if user is None:
        return
    if not user["gender"]:
        await message.answer(GENDER_PROMPT_TEXT, reply_markup=gender_keyboard("onboard"))
    else:
        # Age changed from the profile screen: show the refreshed profile card.
        quota = await service.search_quota(tg_user.id)
        await message.answer(
            profile_text(
                user,
                service.premium_active(user),
                searches_left=quota["searches_left"],
                search_limit=quota["limit"],
            ),
            reply_markup=profile_keyboard(),
        )


@router.message(Command("rules"))
async def cmd_rules(message: Message) -> None:
    await message.answer(RULES_TEXT)


@router.message(Command("privacy"))
async def cmd_privacy(message: Message) -> None:
    await message.answer(PRIVACY_TEXT)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)
