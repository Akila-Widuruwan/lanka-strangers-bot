from pathlib import Path

import pytest

from bot.config import Settings

_ENV_NAMES = (
    "BOT_TOKEN",
    "GEMINI_API_KEYS",
    "GEMINI_MODEL",
    "GATE_MIN_CONFIDENCE",
    "ADMIN_IDS",
    "DB_PATH",
    "INVITE_REWARD_DAYS",
    "PREMIUM_STARS_PRICE",
    "PREMIUM_DAYS",
    "DAILY_SEARCH_LIMIT",
    "ADMIN_LOG_CHAT_ID",
)


def _clear_env(monkeypatch):
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_from_env_parses_all_values(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text(
        "BOT_TOKEN=123456:ABC-def\n"
        "GEMINI_API_KEYS=key-one, key-two;key-one\n"
        "GEMINI_MODEL=gemini-test-model\n"
        "GATE_MIN_CONFIDENCE=0.75\n"
        "ADMIN_IDS=1, 2;3\n"
        "DB_PATH=custom.db\n"
        "INVITE_REWARD_DAYS=3\n"
        "PREMIUM_STARS_PRICE=50\n"
        "PREMIUM_DAYS=14\n"
        "DAILY_SEARCH_LIMIT=30\n"
        "ADMIN_LOG_CHAT_ID=-100123456\n",
        encoding="utf-8",
    )

    settings = Settings.from_env(env)
    assert settings.bot_token == "123456:ABC-def"
    assert settings.gemini_api_keys == ("key-one", "key-two")
    assert settings.gemini_model == "gemini-test-model"
    assert settings.gate_min_confidence == 0.75
    assert settings.admin_ids == frozenset({1, 2, 3})
    assert settings.is_admin(2) and not settings.is_admin(99)
    assert settings.db_path == Path(__file__).resolve().parent.parent / "custom.db"
    assert settings.invite_reward_days == 3
    assert settings.premium_stars_price == 50
    assert settings.premium_enabled is True
    assert settings.premium_days == 14
    assert settings.daily_search_limit == 30
    assert settings.admin_log_chat_id == -100123456


def test_from_env_defaults(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("BOT_TOKEN=1:abc\nGEMINI_API_KEYS=key-one\n", encoding="utf-8")
    settings = Settings.from_env(env)
    assert settings.gemini_api_keys == ("key-one",)
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.gate_min_confidence == 0.6
    assert settings.invite_reward_days == 1
    assert settings.premium_stars_price == 50
    assert settings.premium_enabled is True
    assert settings.premium_days == 30
    assert settings.daily_search_limit == 50
    assert settings.admin_ids == frozenset()


def test_from_env_validates_premium_and_invite_settings(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"

    env.write_text(
        "BOT_TOKEN=1:abc\nGEMINI_API_KEYS=k\nINVITE_REWARD_DAYS=0\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="INVITE_REWARD_DAYS"):
        Settings.from_env(env)

    _clear_env(monkeypatch)
    env.write_text(
        "BOT_TOKEN=1:abc\nGEMINI_API_KEYS=k\nPREMIUM_DAYS=0\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="PREMIUM_DAYS"):
        Settings.from_env(env)

    _clear_env(monkeypatch)
    env.write_text(
        "BOT_TOKEN=1:abc\nGEMINI_API_KEYS=k\nPREMIUM_STARS_PRICE=-5\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="PREMIUM_STARS_PRICE"):
        Settings.from_env(env)

    # Price 0 disables Premium purchases (admin grants still work).
    _clear_env(monkeypatch)
    env.write_text(
        "BOT_TOKEN=1:abc\nGEMINI_API_KEYS=k\nPREMIUM_STARS_PRICE=0\n", encoding="utf-8"
    )
    assert Settings.from_env(env).premium_enabled is False

    _clear_env(monkeypatch)
    env.write_text(
        "BOT_TOKEN=1:abc\nGEMINI_API_KEYS=k\nDAILY_SEARCH_LIMIT=0\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="DAILY_SEARCH_LIMIT"):
        Settings.from_env(env)


def test_from_env_reports_missing_required_values(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("ADMIN_IDS=1\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="BOT_TOKEN"):
        Settings.from_env(env)

    _clear_env(monkeypatch)
    env.write_text("BOT_TOKEN=1:abc\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEYS"):
        Settings.from_env(env)


def test_from_env_rejects_bad_token_and_bad_confidence(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("BOT_TOKEN=not-a-token\nGEMINI_API_KEYS=k\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="does not look like"):
        Settings.from_env(env)

    _clear_env(monkeypatch)
    env.write_text(
        "BOT_TOKEN=1:abc\nGEMINI_API_KEYS=k\nGATE_MIN_CONFIDENCE=1.5\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="GATE_MIN_CONFIDENCE"):
        Settings.from_env(env)

    _clear_env(monkeypatch)
    env.write_text(
        "BOT_TOKEN=1:abc\nGEMINI_API_KEYS=k\nGATE_MIN_CONFIDENCE=high\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="must be a number"):
        Settings.from_env(env)
