"""User-facing copy. All text is HTML-safe for Telegram's HTML parse mode."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any

# Reply keyboard button labels (also used as text filters).
BTN_NEXT = "🎲 Next"
BTN_STOP = "🛑 Stop"
BTN_FIND_GIRL = "👧 Find Girl"
BTN_FIND_BOY = "👦 Find Boy"
BTN_PROFILE = "👤 Profile"

GENDER_LABELS = {
    "girl": "👧 Girl",
    "boy": "👦 Boy",
    "other": "🌈 Other",
}
PREF_LABELS = {
    "any": "🎲 Anyone",
    "girl": "👧 Girls",
    "boy": "👦 Boys",
}

REPORT_REASONS = {
    "sexual": "Sexual or explicit content",
    "harassment": "Harassment or threats",
    "spam": "Spam or scam",
    "minor": "Underage user",
    "other": "Other",
}

BOT_DESCRIPTION = (
    "🇱🇰 Lanka Strangers — Welcome!\n\n"
    "Chat anonymously with random Sri Lankans — no phone number or username needed. "
    "Pass a quick Sri Lankan vibe-check and start chatting. 100% private. 🔒\n\n"
    "නම්බරයක්වත් username එකක්වත් ඕන නෑ. ලංකාවේ vibe එක අල්ලන පොඩි ප්‍රශ්නෙකට උත්තර "
    "දීලා, privacy එක තියාගෙන chat කරමු.\n\n"
    "📚 By using this bot, you agree to our Rules and Privacy Policy. "
    "Send /rules or /privacy anytime to read them.\n\n"
    "Tap Start to begin! 👇"
)

BOT_SHORT_DESCRIPTION = (
    "🇱🇰 Anonymous chat for Sri Lankans only. No phone number or username needed — "
    "just a quick vibe-check."
)

WELCOME_TEXT = (
    "👋 <b>Ayubowan! Welcome to Lanka Strangers 🇱🇰</b>\n\n"
    "Chat anonymously with random Sri Lankans — no names, usernames or phone numbers "
    "are shown to your partner.\n\n"
    "✅ <b>Sri Lanka only.</b> Pass a quick chat check about Sri Lankan life to join — "
    "no phone number needed.\n"
    "🔒 We never ask for or store your mobile number.\n"
    "🎲 Tap <b>Next</b> or send /next to find a random partner — <b>free</b> up to the daily "
    "search limit (👍 Like a chat to earn +2 searches). "
    "Use <b>Find Girl</b> / <b>Find Boy</b> to filter who you meet (⭐ Premium).\n\n"
    "<b>Quick rules:</b> 18+ only. No minors, sexual content involving minors, hate, "
    "harassment, threats, scams, spam, doxxing or illegal activity. Be respectful — "
    "a real person is behind the screen.\n\n"
    "Tap the button below to confirm you are 18+ and accept the rules."
)

RULES_TEXT = (
    "📜 <b>Lanka Strangers — Chat Rules</b>\n\n"
    "1. <b>18+ only.</b> This bot is not for children. Any sexual content involving "
    "minors will be reported and permanently banned.\n"
    "2. <b>Be respectful.</b> No hate speech, racism, sexism, harassment, bullying, "
    "threats or encouragement of self-harm.\n"
    "3. <b>No sexual or explicit content</b> unless both people clearly want it. "
    "Stop immediately if someone asks you to.\n"
    "4. <b>No scams, spam, ads or impersonation.</b> Do not promote other bots, "
    "channels, gambling, loans or fake jobs.\n"
    "5. <b>Protect privacy.</b> Do not share someone else's personal details, photos, "
    "phone number, address or workplace without consent. Never send money to a stranger.\n"
    "6. <b>No illegal activity</b> — including drugs, weapons, fraud or exploitation.\n"
    "7. <b>Sri Lanka only.</b> You must pass a quick chat check about Sri Lankan life "
    "to join. This bot is meant for people in Sri Lanka.\n\n"
    "⚠️ Breaking the rules can get you blocked or banned. Use the <b>Report</b> button "
    "after a chat to alert moderators.\n\n"
    "🔒 <b>Privacy:</b> messages are relayed through Telegram; the bot stores your "
    "profile, your verification status, and reports/blocks for safety. "
    "It never asks for your phone number.\n\n"
    "🆘 <b>Emergency:</b> if you are in danger in Sri Lanka, call <b>119</b> (Police) "
    "or <b>1990</b> (Suwa Seriya ambulance)."
)

PRIVACY_TEXT = (
    "🔒 <b>Lanka Strangers — Privacy Policy</b>\n\n"
    "We keep it simple and collect as little as possible.\n\n"
    "📵 <b>No phone number.</b> We never ask for your mobile number and never see it.\n"
    "🙈 <b>Anonymous chats.</b> Your name, username and profile are never shown to your "
    "partner. Messages are relayed through Telegram — the bot does not store what you "
    "write, it only keeps message IDs so edits, deletes and relays work.\n"
    "🗂️ <b>What we store:</b> your Telegram ID, first name, username, age, gender, "
    "search preference, verification status, Premium expiry, daily search count, last "
    "active time, chat session records, blocks, reactions and reports — only to run "
    "the bot and keep it safe.\n"
    "🛡️ <b>Moderation.</b> Reports and any messages you attach to a report are shared "
    "with the bot admins for review. Breaking the rules can get you banned.\n"
    "📅 <b>Retention.</b> Data is kept while you use the bot. To remove your data, "
    "contact the bot admin.\n\n"
    "By using Lanka Strangers you agree to the chat rules (/rules) and this policy."
)

HELP_TEXT = (
    "🤖 <b>How Lanka Strangers works</b>\n\n"
    "1. Accept the rules and answer one quick question about Sri Lankan life — in "
    "Sinhala, Singlish, Tamil or English (no phone number needed).\n"
    "2. Send your age, choose your gender, then tap <b>🎲 Next</b> for a free random partner.\n"
    "3. Chat anonymously. Messages, photos, stickers, voice notes and files are relayed "
    "without revealing your account.\n"
    "4. Tap <b>🛑 Stop</b> to end the chat, then Like, Dislike, Block or Report.\n\n"
    "<b>Buttons</b>\n"
    "🎲 <b>Next</b> — find a new partner using your saved filter (random is free & unlimited).\n"
    "👧 <b>Find Girl</b> / 👦 <b>Find Boy</b> — gender-wise search, a ⭐ Premium feature "
    "(this filter is also used by Next until you change it back to Anyone).\n"
    "🛑 <b>Stop</b> — leave the chat or cancel a search.\n"
    "👤 <b>Profile</b> — view or change your age, gender and Premium status.\n\n"
    "<b>Commands</b>\n"
    "/next — find a new partner (random is free)\n"
    "/stop — stop the chat or search\n"
    "/link — share your Telegram profile with your current partner\n"
    "/del — reply to one of your messages to delete it for both sides\n"
    "/rules — read the chat rules\n"
    "/privacy — read the privacy policy\n"
    "/profile — view or edit your profile\n"
    "/media — turn incoming media types on or off\n"
    "/premium — unlock gender-wise search and priority matching\n"
    "/invite — invite friends and earn Premium days\n"
    "/blocklist — see and unblock people you blocked\n\n"
    "⭐ <b>Premium:</b> 🎲 random searches (filter “Anyone”) are free up to a daily limit — "
    "👍 Like a chat to earn +2 searches, 👎 Dislike costs 2. Gender-wise search (Find Girl / "
    "Find Boy) and unlimited searches are Premium features — see /premium. Invite friends "
    "with /invite to earn Premium days."
)

def gate_question_text(question: str, *, reason: str | None = None) -> str:
    """Open-ended Sri Lanka check. `question` is trusted; `reason` is AI-generated."""
    head = ""
    if reason:
        head = f"❌ <b>Not quite!</b> <i>{html.escape(reason, quote=False)}</i>\n\n"
    return (
        "🇱🇰 <b>Quick Sri Lanka check</b>\n\n"
        "No phone number needed. Answer in your own words — Sinhala, Singlish, Tamil "
        "or English, however you normally chat.\n\n"
        f"{head}❓ <b>{question}</b>\n\n"
        "✍️ Send your answer as a normal message."
    )


GATE_RULES_FIRST_TEXT = "Please send /start and tap the button to accept the rules first."
GATE_LOADING_FRAMES = (
    "⏳ <b>Checking your answer.</b>",
    "⌛ <b>Checking your answer..</b>",
    "⏳ <b>Checking your answer...</b>",
    "⌛ <b>Checking your answer...</b>",
)
GATE_TEXT_ONLY_TEXT = (
    "✍️ Please answer with a text message (Sinhala, Singlish, Tamil or English)."
)
GATE_UNAVAILABLE_TEXT = (
    "⚠️ The Sri Lanka check is temporarily unavailable. "
    "Please send your answer again in a moment."
)
GATE_EXPIRED_TEXT = "⌛ That question expired — here's a fresh one.\n\n"


def gate_locked_text(minutes: int) -> str:
    return (
        "⏳ <b>Too many tries.</b> Take a short break and try again in about "
        f"<b>{minutes}</b> minute(s)."
    )


VERIFIED_TEXT = (
    "✅ <b>නිවැරදියි — verified!</b>\n\n"
    "You passed the Sri Lanka check. Welcome to Lanka Strangers 🇱🇰"
)
AGE_PROMPT_TEXT = (
    "🎂 <b>How old are you?</b>\n\n"
    "Please send your age as a number (for example: 21). "
    "Lanka Strangers is for adults 18+ only."
)
AGE_INVALID_TEXT = "🎂 Please send your age as a number between 18 and 99."
AGE_UNDERAGE_TEXT = "🚫 You must be 18 or older to use Lanka Strangers."
PROFILE_AGE_PROMPT_TEXT = "🎂 <b>Change your age</b>\n\nSend your age as a number (18–99)."


def age_saved_text(age: int) -> str:
    return f"✅ Age saved: <b>{int(age)}</b>"


GENDER_PROMPT_TEXT = (
    "👤 <b>One last step:</b> choose your gender so we can match you with the right people."
)
PROFILE_GENDER_PROMPT_TEXT = "👤 <b>Choose your gender:</b>"
PROFILE_PREF_PROMPT_TEXT = (
    "🔎 <b>Who would you like to meet?</b>\n"
    "🎲 <b>Anyone</b> is free and unlimited. 👧 Girls / 👦 Boys are a ⭐ Premium feature."
)
PROFILE_CLOSED_TEXT = "👤 Profile closed. Tap <b>👤 Profile</b> to open it again."
GENDER_SAVED_TEXT = "✅ Gender saved."

MAIN_MENU_TEXT = (
    "🎲 <b>Ready to chat?</b>\n\n"
    "Tap <b>Next</b> to meet a random Sri Lankan stranger. Use <b>Find Girl</b> or "
    "<b>Find Boy</b> to filter who you meet.\n\n"
    "🛑 <b>Stop</b> ends the chat or cancels a search."
)

VERIFY_FIRST_TEXT = (
    "🔐 You need to pass the quick Sri Lanka check first.\n"
    "Send /start to begin."
)
GENDER_REQUIRED_TEXT = (
    "👤 Choose your gender first so we can match you with the right people."
)
BANNED_TEXT = (
    "🚫 <b>Your account is banned from Lanka Strangers.</b>\n"
    "If you believe this was a mistake, contact the bot admin."
)

SEARCHING_TEXT = (
    "🔍 <b>Looking for a Sri Lankan stranger...</b>\n\n"
    "You'll be notified as soon as a partner is found. Tap 🛑 Stop to cancel."
)
ALREADY_SEARCHING_TEXT = (
    "⏳ You're already in the queue. Still looking for a partner — hang tight!\n"
    "Tap 🛑 Stop to cancel."
)
SEARCH_CANCELLED_TEXT = "🛑 Search cancelled. Tap 🎲 Next anytime to try again."
NOTHING_TO_STOP_TEXT = (
    "You're not in a chat or searching right now. Tap 🎲 Next to find a partner."
)
NOT_IN_CHAT_TEXT = "💬 You're not in a chat right now. Tap 🎲 Next to find a partner."

STOPPED_CHAT_TEXT = (
    "✅ You stopped the chat.\nUse /next or tap 🎲 Next to find a new partner."
)
PARTNER_LEFT_TEXT = "👋 Your partner left the chat."
PARTNER_UNAVAILABLE_TEXT = (
    "⚠️ Your partner is no longer available. The chat has ended."
)
CONNECT_FAILED_TEXT = (
    "⚠️ Couldn't connect to that partner — tap 🎲 Next to try again."
)
UNSUPPORTED_MESSAGE_TEXT = "⚠️ That type of message can't be forwarded to your partner."

FEEDBACK_TEXT = (
    "💬 <b>How was your chat?</b>\n\n"
    "👍 Like or 👎 Dislike to rate your partner."
)
REPORT_PROMPT_TEXT = "🚨 <b>Why are you reporting this user?</b>\nYour report is anonymous."
REPORT_SENT_TEXT = (
    "✅ <b>Report sent to moderators.</b>\n"
    "Thank you for helping keep Lanka Strangers safe. You can also block this user."
)
REPORT_CANCELLED_TEXT = "Report cancelled."

NO_ACTIVE_CHAT_FOR_DEL_TEXT = "You're not in an active chat, so there's nothing to delete."
DEL_NO_TARGET_TEXT = (
    "Reply to a message <b>you sent</b> in this chat with /del, or send /del alone "
    "to delete your most recent message."
)
DEL_NOT_YOURS_TEXT = (
    "⚠️ You can only delete your own messages. Reply to a message you sent in this chat."
)
DEL_DONE_TEXT = "🗑 Deleted for both sides."
DEL_PARTIAL_TEXT = (
    "🗑 Deleted from your chat. It may be too old to delete from your partner's chat."
)

LINK_NOT_IN_CHAT_TEXT = "You need to be in an active chat to share your Telegram profile."
LINK_SHARED_TO_USER_TEXT = "✅ Your Telegram profile was shared with your partner."


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def gender_label(gender: str | None) -> str:
    return GENDER_LABELS.get(gender or "", "❓ Unknown")


def pref_label(pref: str | None) -> str:
    return PREF_LABELS.get(pref or "any", PREF_LABELS["any"])


def display_name(user: dict[str, Any] | None) -> str:
    if not user:
        return "Stranger"
    name = (user.get("first_name") or "").strip()
    if name:
        return name
    username = user.get("username")
    return f"@{username}" if username else "Stranger"


def match_text() -> str:
    """Match notice. Deliberately hides the partner's gender and identity."""
    return (
        "🎉 <b>Partner found!</b>\n\n"
        "You're now chatting with a random Sri Lankan stranger 🇱🇰.\n"
        "Say hi 👋 — messages are relayed anonymously. Tap 🛑 Stop when you're done."
    )


