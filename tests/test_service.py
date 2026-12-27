from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from bot.service import ChatService
from tests.conftest import make_user


async def test_premium_users_can_filter_gender_and_match(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="girl")
    await make_user(db, 2, gender="girl", pref="boy")
    await service.grant_premium(1, 30)
    await service.grant_premium(2, 30)

    first = await service.start_search(1)
    assert first["status"] == "searching"
    assert first["already_searching"] is False
    assert await db.queue_count() == 1
    assert await db.get_active_chat(1) is None

    second = await service.start_search(2)
    assert second["status"] == "matched"
    session = second["session"]
    assert {session["user_a"], session["user_b"]} == {1, 2}
    assert session["ended_at"] is None
    assert second["partner"]["user_id"] == 1

    active_1 = await db.get_active_chat(1)
    active_2 = await db.get_active_chat(2)
    assert active_1["partner_id"] == 2
    assert active_2["partner_id"] == 1
    assert active_1["session_id"] == active_2["session_id"] == session["id"]
    assert await db.queue_count() == 0


async def test_random_searches_work_for_everyone_within_daily_limit(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")

    assert (await service.start_search(1))["status"] == "searching"
    result = await service.start_search(2)
    assert result["status"] == "matched"

    # Repeat: random matching keeps working for free within the daily quota.
    await service.end_chat(1, reason="left")
    assert (await service.start_search(1))["status"] == "searching"
    again = await service.start_search(2)
    assert again["status"] == "matched"


async def test_non_premium_filtered_search_requires_premium(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="boy")

    # A gender filter without Premium is refused and never queued.
    assert (await service.start_search(2))["status"] == "premium_required"
    assert await db.is_queued(2) is False
    assert (await service.start_search(1))["status"] == "searching"

    # Premium unlocks the gender filter.
    await service.grant_premium(2, 30)
    assert (await service.start_search(2))["status"] == "matched"
    assert (await db.get_active_chat(2))["partner_id"] == 1

    # Once Premium expires, the saved filter is refused again.
    await service.end_chat(2, reason="left")
    await service.revoke_premium(2)
    assert (await service.start_search(2))["status"] == "premium_required"
    assert await db.is_queued(2) is False


async def test_stale_filtered_waiter_whose_premium_expired_is_removed_from_queue(env):
    db, service, _ = env
    await make_user(db, 1, gender="girl", pref="boy")
    await service.grant_premium(1, 30)
    assert (await service.start_search(1))["status"] == "searching"
    await service.revoke_premium(1)

    await make_user(db, 2, gender="boy", pref="any")
    result = await service.start_search(2)
    assert result["status"] == "searching"
    assert await db.is_queued(1) is False
    assert await db.is_queued(2) is True

    # A random (unfiltered) waiter is kept and can still match.
    await make_user(db, 3, gender="girl", pref="any")
    assert (await service.start_search(3))["status"] == "matched"


async def test_gender_filters_must_be_mutually_compatible(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="girl")
    await make_user(db, 2, gender="boy", pref="girl")
    await make_user(db, 3, gender="girl", pref="girl")
    for uid in (1, 2, 3):
        await service.grant_premium(uid, 30)

    assert (await service.start_search(1))["status"] == "searching"
    assert (await service.start_search(2))["status"] == "searching"
    assert await db.queue_count() == 2

    # A girl looking for a girl is not compatible with a boy looking for a girl.
    assert (await service.start_search(3))["status"] == "searching"
    assert await db.queue_count() == 3

    # A girl open to anyone matches the longest-waiting compatible boy (user 1).
    await make_user(db, 4, gender="girl", pref="any")
    result = await service.start_search(4)
    assert result["status"] == "matched"
    assert result["partner"]["user_id"] == 1
    assert await db.is_queued(1) is False
    assert await db.is_queued(2) is True
    assert await db.is_queued(3) is True


async def test_any_preference_matches_other_gender_but_specific_filter_does_not(env):
    db, service, _ = env
    await make_user(db, 1, gender="other", pref="any")
    await make_user(db, 2, gender="boy", pref="any")
    assert (await service.start_search(1))["status"] == "searching"
    assert (await service.start_search(2))["status"] == "matched"

    # A boy specifically looking for a boy (Premium) should not match an "other" user.
    await make_user(db, 3, gender="other", pref="any")
    await make_user(db, 4, gender="boy", pref="boy")
    await service.grant_premium(4, 30)
    assert (await service.start_search(3))["status"] == "searching"
    assert (await service.start_search(4))["status"] == "searching"


async def test_blocked_users_are_not_matched_until_unblocked(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")

    target = await service.block_user(1, 2)
    assert target["user_id"] == 2
    assert await db.is_blocked_either(1, 2)
    assert await db.is_blocked_either(2, 1)

    assert (await service.start_search(1))["status"] == "searching"
    assert (await service.start_search(2))["status"] == "searching"
    assert await db.get_active_chat(1) is None

    assert await db.unblock_user(1, 2) is True
    assert await db.unblock_user(1, 2) is False
    result = await service.start_search(2)
    assert result["status"] == "matched"
    assert result["partner"]["user_id"] == 1


async def test_feedback_records_rating_once_and_only_after_chat_ends(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await service.start_search(1)
    matched = await service.start_search(2)
    session_id = matched["session"]["id"]

    # Cannot rate while the chat is active.
    assert (await service.rate_partner(session_id, 1, "like"))["status"] == "active"

    ended = await service.end_chat(1, reason="left")
    assert ended["partner_id"] == 2
    assert await db.get_active_chat(1) is None
    assert await db.get_active_chat(2) is None
    assert (await db.get_session(session_id))["ended_at"] is not None

    liked = await service.rate_partner(session_id, 1, "like")
    assert liked == {
        "status": "ok",
        "partner_id": 2,
        "rating": "like",
        "searches_left": 51,
        "searches_delta": 2,
        "unlimited": False,
    }
    assert await db.get_feedback(session_id, 1) is not None
    assert (await service.rate_partner(session_id, 1, "like"))["status"] == "duplicate"

    # Non-participants cannot rate; invalid ratings are rejected.
    assert (await service.rate_partner(session_id, 999, "like"))["status"] == "forbidden"
    assert (await service.rate_partner(session_id, 2, "love"))["status"] == "invalid"

    disliked = await service.rate_partner(session_id, 2, "dislike")
    assert disliked == {
        "status": "ok",
        "partner_id": 1,
        "rating": "dislike",
        "searches_left": 47,
        "searches_delta": -2,
        "unlimited": False,
    }
    # Rating never changes Premium.
    assert not service.premium_active(await db.get_user(1))
    assert not service.premium_active(await db.get_user(2))


async def test_abort_match_ends_session_and_clears_active_chats(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="girl")
    await make_user(db, 2, gender="girl", pref="any")
    await service.grant_premium(1, 30)
    await service.start_search(1)
    matched = await service.start_search(2)
    session_id = matched["session"]["id"]

    aborted = await service.abort_match(session_id)
    assert aborted["id"] == session_id
    assert (await db.get_session(session_id))["end_reason"] == "connect_failed"
    assert await db.get_active_chat(1) is None
    assert await db.get_active_chat(2) is None
    assert await service.abort_match(session_id) is None


async def test_ban_ends_chat_clears_queue_and_blocks_searching(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await make_user(db, 3, gender="boy", pref="any")
    await service.start_search(1)
    await service.start_search(2)  # 1 and 2 are now chatting
    await service.start_search(3)  # 3 is waiting

    result = await service.ban_user(2, "Harassment", admin_id=999)
    assert result["target"]["user_id"] == 2
    assert result["ended"]["partner_id"] == 1
    assert await db.get_active_chat(1) is None
    assert (await db.get_user(2))["banned_at"] is not None
    assert (await service.start_search(2))["status"] == "banned"

    await service.ban_user(3, "Spam", admin_id=999)
    assert await db.is_queued(3) is False
    assert (await db.get_user(3))["ban_reason"] == "Spam"

    assert await service.unban_user(2) is True
    assert (await db.get_user(2))["banned_at"] is None
    assert (await service.start_search(2))["status"] == "searching"


async def test_gate_pass_rewards_inviter_with_premium_days_once(env):
    db, service, settings = env
    await make_user(db, 100, gender="boy", pref="any")

    await db.upsert_user(200, "invitee", "Invitee")
    await db.accept_rules(200)
    assert await db.set_referred_by(200, 100) is True
    assert (await db.get_user(200))["referred_by"] == 100

    before = datetime.now(UTC)
    result = await service.pass_gate(200)
    assert result["status"] == "ok"
    assert result["user"]["verified_at"] is not None
    assert result["referral"]["inviter_id"] == 100
    assert result["referral"]["reward_days"] == settings.invite_reward_days == 1
    inviter = await db.get_user(100)
    assert service.premium_active(inviter)
    until = datetime.fromisoformat(inviter["premium_until"])
    assert before + timedelta(hours=23) < until < before + timedelta(days=2)
    assert result["referral"]["premium_until"] == inviter["premium_until"]
    assert await db.count_referrals(100) == 1
    assert (await db.get_user(200))["referral_rewarded"] == 1

    # Passing again (or replaying a stale callback) must not grant a second reward.
    assert (await service.pass_gate(200))["status"] == "already_verified"
    assert (await db.get_user(100))["premium_until"] == inviter["premium_until"]

    # A second account can also pass the gate: it is a soft check, not a phone check.
    await db.upsert_user(300, "second", "Second")
    await db.accept_rules(300)
    second = await service.pass_gate(300)
    assert second["status"] == "ok"
    assert second["referral"] is None

    # Banned users cannot verify, and an already-verified user cannot be tagged as a referral.
    await db.ban_user(300, "test")
    assert (await service.pass_gate(300))["status"] == "banned"
    assert await db.set_referred_by(200, 300) is False


async def test_self_referral_does_not_grant_premium(env):
    db, service, _ = env
    await db.upsert_user(400, "self", "Self")
    await db.accept_rules(400)
    assert await db.set_referred_by(400, 400) is True
    result = await service.pass_gate(400)
    assert result["status"] == "ok"
    assert result["referral"] is None
    assert (await db.get_user(400))["premium_until"] is None


async def test_referral_reward_extends_existing_premium(env):
    db, service, _ = env
    await make_user(db, 100, gender="boy", pref="any")
    await service.grant_premium(100, 30)
    original_until = datetime.fromisoformat((await db.get_user(100))["premium_until"])

    await db.upsert_user(200, "invitee", "Invitee")
    await db.accept_rules(200)
    await db.set_referred_by(200, 100)
    result = await service.pass_gate(200)
    assert result["referral"]["reward_days"] == 1

    extended_until = datetime.fromisoformat((await db.get_user(100))["premium_until"])
    assert timedelta(hours=23) < extended_until - original_until < timedelta(days=2)


async def test_premium_grants_extend_and_payments_are_idempotent(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")

    first = await service.grant_premium(1, 30, charge_id="charge-1", amount=100, currency="XTR")
    assert first["status"] == "ok"
    until_1 = datetime.fromisoformat(first["premium_until"])
    assert service.premium_active(await db.get_user(1))
    assert await db.get_payment("charge-1") is not None

    # Replaying the same Telegram charge must not add time twice.
    duplicate = await service.grant_premium(1, 30, charge_id="charge-1", amount=100, currency="XTR")
    assert duplicate["status"] == "duplicate"
    assert (await db.get_user(1))["premium_until"] == first["premium_until"]

    second = await service.grant_premium(1, 30, charge_id="charge-2", amount=100, currency="XTR")
    assert second["status"] == "ok"
    until_2 = datetime.fromisoformat(second["premium_until"])
    assert 30 <= (until_2 - until_1).days <= 31
    assert (until_2 - until_1).total_seconds() > 29 * 86400

    assert (await service.grant_premium(999, 30))["status"] == "not_found"
    assert await service.revoke_premium(1) is True
    assert not service.premium_active(await db.get_user(1))


async def test_reports_require_participants_and_can_be_resolved(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await make_user(db, 3, gender="boy", pref="any")
    await service.start_search(1)
    matched = await service.start_search(2)
    session_id = matched["session"]["id"]
    await service.end_chat(1, reason="left")

    assert await service.report_user(3, 1, session_id, "Spam") is None
    assert await service.report_user(1, 1, session_id, "Spam") is None

    report_id = await service.report_user(1, 2, session_id, "Harassment or threats")
    assert report_id is not None
    open_reports = await db.list_reports()
    assert len(open_reports) == 1
    assert open_reports[0]["reason"] == "Harassment or threats"
    assert open_reports[0]["reporter_id"] == 1
    assert open_reports[0]["reported_id"] == 2

    assert await db.resolve_report(report_id, admin_id=999) is True
    assert await db.resolve_report(report_id, admin_id=999) is False
    assert await db.list_reports() == []
    assert len(await db.list_reports(status=None)) == 1


async def test_relayed_message_mapping_supports_lookup_latest_update_and_delete(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await service.start_search(1)
    matched = await service.start_search(2)
    session_id = matched["session"]["id"]

    await db.add_relayed_message(session_id, 1, 2, sender_msg_id=10, receiver_msg_id=20)
    await db.add_relayed_message(session_id, 1, 2, sender_msg_id=11, receiver_msg_id=21)
    row = await db.get_relayed_message(session_id, 1, 10)
    assert row["receiver_msg_id"] == 20
    assert (await db.get_latest_relayed_message(session_id, 1))["sender_msg_id"] == 11
    assert await db.get_relayed_message(session_id, 2, 10) is None

    # Re-copying the same source message updates the receiver-side id.
    await db.add_relayed_message(session_id, 1, 2, sender_msg_id=10, receiver_msg_id=99)
    assert (await db.get_relayed_message(session_id, 1, 10))["receiver_msg_id"] == 99

    await db.delete_relayed_message(row["id"])
    assert await db.get_relayed_message(session_id, 1, 10) is None
    assert (await db.get_latest_relayed_message(session_id, 1))["sender_msg_id"] == 11


async def test_reset_all_users_clears_verification_and_live_state_but_keeps_profiles(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="girl")
    await make_user(db, 2, gender="girl", pref="boy")
    await make_user(db, 3, gender="boy", pref="any")
    await make_user(db, 4, gender="boy", pref="any", verified=False)
    await service.grant_premium(1, 30)
    await service.grant_premium(2, 30)
    await db.ban_user(4, "spam")
    await service.block_user(1, 3)

    await service.start_search(1)
    await service.start_search(2)  # users 1 and 2 are now chatting
    await service.start_search(3)  # user 3 is waiting in the queue
    await db.save_gate_challenge(4, "Question?", attempts=1)

    result = await service.reset_all_users()
    assert result == {
        "users_reset": 4,
        "chats_ended": 1,
        "queue_cleared": 1,
        "challenges_cleared": 1,
    }

    for user_id in (1, 2, 3, 4):
        user = await db.get_user(user_id)
        assert user["verified_at"] is None
        assert user["rules_accepted_at"] is None

    # Profiles, Premium, blocks and bans survive the reset.
    user1 = await db.get_user(1)
    assert user1["gender"] == "boy"
    assert user1["pref"] == "girl"
    assert service.premium_active(user1)
    assert (await db.get_user(4))["banned_at"] is not None
    assert await db.is_blocked_either(1, 3)

    # Live state is gone.
    assert await db.get_active_chat(1) is None
    assert await db.get_active_chat(2) is None
    assert await db.queue_count() == 0
    assert await db.get_gate_challenge(4) is None
    session = await db.get_session(1)
    assert session["ended_at"] is not None
    assert session["end_reason"] == "reset"

    # Nobody can search again until they pass the gate.
    assert (await service.start_search(1))["status"] == "not_verified"


async def test_stats_reflect_users_chats_queue_reports_and_premium(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await make_user(db, 3, gender="boy", pref="any", verified=False)
    await service.start_search(1)
    await service.start_search(2)
    await service.grant_premium(1, 30)

    stats = await db.get_stats()
    assert stats["users_total"] == 3
    assert stats["users_verified"] == 2
    assert stats["active_chats"] == 1
    assert stats["queue_size"] == 0
    assert stats["premium_users"] == 1
    assert stats["total_chats"] == 1


async def test_search_requires_age(env):
    db, service, _ = env
    await make_user(db, 1, gender="boy", pref="any", age=None)
    result = await service.start_search(1)
    assert result["status"] == "no_age"
    assert await db.is_queued(1) is False

    await db.set_age(1, 22)
    assert (await service.start_search(1))["status"] == "searching"


async def test_daily_search_limit_rewards_likes_and_penalises_dislikes(env):
    db, _service, settings = env
    limited_settings = replace(settings, daily_search_limit=5)
    service = ChatService(db, limited_settings)
    await make_user(db, 1, gender="boy", pref="any")
    await make_user(db, 2, gender="girl", pref="any")
    await make_user(db, 3, gender="girl", pref="any")

    # Each search spends one of the 5 daily searches; re-tapping Next while already
    # queued does not spend another one.
    assert (await service.start_search(1))["status"] == "searching"
    assert (await service.search_quota(1))["searches_left"] == 4
    again = await service.start_search(1)
    assert again["status"] == "searching" and again["already_searching"] is True
    assert (await service.search_quota(1))["searches_left"] == 4

    matched = await service.start_search(2)  # user 2 spends one and matches user 1
    assert matched["status"] == "matched"
    session_a = matched["session"]["id"]
    assert (await service.search_quota(2))["searches_left"] == 4

    await service.end_chat(1, reason="left")
    assert (await service.start_search(1))["status"] == "searching"  # 3 left
    await service.cancel_search(1)
    assert (await service.search_quota(1))["searches_left"] == 3

    # A good reaction (Like) earns +2 searches.
    liked = await service.rate_partner(session_a, 1, "like")
    assert liked["searches_delta"] == 2
    assert liked["searches_left"] == 5

    # Next chat, then a bad reaction (Dislike) costs 2 searches.
    assert (await service.start_search(1))["status"] == "searching"  # 4 left
    matched_b = await service.start_search(3)  # user 3 spends one and matches user 1
    assert matched_b["status"] == "matched"
    session_b = matched_b["session"]["id"]
    await service.end_chat(1, reason="left")
    disliked = await service.rate_partner(session_b, 1, "dislike")
    assert disliked["searches_delta"] == -2
    assert disliked["searches_left"] == 2

    # Spend the remaining two searches, then the limit blocks further searches.
    assert (await service.start_search(1))["status"] == "searching"  # 1 left
    await service.cancel_search(1)
    assert (await service.start_search(1))["status"] == "searching"  # 0 left
    await service.cancel_search(1)
    blocked = await service.start_search(1)
    assert blocked == {"status": "limit_reached", "searches_left": 0, "limit": 5}
    assert await db.is_queued(1) is False

    # The limit resets on the next day (Sri Lanka time).
    await db._execute("UPDATE users SET searches_date = '2000-01-01' WHERE user_id = 1")
    assert (await service.search_quota(1))["searches_left"] == 5
    assert (await service.start_search(1))["status"] == "searching"
    await service.cancel_search(1)

    # Premium users are not limited by the daily quota.
    await db._execute("UPDATE users SET searches_left = 0 WHERE user_id = 1")
    await service.grant_premium(1, 30)
    quota = await service.search_quota(1)
    assert quota["unlimited"] is True
    assert (await service.start_search(1))["status"] == "searching"
