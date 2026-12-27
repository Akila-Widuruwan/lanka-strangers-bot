from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from bot.ai_gate import GateUnavailable, GateVerdict
from bot.handlers import onboarding
from bot.handlers.admin import (
    cmd_admin,
    cmd_ban,
    cmd_grant_premium,
    cmd_reports,
    cmd_resetbot,
    cmd_resolve,
    cmd_revoke_premium,
    cmd_stats,
    cmd_unban,
    on_resetbot_cancel,
    on_resetbot_confirm,
)
from bot.handlers.feedback import on_feedback_button, on_report_reason
from bot.handlers.matching import (
    _start_search,
    _stop,
    cmd_del,
    cmd_link,
    on_search_any,
    relay_message,
)
from bot.handlers.media import cmd_media, on_media_button
from bot.handlers.onboarding import (
    GATE_LOCK,
    MAX_GATE_ATTEMPTS,
    cmd_start,
    handle_age_answer,
    handle_gate_answer,
    on_agree_rules,
    onboard_gender,
)
from bot.handlers.payments import (
    cmd_premium,
    on_successful_payment,
    pre_checkout,
    premium_buy,
)
from bot.handlers.profile import (
    cmd_blocklist,
    cmd_profile,
    profile_edit_age,
    profile_premium,
    profile_set_pref,
    unblock_user,
)
from bot.service import ChatService
from bot.texts import (
    AGE_INVALID_TEXT,
    AGE_PROMPT_TEXT,
    AGE_UNDERAGE_TEXT,
    ALREADY_SEARCHING_TEXT,
    DEL_DONE_TEXT,
    GATE_EXPIRED_TEXT,
    GATE_LOADING_FRAMES,
    GATE_RULES_FIRST_TEXT,
    GATE_TEXT_ONLY_TEXT,
    GATE_UNAVAILABLE_TEXT,
    GENDER_PROMPT_TEXT,
    LINK_SHARED_TO_USER_TEXT,
    PARTNER_LEFT_TEXT,
    REPORT_SENT_TEXT,
    SEARCHING_TEXT,
    STOPPED_CHAT_TEXT,
    VERIFIED_TEXT,
    VERIFY_FIRST_TEXT,
    media_blocked_text,
    media_settings_text,
    premium_required_text,
    search_limit_reached_text,
)
from tests.conftest import make_user


class FakeMessage:
    def __init__(self, user, text: str = "", message_id: int = 1):
        self.from_user = user
        self.chat = SimpleNamespace(type="private")
        self.text = text
        self.caption = None
        self.message_id = message_id
        self.contact = None
        self.reply_to_message = None
        self.successful_payment = None
        self.deleted = False
        self.answers: list[dict] = []
        self.edits: list[dict] = []

    async def answer(self, text: str, reply_markup=None, **kwargs):
        self.answers.append({"text": text, "reply_markup": reply_markup})
        return self

    async def edit_text(self, text: str, reply_markup=None, **kwargs):
        self.edits.append({"text": text, "reply_markup": reply_markup})
        return self

    async def delete(self):
        self.deleted = True
        return True


class FakeCallback:
    def __init__(self, user, data: str, message=None, bot=None):
        self.from_user = user
        self.data = data
        self.message = message or FakeMessage(user, message_id=900)
        self.bot = bot or FakeBot()
        self.answers: list[dict] = []

    async def answer(self, text=None, show_alert: bool = False, **kwargs):
        self.answers.append({"text": text, "show_alert": show_alert})


class FakeBot:
    def __init__(self):
        self.sent: list[dict] = []
        self.copied: list[tuple[int, int, int, int]] = []
        self.deleted: list[tuple[int, int]] = []
        self.invoices: list[dict] = []
        self.actions: list[tuple[int, str]] = []
        self._next_id = 1000

    async def send_chat_action(self, chat_id, action, **kwargs):
        self.actions.append((chat_id, action))

    async def send_message(self, chat_id, text, reply_markup=None, **kwargs):
        self._next_id += 1
        self.sent.append(
            {"chat_id": chat_id, "text": text, "reply_markup": reply_markup, "id": self._next_id}
        )
        return SimpleNamespace(message_id=self._next_id)

    async def copy_message(self, chat_id, from_chat_id, message_id, **kwargs):
        self._next_id += 1
        self.copied.append((chat_id, from_chat_id, message_id, self._next_id))
        return SimpleNamespace(message_id=self._next_id)

    async def delete_message(self, chat_id, message_id):
        self.deleted.append((chat_id, message_id))

    async def me(self):
        return SimpleNamespace(username="lanka_test_bot", id=1)

    async def send_invoice(self, **kwargs):
        self.invoices.append(kwargs)
        return SimpleNamespace(message_id=self._next_id + 1)


class FakePreCheckout:
    def __init__(self, payload: str, user_id: int, currency: str = "XTR", total: int = 100):
        self.invoice_payload = payload
        self.from_user = SimpleNamespace(id=user_id)
        self.currency = currency
        self.total_amount = total
        self.result: tuple[bool, str | None] | None = None

    async def answer(self, ok: bool, error_message: str | None = None):
        self.result = (ok, error_message)


def _tg_user(user_id: int, username: str | None = None, first_name: str | None = None):
    return SimpleNamespace(
        id=user_id,
        username=username if username is not None else f"user{user_id}",
        first_name=first_name or f"User {user_id}",
    )


async def _start_and_accept(db, service, settings, tg_user, payload: str | None = None):
    start_msg = FakeMessage(tg_user, message_id=1)
    await cmd_start(start_msg, SimpleNamespace(args=payload), db, service, settings)
    agree_cb = FakeCallback(tg_user, "agree_rules", message=FakeMessage(tg_user, message_id=2))
    await on_agree_rules(agree_cb, db, service, settings)
    return start_msg, agree_cb


class FakeGate:
    """Scripted stand-in for AIGate; records (question, answer) calls."""

    def __init__(self, passed: bool = True, reason: str = "Patta answer eka machan!"):
        self.calls: list[tuple[str, str]] = []
        self.passed = passed
        self.reason = reason
        self.unavailable = False
        self.delay = 0.0

    async def judge(self, question: str, answer: str) -> GateVerdict:
        self.calls.append((question, answer))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.unavailable:
            raise GateUnavailable("test outage")
        return GateVerdict(
            is_lk=self.passed,
            confidence=0.95 if self.passed else 0.2,
            reason=self.reason,
            passed=self.passed,
        )


async def _answer(user, text: str, message_id: int = 3) -> FakeMessage:
    return FakeMessage(user, text=text, message_id=message_id)


