"""Media categories that users can individually enable or disable with /media."""

from __future__ import annotations

from typing import Any

# (key, label) in the order shown in the Media Settings keyboard.
MEDIA_TYPES: tuple[tuple[str, str], ...] = (
    ("stickers", "Stickers"),
    ("gifs", "GIFs"),
    ("photos", "Photos"),
    ("videos", "Videos"),
    ("voice", "Voice"),
    ("round_videos", "Round Videos"),
    ("audio", "Audio"),
    ("files", "Files"),
)
MEDIA_KEYS: tuple[str, ...] = tuple(key for key, _ in MEDIA_TYPES)
MEDIA_LABELS: dict[str, str] = dict(MEDIA_TYPES)


def media_kind(message: Any) -> str | None:
    """Return the media category of a Telegram message, or None for non-media.

    Checked in a fixed order so containers such as animations (which also carry
    a document) map to their specific category first.
    """
    if getattr(message, "sticker", None) is not None:
        return "stickers"
    if getattr(message, "animation", None) is not None:
        return "gifs"
    if getattr(message, "photo", None):
        return "photos"
    if getattr(message, "video", None) is not None:
        return "videos"
    if getattr(message, "voice", None) is not None:
        return "voice"
    if getattr(message, "video_note", None) is not None:
        return "round_videos"
    if getattr(message, "audio", None) is not None:
        return "audio"
    if getattr(message, "document", None) is not None:
        return "files"
    return None