def profile_link_html(user: dict[str, Any]) -> str:
    """A clickable Telegram profile link for /link. The user chooses to share it."""
    username = user.get("username")
    if username:
        label = "@" + username
        return f'<a href="https://t.me/{esc(username)}">{esc(label)}</a>'
    label = display_name(user)
    return f'<a href="tg://user?id={int(user["user_id"])}">{esc(label)}</a>'


def format_date(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y")
    except ValueError:
        return "—"


def welcome_back_text(user: dict[str, Any], premium: bool) -> str:
    if premium:
        premium_line = (
            "⭐ Premium: <b>active until "
            f"{esc(format_date(user.get('premium_until')))}</b> — Find Girl / Find Boy unlocked."
        )
    else:
        premium_line = (
            "⭐ Premium: <b>not active</b> — Find Girl / Find Boy is a Premium feature (/premium)."
        )
    return (
        "👋 <b>Welcome back to Lanka Strangers!</b>\n\n"
        f"{premium_line}\n"
        "🎲 Tap <b>Next</b> for a free random stranger, or use <b>Find Girl</b> / "
        "<b>Find Boy</b> with ⭐ Premium to filter."
    )


def search_limit_reached_text(limit: int) -> str:
    return (
        "🚫 <b>Daily search limit reached</b>\n\n"
        f"You've used all <b>{int(limit)}</b> searches for today.\n"
        "👍 Like a chat to earn <b>+2 searches</b>.\n"
        "⭐ Premium members get unlimited searches — /premium.\n\n"
        "Your searches reset tomorrow (Sri Lanka time)."
    )


def like_feedback_text(
    searches_delta: int, searches_left: int, *, unlimited: bool = False
) -> str:
    lines = [
        "👍 <b>Thanks for the feedback!</b>",
        "Your partner got a Like — it helps keep Lanka Strangers friendly.",
    ]
    if searches_delta > 0:
        if unlimited:
            lines.append(f"🎲 <b>+{int(searches_delta)} searches</b> earned.")
        else:
            lines.append(
                f"🎲 <b>+{int(searches_delta)} searches</b> earned — "
                f"<b>{int(searches_left)}</b> left today."
            )
    return "\n".join(lines)


def dislike_feedback_text(
    searches_delta: int, searches_left: int, *, unlimited: bool = False
) -> str:
    lines = [
        "👎 <b>Thanks for the feedback!</b>",
        "Your rating helps moderators keep Lanka Strangers safe.",
    ]
    if searches_delta < 0:
        if unlimited:
            lines.append(f"🎲 <b>{int(searches_delta)} searches</b>.")
        else:
            lines.append(
                f"🎲 <b>{int(searches_delta)} searches</b> — "
                f"<b>{int(searches_left)}</b> left today."
            )
    return "\n".join(lines)


def profile_text(
    user: dict[str, Any],
    premium: bool,
    *,
    searches_left: int | None = None,
    search_limit: int | None = None,
) -> str:
    """Profile card: Age, Gender, searches left today and Premium status."""
    age = user.get("age")
    lines = [
        "👤 <b>Your profile</b>",
        "",
        f"Age: <b>{int(age)}</b>" if age else "Age: <b>not set</b>",
        f"Gender: {gender_label(user.get('gender'))}",
    ]
    if premium:
        lines.append("Searches left today: <b>Unlimited</b> ⭐")
    elif searches_left is not None and search_limit:
        lines.append(
            f"Searches left today: <b>{int(searches_left)}</b>/{int(search_limit)}"
        )
    if premium:
        lines.append(
            "Status: ✅ Active until "
            f"<b>{esc(format_date(user.get('premium_until')))}</b>"
        )
    else:
        lines.append("Status: ❌ Not active")
    return "\n".join(lines)


def invite_text(link: str, invited_count: int, reward_days: int) -> str:
    day_word = "day" if reward_days == 1 else "days"
    return (
        "🎁 <b>Invite friends, earn Premium</b>\n\n"
        "Share your personal link:\n"
        f"<code>{esc(link)}</code>\n\n"
        f"You get <b>+{reward_days} {day_word} of ⭐ Premium</b> when a friend joins and "
        "passes the Sri Lanka check. They must be new to the bot.\n\n"
        f"👥 Friends verified through your link: <b>{invited_count}</b>"
    )


def media_settings_text() -> str:
    return (
        "⚙️ <b>Media Settings</b>\n\n"
        "Tap a button to turn a media type on or off.\n"
        "Disabled types will not be delivered to you.\n\n"
        "✅ Enabled  |  ❌ Disabled"
    )


def media_blocked_text(label: str) -> str:
    return (
        "⚠️ <b>Not delivered.</b> Your partner has turned off "
        f"<b>{esc(label)}</b>."
    )


PREMIUM_BENEFITS_TEXT = (
    "<b>⭐ Premium Benefits:</b>\n"
    "🎲 Unlimited searches\n"
    "⚡ Priority matching\n"
    "🚀 Boost your profile\n"
    "💬 Unlimited messaging"
)


def _premium_status_line(user: dict[str, Any], premium: bool) -> str:
    if premium:
        return (
            "<b>⭐ Premium Status:</b> ✅ Active until "
            f"<b>{esc(format_date(user.get('premium_until')))}</b>"
        )
    return "<b>⭐ Premium Status:</b> ❌ Not active"


def premium_required_text(user: dict[str, Any], *, premium: bool = False) -> str:
    """The Premium screen shown when a non-Premium user tries a gender filter."""
    return (
        "⭐ <b>Premium</b>\n\n"
        "Gender-wise search is a Premium feature. Upgrade to Premium to find boys or girls.\n\n"
        f"{PREMIUM_BENEFITS_TEXT}\n\n"
        f"{_premium_status_line(user, premium)}"
    )


def premium_text(
    user: dict[str, Any],
    *,
    premium: bool,
    price: int,
    days: int,
) -> str:
    body = (
        f"{premium_required_text(user, premium=premium)}\n\n"
    )
    if premium:
        body += "Your Premium is active — enjoy all the benefits! 🎉"
    elif price > 0:
        body += (
            f"Price: <b>{price} Telegram Stars</b> for <b>{days} days</b>.\n"
            "Tap the button below to buy with Telegram Stars."
        )
    else:
        body += (
            "Premium purchases are not enabled on this bot right now. "
            "Ask the bot admin about getting Premium access."
        )
    return body


def report_log_text(report_id: int, reporter: dict[str, Any], reported: dict[str, Any], session_id: int | None, reason: str) -> str:
    def who(u: dict[str, Any]) -> str:
        username = f" (@{esc(u['username'])})" if u.get("username") else ""
        return f"{esc(display_name(u))}{username} — <code>{int(u['user_id'])}</code>"

    return (
        f"🚨 <b>New report #{report_id}</b>\n"
        f"Reporter: {who(reporter)}\n"
        f"Reported: {who(reported)}\n"
        f"Chat: <code>{session_id if session_id is not None else 'n/a'}</code>\n"
        f"Reason: {esc(reason)}"
    )


def ban_notice_text(reason: str | None) -> str:
    text = "🚫 <b>You have been banned from Lanka Strangers.</b>"
    if reason:
        text += f"\nReason: {esc(reason)}"
    return text