async def test_full_onboarding_chat_feedback_and_safety_flow(env):
    db, service, settings = env
    bot = FakeBot()
    gate = FakeGate()
    service.gate = gate
    user1 = _tg_user(1, "kasun", "Kasun")
    user2 = _tg_user(2, "nimali", "Nimali")

    # /start shows rules and does not verify yet.
    start_msg, agree_cb = await _start_and_accept(db, service, settings, user1)
    assert "Ayubowan" in start_msg.answers[-1]["text"]
    assert (await db.get_user(1))["verified_at"] is None
    assert (await db.get_user(1))["rules_accepted_at"] is not None
    # Accepting the rules turns the message into an open-ended question (no buttons).
    gate_edit = agree_cb.message.edits[-1]
    assert "Quick Sri Lanka check" in gate_edit["text"]
    assert "❓" in gate_edit["text"]
    assert gate_edit["reply_markup"] is None
    challenge = await db.get_gate_challenge(1)
    assert challenge is not None
    assert challenge["question"] in gate_edit["text"]

    # No phone number is ever requested or stored.
    assert "phone_hash" not in (await db.get_user(1))
    assert "phone_last2" not in (await db.get_user(1))

    # A casual Singlish reply is sent to the AI judge and verifies the account.
    answer_msg = await _answer(user1, "ow bn kottu thama, cheese ekath daganna oni")
    await relay_message(answer_msg, bot, db, service, settings)
    assert gate.calls == [(challenge["question"], answer_msg.text)]
    verified = await db.get_user(1)
    assert verified["verified_at"] is not None
    assert await db.get_gate_challenge(1) is None
    assert answer_msg.answers[0]["text"] == GATE_LOADING_FRAMES[0]
    assert answer_msg.edits[-1]["text"] == VERIFIED_TEXT
    # New users are asked their age right after verification.
    assert answer_msg.answers[1]["text"] == AGE_PROMPT_TEXT
    assert (await db.get_user(1))["age"] is None
    assert (await db.get_user(1))["age_pending"] == 1

    # Invalid, underage and out-of-range answers are rejected without saving.
    bad_age = FakeMessage(user1, text="twenty", message_id=41)
    await handle_age_answer(bad_age, db, service)
    assert bad_age.answers[-1]["text"] == AGE_INVALID_TEXT
    underage = FakeMessage(user1, text="16", message_id=42)
    await handle_age_answer(underage, db, service)
    assert underage.answers[-1]["text"] == AGE_UNDERAGE_TEXT
    too_old = FakeMessage(user1, text="120", message_id=43)
    await handle_age_answer(too_old, db, service)
    assert too_old.answers[-1]["text"] == AGE_INVALID_TEXT
    assert (await db.get_user(1))["age"] is None
    assert (await db.get_user(1))["age_pending"] == 1

    # A valid age is saved, then the gender step is shown.
    age_msg = FakeMessage(user1, text="23", message_id=44)
    await handle_age_answer(age_msg, db, service)
    saved_user = await db.get_user(1)
    assert saved_user["age"] == 23
    assert saved_user["age_pending"] == 0
    assert age_msg.answers[0]["text"] == "✅ Age saved: <b>23</b>"
    assert age_msg.answers[1]["text"] == GENDER_PROMPT_TEXT

    # Gender selection unlocks the main menu.
    gender_cb = FakeCallback(user1, "onboard:gender:boy", message=FakeMessage(user1, message_id=4))
    await onboard_gender(gender_cb, db, service)
    assert (await db.get_user(1))["gender"] == "boy"
    assert gender_cb.message.answers[-1]["reply_markup"] is not None

    # User 1 starts searching; user 2 completes onboarding through the DB helper and matches.
    search_msg = FakeMessage(user1, text="🎲 Next", message_id=5)
    await _start_search(search_msg, bot, db, service, settings)
    assert search_msg.answers[-1]["text"] == SEARCHING_TEXT
    assert await db.is_queued(1) is True

    await make_user(db, 2, gender="girl", pref="any", username="nimali", first_name="Nimali")
    search_msg_2 = FakeMessage(user2, message_id=6)
    await _start_search(search_msg_2, bot, db, service, settings)

    match_messages = [m for m in bot.sent if "Partner found" in m["text"]]
    assert {m["chat_id"] for m in match_messages} == {1, 2}
    assert all("Nimali" not in m["text"] for m in match_messages)  # anonymous
    session = await db.get_active_chat(1)
    session_id = session["session_id"]
    assert (await db.get_active_chat(2))["partner_id"] == 1

    # Messages are relayed both ways through copy_message and recorded for /del.
    relay_1 = FakeMessage(user1, text="hello", message_id=10)
    await relay_message(relay_1, bot, db, service, settings)
    copy_1 = bot.copied[-1]
    assert copy_1[:3] == (2, 1, 10)
    row_1 = await db.get_relayed_message(session_id, 1, 10)
    assert row_1["receiver_msg_id"] == copy_1[3]

    relay_2 = FakeMessage(user2, text="hi back", message_id=11)
    await relay_message(relay_2, bot, db, service, settings)
    copy_2 = bot.copied[-1]
    assert copy_2[:3] == (1, 2, 11)
    assert (await db.get_relayed_message(session_id, 2, 11))["receiver_msg_id"] == copy_2[3]

    # /link shares the caller's Telegram profile with the partner only.
    link_msg = FakeMessage(user1, text="/link", message_id=12)
    await cmd_link(link_msg, bot, db, service, settings)
    assert bot.sent[-1]["chat_id"] == 2
    assert "https://t.me/kasun" in bot.sent[-1]["text"]
    assert link_msg.answers[-1]["text"] == LINK_SHARED_TO_USER_TEXT

    # /del replying to a sent message deletes both copies.
    del_msg = FakeMessage(user1, text="/del", message_id=13)
    del_msg.reply_to_message = SimpleNamespace(message_id=10)
    await cmd_del(del_msg, bot, db, service)
    assert (1, 10) in bot.deleted
    assert (2, row_1["receiver_msg_id"]) in bot.deleted
    assert del_msg.answers[-1]["text"] == DEL_DONE_TEXT

    # /del without a reply removes the latest message from that sender.
    del_latest = FakeMessage(user2, text="/del", message_id=14)
    await cmd_del(del_latest, bot, db, service)
    assert (2, 11) in bot.deleted
    assert (1, copy_2[3]) in bot.deleted

    # Stopping notifies both sides and shows the feedback prompt.
    stop_msg = FakeMessage(user1, text="🛑 Stop", message_id=15)
    await _stop(stop_msg, bot, db, service)
    assert await db.get_active_chat(1) is None
    assert await db.get_active_chat(2) is None
    sent_texts = [(m["chat_id"], m["text"]) for m in bot.sent[-4:]]
    assert (1, STOPPED_CHAT_TEXT) in sent_texts
    assert (2, PARTNER_LEFT_TEXT) in sent_texts
    assert sum("How was your chat?" in text for _, text in sent_texts) == 2

    # Like records feedback once and cannot be repeated.
    feedback_msg = FakeMessage(user2, message_id=20)
    like_cb = FakeCallback(user2, f"fb:like:{session_id}", message=feedback_msg, bot=bot)
    await on_feedback_button(like_cb, db, service)
    assert "Thanks for the feedback" in feedback_msg.edits[-1]["text"]
    assert "🎲 <b>+2 searches</b> earned — <b>51</b> left today." in feedback_msg.edits[-1]["text"]
    assert "token" not in feedback_msg.edits[-1]["text"].lower()
    # Block/Report remain available after rating.
    assert feedback_msg.edits[-1]["reply_markup"] is not None
    await on_feedback_button(like_cb, db, service)
    assert like_cb.answers[-1]["show_alert"] is True
    assert (await db.get_feedback(session_id, 2)) is not None

    # Report flow records a report for moderators.
    report_msg = FakeMessage(user2, message_id=21)
    await on_feedback_button(
        FakeCallback(user2, f"fb:report:{session_id}", message=report_msg, bot=bot), db, service
    )
    assert "Why are you reporting" in report_msg.edits[-1]["text"]
    await on_report_reason(
        FakeCallback(user2, f"rep:{session_id}:spam", message=report_msg, bot=bot),
        bot,
        db,
        service,
        settings,
    )
    assert report_msg.edits[-1]["text"] == REPORT_SENT_TEXT
    done_keyboard = report_msg.edits[-1]["reply_markup"]
    assert done_keyboard.inline_keyboard[0][0].callback_data == f"fb:blockdone:{session_id}"
    reports = await db.list_reports()
    assert len(reports) == 1
    assert reports[0]["reporter_id"] == 2 and reports[0]["reported_id"] == 1

    # Blocking hides the user from future matching and appears in /blocklist.
    block_msg = FakeMessage(user2, message_id=22)
    await on_feedback_button(
        FakeCallback(user2, f"fb:blockdone:{session_id}", message=block_msg, bot=bot),
        db,
        service,
    )
    assert await db.is_blocked_either(1, 2)
    assert "User blocked" in block_msg.edits[-1]["text"]
    assert block_msg.edits[-1]["reply_markup"] is None

    blocklist_msg = FakeMessage(user2, text="/blocklist", message_id=23)
    await cmd_blocklist(blocklist_msg, db)
    assert "Kasun" in blocklist_msg.answers[-1]["text"]
    assert blocklist_msg.answers[-1]["reply_markup"] is not None

    unblock_msg = FakeMessage(user2, message_id=24)
    await unblock_user(FakeCallback(user2, "unblock:1", message=unblock_msg, bot=bot), db)
    assert not await db.is_blocked_either(1, 2)
    assert "haven't blocked anyone" in unblock_msg.edits[-1]["text"]


