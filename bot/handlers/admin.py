"""Moderation and admin commands."""

from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import BaseFilter, Command, CommandObject
from aiogram.types import CallbackQuery, Message

from ..config import Settings
from ..custom_emoji import custom_emoji_list_text, message_custom_emojis
from ..db import ONLINE_WINDOW_SECONDS, Database
from ..keyboards import resetbot_keyboard
from ..service import ChatService
from ..texts import (
    PARTNER_LEFT_TEXT,
    ban_notice_text,
    esc,
    format_date,
)
from .common import notify_chat_ended, safe_edit, safe_send

router = Router(name="admin")

ADMIN_HELP = (
    "<b>Commands</b>\n"
    "/stats — total users and who is online right now\n"
    "/reports [all] — open (or recent) reports\n"
    "/resolve &lt;report_id&gt; — mark a report resolved\n"
    "/ban &lt;user_id&gt; [reason] — ban and disconnect\n"
    "/unban &lt;user_id&gt; — remove a ban\n"
    "/grantpremium &lt;user_id&gt; [days] — grant Premium\n"
    "/revokepremium &lt;user_id&gt; — revoke Premium\n"
    "/resetbot — make everyone pass the Sri Lanka check again"
)


async def _require_admin(message: Message, settings: Settings) -> bool:
    if message.from_user is None or not settings.is_admin(message.from_user.id):
        await message.answer("⛔ This command is for bot admins only.")
        return False
    return True


class AdminCustomEmojiFilter(BaseFilter):
    """Matches messages from admins that contain at least one Telegram Premium emoji."""

    async def __call__(self, message: Message, settings: Settings) -> bool:
        if message.from_user is None or not settings.is_admin(message.from_user.id):
            return False
        return bool(message_custom_emojis(message))


@router.message(AdminCustomEmojiFilter())
async def admin_custom_emoji_ids(message: Message) -> None:
    """Admins can forward/send a message with Premium emojis to get their IDs and HTML."""
    items = message_custom_emojis(message)
    if items:
        await message.answer(custom_emoji_list_text(items))


def _parse_target(args: str | None) -> tuple[int | None, str]:
    """Split '<user_id> [rest]' into (user_id, rest)."""
    parts = (args or "").strip().split(maxsplit=1)
    if not parts or not parts[0].isdigit():
        return None, ""
    return int(parts[0]), (parts[1].strip() if len(parts) > 1 else "")


def _who(user_id: int, username: str | None, name: str | None) -> str:
    handle = f" (@{esc(username)})" if username else ""
    return f"{esc(name or 'Stranger')}{handle} — <code>{user_id}</code>"


