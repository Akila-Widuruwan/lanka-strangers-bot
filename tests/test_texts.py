from bot.texts import (
    BOT_DESCRIPTION,
    BOT_SHORT_DESCRIPTION,
    ban_notice_text,
    dislike_feedback_text,
    invite_text,
    like_feedback_text,
    match_text,
    premium_required_text,
    premium_text,
    profile_link_html,
    profile_text,
    report_log_text,
    search_limit_reached_text,
    welcome_back_text,
)


def _user(**overrides):
    user = {
        "user_id": 42,
        "username": "kasun",
        "first_name": "Kasun",
        "gender": "boy",
        "pref": "girl",
        "age": 19,
        "premium_until": None,
        "created_at": "2026-12-26T10:00:00+00:00",
        "referred_by": None,
        "referral_rewarded": 0,
        "verified_at": "2026-12-26T10:00:00+00:00",
    }
    user.update(overrides)
    return user


def test_bot_description_uses_the_no_phone_vibe_check_pitch():
    assert 1 <= len(BOT_DESCRIPTION) <= 512
    assert BOT_DESCRIPTION.startswith("🇱🇰 Lanka Strangers — Welcome!")
    assert "no phone number or username needed" in BOT_DESCRIPTION
    assert "quick Sri Lankan vibe-check" in BOT_DESCRIPTION
    assert "100% private" in BOT_DESCRIPTION
    assert "නම්බරයක්වත් username එකක්වත් ඕන නෑ." in BOT_DESCRIPTION
    assert "privacy එක තියාගෙන chat කරමු." in BOT_DESCRIPTION
    assert "you agree to our Rules and Privacy Policy." in BOT_DESCRIPTION
    assert "/rules" in BOT_DESCRIPTION and "/privacy" in BOT_DESCRIPTION
    assert BOT_DESCRIPTION.endswith("Tap Start to begin! 👇")
    # Plain text only: Telegram Desktop shows raw markdown brackets in descriptions.
    assert "](" not in BOT_DESCRIPTION
    assert "http" not in BOT_DESCRIPTION
    # Five paragraphs separated by blank lines so it reads cleanly in Telegram.
    paragraphs = BOT_DESCRIPTION.split("\n\n")
    assert len(paragraphs) == 5
    assert all(paragraph.strip() and "\n" not in paragraph for paragraph in paragraphs)
    # No leftover phone-verification wording.
    assert "+94" not in BOT_DESCRIPTION
    assert "Verify" not in BOT_DESCRIPTION

    assert 1 <= len(BOT_SHORT_DESCRIPTION) <= 120
    assert "Anonymous chat for Sri Lankans only" in BOT_SHORT_DESCRIPTION
    assert "No phone number or username" in BOT_SHORT_DESCRIPTION


def test_privacy_text_explains_what_is_stored():
    from bot.texts import PRIVACY_TEXT

    assert PRIVACY_TEXT.startswith("🔒 <b>Lanka Strangers — Privacy Policy</b>")
    assert "never ask for your mobile number" in PRIVACY_TEXT
    assert "does not store what you write" in PRIVACY_TEXT
    assert "Telegram ID" in PRIVACY_TEXT
    assert "/rules" in PRIVACY_TEXT


def test_profile_text_shows_age_gender_and_premium_status():
    text = profile_text(_user(age=19), premium=False)
    assert text.startswith("👤 <b>Your profile</b>")
    assert "Age: <b>19</b>" in text
    assert "Gender: 👦 Boy" in text
    assert "Status: ❌ Not active" in text
    assert "Country" not in text
    assert "Searches left" not in text
    assert "token" not in text.lower()
    assert "number" not in text.lower()


def test_profile_text_shows_premium_as_active_until_date():
    text = profile_text(
        _user(age=19, premium_until="2027-01-25T10:00:00+00:00"), premium=True
    )
    assert "Status: ✅ Active until" in text
    assert "25 Jan 2027" in text
    assert "❌" not in text


def test_profile_text_handles_missing_age():
    text = profile_text(_user(age=None), premium=False)
    assert "Age: <b>not set</b>" in text


def test_profile_text_shows_daily_searches_or_unlimited():
    free = profile_text(_user(age=19), premium=False, searches_left=48, search_limit=50)
    assert "Searches left today: <b>48</b>/50" in free
    assert "Status: ❌ Not active" in free

    premium = profile_text(
        _user(age=19, premium_until="2027-01-25T10:00:00+00:00"),
        premium=True,
        searches_left=3,
        search_limit=50,
    )
    assert "Searches left today: <b>Unlimited</b> ⭐" in premium
    assert "Status: ✅ Active until" in premium