async def test_gate_wrong_answer_rotates_question_and_shows_ai_reason(env):
    db, service, settings = env
    bot = FakeBot()
    gate = FakeGate(passed=False, reason="Pizza nemei bng, kottu thama!")
    service.gate = gate

    user10 = _tg_user(10)
    await _start_and_accept(db, service, settings, user10)
    first = await db.get_gate_challenge(10)
    assert first is not None

    msg = await _answer(user10, "I enjoy a good pizza with friends")
    await handle_gate_answer(msg, bot, db, service)

    assert (await db.get_user(10))["verified_at"] is None
    assert gate.calls == [(first["question"], "I enjoy a good pizza with friends")]
    second = await db.get_gate_challenge(10)
    assert second is not None
    assert second["question"] != first["question"]  # rotated
    assert second["attempts"] == 1
    reply = msg.edits[-1]["text"]
    assert "Not quite!" in reply
    assert "Pizza nemei bng, kottu thama!" in reply
    assert second["question"] in reply

    # The next answer is judged against the new question and passes.
    gate.passed = True
    ok = await _answer(user10, "kottu thama machan", message_id=4)
    await handle_gate_answer(ok, bot, db, service)
    assert gate.calls[-1] == (second["question"], "kottu thama machan")
    assert (await db.get_user(10))["verified_at"] is not None
    assert await db.get_gate_challenge(10) is None


async def test_gate_reason_is_html_escaped(env):
    db, service, settings = env
    bot = FakeBot()
    service.gate = FakeGate(passed=False, reason="<b>pizza</b> nemei & <script>")
    user11 = _tg_user(11)
    await _start_and_accept(db, service, settings, user11)
    msg = await _answer(user11, "pizza")
    await handle_gate_answer(msg, bot, db, service)
    reply = msg.edits[-1]["text"]
    assert "<script>" not in reply
    assert "&lt;script&gt;" in reply
    assert "&amp;" in reply


async def test_gate_unavailable_keeps_question_and_does_not_count_attempt(env):
    db, service, settings = env
    bot = FakeBot()
    gate = FakeGate()
    gate.unavailable = True
    service.gate = gate

    user12 = _tg_user(12)
    await _start_and_accept(db, service, settings, user12)
    before = await db.get_gate_challenge(12)

    msg = await _answer(user12, "ow bn kottu thama")
    await handle_gate_answer(msg, bot, db, service)

    assert (await db.get_user(12))["verified_at"] is None
    assert msg.edits[-1]["text"] == GATE_UNAVAILABLE_TEXT
    after = await db.get_gate_challenge(12)
    assert after["question"] == before["question"]
    assert after["attempts"] == 0


async def test_gate_animates_loading_until_verdict_then_edits_to_result(env, monkeypatch):
    db, service, settings = env
    bot = FakeBot()
    gate = FakeGate()
    gate.delay = 0.08
    service.gate = gate
    monkeypatch.setattr(onboarding, "LOADING_INTERVAL", 0.01)

    user13 = _tg_user(13)
    await _start_and_accept(db, service, settings, user13)
    msg = await _answer(user13, "ow bn kottu thama")
    await handle_gate_answer(msg, bot, db, service)

    # The loading frame is the first new message; it is animated in place and then
    # replaced by the verdict, so the chat is not left with a stale "checking" bubble.
    assert msg.answers[0]["text"] == GATE_LOADING_FRAMES[0]
    edited_texts = [edit["text"] for edit in msg.edits]
    animated = [text for text in edited_texts if text in GATE_LOADING_FRAMES]
    assert len(animated) >= 2
    assert len(set(animated)) >= 2  # frames actually change
    assert edited_texts[-1] == VERIFIED_TEXT
    assert (13, "typing") in bot.actions
    assert (await db.get_user(13))["verified_at"] is not None
    # The verdict is the final edit: the animator is stopped and edits nothing more.
    edits_at_end = len(msg.edits)
    await asyncio.sleep(0.05)
    assert len(msg.edits) == edits_at_end


async def test_gate_expired_question_is_replaced_without_judging(env):
    db, service, settings = env
    bot = FakeBot()
    gate = FakeGate()
    service.gate = gate

    user20 = _tg_user(20)
    await _start_and_accept(db, service, settings, user20)
    first = await db.get_gate_challenge(20)
    stale_time = (datetime.now(UTC) - timedelta(minutes=30)).isoformat(timespec="seconds")
    await db.db.execute(
        "UPDATE gate_challenges SET created_at = ? WHERE user_id = ?", (stale_time, 20)
    )
    await db.db.commit()

    msg = await _answer(user20, "ow bn kottu thama")
    await handle_gate_answer(msg, bot, db, service)
    assert (await db.get_user(20))["verified_at"] is None
    assert gate.calls == []  # answer was not judged against a stale question
    assert msg.answers[-1]["text"].startswith(GATE_EXPIRED_TEXT)
    second = await db.get_gate_challenge(20)
    assert second["question"] != first["question"]
    assert second["question"] in msg.answers[-1]["text"]

    ok = await _answer(user20, "kottu thama machan", message_id=4)
    await handle_gate_answer(ok, bot, db, service)
    assert (await db.get_user(20))["verified_at"] is not None


async def test_gate_needs_rules_acceptance_text_answers_and_locks_out_spam(env):
    db, service, settings = env
    bot = FakeBot()
    gate = FakeGate(passed=False, reason="Try again machan")
    service.gate = gate

    # Someone who never ran /start is told to accept the rules first.
    stranger = _tg_user(30)
    msg = await _answer(stranger, "ow bn")
    await relay_message(msg, bot, db, service, settings)
    assert msg.answers[-1]["text"] == GATE_RULES_FIRST_TEXT
    assert gate.calls == []

    # A sticker / photo without text is not judged.
    user31 = _tg_user(31)
    await _start_and_accept(db, service, settings, user31)
    sticker = FakeMessage(user31, text="", message_id=3)
    await handle_gate_answer(sticker, bot, db, service)
    assert sticker.answers[-1]["text"] == GATE_TEXT_ONLY_TEXT
    assert gate.calls == []

    # An unknown slash command is not treated as an answer either.
    cmd = FakeMessage(user31, text="/whatever", message_id=4)
    await handle_gate_answer(cmd, bot, db, service)
    assert cmd.answers[-1]["text"] == VERIFY_FIRST_TEXT
    assert gate.calls == []

    # After MAX_GATE_ATTEMPTS failed answers the gate locks temporarily.
    for i in range(MAX_GATE_ATTEMPTS):
        await handle_gate_answer(
            FakeMessage(user31, text=f"wrong answer {i}", message_id=10 + i), bot, db, service
        )
    assert (await db.get_user(31))["verified_at"] is None
    assert len(gate.calls) == MAX_GATE_ATTEMPTS
    locked = await db.get_gate_challenge(31)
    assert locked["locked_until"] is not None
    until = datetime.fromisoformat(locked["locked_until"])
    assert until > datetime.now(UTC) + GATE_LOCK - timedelta(seconds=5)

    # While locked, answers are ignored and the AI is not called.
    locked_msg = FakeMessage(user31, text="kottu thama", message_id=50)
    await handle_gate_answer(locked_msg, bot, db, service)
    assert "Too many tries" in locked_msg.answers[-1]["text"]
    assert len(gate.calls) == MAX_GATE_ATTEMPTS

    # Once the lock expires the user gets a fresh question and can pass.
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat(timespec="seconds")
    await db.db.execute(
        "UPDATE gate_challenges SET locked_until = ? WHERE user_id = ?", (past, 31)
    )
    await db.db.commit()
    gate.passed = True
    fresh = FakeMessage(user31, text="kottu thama machan", message_id=51)
    await handle_gate_answer(fresh, bot, db, service)
    assert len(gate.calls) == MAX_GATE_ATTEMPTS  # not judged: fresh question issued instead
    assert "Quick Sri Lanka check" in fresh.answers[-1]["text"]

    passed = FakeMessage(user31, text="kottu thama machan", message_id=52)
    await handle_gate_answer(passed, bot, db, service)
    assert (await db.get_user(31))["verified_at"] is not None


