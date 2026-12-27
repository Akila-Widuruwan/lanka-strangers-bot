"""Telegram keyboards (reply and inline)."""

from __future__ import annotations

from typing import Any

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from .media import MEDIA_TYPES
from .texts import (
    BTN_FIND_BOY,
    BTN_FIND_GIRL,
    BTN_NEXT,
    BTN_PROFILE,
    BTN_STOP,
    GENDER_LABELS,
    PREF_LABELS,
    REPORT_REASONS,
)


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_NEXT), KeyboardButton(text=BTN_STOP)],
            [KeyboardButton(text=BTN_FIND_GIRL), KeyboardButton(text=BTN_FIND_BOY)],
            [KeyboardButton(text=BTN_PROFILE)],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def agree_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ I'm 18+ — Accept & Start", callback_data="agree_rules"
                )
            ]
        ]
    )


def gender_keyboard(prefix: str = "onboard") -> InlineKeyboardMarkup:
    """prefix is 'onboard' or 'profile'."""
    rows = [
        [
            InlineKeyboardButton(
                text=GENDER_LABELS["girl"], callback_data=f"{prefix}:gender:girl"
            ),
            InlineKeyboardButton(
                text=GENDER_LABELS["boy"], callback_data=f"{prefix}:gender:boy"
            ),
        ],
        [
            InlineKeyboardButton(
                text=GENDER_LABELS["other"], callback_data=f"{prefix}:gender:other"
            )
        ],
    ]
    if prefix == "profile":
        rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data="profile:view")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def pref_keyboard(prefix: str = "profile") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=PREF_LABELS["any"], callback_data=f"{prefix}:pref:any"
            )
        ],
        [
            InlineKeyboardButton(
                text=PREF_LABELS["girl"], callback_data=f"{prefix}:pref:girl"
            ),
            InlineKeyboardButton(
                text=PREF_LABELS["boy"], callback_data=f"{prefix}:pref:boy"
            ),
        ],
    ]
    if prefix == "profile":
        rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data="profile:view")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📅 Age", callback_data="profile:edit_age"),
                InlineKeyboardButton(text="🧑 Gender", callback_data="profile:edit_gender"),
            ],
            [InlineKeyboardButton(text="💎 Premium", callback_data="profile:premium")],
        ]
    )


def profile_age_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Back", callback_data="profile:view")]
        ]
    )


def profile_premium_keyboard(price: int, *, premium: bool) -> InlineKeyboardMarkup:
    """Profile → Premium screen: buy (or change filter when active) plus Back."""
    rows = []
    if premium:
        rows.append(
            [InlineKeyboardButton(text="🔎 Change filter", callback_data="profile:edit_pref")]
        )
    elif price > 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⭐ Buy Premium — {price} Stars", callback_data="premium:buy"
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data="profile:view")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def feedback_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👍 Like", callback_data=f"fb:like:{session_id}"),
                InlineKeyboardButton(text="👎 Dislike", callback_data=f"fb:dislike:{session_id}"),
            ],
            [InlineKeyboardButton(text="🚫 Block user", callback_data=f"fb:block:{session_id}")],
            [InlineKeyboardButton(text="🚩 Report user", callback_data=f"fb:report:{session_id}")],
        ]
    )


def report_reasons_keyboard(session_id: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"rep:{session_id}:{code}")]
        for code, label in REPORT_REASONS.items()
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data=f"rep:{session_id}:back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def safety_keyboard(session_id: int) -> InlineKeyboardMarkup:
    """Shown after a rating so the user can still block or report the partner."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🚫 Block user", callback_data=f"fb:block:{session_id}"),
                InlineKeyboardButton(text="🚩 Report user", callback_data=f"fb:report:{session_id}"),
            ]
        ]
    )


def report_only_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🚩 Report user", callback_data=f"fb:report:{session_id}")]
        ]
    )


def report_done_keyboard(session_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🚫 Block this user too", callback_data=f"fb:blockdone:{session_id}"
                )
            ]
        ]
    )


def blocklist_keyboard(blocks: list[dict[str, Any]]) -> InlineKeyboardMarkup | None:
    if not blocks:
        return None
    rows = []
    for block in blocks:
        name = (block.get("blocked_name") or "").strip()
        username = block.get("blocked_username")
        label = name or (f"@{username}" if username else f"ID {block['blocked_id']}")
        if len(label) > 24:
            label = label[:23] + "…"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🔓 Unblock {label}", callback_data=f"unblock:{int(block['blocked_id'])}"
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def resetbot_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="♻️ Yes, reset everyone", callback_data="resetbot:confirm"
                )
            ],
            [InlineKeyboardButton(text="✖️ Cancel", callback_data="resetbot:cancel")],
        ]
    )


def premium_keyboard(price: int) -> InlineKeyboardMarkup | None:
    if price <= 0:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"⭐ Buy Premium — {price} Stars", callback_data="premium:buy"
                )
            ]
        ]
    )


def premium_offer_keyboard(price: int) -> InlineKeyboardMarkup:
    """Premium offer screen: buy Premium, or fall back to the free random search."""
    rows = []
    if price > 0:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⭐ Buy Premium — {price} Stars", callback_data="premium:buy"
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="🎲 Search anyone (free)", callback_data="search:any")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def media_keyboard(settings: dict[str, bool]) -> InlineKeyboardMarkup:
    """Toggle buttons for each media type, plus Enable all / Disable all."""
    rows = []
    for index in range(0, len(MEDIA_TYPES), 2):
        row = []
        for key, label in MEDIA_TYPES[index : index + 2]:
            mark = "✅" if settings.get(key, True) else "❌"
            row.append(
                InlineKeyboardButton(text=f"{mark} {label}", callback_data=f"media:toggle:{key}")
            )
        rows.append(row)
    rows.append(
        [
            InlineKeyboardButton(text="✅ Enable all", callback_data="media:all:on"),
            InlineKeyboardButton(text="❌ Disable all", callback_data="media:all:off"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