def test_search_limit_and_feedback_texts_mention_search_changes():
    limit = search_limit_reached_text(50)
    assert "Daily search limit reached" in limit
    assert "<b>50</b> searches" in limit
    assert "+2 searches" in limit
    assert "/premium" in limit

    like = like_feedback_text(2, 51)
    assert "🎲 <b>+2 searches</b> earned — <b>51</b> left today." in like
    dislike = dislike_feedback_text(-2, 0)
    assert "🎲 <b>-2 searches</b> — <b>0</b> left today." in dislike
    # Premium users see the change without a "left today" count.
    assert "left today" not in like_feedback_text(2, 51, unlimited=True)
    assert "left today" not in dislike_feedback_text(-2, 0, unlimited=True)
    # No change (already at zero) adds no search line.
    assert "searches" not in dislike_feedback_text(0, 0)


def test_profile_link_prefers_username_and_falls_back_to_user_id():
    with_username = profile_link_html(_user())
    assert 'href="https://t.me/kasun"' in with_username
    assert ">@kasun</a>" in with_username

    without_username = profile_link_html(_user(username=None, first_name="A <B>"))
    assert 'href="tg://user?id=42"' in without_username
    assert "A &lt;B&gt;" in without_username


def test_match_text_hides_partner_gender_and_identity():
    text = match_text()
    assert "Partner found!" in text
    assert "random Sri Lankan stranger" in text
    assert "Kasun" not in text and "@kasun" not in text
    for label in ("Girl", "Boy", "Other", "👧", "👦", "🌈"):
        assert label not in text


def test_premium_required_text_matches_the_premium_screen():
    text = premium_required_text(_user())
    assert "⭐ <b>Premium</b>" in text
    assert (
        "Gender-wise search is a Premium feature. Upgrade to Premium to find boys or girls."
        in text
    )
    assert "<b>⭐ Premium Benefits:</b>" in text
    for benefit in (
        "🎲 Unlimited searches",
        "⚡ Priority matching",
        "🚀 Boost your profile",
        "💬 Unlimited messaging",
    ):
        assert benefit in text
    assert "<b>⭐ Premium Status:</b> ❌ Not active" in text
    assert "token" not in text.lower()

    active = premium_required_text(
        _user(premium_until="2027-01-25T10:00:00+00:00"), premium=True
    )
    assert "<b>⭐ Premium Status:</b> ✅ Active until" in active
    assert "25 Jan 2027" in active
    assert "❌" not in active


def test_premium_text_handles_enabled_disabled_and_active_status():
    enabled = premium_text(_user(), premium=False, price=100, days=30)
    assert "<b>⭐ Premium Benefits:</b>" in enabled
    assert "❌ Not active" in enabled
    assert "100 Telegram Stars" in enabled
    assert "30 days" in enabled

    disabled = premium_text(_user(), premium=False, price=0, days=30)
    assert "not enabled" in disabled

    active = premium_text(
        _user(premium_until="2027-01-25T10:00:00+00:00"), premium=True, price=100, days=30
    )
    assert "✅ Active until" in active
    assert "25 Jan 2027" in active
    assert "100 Telegram Stars" not in active


def test_invite_text_contains_link_reward_days_and_count():
    one_day = invite_text("https://t.me/lanka_bot?start=ref_42", invited_count=3, reward_days=1)
    assert "https://t.me/lanka_bot?start=ref_42" in one_day
    assert "+1 day of ⭐ Premium" in one_day
    assert "<b>3</b>" in one_day
    assert "token" not in one_day.lower()

    many = invite_text("https://t.me/lanka_bot?start=ref_42", invited_count=0, reward_days=7)
    assert "+7 days of ⭐ Premium" in many


def test_welcome_back_text_mentions_premium_status():
    inactive = welcome_back_text(_user(), premium=False)
    assert "not active" in inactive
    assert "Premium feature" in inactive
    active = welcome_back_text(_user(premium_until="2027-01-25T10:00:00+00:00"), premium=True)
    assert "active until" in active
    assert "25 Jan 2027" in active


def test_report_and_ban_texts_escape_user_controlled_values():
    reporter = _user(user_id=1, username="rep", first_name="Rep")
    reported = _user(user_id=2, username=None, first_name="<script>alert(1)</script>")
    log = report_log_text(7, reporter, reported, 99, "Spam & scam")
    assert "&lt;script&gt;" in log
    assert "<script>" not in log
    assert "Spam &amp; scam" in log
    assert "report #7" in log

    notice = ban_notice_text("<b>bad</b>")
    assert "&lt;b&gt;bad&lt;/b&gt;" in notice
    assert "<b>bad</b>" not in notice