async def test_start_after_rules_accepted_issues_fresh_question(env):
    db, service, settings = env
    user40 = _tg_user(40)
    await _start_and_accept(db, service, settings, user40)
    again = FakeMessage(user40, message_id=9)
    await cmd_start(again, SimpleNamespace(args=None), db, service, settings)
    assert "Quick Sri Lanka check" in again.answers[-1]["text"]


async def test_start_deep_links_show_rules_and_privacy_then_onboarding(env):
    db, service, settings = env
    user41 = _tg_user(41)

    rules_msg = FakeMessage(user41, message_id=11)
    await cmd_start(rules_msg, SimpleNamespace(args="rules"), db, service, settings)
    assert "Lanka Strangers — Chat Rules" in rules_msg.answers[0]["text"]
    # The normal onboarding welcome still follows the rules text.
    assert "Ayubowan" in rules_msg.answers[-1]["text"]

    privacy_msg = FakeMessage(user41, message_id=12)
    await cmd_start(privacy_msg, SimpleNamespace(args="privacy"), db, service, settings)
    assert "Privacy Policy" in privacy_msg.answers[0]["text"]
    assert "Ayubowan" in privacy_msg.answers[-1]["text"]


async def test_start_sends_a_plain_welcome_text_without_photos(env):
    db, service, settings = env
    user42 = _tg_user(42)

    start_msg = FakeMessage(user42, message_id=13)
    await cmd_start(start_msg, SimpleNamespace(args=None), db, service, settings)
    welcome = start_msg.answers[-1]
    assert "Ayubowan" in welcome["text"]
    assert welcome["reply_markup"] is not None

    # Verified users get the welcome-back text.
    await db.accept_rules(42)
    await db.mark_verified(42)
    await db.set_age(42, 21)
    await db.set_gender(42, "boy")
    again = FakeMessage(user42, message_id=14)
    await cmd_start(again, SimpleNamespace(args=None), db, service, settings)
    assert "Welcome back" in again.answers[-1]["text"]


async def test_privacy_command_shows_the_privacy_policy(env):
    user43 = _tg_user(43)
    msg = FakeMessage(user43, message_id=15)
    await onboarding.cmd_privacy(msg)
    assert "Privacy Policy" in msg.answers[-1]["text"]
    assert "never ask for your mobile number" in msg.answers[-1]["text"]


async def test_referral_link_rewards_inviter_with_premium_days_after_gate_pass(env):
    db, service, settings = env
    bot = FakeBot()
    service.gate = FakeGate()
    await make_user(db, 100, gender="boy", pref="any", username="inviter", first_name="Inviter")

    invitee = _tg_user(200, "invitee", "Invitee")
    start_msg, _agree_cb = await _start_and_accept(db, service, settings, invitee, payload="ref_100")
    assert "Ayubowan" in start_msg.answers[-1]["text"]
    assert (await db.get_user(200))["referred_by"] == 100

    answer_msg = await _answer(invitee, "ow bn kottu thama")
    await handle_gate_answer(answer_msg, bot, db, service)
    assert (await db.get_user(200))["verified_at"] is not None
    inviter = await db.get_user(100)
    assert service.premium_active(inviter)
    assert await db.count_referrals(100) == 1
    notice = next(
        m for m in bot.sent if m["chat_id"] == 100 and "New verified friend" in m["text"]
    )
    assert "+1 day of Premium" in notice["text"]
    assert "token" not in notice["text"].lower()


async def test_find_girl_filter_is_saved_and_applied_to_matching(env):
    db, service, settings = env
    bot = FakeBot()
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await make_user(db, 3, gender="boy", pref="any")
    await service.grant_premium(1, 30)

    await _start_search(
        FakeMessage(_tg_user(1), message_id=1), bot, db, service, settings, pref="girl"
    )
    assert (await db.get_user(1))["pref"] == "girl"

    # Another boy is not a valid partner for user 1's new "girls only" filter.
    await _start_search(FakeMessage(_tg_user(3), message_id=2), bot, db, service, settings)
    assert await db.get_active_chat(1) is None
    assert await db.is_queued(1) and await db.is_queued(3)

    # A girl joins and matches the longest-waiting compatible user (user 1).
    await _start_search(FakeMessage(_tg_user(2), message_id=3), bot, db, service, settings)
    assert (await db.get_active_chat(1))["partner_id"] == 2
    assert (await db.get_active_chat(3)) is None


async def test_next_during_chat_leaves_partner_and_matches_someone_else(env):
    db, service, settings = env
    bot = FakeBot()
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await make_user(db, 3, gender="girl", pref="any")

    await _start_search(FakeMessage(_tg_user(1), message_id=1), bot, db, service, settings)
    await _start_search(FakeMessage(_tg_user(2), message_id=2), bot, db, service, settings)
    assert await db.get_active_chat(1) is not None

    # User 1 presses Next while chatting with user 2.
    next_msg = FakeMessage(_tg_user(1), message_id=3)
    await _start_search(next_msg, bot, db, service, settings)
    assert await db.get_active_chat(2) is None
    assert await db.is_queued(1) is True
    assert any(m["chat_id"] == 2 and m["text"] == PARTNER_LEFT_TEXT for m in bot.sent)
    assert "Looking for a Sri Lankan stranger" in next_msg.answers[-1]["text"]

    # User 3 joins and is matched with the waiting user 1.
    await _start_search(FakeMessage(_tg_user(3), message_id=4), bot, db, service, settings)
    assert (await db.get_active_chat(1))["partner_id"] == 3
    assert (await db.get_active_chat(3))["partner_id"] == 1


