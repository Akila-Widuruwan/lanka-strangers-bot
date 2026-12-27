from __future__ import annotations

from types import SimpleNamespace

import pytest

from bot.db import Database
from bot.keyboards import media_keyboard
from bot.media import MEDIA_KEYS, MEDIA_LABELS, MEDIA_TYPES, media_kind
from bot.texts import media_blocked_text, media_settings_text

_MEDIA_ATTRS = (
    "sticker",
    "animation",
    "photo",
    "video",
    "voice",
    "video_note",
    "audio",
    "document",
)


def _msg(**kwargs):
    base = dict.fromkeys(_MEDIA_ATTRS)
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_media_kind_maps_each_telegram_type():
    assert media_kind(_msg(sticker=object())) == "stickers"
    assert media_kind(_msg(animation=object(), document=object())) == "gifs"
    assert media_kind(_msg(photo=[object()])) == "photos"
    assert media_kind(_msg(video=object())) == "videos"
    assert media_kind(_msg(voice=object())) == "voice"
    assert media_kind(_msg(video_note=object())) == "round_videos"
    assert media_kind(_msg(audio=object())) == "audio"
    assert media_kind(_msg(document=object())) == "files"
    assert media_kind(_msg()) is None
    # Objects without media attributes (e.g. minimal fakes) are treated as non-media.
    assert media_kind(SimpleNamespace(text="hi")) is None


def test_media_keyboard_lists_all_types_in_order_with_toggles():
    settings = dict.fromkeys(MEDIA_KEYS, True)
    keyboard = media_keyboard(settings)
    labels = [[button.text for button in row] for row in keyboard.inline_keyboard]
    assert labels == [
        ["✅ Stickers", "✅ GIFs"],
        ["✅ Photos", "✅ Videos"],
        ["✅ Voice", "✅ Round Videos"],
        ["✅ Audio", "✅ Files"],
        ["✅ Enable all", "❌ Disable all"],
    ]
    callbacks = [[button.callback_data for button in row] for row in keyboard.inline_keyboard]
    assert callbacks[0] == ["media:toggle:stickers", "media:toggle:gifs"]
    assert callbacks[2] == ["media:toggle:voice", "media:toggle:round_videos"]
    assert callbacks[-1] == ["media:all:on", "media:all:off"]
    assert [key for key, _ in MEDIA_TYPES] == list(MEDIA_KEYS)
    assert MEDIA_LABELS["round_videos"] == "Round Videos"

    off = dict.fromkeys(MEDIA_KEYS, True)
    off["photos"] = False
    off["files"] = False
    labels_off = [[button.text for button in row] for row in media_keyboard(off).inline_keyboard]
    assert labels_off[1] == ["❌ Photos", "✅ Videos"]
    assert labels_off[3] == ["✅ Audio", "❌ Files"]


def test_media_texts_match_the_settings_screen():
    text = media_settings_text()
    assert "Media Settings" in text
    assert "Tap a button to turn a media type on or off." in text
    assert "Disabled types will not be delivered to you." in text
    assert "✅ Enabled" in text and "❌ Disabled" in text

    blocked = media_blocked_text("Photos")
    assert "Not delivered" in blocked
    assert "Photos" in blocked


async def test_db_media_settings_default_on_toggle_and_set_all(tmp_path):
    db = Database(tmp_path / "media.db")
    await db.connect()
    try:
        assert await db.get_media_settings(1) == dict.fromkeys(MEDIA_KEYS, True)

        updated = await db.set_media_setting(1, "photos", False)
        assert updated["photos"] is False
        assert updated["videos"] is True
        # Persisted for this user only.
        assert (await db.get_media_settings(1))["photos"] is False
        assert (await db.get_media_settings(2))["photos"] is True

        all_off = await db.set_all_media(1, False)
        assert all(value is False for value in all_off.values())
        assert (await db.get_media_settings(1)) == dict.fromkeys(MEDIA_KEYS, False)

        all_on = await db.set_all_media(1, True)
        assert all(value is True for value in all_on.values())

        with pytest.raises(ValueError, match="Unknown media type"):
            await db.set_media_setting(1, "photos; DROP TABLE users", False)
    finally:
        await db.close()
