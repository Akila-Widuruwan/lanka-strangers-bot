"""Filesystem locations of bundled bot assets."""

from __future__ import annotations

from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
# Square welcome banner: the bot's profile photo and the photo sent on /start.
WELCOME_BANNER = ASSETS_DIR / "welcome_banner.jpg"
# Remembers which banner file was last uploaded as the bot's profile photo.
PROFILE_PHOTO_STAMP = ASSETS_DIR / ".profile_photo.sha256"