async def test_premium_purchase_with_telegram_stars_is_idempotent(env):
    db, service, settings = env
    bot = FakeBot()
    await make_user(db, 1, gender="boy", pref="any")
    user1 = _tg_user(1, "buyer", "Buyer")

    premium_msg = FakeMessage(user1, message_id=1)
    await cmd_premium(premium_msg, db, service, settings)
    premium_copy = premium_msg.answers[-1]["text"]
    assert "Gender-wise search is a Premium feature" in premium_copy
    assert "❌ Not active" in premium_copy
    assert "100 Telegram Stars" in premium_copy
    assert premium_msg.answers[-1]["reply_markup"] is not None

    buy_cb = FakeCallback(user1, "premium:buy", message=FakeMessage(user1, message_id=2), bot=bot)
    await premium_buy(buy_cb, db, service, settings)
    assert len(bot.invoices) == 1
    invoice = bot.invoices[0]
    assert invoice["currency"] == "XTR"
    assert invoice["prices"][0].amount == 100
    assert invoice["payload"].startswith("premium:1:")

    payload = invoice["payload"]
    good = FakePreCheckout(payload, 1)
    await pre_checkout(good, settings)
    assert good.result == (True, None)

    # Legacy token-pack invoices are no longer accepted.
    legacy = FakePreCheckout("tokens:1:123", 1)
    await pre_checkout(legacy, settings)
    assert legacy.result[0] is False

    wrong_user = FakePreCheckout(payload, 2)
    await pre_checkout(wrong_user, settings)
    assert wrong_user.result[0] is False

    wrong_amount = FakePreCheckout(payload, 1, total=1)
    await pre_checkout(wrong_amount, settings)
    assert wrong_amount.result[0] is False

    payment_msg = FakeMessage(user1, message_id=3)
    payment_msg.successful_payment = SimpleNamespace(
        invoice_payload=payload,
        currency="XTR",
        total_amount=100,
        telegram_payment_charge_id="charge-abc",
    )
    await on_successful_payment(payment_msg, db, service, settings)
    assert service.premium_active(await db.get_user(1))
    assert "Premium activated" in payment_msg.answers[-1]["text"]
    first_until = (await db.get_user(1))["premium_until"]

    # Replaying the same successful_payment update must not grant extra time.
    await on_successful_payment(payment_msg, db, service, settings)
    assert len(payment_msg.answers) == 1
    assert (await db.get_user(1))["premium_until"] == first_until

    # /premium now reports active status and hides the buy button.
    premium_again = FakeMessage(user1, message_id=4)
    await cmd_premium(premium_again, db, service, settings)
    again_text = premium_again.answers[-1]["text"]
    assert "Active until" in again_text
    assert "❌ Not active" not in again_text
    assert premium_again.answers[-1]["reply_markup"] is None


async def test_admin_commands_ban_unban_and_grant_premium(env):
    db, service, settings = env
    bot = FakeBot()
    admin_settings = replace(settings, admin_ids=frozenset({999}))
    admin = _tg_user(999, "admin", "Admin")
    user1 = _tg_user(1)
    user2 = _tg_user(2)

    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await _start_search(FakeMessage(user1, message_id=1), bot, db, service, settings)
    await _start_search(FakeMessage(user2, message_id=2), bot, db, service, settings)
    session_id = (await db.get_active_chat(1))["session_id"]
    report_id = await service.report_user(1, 2, session_id, "Spam or scam")

    # Non-admins are refused.
    denied = FakeMessage(user1, message_id=3)
    await cmd_admin(denied, db, admin_settings)
    assert "admins only" in denied.answers[-1]["text"]

    dashboard = FakeMessage(admin, message_id=4)
    await cmd_admin(dashboard, db, admin_settings)
    assert "Admin dashboard" in dashboard.answers[-1]["text"]

    reports_msg = FakeMessage(admin, message_id=41)
    await cmd_reports(reports_msg, SimpleNamespace(args=None), db, admin_settings)
    assert "Open reports" in reports_msg.answers[-1]["text"]
    assert "Spam or scam" in reports_msg.answers[-1]["text"]

    resolve_msg = FakeMessage(admin, message_id=42)
    await cmd_resolve(resolve_msg, SimpleNamespace(args=str(report_id)), db, admin_settings)
    assert "resolved" in resolve_msg.answers[-1]["text"]
    assert await db.count_open_reports() == 0

    ban_msg = FakeMessage(admin, message_id=5)
    await cmd_ban(
        ban_msg, bot, SimpleNamespace(args="2 Harassment in chat"), db, service, admin_settings
    )
    assert (await db.get_user(2))["banned_at"] is not None
    assert (await db.get_user(2))["ban_reason"] == "Harassment in chat"
    assert await db.get_active_chat(1) is None
    assert any(m["chat_id"] == 2 and "banned" in m["text"] for m in bot.sent)
    assert any(m["chat_id"] == 1 and m["text"] == PARTNER_LEFT_TEXT for m in bot.sent)

    unban_msg = FakeMessage(admin, message_id=6)
    await cmd_unban(unban_msg, SimpleNamespace(args="2"), service, admin_settings)
    assert (await db.get_user(2))["banned_at"] is None

    grant_msg = FakeMessage(admin, message_id=7)
    await cmd_grant_premium(
        grant_msg, bot, SimpleNamespace(args="1 10"), db, service, admin_settings
    )
    assert service.premium_active(await db.get_user(1))
    assert any(m["chat_id"] == 1 and "Premium activated" in m["text"] for m in bot.sent)

    revoke_msg = FakeMessage(admin, message_id=8)
    await cmd_revoke_premium(revoke_msg, SimpleNamespace(args="1"), service, admin_settings)
    assert not service.premium_active(await db.get_user(1))


async def test_stats_command_is_admin_only_and_reports_users_and_online(env):
    db, _service, settings = env
    admin_settings = replace(settings, admin_ids=frozenset({999}))
    admin = _tg_user(999, "admin", "Admin")
    user1 = _tg_user(1)

    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any", verified=False)
    # User 2 was last active an hour ago, so only user 1 is online now.
    await db.touch_user(
        2, (datetime.now(UTC) - timedelta(hours=1)).isoformat(timespec="seconds")
    )

    # Non-admins are refused.
    denied = FakeMessage(user1, text="/stats", message_id=1)
    await cmd_stats(denied, db, admin_settings)
    assert "admins only" in denied.answers[-1]["text"]

    reply = FakeMessage(admin, text="/stats", message_id=2)
    await cmd_stats(reply, db, admin_settings)
    text = reply.answers[-1]["text"]
    assert "Bot stats" in text
    assert "Total users: <b>2</b>" in text
    assert "Verified users: <b>1</b>" in text
    assert "Online now: <b>1</b>" in text
    assert "active in the last 5 min" in text

    # The dashboard also shows the online counter.
    dashboard = FakeMessage(admin, message_id=3)
    await cmd_admin(dashboard, db, admin_settings)
    assert "Online now: <b>1</b>" in dashboard.answers[-1]["text"]
    assert "/stats" in dashboard.answers[-1]["text"]


