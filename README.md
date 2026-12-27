# Lanka Strangers 🇱🇰 — Sri Lanka-only anonymous chat bot

> **Live bot:** [@strangerlk_bot](https://t.me/strangerlk_bot)

A Telegram bot inspired by **Strangers Talks**, built for Sri Lanka. Users chat anonymously with random strangers, and **only users who pass an AI-judged Sri Lanka check can search, match, or send messages**. The check asks an open question in Sinhala / Singlish / Tamil / Sri Lankan English and a Gemini model decides whether the reply shows genuine local language, slang or cultural knowledge. No phone number is ever requested or stored.

Built with Python 3.11+ and [aiogram 3](https://docs.aiogram.dev/), with SQLite storage.

---

## What is included

| Area | What it does |
|---|---|
| 🇱🇰 Sri Lanka community gate | `/start` → accept rules → answer one open question in your own words. A **Gemini AI gatekeeper** judges whether the reply shows real Sri Lankan language, slang, humour or cultural context. Pass → account verified. No phone number, contact card or SMS is involved. |
| 📝 Bot description & welcome screen | The “What can this bot do?” text and the short profile description are applied on every startup via `setMyDescription` / `setMyShortDescription` (`BOT_DESCRIPTION`, `BOT_SHORT_DESCRIPTION` in `bot/texts.py`). The description is **plain text** (no markdown links — Telegram Desktop shows `[text](url)` raw): it opens with “🇱🇰 Lanka Strangers — Welcome!”, says “By using this bot, you agree to our Rules and Privacy Policy. Send /rules or /privacy anytime to read them.” and ends with “Tap Start to begin! 👇”. `/start rules` and `/start privacy` deep links show the rules / privacy texts. `/start` itself sends plain text only (no photo message). On startup the bot uploads `assets/welcome_banner.jpg` as its profile photo via `setMyProfilePhoto` — only when the file's hash changed (stamp in `assets/.profile_photo.sha256`), so an owner-chosen photo is never overwritten on restart. |
| 🤖 AI judge | `bot/ai_gate.py` sends the question + answer to Gemini with a strict JSON schema (`is_lk`, `confidence`, `reason`). Multiple API keys are rotated on quota/auth errors, with model fallback and retries. If the AI is unreachable, the user is asked to resend — never penalised. |
| 🔒 No phone data | The bot never asks for, receives, or stores a mobile number. The only verification data kept is a timestamp (`users.verified_at`). |
| 💬 Anonymous matching | `/next` or **🎲 Next** queues you and matches compatible waiting users. Messages, photos, stickers, voice notes, files, etc. are relayed via `copy_message` — no names, usernames or phone numbers are shown. The **Partner found!** notice does not reveal the partner's gender either; it only says you're chatting with a random Sri Lankan stranger. |
| 👧👦 Gender filter (Premium) | **Find Girl** / **Find Boy** are a **⭐ Premium** feature. Without Premium, tapping them shows the **⭐ Premium** screen: *“Gender-wise search is a Premium feature. Upgrade to Premium to find boys or girls.”* with **⭐ Premium Benefits** (🎲 Unlimited searches, ⚡ Priority matching, 🚀 Boost your profile, 💬 Unlimited messaging), **⭐ Premium Status** (❌ Not active / ✅ Active until <date>) and a **⭐ Buy Premium** button. Premium users set the filter and search; **🎲 Next** reuses the saved filter. Profile genders: Girl, Boy, Other. Filters: Anyone, Girls, Boys (changing to Girls/Boys in `/profile` also requires Premium). |
| 🎲 Free random search | Searching with filter **Anyone** is free for every verified user, up to the **daily limit** (see next row). |
| 📆 Daily search limit | Free users get **`DAILY_SEARCH_LIMIT` searches per day** (default **50**), reset at midnight Sri Lanka time (UTC+5:30). Each started search (Next / Find Girl / Find Boy) spends 1; re-tapping Next while already queued does not. At 0 the bot shows **“Daily search limit reached”** with a **⭐ Buy Premium** button and does not end an active chat. Profile shows `Searches left today: 48/50`. **Premium users have unlimited searches** (profile shows `Unlimited ⭐`). |
| 👍👎 Reactions change searches | After a chat, **👍 Like** earns **+2 searches** for the rater (can go above 50, e.g. 49 → 51) and **👎 Dislike** costs **-2 searches** (never below 0). One reaction per user per chat; the feedback confirmation shows the change and the new total. |
| ⭐ Premium | Unlocks gender-wise search, unlimited searches, earlier queue placement (priority matching), profile boost and unlimited messaging. Buy with **Telegram Stars** via `/premium` (`PREMIUM_STARS_PRICE`, default 50 Stars for 30 days) or grant with admin `/grantpremium`. |
| 👍👎 Feedback | After a chat ends, both sides get **Like / Dislike / Block / Report**. One rating per user per chat. |
| 🚫 Block & report | Blocks are mutual for matching (neither user will meet the other again). `/blocklist` lets you unblock. Reports are stored for admins and optionally posted to `ADMIN_LOG_CHAT_ID`. |
| ⚙️ `/media` | Per-user **Media Settings** panel: toggle **Stickers, GIFs, Photos, Videos, Voice, Round Videos, Audio, Files** on/off individually, or **Enable all / Disable all**. Disabled types are **not delivered to you** (the sender is told it wasn't delivered; the chat stays open). Text messages are always delivered. Everything is enabled by default. |
| 🗑 `/del` | Reply to one of your own relayed messages with `/del` (or send `/del` alone for your latest message) to delete it for both sides, within Telegram's 48-hour deletion limit. |
| 🔗 `/link` | Explicitly share your Telegram profile (`t.me/username` or `tg://user?id=…`) with your current partner. |
| 🎁 `/invite` | Personal referral link. When a **new** user joins through it and passes the AI check, you get `INVITE_REWARD_DAYS` day(s) of Premium (default +1 day), once. |
| 👤 Profile | `/profile` (or **👤 Profile**) shows a compact card: **Age**, **Gender**, **Searches left today** (e.g. `48/50`, or `Unlimited ⭐` for Premium) and **Status** (❌ Not active / ✅ Active until <date>). No country line. Buttons: **📅 Age**, **🧑 Gender**, **💎 Premium**. **Age** asks for a new age as a text reply (18–99); **Gender** opens the gender picker; **Premium** opens the ⭐ Premium screen (Buy button when inactive, Change filter when active). |
| 🎂 Age onboarding | After passing the Sri Lanka check, new users are asked **“How old are you?”** and must reply with a number (18–99). Verified users without a saved age are asked the same question on `/start`, and `🎲 Next` / Find Girl / Find Boy prompt for it before searching. The saved age is shown on the profile card. |
| 🛡 Admin tools | `/stats`, `/admin`, `/reports`, `/resolve`, `/ban`, `/unban`, `/grantpremium`, `/revokepremium`, `/resetbot`. |
| 🧱 Persistence | SQLite via `aiosqlite`. Active chats and the queue survive a restart. |

---

## Commands and buttons

**Reply keyboard**

| Button | Action |
|---|---|
| 🎲 Next | End any current chat, then find a partner using your saved filter (Anyone = free up to the daily limit; a saved Girls/Boys filter needs Premium) |
| 🛑 Stop | End the current chat, or cancel a search |
| 👧 Find Girl | Premium: set filter to Girls and search. Without Premium: shows the ⭐ Premium screen |
| 👦 Find Boy | Premium: set filter to Boys and search. Without Premium: shows the ⭐ Premium screen |
| 👤 Profile | View your profile card (Age, Gender, Premium status) and edit Age, Gender or Premium |

**Commands**

| Command | Description |
|---|---|
| `/start` | Welcome, rules acceptance, AI Sri Lanka check |
| `/next` | Find a partner (random/Anyone is free and unlimited) |
| `/stop` | Stop the chat or cancel a search |
| `/link` | Share your Telegram profile with your current partner |
| `/rules` | Read the chat rules |
| `/privacy` | Read the privacy policy |
| `/profile` | View or edit your profile |
| `/media` | Media Settings: choose which incoming media types are delivered to you |
| `/premium` | ⭐ Premium screen: benefits, status and purchase (gender-wise search + priority matching) |
| `/invite` | Invite friends and earn Premium days |
| `/blocklist` | See and unblock blocked users |
| `/del` | Delete your own message for both sides |
| `/help` | How the bot works |
| `/admin` | Admin dashboard (admins only) |
| `/stats` | Total users, verified users and how many are online right now (admins only) |
| `/reports [all]` | List open (or recent) reports (admins only) |
| `/resolve <report_id>` | Mark a report resolved (admins only) |
| `/ban <user_id> [reason]` | Ban a user and disconnect their active chat (admins only) |
| `/unban <user_id>` | Remove a ban (admins only) |
| `/grantpremium <user_id> [days]` | Grant Premium (admins only) |
| `/revokepremium <user_id>` | Revoke Premium (admins only) |
| `/resetbot` | Ask to reset every user's verification + live chat state; requires an inline confirm tap (admins only) |

---

## How the Sri Lanka gate works

1. User sends `/start` and taps **“✅ I'm 18+ — Accept & Start”**.
2. The bot picks a random open-ended question from `bot/ai_gate.py` (Sinhala, Singlish, Tamil and Sri Lankan English questions about food, buses, Avurudu, local humour, etc.) and asks the user to reply in their own words — any language or script.
3. The question is stored per user in `gate_challenges` with a **10-minute expiry** and an attempt counter. Nothing about the user's identity is stored.
4. The user's next message is sent to **Gemini** together with the fixed gatekeeper system prompt (in `GATEKEEPER_PROMPT`). The model must return strict JSON: `{"is_lk": bool, "confidence": 0..1, "reason": "..."}`. While the judge runs, the bot shows an in-chat loading animation (hourglass + dots frames edited in place every 0.8 s) and keeps the Telegram **typing…** status alive via `sendChatAction`; the loading message is then edited into the final outcome (verdict, next question, lock or unavailable notice) instead of leaving a stale “checking” bubble.
5. **Pass** when `is_lk` is true and `confidence >= GATE_MIN_CONFIDENCE` (default 0.6) → `service.pass_gate()` sets `users.verified_at`, the challenge is deleted, and the user is asked **“How old are you?”** (reply with a number 18–99; `users.age` is saved, invalid/underage replies are rejected). Next comes gender selection, then the main menu.
6. **Fail** → the account is not verified; the bot shows the model's short playful reason (HTML-escaped) and asks a **different** question. Each failure increments the attempt counter.
7. **API hiccup** (all keys rate-limited, network error, unusable model output) → the user sees “check temporarily unavailable” and keeps the same question; the attempt is not counted.
8. **Expired question** → the answer is not judged; the bot says the question expired and asks a fresh one. After **10 failed attempts** the gate locks for 10 minutes to protect the API quota.
9. Every chat-related handler (`/next`, relay, `/profile`, `/invite`, `/premium`, `/link`, `/del`, `/blocklist`, `/stop`) checks `verified_at`; users who have not passed the check cannot enter the queue, match, or send messages.

### Honest limitation

This is a **soft language/culture gate, not identity verification**. An AI judge is more flexible than a fixed quiz — it accepts casual Singlish like “ow bn kottu thama” and Sri Lankan Tamil, and rejects generic or translated answers — but it is still not proof of nationality or residence. Someone who knows Sri Lankan culture, or who uses a translation tool and a bit of effort, can pass. It also costs one LLM call per attempt, which is why the attempt lock exists.

If you ever need stronger assurance, options include a human moderator check, an invite-only referral tree, or a third-party KYC provider — all of which involve trade-offs (privacy, manual effort, cost) and are intentionally not part of this bot.

---

## Quick start

### 1. Create the bot

1. Open [@BotFather](https://t.me/BotFather) in Telegram.
2. Send `/newbot`, choose a name and a username ending in `bot`.
3. Copy the token (looks like `123456789:AA...`).

### 2. Configure

Requirements: **Python 3.11+** (tested on Python 3.13).

```bash
cd lanka-strangers-bot

# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
# python3 -m venv .venv && source .venv/bin/activate

pip install -r requirements.txt
```

A `.env` file has already been generated in this project. Fill in `BOT_TOKEN`, `ADMIN_IDS` and `GEMINI_API_KEYS`:

```dotenv
BOT_TOKEN=123456789:your-botfather-token
ADMIN_IDS=123456789
GEMINI_API_KEYS=key-one,key-two
GEMINI_MODEL=gemini-3.5-flash-lite
GATE_MIN_CONFIDENCE=0.6
```

If you are starting from a fresh copy instead, create `.env` from `.env.example`:

```bash
# Windows (cmd)
copy .env.example .env
# macOS / Linux
# cp .env.example .env
```

Get your numeric Telegram ID from [@userinfobot](https://t.me/userinfobot) and put it in `ADMIN_IDS` (comma-separated for multiple admins). Get one or more Gemini API keys from [Google AI Studio](https://aistudio.google.com/apikey) and put them in `GEMINI_API_KEYS` (comma-separated; keys are rotated automatically on quota or auth errors).

### 3. Run

```bash
python -m bot
```

On startup the bot registers its command menu and begins long polling. Open your bot in Telegram and send `/start`.

> The bot only responds in **private chats**. Messages and callbacks from groups/channels are ignored by a middleware.

---

## Environment variables

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `BOT_TOKEN` | ✅ | — | Token from @BotFather |
| `GEMINI_API_KEYS` | ✅ | — | One or more Gemini API keys (comma/semicolon/whitespace separated). Rotated on quota or auth errors; duplicates are ignored. |
| `GEMINI_MODEL` | — | `gemini-3.5-flash-lite` | Primary model for the AI gatekeeper. Falls back to `gemini-flash-lite-latest`, `gemini-3.5-flash`, `gemini-flash-latest` on 404/outage. |
| `GATE_MIN_CONFIDENCE` | — | `0.6` | Minimum model confidence (0–1) needed for a pass, even when `is_lk` is true. |
| `ADMIN_IDS` | — | empty | Comma-separated numeric Telegram IDs with admin access |
| `DB_PATH` | — | `data/bot.db` | SQLite file path (relative paths are relative to the project root) |
| `PREMIUM_STARS_PRICE` | — | `50` | Price in Telegram Stars for Premium; `0` disables purchases |
| `PREMIUM_DAYS` | — | `30` | Days added per Premium purchase/grant |
| `DAILY_SEARCH_LIMIT` | — | `50` | Free searches per user per day (resets midnight Sri Lanka time). Likes add 2, Dislikes subtract 2. Premium is unlimited. |
| `INVITE_REWARD_DAYS` | — | `1` | Premium days the inviter earns per verified new user |
| `ADMIN_LOG_CHAT_ID` | — | empty | Optional chat/group ID for new-report notifications |

---

## Premium and gender-wise search

- **Random searches are free and unlimited.** With filter **Anyone** (the default), every verified user can enter the queue and match.
- **Gender-wise search is Premium-only.** Tapping **👧 Find Girl** or **👦 Find Boy** without Premium does **not** change your saved filter, does **not** end your current chat and does **not** queue you — it shows the **⭐ Premium** screen:
  - *“Gender-wise search is a Premium feature. Upgrade to Premium to find boys or girls.”*
  - **⭐ Premium Benefits:** 🎲 Unlimited searches · ⚡ Priority matching · 🚀 Boost your profile · 💬 Unlimited messaging
  - **⭐ Premium Status:** ❌ Not active (or ✅ Active until `<date>`)
  - Buttons: **⭐ Buy Premium — N Stars** and **🎲 Search anyone (free)** (switches the filter back to Anyone and starts a free random search).
- **With Premium**, Find Girl / Find Boy set the filter and search; **🎲 Next** keeps using the saved filter. Changing the filter to Girls/Boys in `/profile` is gated the same way.
- If a Premium subscription expires while the saved filter is still Girls/Boys, **🎲 Next** shows the Premium screen (with the free **🎲 Search anyone** fallback) instead of searching. Filtered waiters whose Premium ran out are removed from the queue the next time they are considered.
- **Priority matching:** Premium users are offered to waiting users before free users (`list_queue_candidates` ordering).
- **Invite reward:** when a new user passes the AI check through an invite link, the inviter gets `INVITE_REWARD_DAYS` day(s) of Premium (default 1), once per verified invitee. Existing Premium time is extended.
- **Feedback** (👍 / 👎) records the rating for the partner and does not change any balance.

---

## Premium with Telegram Stars

Premium purchases are **enabled by default** (`PREMIUM_STARS_PRICE=50`, `PREMIUM_DAYS=30`). Set `PREMIUM_STARS_PRICE=0` to disable purchases; admins can still use `/grantpremium`.

```dotenv
PREMIUM_STARS_PRICE=50
PREMIUM_DAYS=30
```

`/premium` and the Find Girl / Find Boy Premium screen show a **⭐ Buy Premium — N Stars** button. The bot sends a Telegram Stars invoice (`currency="XTR"`, payload `premium:<user_id>:<ts>`). `pre_checkout_query` validates the payload kind, owner and amount; `successful_payment` extends Premium from the current expiry and records `telegram_payment_charge_id` in `payments`, so replaying the same update never grants time twice. Legacy `tokens:` invoices are rejected.

Telegram Stars payouts and eligibility depend on Telegram's rules for your bot/account/region; check Telegram's current terms before charging users.

---

## Telegram Premium (custom) emojis

Bot messages are sent with `parse_mode="HTML"`, so Telegram Premium emojis can be embedded as `<tg-emoji emoji-id="5368324170671202286">👍</tg-emoji>`. The plain emoji inside the tag is the fallback Telegram shows wherever a custom emoji cannot be displayed.

Telegram only renders custom emoji sent by a bot if **the bot purchased additional usernames on Fragment**, or **in direct messages when the bot owner's Telegram account has Telegram Premium**. Without either, Telegram silently replaces the custom emoji with the plain fallback emoji.

To get IDs: an admin account can forward (or send) any message containing Premium emojis to the bot — the bot replies with each emoji's `custom_emoji_id` and a copy-ready `<tg-emoji …>` snippet (`bot/custom_emoji.py`, `AdminCustomEmojiFilter` in `bot/handlers/admin.py`).

---

## Admin guide

Set `ADMIN_IDS` and restart the bot. Non-admins who try admin commands receive “⛔ This command is for bot admins only.”

- `/stats` — **owner/admin only** quick answer to “how many people use this bot and how many are online right now”: total users, verified users, **online now** (users who interacted with the bot in the last 5 minutes — messages and button taps both count, banned users excluded), users currently searching, active chats and banned count. Online status is tracked via `users.last_seen_at`, updated by `ActivityMiddleware` on every update and by `upsert_user`.
- `/admin` — totals: users, verified, online now, active chats, queue size, open reports, banned, premium, total chats.
- `/reports` — latest 10 open reports with reporter/reported names, usernames, IDs, chat ID and reason. `/reports all` shows latest 10 regardless of status.
- `/resolve <id>` — mark an open report resolved.
- `/ban <user_id> [reason]` — ban, remove from queue, end any active chat, notify the partner, and send the ban notice to the user. The banned user cannot search or send messages.
- `/unban <user_id>` — clear the ban.
- `/grantpremium <user_id> [days]` — grant Premium (defaults to `PREMIUM_DAYS`). The user is notified.
- `/revokepremium <user_id>` — remove Premium.
- `/resetbot` — sends **everyone** (including admins) back through onboarding: clears `verified_at` and `rules_accepted_at`, deletes pending gate questions, empties the search queue and ends all active chats. Profiles, Premium status, gender/filter, blocks, reports, referrals and bans are kept. The bot first shows a warning with **♻️ Yes, reset everyone / ✖️ Cancel** buttons; only an admin's confirm tap performs the reset. Use this to re-test the Sri Lanka check yourself or to force a fresh verification wave.
- **Premium emoji IDs** — forward or send a message containing Telegram Premium emojis to the bot from an admin account; the bot replies with each emoji's `custom_emoji_id` and a copy-ready `<tg-emoji emoji-id="…">😀</tg-emoji>` HTML snippet.

If `ADMIN_LOG_CHAT_ID` is set, each new report is also posted there. The bot must be able to send messages to that chat.

---

## Project layout

```text
lanka-strangers-bot/
├── bot/
│   ├── __main__.py          # Entry point: python -m bot
│   ├── config.py            # Settings from environment/.env
│   ├── db.py                # SQLite schema + all queries (aiosqlite)
│   ├── service.py           # Matching, Premium gating, gate verification, bans, premium logic
│   ├── ai_gate.py           # AI gatekeeper: system prompt, question bank, Gemini client, key rotation
│   ├── media.py             # Media categories (Stickers, GIFs, Photos, …) and Telegram message → category mapping
│   ├── custom_emoji.py      # Telegram Premium emoji helpers (extract custom_emoji entities, <tg-emoji> snippets)
│   ├── paths.py             # Asset locations (welcome banner, profile photo stamp)
│   ├── texts.py             # User-facing copy (HTML-safe)
│   ├── keyboards.py         # Reply and inline keyboards
│   ├── middlewares.py       # Private-chat-only + last-seen activity-tracking middlewares
│   └── handlers/
│       ├── __init__.py      # Router registration order
│       ├── common.py        # safe_send/safe_edit, match/end notifications
│       ├── onboarding.py    # /start, rules, AI Sri Lanka check, gender, age, /rules, /privacy, /help
│       ├── profile.py       # /profile, profile callbacks, /blocklist, unblock
│       ├── media.py         # /media Media Settings panel and toggle callbacks
│       ├── matching.py      # /next, /stop, /link, /invite, /del, relay handler
│       ├── feedback.py      # Like/Dislike/Block/Report callbacks
│       ├── payments.py      # /premium, Stars invoices, pre-checkout, payments
│       └── admin.py         # Admin dashboard and moderation commands
├── assets/
│   ├── welcome_banner.jpg   # 1024×1024 welcome banner / bot profile photo (uploaded via setMyProfilePhoto)
│   └── profile.jpg          # Older bot profile icon (no longer uploaded)
├── scripts/
│   └── make_welcome_banner.py  # Pillow generator for assets/welcome_banner.jpg (run: python scripts/make_welcome_banner.py)
├── deploy/
│   ├── install.sh           # One-shot Debian/Ubuntu VPS installer (venv + systemd service)
│   └── lanka-strangers.service  # systemd unit template (@APP_DIR@ / @APP_USER@)
├── .github/workflows/ci.yml # CI: ruff + pytest on push/PR
├── tests/                   # pytest suite (ai_gate, service, handlers, media, texts)
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── pytest.ini
├── Dockerfile
└── docker-compose.yml
```

### Data model (SQLite)

`users`, `queue`, `chat_sessions`, `active_chats`, `relayed_messages`, `media_settings`, `blocks`, `feedback`, `reports`, `referrals`, `payments`, `gate_challenges`. (Older databases may still contain the unused `users.tokens`, `chat_sessions.charged_a/charged_b` columns and `token_payments` table from the retired token economy; they are ignored.)

- `media_settings` stores one row per user with a 0/1 flag for each media category (stickers, gifs, photos, videos, voice, round_videos, audio, files). Missing rows mean everything is enabled.

- `users.verified_at` is set once the AI Sri Lanka check is passed; no phone data exists anywhere in the schema.
- `users.last_seen_at` stores the last time a user interacted with the bot (ISO-8601 UTC). `get_stats()` counts non-banned users seen within `ONLINE_WINDOW_SECONDS` (300 s) as `online_now`. Existing databases get the column automatically on connect (`ALTER TABLE`).
- `users.age` stores the age the user sent during onboarding (18–99, `AGE_MIN`/`AGE_MAX` in `bot/service.py`). `users.age_pending` is 1 while the bot is waiting for an age reply (onboarding, `/start`, search attempt, or the profile **📅 Age** button); `set_age()` clears it. `service.start_search()` returns `{"status": "no_age"}` until an age is saved. Older databases get both columns automatically on connect.
- `users.searches_left` + `users.searches_date` hold the daily search quota. `get_daily_searches(user_id, day, limit)` resets the counter to the limit when `searches_date` is not today's Sri Lanka date (`service.search_day()` → `YYYY-MM-DD` in UTC+5:30); `spend_search()` returns the remaining count or `None`; `adjust_searches(..., delta)` adds/subtracts (floor 0). `service.start_search()` returns `{"status": "limit_reached"}` when a free user has 0 left; `service.rate_partner()` returns `searches_left`, `searches_delta` and `unlimited` alongside the rating result. Both columns are added to older databases on connect.
- `gate_challenges` holds one active question per user (`question`, `attempts`, `locked_until`, `created_at`) and is deleted on success. It never stores the user's answer.
- `active_chats` has `user_id` as primary key (one active chat per user) and two rows per session (one per direction).
- `relayed_messages` maps sender-side message IDs to receiver-side message IDs so `/del` can delete both copies. Message content is **not** stored.
- `payments.charge_id` is the primary key for Telegram Stars idempotency.

---

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The suite covers:

- AI gate verdict parsing (thresholds, code fences, bad output), key rotation on 429/403, model fallback on 404, retries/`GateUnavailable`, answer truncation;
- question bank well-formedness and rotation;
- matching compatibility, FIFO/premium queue order, blocks, free unlimited random matching, Premium-only gender filters (`premium_required` without Premium, unlocked by `/grantpremium`), stale filtered waiters whose Premium expired removed from the queue, Premium grants;
- feedback (no balance changes), duplicates, active-chat protection, abort;
- gate pass, wrong-answer question rotation + AI reason display, API-outage handling, expired-question replacement, attempt lockout, referral rewards = Premium days (once only, extends existing Premium), self-referral protection;
- bans, reports, payment idempotency, `/del` message mapping;
- full handler-level flow: onboarding → AI check → gender → match → relay → `/link` → `/del` → `/stop` → feedback → report → block → blocklist → unblock;
- admin ban/unban/premium commands;
- `/stats`: admin-only guard, total/verified/online-now counts, online window excluding stale and banned users, `ActivityMiddleware` recording message + callback activity and never blocking updates when the DB write fails;
- age onboarding & profile card: age is asked right after the gate, invalid/underage/out-of-range replies are rejected, search requires a saved age (`no_age`), profile shows Age/Gender/Searches/Status with **📅 Age / 🧑 Gender / 💎 Premium** buttons, profile Premium screen (Buy vs Change filter + Back), and editing age from the profile refreshes the card;
- daily search limit: each search spends 1, re-tapping Next while queued is free, 0 left → `limit_reached` + “Daily search limit reached” message with Premium button, Like +2 / Dislike -2 (floor 0), next-day rollover, Premium unlimited, profile `N/50` vs `Unlimited ⭐`, and feedback confirmation texts;
- `/resetbot`: admin-only check, confirm/cancel callbacks, full reset of verification + live chat state while profiles/Premium/bans survive, and re-verification through the gate afterwards;
- Premium gender gating end-to-end: free random search, Find Girl / Find Boy showing the ⭐ Premium screen (benefits, ❌ Not active status, `premium:buy` + `search:any` buttons) without changing the filter, queue or active chat, Premium unlocking filtered search, Next with an expired saved filter offering the Premium screen + free fallback, profile filter changes gated for non-Premium, `/premium` screen, Stars invoice + pre-checkout validation + idempotent payment, legacy `tokens:` payload rejected;
- legacy token-era database compatibility (`users.tokens`, `chat_sessions.charged_a/charged_b`, `token_payments` ignored by new code).
- loading animation: a slow gate shows the first loading frame as a new message, cycles multiple frames via in-place edits, sends `typing` chat actions, edits the same message to the final verdict, and stops animating once the judge returns;
- `/media`: Media Settings panel layout (8 toggles + Enable all / Disable all), toggle and all-on/all-off callbacks, verified-only access, per-user DB defaults/persistence, Telegram message → media category mapping, and relay filtering where disabled types are not copied to the partner while enabled types and plain text still are.
- Telegram Premium emoji helpers: extracting `custom_emoji` entities from text and caption entities with UTF-16 offsets, `<tg-emoji>` snippet generation/escaping, the admin-only filter, and the admin reply listing emoji IDs.

Optional lint:

```bash
pip install ruff
ruff check bot tests
```

---

## Deployment notes

The bot uses **long polling**, an in-process `asyncio.Lock` and SQLite, so run **exactly one bot process per token**. Do not run multiple replicas, multiple workers or a webhook setup against the same database: two workers could match the same waiting user, and SQLite is not made for that write concurrency. Every method below reads its configuration from `.env` (see [Environment variables](#environment-variables)) and keeps the SQLite database in `data/bot.db`.

### Method 1 — Linux VPS with systemd (recommended)

One-shot installer for Debian/Ubuntu — run it as root from the repo root:

```bash
git clone https://github.com/Akila-Widuruwan/lanka-strangers-bot.git
cd lanka-strangers-bot
sudo bash deploy/install.sh
sudo nano /opt/lanka-strangers/.env     # BOT_TOKEN, GEMINI_API_KEYS, ADMIN_IDS
sudo systemctl restart lanka-strangers
journalctl -u lanka-strangers -f
```

`deploy/install.sh` installs `python3-venv`, creates the system user `lankabot`, copies `bot/`, `assets/`, `scripts/`, `requirements.txt` and `README.md` to `/opt/lanka-strangers`, builds `.venv`, installs the dependencies, creates `.env` from `.env.example` (mode 600) and installs `deploy/lanka-strangers.service` — a hardened systemd unit (`Restart=always`, `ProtectSystem=strict`, only `data/` and `assets/` writable, logs to journald).

- **Update:** `git pull && sudo bash deploy/install.sh && sudo systemctl restart lanka-strangers` — `.env` and `data/bot.db` are kept.
- **Custom paths:** `sudo APP_DIR=/srv/lanka APP_USER=bot SERVICE_NAME=lanka-strangers bash deploy/install.sh`.
- **Manual install:** copy the project, create `.venv`, `pip install -r requirements.txt`, then copy `deploy/lanka-strangers.service` to `/etc/systemd/system/`, replace `@APP_DIR@` and `@APP_USER@`, run `systemctl daemon-reload && systemctl enable --now lanka-strangers`.
- **Logs:** `journalctl -u lanka-strangers -f` · **restart:** `systemctl restart lanka-strangers` · **stop:** `systemctl stop lanka-strangers`.

### Method 2 — Docker / Docker Compose

```bash
cp .env.example .env   # fill it in
docker compose up -d --build
docker compose logs -f bot
```

- **Update:** `git pull && docker compose up -d --build`.
- The compose file stores SQLite in the named volume `bot_data` (`/app/data`); the image includes `bot/` and `assets/`.
- **Plain Docker:** `docker build -t lanka-strangers . && docker run -d --name lanka-strangers --env-file .env -v lanka_data:/app/data --restart unless-stopped lanka-strangers`.
- **Backup:** `docker compose cp bot:/app/data/bot.db ./bot-backup.db`.

### Method 3 — Windows (run directly, Task Scheduler or NSSM)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env    # then edit it
.\.venv\Scripts\python -m bot
```

To keep it running in the background:

- **Task Scheduler:** create a task → trigger "At startup" (or "At log on") → action "Start a program": program `C:\path\to\lanka-strangers-bot\.venv\Scripts\python.exe`, arguments `-m bot`, start in `C:\path\to\lanka-strangers-bot`; tick "Run whether user is logged on or not".
- **NSSM:** `nssm install LankaStrangers` → Path `.venv\Scripts\python.exe`, Startup directory the project folder, Arguments `-m bot`, set `AppStdout`/`AppStderr` to a log file, then `nssm start LankaStrangers`.
- **Update:** stop the task/service, `git pull`, `pip install -r requirements.txt`, start again.

### Method 4 — Managed platform (Railway / Render / Fly.io)

The bot needs no public HTTP port, so deploy it as a **worker** (background process), not a web service:

- Build command: `pip install -r requirements.txt`
- Start command: `python -m bot`
- Add the same variables as `.env` in the dashboard, and attach a persistent disk/volume mounted at `data` so `bot.db` survives redeploys.
- Keep the instance count at **1**.

### Backups

Back up `data/bot.db` (and its `-wal`/`-shm` files) while the bot is stopped, or use `sqlite3 data/bot.db ".backup 'backup.db'"` online.

### CI

`.github/workflows/ci.yml` runs `ruff check bot tests` and `pytest -q` on every push to `main` and on pull requests.

### Keep private

- Never commit `.env` — it is in `.gitignore`; `.env.example` holds placeholders only. `data/` and `assets/.profile_photo.sha256` are ignored too.
- Keep `BOT_TOKEN`, `GEMINI_API_KEYS` and `ADMIN_IDS` private. Restrict each Gemini key in Google AI Studio — anyone with a key can spend your quota.
- If a token or key ever leaks: revoke the token in @BotFather (`/revoke`) or delete the key in Google AI Studio, then put the new value in `.env`.
- Restrict access to the server and the database file.

---

## Safety, privacy and limits

- **18+ gate and rules** are shown before the AI check. The bot includes reporting, blocking, ban tools and an optional admin report log.
- **No phone numbers:** the bot never asks for or stores mobile numbers, and contact cards shared in a chat are simply relayed like any other message.
- **The AI check is a soft gate:** it filters for local language/culture knowledge, not for nationality or location. Treat it as a lightweight community check, not KYC.
- **Your answer is sent to Gemini:** the user's reply and the question are sent to Google's Generative Language API for judging. The bot does not store the answer in its database. Mention this in your bot's privacy description if you launch publicly.
- **Message content:** relayed messages are copied through Telegram and are not written to the database. The database stores sender/receiver IDs and message IDs for `/del`.
- **`/link` reveals your Telegram profile** to your current partner only when you explicitly use it.
- **`/del`** is limited by Telegram: bots can delete messages only within 48 hours; older messages may be deleted on one side or not at all. The bot reports the outcome.
- **Albums:** Telegram delivers each photo/video in an album as a separate message; they are relayed individually. There is no album grouping.
- **No end-to-end encryption beyond Telegram:** messages pass through Telegram and the bot copies them; do not send highly sensitive information.
- **No custom flood control:** Telegram's own rate limits apply. For a large public launch, consider adding per-user rate limiting and a moderation queue.
- **Reports are not auto-actioned:** admins review `/reports` and use `/ban` manually.
- **Premium payments:** test with a small Stars price in a test bot before enabling real prices.

---

## Ideas for next steps

- Sinhala/Tamil language selection.
- Daily free search refill or rewarded ads.
- Mutual-interest matching (both press Like to reveal usernames).
- Admin inline buttons on reports (ban/reply from the report message).
- Per-user rate limiting and media restrictions.
- Webhook deployment on a VPS with PostgreSQL if you need multiple workers.