@router.message(Command("admin"))
async def cmd_admin(message: Message, db: Database, settings: Settings) -> None:
    if not await _require_admin(message, settings):
        return
    stats = await db.get_stats()
    await message.answer(
        "🛡 <b>Admin dashboard</b>\n\n"
        f"👥 Users: <b>{stats['users_total']}</b> total / <b>{stats['users_verified']}</b> verified\n"
        f"🟢 Online now: <b>{stats['online_now']}</b>\n"
        f"💬 Active chats: <b>{stats['active_chats']}</b>\n"
        f"⏳ In queue: <b>{stats['queue_size']}</b>\n"
        f"🚨 Open reports: <b>{stats['open_reports']}</b>\n"
        f"🚫 Banned: <b>{stats['users_banned']}</b>\n"
        f"⭐ Premium: <b>{stats['premium_users']}</b>\n"
        f"🗂 Total chats: <b>{stats['total_chats']}</b>\n\n"
        f"{ADMIN_HELP}"
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, settings: Settings) -> None:
    """Owner/admin-only: how many people use the bot and how many are online right now."""
    if not await _require_admin(message, settings):
        return
    stats = await db.get_stats()
    minutes = max(1, ONLINE_WINDOW_SECONDS // 60)
    await message.answer(
        "📊 <b>Bot stats</b>\n\n"
        f"👥 Total users: <b>{stats['users_total']}</b>\n"
        f"✅ Verified users: <b>{stats['users_verified']}</b>\n"
        f"🟢 Online now: <b>{stats['online_now']}</b> <i>(active in the last {minutes} min)</i>\n"
        f"⏳ Searching now: <b>{stats['queue_size']}</b>\n"
        f"💬 Active chats now: <b>{stats['active_chats']}</b>\n"
        f"🚫 Banned: <b>{stats['users_banned']}</b>"
    )


@router.message(Command("reports"))
async def cmd_reports(message: Message, command: CommandObject, db: Database, settings: Settings) -> None:
    if not await _require_admin(message, settings):
        return
    show_all = (command.args or "").strip().lower() == "all"
    reports = await db.list_reports(status=None if show_all else "open", limit=10)
    if not reports:
        await message.answer("No reports found." if show_all else "No open reports. 🎉")
        return

    lines = ["🚨 <b>Reports</b> (latest 10)" if show_all else "🚨 <b>Open reports</b> (latest 10)", ""]
    for report in reports:
        lines.append(
            f"<b>#{report['id']}</b> • {esc(format_date(report['created_at']))} • "
            f"<b>{esc(report['status'])}</b>"
        )
        lines.append(
            "👤 Reporter: "
            + _who(report["reporter_id"], report.get("reporter_username"), report.get("reporter_name"))
        )
        lines.append(
            "🎯 Reported: "
            + _who(report["reported_id"], report.get("reported_username"), report.get("reported_name"))
        )
        lines.append(
            f"💬 Chat: <code>{report['session_id'] if report['session_id'] is not None else 'n/a'}</code>"
        )
        lines.append(f"📝 Reason: {esc(report['reason'])}")
        lines.append("")
    await message.answer("\n".join(lines).strip())


@router.message(Command("resolve"))
async def cmd_resolve(message: Message, command: CommandObject, db: Database, settings: Settings) -> None:
    if not await _require_admin(message, settings):
        return
    raw = (command.args or "").strip()
    if not raw.isdigit():
        await message.answer("Usage: /resolve &lt;report_id&gt;")
        return
    ok = await db.resolve_report(int(raw), message.from_user.id)
    await message.answer(
        f"✅ Report #{int(raw)} marked as resolved." if ok else "Report not found or already resolved."
    )


@router.message(Command("ban"))
async def cmd_ban(
    message: Message, bot: Bot, command: CommandObject, db: Database, service: ChatService, settings: Settings
) -> None:
    if not await _require_admin(message, settings):
        return
    target_id, reason = _parse_target(command.args)
    if target_id is None:
        await message.answer("Usage: /ban &lt;user_id&gt; [reason]")
        return
    if target_id == message.from_user.id:
        await message.answer("You can't ban yourself.")
        return
    reason = reason[:200] or "No reason provided"

    result = await service.ban_user(target_id, reason, admin_id=message.from_user.id)
    if result is None:
        await message.answer("User not found.")
        return

    target = result["target"]
    ended = result["ended"]
    if ended is not None:
        await notify_chat_ended(
            bot,
            ended,
            leaver_text=ban_notice_text(reason),
            partner_text=PARTNER_LEFT_TEXT,
            feedback_to_leaver=False,
            feedback_to_partner=True,
        )
    else:
        await safe_send(bot, target_id, ban_notice_text(reason))

    await message.answer(
        f"🚫 Banned {_who(target_id, target.get('username'), target.get('first_name'))}\n"
        f"Reason: {esc(reason)}"
        + ("\nTheir active chat was ended and their partner was notified." if ended else "")
    )


@router.message(Command("unban"))
async def cmd_unban(message: Message, command: CommandObject, service: ChatService, settings: Settings) -> None:
    if not await _require_admin(message, settings):
        return
    target_id, _ = _parse_target(command.args)
    if target_id is None:
        await message.answer("Usage: /unban &lt;user_id&gt;")
        return
    ok = await service.unban_user(target_id)
    await message.answer("✅ User unbanned." if ok else "User not found.")


@router.message(Command("grantpremium"))
async def cmd_grant_premium(
    message: Message, bot: Bot, command: CommandObject, db: Database, service: ChatService, settings: Settings
) -> None:
    if not await _require_admin(message, settings):
        return
    target_id, rest = _parse_target(command.args)
    if target_id is None:
        await message.answer("Usage: /grantpremium &lt;user_id&gt; [days]")
        return
    days = settings.premium_days
    if rest:
        if not rest.isdigit() or not (1 <= int(rest) <= 36500):
            await message.answer("Days must be a number between 1 and 36500.")
            return
        days = int(rest)

    result = await service.grant_premium(target_id, days)
    if result["status"] != "ok":
        await message.answer("User not found.")
        return
    user = await db.get_user(target_id)
    until = format_date(result["premium_until"])
    await message.answer(
        f"⭐ Premium granted to {_who(target_id, user.get('username') if user else None, user.get('first_name') if user else None)} "
        f"for <b>{days} days</b> (until <b>{esc(until)}</b>)."
    )
    await safe_send(
        bot,
        target_id,
        "⭐ <b>Premium activated!</b>\n\n"
        f"An admin granted you Premium for <b>{days} days</b> (until <b>{esc(until)}</b>).\n"
        "Enjoy unlimited gender filters and priority matching! 🇱🇰",
    )


@router.message(Command("revokepremium"))
async def cmd_revoke_premium(
    message: Message, command: CommandObject, service: ChatService, settings: Settings
) -> None:
    if not await _require_admin(message, settings):
        return
    target_id, _ = _parse_target(command.args)
    if target_id is None:
        await message.answer("Usage: /revokepremium &lt;user_id&gt;")
        return
    ok = await service.revoke_premium(target_id)
    await message.answer("✅ Premium revoked." if ok else "User not found.")


@router.message(Command("resetbot"))
async def cmd_resetbot(message: Message, db: Database, settings: Settings) -> None:
    if not await _require_admin(message, settings):
        return
    stats = await db.get_stats()
    await message.answer(
        "⚠️ <b>Reset everyone's verification?</b>\n\n"
        f"This logs out <b>{stats['users_total']}</b> user(s) from the Sri Lanka check, "
        f"clears the search queue (<b>{stats['queue_size']}</b>) and ends all active chats "
        f"(<b>{stats['active_chats']}</b>). Every user — including you — must accept the "
        "rules and pass the AI check again.\n\n"
        "Profiles, Premium status, gender/filter, blocks, reports, referrals and bans "
        "are kept.\n\n"
        "Tap <b>♻️ Yes, reset everyone</b> to confirm.",
        reply_markup=resetbot_keyboard(),
    )


@router.callback_query(F.data == "resetbot:confirm")
async def on_resetbot_confirm(
    callback: CallbackQuery, service: ChatService, settings: Settings
) -> None:
    if not settings.is_admin(callback.from_user.id):
        await callback.answer("This button is for bot admins only.", show_alert=True)
        return
    result = await service.reset_all_users()
    await callback.answer("Reset done.")
    if callback.message is not None:
        await safe_edit(
            callback.message,
            "✅ <b>Reset complete.</b>\n\n"
            f"👥 Users who must verify again: <b>{result['users_reset']}</b>\n"
            f"💬 Active chats ended: <b>{result['chats_ended']}</b>\n"
            f"⏳ Queue cleared: <b>{result['queue_cleared']}</b>\n"
            f"🧹 Pending questions cleared: <b>{result['challenges_cleared']}</b>\n\n"
            "Send /start to try the Sri Lanka check yourself.",
            reply_markup=None,
        )


@router.callback_query(F.data == "resetbot:cancel")
async def on_resetbot_cancel(callback: CallbackQuery, settings: Settings) -> None:
    if not settings.is_admin(callback.from_user.id):
        await callback.answer("This button is for bot admins only.", show_alert=True)
        return
    await callback.answer("Cancelled.")
    if callback.message is not None:
        await safe_edit(
            callback.message, "Reset cancelled — nothing was changed.", reply_markup=None
        )