async def test_resetbot_requires_admin_confirmation_and_resets_everyone(env):
    db, service, settings = env
    bot = FakeBot()
    admin_settings = replace(settings, admin_ids=frozenset({999}))
    admin = _tg_user(999, "admin", "Admin")
    user1 = _tg_user(1)
    user2 = _tg_user(2)

    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await _start_search(FakeMessage(user1, message_id=1), bot, db, service, settings)
    await _start_search(FakeMessage(user2, message_id=2), bot, db, service, settings)
    assert await db.get_active_chat(1) is not None

    # Non-admins cannot trigger the reset.
    denied = FakeMessage(user1, text="/resetbot", message_id=3)
    await cmd_resetbot(denied, db, admin_settings)
    assert "admins only" in denied.answers[-1]["text"]
    assert (await db.get_user(1))["verified_at"] is not None

    # The admin gets a warning with confirm / cancel buttons.
    warning = FakeMessage(admin, text="/resetbot", message_id=4)
    await cmd_resetbot(warning, db, admin_settings)
    warning_text = warning.answers[-1]["text"]
    assert "Reset everyone's verification" in warning_text
    assert "<b>2</b> user(s)" in warning_text
    keyboard = warning.answers[-1]["reply_markup"]
    assert keyboard.inline_keyboard[0][0].callback_data == "resetbot:confirm"
    assert keyboard.inline_keyboard[1][0].callback_data == "resetbot:cancel"

    # A non-admin pressing the confirm button is refused.
    fake_cb = FakeCallback(
        user1, "resetbot:confirm", message=FakeMessage(admin, message_id=5), bot=bot
    )
    await on_resetbot_confirm(fake_cb, service, admin_settings)
    assert fake_cb.answers[-1]["show_alert"] is True
    assert (await db.get_user(1))["verified_at"] is not None

    # Cancel leaves everything untouched.
    cancel_cb = FakeCallback(
        admin, "resetbot:cancel", message=FakeMessage(admin, message_id=6), bot=bot
    )
    await on_resetbot_cancel(cancel_cb, admin_settings)
    assert "cancelled" in cancel_cb.message.edits[-1]["text"].lower()
    assert (await db.get_user(1))["verified_at"] is not None

    # Confirming resets verification, ends chats and clears the queue.
    confirm_cb = FakeCallback(
        admin, "resetbot:confirm", message=FakeMessage(admin, message_id=7), bot=bot
    )
    await on_resetbot_confirm(confirm_cb, service, admin_settings)
    done_text = confirm_cb.message.edits[-1]["text"]
    assert "Reset complete" in done_text
    assert "Users who must verify again: <b>2</b>" in done_text
    assert "Active chats ended: <b>1</b>" in done_text
    assert (await db.get_user(1))["verified_at"] is None
    assert (await db.get_user(2))["verified_at"] is None
    assert (await db.get_user(1))["rules_accepted_at"] is None
    assert await db.get_active_chat(1) is None
    assert await db.queue_count() == 0
    # Profile data survives the reset.
    assert (await db.get_user(1))["gender"] == "boy"
    assert (await db.get_user(1))["pref"] == "any"

    # The reset user must accept the rules and pass the gate again.
    service.gate = FakeGate()
    start_msg = FakeMessage(user1, text="/start", message_id=8)
    await cmd_start(start_msg, SimpleNamespace(args=None), db, service, settings)
    assert "Ayubowan" in start_msg.answers[-1]["text"]
    assert (await db.get_user(1))["verified_at"] is None

    agree_cb = FakeCallback(
        user1, "agree_rules", message=FakeMessage(user1, message_id=9), bot=bot
    )
    await on_agree_rules(agree_cb, db, service, settings)
    assert "Quick Sri Lanka check" in agree_cb.message.edits[-1]["text"]

    answer_msg = await _answer(user1, "ow bn kottu thama", message_id=10)
    await relay_message(answer_msg, bot, db, service, settings)
    assert (await db.get_user(1))["verified_at"] is not None
    assert answer_msg.edits[-1]["text"] == VERIFIED_TEXT
    # Gender was already saved, so the returning user goes straight to the main menu.
    assert "Welcome back" in answer_msg.answers[1]["text"]
    assert answer_msg.answers[1]["reply_markup"] is not None


async def test_find_girl_and_find_boy_show_premium_screen_without_premium(env):
    db, service, settings = env
    bot = FakeBot()
    user50 = _tg_user(50, "kasun", "Kasun")
    user51 = _tg_user(51, "nimali", "Nimali")
    await make_user(db, 50, gender="boy", pref="any")
    await make_user(db, 51, gender="girl", pref="any")

    # Random search is free within the daily limit.
    next_msg = FakeMessage(user50, text="🎲 Next", message_id=1)
    await _start_search(next_msg, bot, db, service, settings)
    assert next_msg.answers[-1]["text"] == SEARCHING_TEXT
    assert await db.is_queued(50) is True

    # Find Girl without Premium shows the Premium screen: filter and queue untouched.
    girl_msg = FakeMessage(user50, text="👧 Find Girl", message_id=2)
    await _start_search(girl_msg, bot, db, service, settings, pref="girl")
    out = girl_msg.answers[-1]
    assert out["text"] == premium_required_text(await db.get_user(50))
    assert "Gender-wise search is a Premium feature" in out["text"]
    assert "❌ Not active" in out["text"]
    assert (await db.get_user(50))["pref"] == "any"
    assert await db.is_queued(50) is True
    callbacks = [
        button.callback_data for row in out["reply_markup"].inline_keyboard for button in row
    ]
    assert callbacks == ["premium:buy", "search:any"]

    # Find Boy is gated the same way.
    boy_msg = FakeMessage(user50, text="👦 Find Boy", message_id=3)
    await _start_search(boy_msg, bot, db, service, settings, pref="boy")
    assert boy_msg.answers[-1]["text"] == premium_required_text(await db.get_user(50))
    assert (await db.get_user(50))["pref"] == "any"

    # Premium unlocks Find Girl; the filtered match no longer charges anything.
    await service.grant_premium(50, 30)
    girl_msg_2 = FakeMessage(user50, text="👧 Find Girl", message_id=4)
    await _start_search(girl_msg_2, bot, db, service, settings, pref="girl")
    assert (await db.get_user(50))["pref"] == "girl"
    assert girl_msg_2.answers[-1]["text"] == ALREADY_SEARCHING_TEXT

    next_51 = FakeMessage(user51, text="🎲 Next", message_id=5)
    await _start_search(next_51, bot, db, service, settings)
    assert (await db.get_active_chat(50))["partner_id"] == 51


async def test_premium_offer_does_not_end_current_chat_or_change_filter(env):
    db, service, settings = env
    bot = FakeBot()
    await make_user(db, 53, gender="boy", pref="any")
    await make_user(db, 54, gender="girl", pref="any")
    await _start_search(FakeMessage(_tg_user(53), message_id=1), bot, db, service, settings)
    await _start_search(FakeMessage(_tg_user(54), message_id=2), bot, db, service, settings)
    assert (await db.get_active_chat(53))["partner_id"] == 54

    girl_msg = FakeMessage(_tg_user(53), text="👧 Find Girl", message_id=3)
    await _start_search(girl_msg, bot, db, service, settings, pref="girl")
    assert girl_msg.answers[-1]["text"] == premium_required_text(await db.get_user(53))
    assert (await db.get_user(53))["pref"] == "any"
    # The current chat is untouched and the partner was not notified.
    assert (await db.get_active_chat(53))["partner_id"] == 54
    assert (await db.get_active_chat(54))["partner_id"] == 53
    assert not any(m["text"] == PARTNER_LEFT_TEXT for m in bot.sent)


async def test_next_with_expired_premium_filter_offers_premium_and_free_fallback(env):
    db, service, settings = env
    bot = FakeBot()
    user52 = _tg_user(52, "kasun", "Kasun")
    # Saved gender filter left over from an expired Premium subscription.
    await make_user(db, 52, gender="boy", pref="girl")
    assert (await db.get_user(52))["premium_until"] is None

    next_msg = FakeMessage(user52, text="🎲 Next", message_id=1)
    await _start_search(next_msg, bot, db, service, settings)
    assert next_msg.answers[-1]["text"] == premium_required_text(await db.get_user(52))
    assert await db.is_queued(52) is False

    # The fallback button switches the filter back to Anyone and searches for free.
    cb_msg = FakeMessage(user52, message_id=2)
    cb = FakeCallback(user52, "search:any", message=cb_msg, bot=bot)
    await on_search_any(cb, bot, db, service, settings)
    assert (await db.get_user(52))["pref"] == "any"
    assert await db.is_queued(52) is True
    assert cb_msg.answers[-1]["text"] == SEARCHING_TEXT
    assert cb.answers[-1]["text"] is None


