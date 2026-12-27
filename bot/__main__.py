"""Entry point: python -m bot"""

from __future__ import annotations

import asyncio
import hashlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand, FSInputFile, InputProfilePhotoStatic

from .config import Settings
from .db import Database
from .handlers import build_router
from .middlewares import ActivityMiddleware, PrivateOnlyMiddleware
from .paths import PROFILE_PHOTO_STAMP, WELCOME_BANNER
from .service import ChatService
from .texts import BOT_DESCRIPTION, BOT_SHORT_DESCRIPTION

COMMANDS = [
    BotCommand(command="start", description="Start and pass the Sri Lanka check"),
    BotCommand(command="next", description="Find a random partner (free)"),
    BotCommand(command="stop", description="Stop the chat or cancel a search"),
    BotCommand(command="link", description="Share your Telegram profile with your partner"),
    BotCommand(command="rules", description="Read the chat rules"),
    BotCommand(command="privacy", description="Read the privacy policy"),
    BotCommand(command="profile", description="View or edit your profile"),
    BotCommand(command="media", description="Choose which media types you receive"),
    BotCommand(command="premium", description="Unlock gender-wise search + priority matching"),
    BotCommand(command="invite", description="Invite friends and earn Premium days"),
    BotCommand(command="blocklist", description="See all blocked users"),
    BotCommand(command="del", description="Delete your own message for both sides"),
    BotCommand(command="help", description="How to use this bot"),
]


async def _sync_profile_photo(bot: Bot, log: logging.Logger) -> None:
    """Upload the welcome banner as the bot's profile photo whenever the file changes."""
    if not WELCOME_BANNER.exists():
        return
    digest = hashlib.sha256(WELCOME_BANNER.read_bytes()).hexdigest()
    stamp = ""
    try:
        if PROFILE_PHOTO_STAMP.exists():
            stamp = PROFILE_PHOTO_STAMP.read_text(encoding="utf-8").strip()
    except OSError:
        stamp = ""
    if stamp == digest:
        return
    try:
        await bot.set_my_profile_photo(
            InputProfilePhotoStatic(type="static", photo=FSInputFile(WELCOME_BANNER))
        )
    except TelegramAPIError as exc:
        log.warning("Could not update the bot profile photo: %s", exc)
        return
    try:
        PROFILE_PHOTO_STAMP.write_text(digest, encoding="utf-8")
    except OSError as exc:
        # Read-only assets dir (e.g. hardened systemd unit): the photo is set,
        # it will just be uploaded again on the next start.
        log.warning("Could not save the profile photo stamp: %s", exc)
    log.info("Bot profile photo updated from %s", WELCOME_BANNER.name)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log = logging.getLogger("lanka-strangers")

    settings = Settings.from_env()
    db = Database(settings.db_path)
    await db.connect()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    # Workflow data is injected into handlers by parameter name (db, service, settings).
    dp["settings"] = settings
    dp["db"] = db
    dp["service"] = ChatService(db, settings)
    dp.update.outer_middleware(PrivateOnlyMiddleware())
    dp.update.outer_middleware(ActivityMiddleware(db))
    dp.include_router(build_router())

    try:
        await bot.set_my_commands(COMMANDS)
        await bot.set_my_description(BOT_DESCRIPTION)
        await bot.set_my_short_description(BOT_SHORT_DESCRIPTION)
        await _sync_profile_photo(bot, log)
        me = await bot.me()
        log.info("Bot started as @%s (id=%s)", me.username, me.id)
        log.info("Database: %s", settings.db_path)
        log.info("Admins: %s", ", ".join(str(i) for i in settings.admin_ids) or "none")
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
            close_bot_session=False,
        )
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
