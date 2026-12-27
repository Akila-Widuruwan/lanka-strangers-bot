"""Telegram Premium (custom) emoji helpers.

Telegram only renders custom emoji sent by a bot if the bot purchased additional
usernames on Fragment, or in direct messages when the bot owner has Telegram
Premium. The plain emoji inside ``<tg-emoji>`` is the fallback shown otherwise.
"""

from __future__ import annotations

from typing import Any

from .texts import esc


def _utf16_slice(text: str, offset: int, length: int) -> str:
    """Slice text using Telegram's UTF-16 code-unit offsets."""
    data = text.encode("utf-16-le")
    return data[offset * 2 : (offset + length) * 2].decode("utf-16-le", errors="ignore")


def extract_custom_emojis(
    text: str | None, entities: list[Any] | None
) -> list[dict[str, str]]:
    """Return ``{"emoji", "emoji_id"}`` for each custom emoji entity, in order."""
    if not text or not entities:
        return []
    found: list[dict[str, str]] = []
    for entity in entities:
        if isinstance(entity, dict):
            kind = entity.get("type")
            emoji_id = entity.get("custom_emoji_id")
            offset = entity.get("offset", 0)
            length = entity.get("length", 0)
        else:
            kind = getattr(entity, "type", None)
            emoji_id = getattr(entity, "custom_emoji_id", None)
            offset = getattr(entity, "offset", 0)
            length = getattr(entity, "length", 0)
        if kind != "custom_emoji" or not emoji_id:
            continue
        emoji = _utf16_slice(text, int(offset), int(length)).strip() or "⭐"
        found.append({"emoji": emoji, "emoji_id": str(emoji_id)})
    return found


def message_custom_emojis(message: Any) -> list[dict[str, str]]:
    """Extract custom emoji from a message's text or caption entities."""
    items = extract_custom_emojis(
        getattr(message, "text", None), getattr(message, "entities", None)
    )
    if not items:
        items = extract_custom_emojis(
            getattr(message, "caption", None), getattr(message, "caption_entities", None)
        )
    return items


def tg_emoji_html(emoji: str, emoji_id: str) -> str:
    """HTML snippet that renders a Telegram Premium emoji."""
    return f'<tg-emoji emoji-id="{esc(emoji_id)}">{esc(emoji)}</tg-emoji>'


def custom_emoji_list_text(items: list[dict[str, str]]) -> str:
    """Admin reply listing each custom emoji with a copy-ready HTML snippet."""
    lines = [f"🔎 <b>Custom emoji found:</b> {len(items)}", ""]
    for index, item in enumerate(items, start=1):
        snippet = tg_emoji_html(item["emoji"], item["emoji_id"])
        lines.append(
            f"{index}. {esc(item['emoji'])} — ID <code>{esc(item['emoji_id'])}</code>"
        )
        lines.append(f"<code>{esc(snippet)}</code>")
    lines.append("")
    lines.append("Tap a snippet to copy it, then paste it where this emoji should be used.")
    return "\n".join(lines)