async def test_profile_gender_filter_requires_premium(env):
    db, service, _settings = env
    user55 = _tg_user(55, "kasun", "Kasun")
    await make_user(db, 55, gender="boy", pref="any")

    denied = FakeCallback(user55, "profile:pref:girl", message=FakeMessage(user55, message_id=1))
    await profile_set_pref(denied, db, service)
    assert denied.answers[-1]["show_alert"] is True
    assert "Premium" in denied.answers[-1]["text"]
    assert (await db.get_user(55))["pref"] == "any"

    # Anyone stays free for everyone.
    anyone = FakeCallback(user55, "profile:pref:any", message=FakeMessage(user55, message_id=2))
    await profile_set_pref(anyone, db, service)
    assert anyone.answers[-1]["show_alert"] is False

    await service.grant_premium(55, 30)
    allowed = FakeCallback(user55, "profile:pref:girl", message=FakeMessage(user55, message_id=3))
    await profile_set_pref(allowed, db, service)
    assert (await db.get_user(55))["pref"] == "girl"


async def test_profile_card_shows_age_gender_and_premium_buttons(env):
    db, service, settings = env
    bot = FakeBot()
    user60 = _tg_user(60, "kasun", "Kasun")
    await make_user(db, 60, gender="boy", pref="any", age=25)

    profile_msg = FakeMessage(user60, text="/profile", message_id=1)
    await cmd_profile(profile_msg, db, service)
    text = profile_msg.answers[-1]["text"]
    assert text == (
        "👤 <b>Your profile</b>\n\n"
        "Age: <b>25</b>\n"
        "Gender: 👦 Boy\n"
        "Searches left today: <b>50</b>/50\n"
        "Status: ❌ Not active"
    )
    assert "Country" not in text
    assert "token" not in text.lower()
    keyboard = profile_msg.answers[-1]["reply_markup"]
    labels = [[button.text for button in row] for row in keyboard.inline_keyboard]
    assert labels == [["📅 Age", "🧑 Gender"], ["💎 Premium"]]
    callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
    assert callbacks == ["profile:edit_age", "profile:edit_gender", "profile:premium"]

    # Premium button opens the Premium screen with a Buy button and a Back button.
    premium_panel = FakeMessage(user60, message_id=2)
    premium_cb = FakeCallback(user60, "profile:premium", message=premium_panel, bot=bot)
    await profile_premium(premium_cb, db, service, settings)
    assert "⭐ <b>Premium</b>" in premium_panel.edits[-1]["text"]
    assert "100 Telegram Stars" in premium_panel.edits[-1]["text"]
    premium_callbacks = [
        button.callback_data
        for row in premium_panel.edits[-1]["reply_markup"].inline_keyboard
        for button in row
    ]
    assert premium_callbacks == ["premium:buy", "profile:view"]

    # Age button asks for a new age; the next numeric message updates the profile.
    age_panel = FakeMessage(user60, message_id=3)
    age_cb = FakeCallback(user60, "profile:edit_age", message=age_panel, bot=bot)
    await profile_edit_age(age_cb, db)
    assert "Change your age" in age_panel.edits[-1]["text"]
    assert (await db.get_user(60))["age_pending"] == 1
    reply = FakeMessage(user60, text="31", message_id=4)
    await handle_age_answer(reply, db, service)
    assert (await db.get_user(60))["age"] == 31
    assert (await db.get_user(60))["gender"] == "boy"
    assert reply.answers[0]["text"] == "✅ Age saved: <b>31</b>"
    refreshed = reply.answers[-1]
    assert "Age: <b>31</b>" in refreshed["text"]
    assert refreshed["reply_markup"] is not None

    # With Premium active the profile shows the status and the Premium screen offers
    # the filter button instead of the Buy button.
    await service.grant_premium(60, 30)
    active_msg = FakeMessage(user60, text="/profile", message_id=5)
    await cmd_profile(active_msg, db, service)
    active_text = active_msg.answers[-1]["text"]
    assert "Status: ✅ Active until" in active_text
    assert "Searches left today: <b>Unlimited</b> ⭐" in active_text
    active_panel = FakeMessage(user60, message_id=6)
    active_cb = FakeCallback(user60, "profile:premium", message=active_panel, bot=bot)
    await profile_premium(active_cb, db, service, settings)
    active_callbacks = [
        button.callback_data
        for row in active_panel.edits[-1]["reply_markup"].inline_keyboard
        for button in row
    ]
    assert active_callbacks == ["profile:edit_pref", "profile:view"]


async def test_search_without_age_prompts_for_age_first(env):
    db, service, settings = env
    bot = FakeBot()
    user61 = _tg_user(61, "kasun", "Kasun")
    await make_user(db, 61, gender="boy", pref="any", age=None)

    msg = FakeMessage(user61, text="🎲 Next", message_id=1)
    await _start_search(msg, bot, db, service, settings)
    assert msg.answers[-1]["text"] == AGE_PROMPT_TEXT
    assert await db.is_queued(61) is False
    assert (await db.get_user(61))["age_pending"] == 1

    # After sending the age the user can search normally.
    age_msg = FakeMessage(user61, text="27", message_id=2)
    await handle_age_answer(age_msg, db, service)
    again = FakeMessage(user61, text="🎲 Next", message_id=3)
    await _start_search(again, bot, db, service, settings)
    assert again.answers[-1]["text"] == SEARCHING_TEXT
    assert await db.is_queued(61) is True


async def test_daily_limit_blocks_search_and_reactions_change_searches(env):
    db, _service, settings = env
    limited_settings = replace(settings, daily_search_limit=2)
    service = ChatService(db, limited_settings)
    bot = FakeBot()
    user90 = _tg_user(90, "kasun", "Kasun")
    user91 = _tg_user(91, "nimali", "Nimali")
    await make_user(db, 90, gender="boy", pref="any")
    await make_user(db, 91, gender="girl", pref="any")

    first = FakeMessage(user90, text="🎲 Next", message_id=1)
    await _start_search(first, bot, db, service, limited_settings)
    assert first.answers[-1]["text"] == SEARCHING_TEXT
    assert (await service.search_quota(90))["searches_left"] == 1

    await _start_search(
        FakeMessage(user91, text="🎲 Next", message_id=2), bot, db, service, limited_settings
    )
    session_a = (await db.get_active_chat(90))["session_id"]
    await service.end_chat(90, reason="left")

    # Like earns +2 searches: 1 -> 3.
    like_msg = FakeMessage(user90, message_id=3)
    await on_feedback_button(
        FakeCallback(user90, f"fb:like:{session_a}", message=like_msg, bot=bot), db, service
    )
    like_text = like_msg.edits[-1]["text"]
    assert "👍 <b>Thanks for the feedback!</b>" in like_text
    assert "🎲 <b>+2 searches</b> earned — <b>3</b> left today." in like_text
    assert (await service.search_quota(90))["searches_left"] == 3

    # Second chat: user 90 spends one (2 left), user 91 spends the last one.
    await _start_search(
        FakeMessage(user90, text="🎲 Next", message_id=4), bot, db, service, limited_settings
    )
    await _start_search(
        FakeMessage(user91, text="🎲 Next", message_id=5), bot, db, service, limited_settings
    )
    session_b = (await db.get_active_chat(90))["session_id"]
    await service.end_chat(90, reason="left")

    # Dislike costs 2 searches: 2 -> 0.
    dislike_msg = FakeMessage(user90, message_id=6)
    await on_feedback_button(
        FakeCallback(user90, f"fb:dislike:{session_b}", message=dislike_msg, bot=bot), db, service
    )
    dislike_text = dislike_msg.edits[-1]["text"]
    assert "👎 <b>Thanks for the feedback!</b>" in dislike_text
    assert "🎲 <b>-2 searches</b> — <b>0</b> left today." in dislike_text
    assert (await service.search_quota(90))["searches_left"] == 0

    # With 0 searches left, Next shows the daily limit message with a Premium button.
    blocked = FakeMessage(user90, text="🎲 Next", message_id=7)
    await _start_search(blocked, bot, db, service, limited_settings)
    assert blocked.answers[-1]["text"] == search_limit_reached_text(2)
    callbacks = [
        button.callback_data
        for row in blocked.answers[-1]["reply_markup"].inline_keyboard
        for button in row
    ]
    assert callbacks == ["premium:buy"]
    assert await db.is_queued(90) is False

    profile_msg = FakeMessage(user90, text="/profile", message_id=8)
    await cmd_profile(profile_msg, db, service)
    assert "Searches left today: <b>0</b>/2" in profile_msg.answers[-1]["text"]


