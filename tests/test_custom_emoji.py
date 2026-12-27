from __future__ import annotations

from types import SimpleNamespace

from bot.config import Settings
from bot.custom_emoji import (
    custom_emoji_list_text,
    extract_custom_emojis,
    message_custom_emojis,
    tg_emoji_html,
)
from bot.handlers.admin import AdminCustomEmojiFilter, admin_custom_emoji_ids


def _entity(**kwargs):
    return SimpleNamespace(**kwargs)


def _msg(user_id: int, **kwargs):
    base = {
        "from_user": SimpleNamespace(id=user_id),
        "text": None,
        "entities": None,
        "caption": None,
        "caption_entities": None,
        "answers": [],
    }
    base.update(kwargs)

    class _Msg(SimpleNamespace):
        async def answer(self, text, **reply_kwargs):
            self.answers.append({"text": text, **reply_kwargs})

    return _Msg(**base)


def test_extract_custom_emojis_returns_emoji_and_id_in_order():
    text = "hi 👍 there 🎲"
    entities = [
        _entity(type="bold", offset=0, length=2),
        _entity(type="custom_emoji", offset=3, length=2, custom_emoji_id="111"),
        {"type": "custom_emoji", "offset": 12, "length": 2, "custom_emoji_id": "222"},
        _entity(type="custom_emoji", offset=0, length=1),  # missing id → skipped
    ]
    assert extract_custom_emojis(text, entities) == [
        {"emoji": "👍", "emoji_id": "111"},
        {"emoji": "🎲", "emoji_id": "222"},
    ]


def test_extract_custom_emojis_uses_telegram_utf16_offsets():
    # "😀 " is 3 UTF-16 code units (surrogate pair + space), so the emoji starts at 3.
    text = "😀 🎲!"
    entities = [_entity(type="custom_emoji", offset=3, length=2, custom_emoji_id="42")]
    assert extract_custom_emojis(text, entities) == [{"emoji": "🎲", "emoji_id": "42"}]
    assert extract_custom_emojis(None, entities) == []
    assert extract_custom_emojis(text, None) == []


def test_message_custom_emojis_falls_back_to_caption_entities():
    text_msg = _msg(1, text="a ⭐", entities=[_entity(type="custom_emoji", offset=2, length=1, custom_emoji_id="9")])
    assert message_custom_emojis(text_msg) == [{"emoji": "⭐", "emoji_id": "9"}]

    photo_msg = _msg(
        1,
        caption="pic 👍",
        caption_entities=[_entity(type="custom_emoji", offset=4, length=2, custom_emoji_id="7")],
    )
    assert message_custom_emojis(photo_msg) == [{"emoji": "👍", "emoji_id": "7"}]

    plain = _msg(1, text="no premium here")
    assert message_custom_emojis(plain) == []


def test_tg_emoji_html_and_list_text_are_copy_ready():
    snippet = tg_emoji_html("👍", "5368324170671202286")
    assert snippet == '<tg-emoji emoji-id="5368324170671202286">👍</tg-emoji>'

    text = custom_emoji_list_text(
        [
            {"emoji": "👍", "emoji_id": "5368324170671202286"},
            {"emoji": "🎲", "emoji_id": "999"},
        ]
    )
    assert "Custom emoji found:</b> 2" in text
    assert "<code>5368324170671202286</code>" in text
    # The snippet is HTML-escaped inside <code> so Telegram shows the raw tag.
    assert "&lt;tg-emoji emoji-id=&quot;5368324170671202286&quot;&gt;👍&lt;/tg-emoji&gt;" in text
    assert "<tg-emoji " not in text


async def test_admin_filter_matches_only_admins_with_custom_emoji():
    settings = Settings(bot_token="1:abc", admin_ids=frozenset({999}))
    custom = [_entity(type="custom_emoji", offset=0, length=2, custom_emoji_id="1")]
    admin_msg = _msg(999, text="👍", entities=custom)
    plain_admin_msg = _msg(999, text="👍")
    user_msg = _msg(5, text="👍", entities=custom)

    flt = AdminCustomEmojiFilter()
    assert await flt(admin_msg, settings) is True
    assert await flt(plain_admin_msg, settings) is False
    assert await flt(user_msg, settings) is False
    assert await flt(_msg(0, text="👍", entities=custom), settings) is False


async def test_admin_handler_replies_with_emoji_ids():
    custom = [_entity(type="custom_emoji", offset=0, length=2, custom_emoji_id="5368324170671202286")]
    msg = _msg(999, text="👍", entities=custom)
    await admin_custom_emoji_ids(msg)
    assert len(msg.answers) == 1
    assert "5368324170671202286" in msg.answers[0]["text"]
    assert "Custom emoji found" in msg.answers[0]["text"]
