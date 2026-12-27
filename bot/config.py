"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc


def _parse_api_keys(raw: str | None) -> tuple[str, ...]:
    """Split GEMINI_API_KEYS on commas, semicolons or whitespace and de-duplicate."""
    if not raw:
        return ()
    keys: dict[str, None] = {}
    for part in re.split(r"[\s,;]+", raw):
        part = part.strip()
        if part:
            keys.setdefault(part, None)
    return tuple(keys)


def _parse_admin_ids(raw: str | None) -> frozenset[int]:
    if not raw:
        return frozenset()
    result: set[int] = set()
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.add(int(part))
        except ValueError as exc:
            raise ValueError(f"ADMIN_IDS contains a non-numeric value: {part!r}") from exc
    return frozenset(result)


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_ids: frozenset[int] = frozenset()
    gemini_api_keys: tuple[str, ...] = ()
    gemini_model: str = "gemini-3.5-flash-lite"
    gate_min_confidence: float = 0.6
    db_path: Path = BASE_DIR / "data" / "bot.db"
    invite_reward_days: int = 1
    premium_stars_price: int = 50
    premium_days: int = 30
    daily_search_limit: int = 50
    admin_log_chat_id: int | None = None

    @property
    def premium_enabled(self) -> bool:
        return self.premium_stars_price > 0

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids

    @classmethod
    def from_env(cls, env_file: str | os.PathLike[str] | None = None) -> Settings:
        load_dotenv(env_file or BASE_DIR / ".env")

        token = (os.getenv("BOT_TOKEN") or "").strip()
        if not token:
            raise RuntimeError(
                "Missing required environment variable: BOT_TOKEN. "
                "Copy .env.example to .env and fill it in."
            )
        if ":" not in token:
            raise RuntimeError("BOT_TOKEN does not look like a Telegram bot token.")

        gemini_api_keys = _parse_api_keys(os.getenv("GEMINI_API_KEYS"))
        if not gemini_api_keys:
            raise RuntimeError(
                "Missing required environment variable: GEMINI_API_KEYS. "
                "Add one or more Gemini API keys (comma-separated) for the Sri Lanka check."
            )
        gemini_model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()
        gate_min_confidence = _float_env("GATE_MIN_CONFIDENCE", 0.6)
        if not 0.0 <= gate_min_confidence <= 1.0:
            raise ValueError("GATE_MIN_CONFIDENCE must be between 0 and 1.")

        raw_db = (os.getenv("DB_PATH") or "data/bot.db").strip()
        db_path = Path(raw_db)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path

        invite_reward_days = _int_env("INVITE_REWARD_DAYS", 1)
        premium_stars_price = _int_env("PREMIUM_STARS_PRICE", 50)
        premium_days = _int_env("PREMIUM_DAYS", 30)
        daily_search_limit = _int_env("DAILY_SEARCH_LIMIT", 50)
        if invite_reward_days < 1:
            raise ValueError("INVITE_REWARD_DAYS must be at least 1.")
        if premium_stars_price < 0:
            raise ValueError("PREMIUM_STARS_PRICE cannot be negative.")
        if premium_days < 1:
            raise ValueError("PREMIUM_DAYS must be at least 1.")
        if daily_search_limit < 1:
            raise ValueError("DAILY_SEARCH_LIMIT must be at least 1.")

        raw_log = (os.getenv("ADMIN_LOG_CHAT_ID") or "").strip()
        admin_log_chat_id: int | None = None
        if raw_log:
            try:
                admin_log_chat_id = int(raw_log)
            except ValueError as exc:
                raise ValueError("ADMIN_LOG_CHAT_ID must be an integer chat id.") from exc

        return cls(
            bot_token=token,
            admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS")),
            gemini_api_keys=gemini_api_keys,
            gemini_model=gemini_model,
            gate_min_confidence=gate_min_confidence,
            db_path=db_path,
            invite_reward_days=invite_reward_days,
            premium_stars_price=premium_stars_price,
            premium_days=premium_days,
            daily_search_limit=daily_search_limit,
            admin_log_chat_id=admin_log_chat_id,
        )