async def test_media_settings_command_and_toggles(env):
    db, _service, _settings = env
    bot = FakeBot()
    user70 = _tg_user(70, "kasun", "Kasun")
    await make_user(db, 70, gender="boy", pref="any")

    # Unverified users cannot open media settings.
    unverified = _tg_user(71)
    gate_msg = FakeMessage(unverified, text="/media", message_id=1)
    await cmd_media(gate_msg, db)
    assert gate_msg.answers[-1]["text"] == VERIFY_FIRST_TEXT

    cmd_msg = FakeMessage(user70, text="/media", message_id=2)
    await cmd_media(cmd_msg, db)
    assert cmd_msg.answers[-1]["text"] == media_settings_text()
    markup = cmd_msg.answers[-1]["reply_markup"]
    assert [button.text for button in markup.inline_keyboard[0]] == ["✅ Stickers", "✅ GIFs"]
    assert [button.text for button in markup.inline_keyboard[-1]] == [
        "✅ Enable all",
        "❌ Disable all",
    ]

    # Toggling Photos turns it off and updates the panel in place.
    panel = FakeMessage(user70, message_id=3)
    cb = FakeCallback(user70, "media:toggle:photos", message=panel, bot=bot)
    await on_media_button(cb, db)
    assert cb.answers[-1]["text"] == "Photos disabled."
    assert (await db.get_media_settings(70))["photos"] is False
    assert panel.edits[-1]["text"] == media_settings_text()
    photo_button = next(
        button
        for row in panel.edits[-1]["reply_markup"].inline_keyboard
        for button in row
        if button.callback_data == "media:toggle:photos"
    )
    assert photo_button.text == "❌ Photos"

    # Toggling again turns it back on.
    again = FakeCallback(user70, "media:toggle:photos", message=panel, bot=bot)
    await on_media_button(again, db)
    assert again.answers[-1]["text"] == "Photos enabled."
    assert (await db.get_media_settings(70))["photos"] is True

    # Disable all / Enable all.
    off_cb = FakeCallback(user70, "media:all:off", message=panel, bot=bot)
    await on_media_button(off_cb, db)
    assert off_cb.answers[-1]["text"] == "All media disabled."
    assert all(v is False for v in (await db.get_media_settings(70)).values())
    all_buttons = [
        button.text for row in panel.edits[-1]["reply_markup"].inline_keyboard for button in row
    ]
    assert all_buttons[0] == "❌ Stickers"
    assert all_buttons[-2:] == ["✅ Enable all", "❌ Disable all"]

    on_cb = FakeCallback(user70, "media:all:on", message=panel, bot=bot)
    await on_media_button(on_cb, db)
    assert on_cb.answers[-1]["text"] == "All media enabled."
    assert all(v is True for v in (await db.get_media_settings(70)).values())

    # Unknown action is rejected without changing settings.
    bad = FakeCallback(user70, "media:toggle:unknown", message=panel, bot=bot)
    await on_media_button(bad, db)
    assert bad.answers[-1]["show_alert"] is True

    # Unverified callback is refused too.
    bad_user = FakeCallback(
        unverified, "media:all:on", message=FakeMessage(unverified, message_id=4), bot=bot
    )
    await on_media_button(bad_user, db)
    assert bad_user.answers[-1]["show_alert"] is True


async def test_disabled_media_types_are_not_delivered_to_partner(env):
    db, service, settings = env
    bot = FakeBot()
    user80 = _tg_user(80, "kasun", "Kasun")
    user81 = _tg_user(81, "nimali", "Nimali")
    await make_user(db, 80, gender="boy", pref="any")
    await make_user(db, 81, gender="girl", pref="any")
    await _start_search(FakeMessage(user80, text="🎲 Next", message_id=1), bot, db, service, settings)
    await _start_search(FakeMessage(user81, text="🎲 Next", message_id=2), bot, db, service, settings)
    assert (await db.get_active_chat(80))["partner_id"] == 81

    # Recipient (user 81) disables Photos and Voice.
    await db.set_media_setting(81, "photos", False)
    await db.set_media_setting(81, "voice", False)

    copied = len(bot.copied)
    photo = FakeMessage(user80, message_id=10)
    photo.photo = [SimpleNamespace(file_id="photo-1")]
    await relay_message(photo, bot, db, service, settings)
    assert len(bot.copied) == copied  # not relayed
    assert photo.answers[-1]["text"] == media_blocked_text("Photos")
    assert (await db.get_active_chat(80)) is not None  # chat stays open

    # Enabled media types are still delivered.
    video = FakeMessage(user80, message_id=11)
    video.video = SimpleNamespace(file_id="video-1")
    await relay_message(video, bot, db, service, settings)
    assert len(bot.copied) == copied + 1
    assert bot.copied[-1][:3] == (81, 80, 11)
    assert video.answers == []
    copied += 1

    # Plain text is never filtered.
    text = FakeMessage(user80, text="hello", message_id=12)
    await relay_message(text, bot, db, service, settings)
    assert len(bot.copied) == copied + 1
    assert bot.copied[-1][:3] == (81, 80, 12)
    copied += 1

    # The sender's own settings do not stop them sending to their partner.
    await db.set_media_setting(80, "audio", False)
    audio = FakeMessage(user80, message_id=13)
    audio.audio = SimpleNamespace(file_id="audio-1")
    await relay_message(audio, bot, db, service, settings)
    assert len(bot.copied) == copied + 1
    assert bot.copied[-1][:3] == (81, 80, 13)
    copied += 1

    # Disable all on the recipient: every media category is blocked, text still passes.
    await db.set_all_media(81, False)
    samples = {
        "Stickers": ("sticker", SimpleNamespace(file_id="s-1")),
        "GIFs": ("animation", SimpleNamespace(file_id="g-1")),
        "Videos": ("video", SimpleNamespace(file_id="v-1")),
        "Voice": ("voice", SimpleNamespace(file_id="vo-1")),
        "Round Videos": ("video_note", SimpleNamespace(file_id="vn-1")),
        "Files": ("document", SimpleNamespace(file_id="d-1")),
    }
    for offset, (label, (attr, value)) in enumerate(samples.items()):
        blocked = FakeMessage(user80, message_id=20 + offset)
        setattr(blocked, attr, value)
        await relay_message(blocked, bot, db, service, settings)
        assert len(bot.copied) == copied
        assert blocked.answers[-1]["text"] == media_blocked_text(label)

    text_after = FakeMessage(user80, text="still works", message_id=30)
    await relay_message(text_after, bot, db, service, settings)
    assert len(bot.copied) == copied + 1

    # Re-enabling Photos lets photos through again.
    await db.set_media_setting(81, "photos", True)
    photo_again = FakeMessage(user80, message_id=31)
    photo_again.photo = [SimpleNamespace(file_id="photo-2")]
    await relay_message(photo_again, bot, db, service, settings)
    assert len(bot.copied) == copied + 2
    assert bot.copied[-1][:3] == (81, 80, 31)
