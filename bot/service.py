"""Business logic for matching, safety and community verification."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from .ai_gate import AIGate, GateVerdict
from .config import Settings
from .db import Database, utcnow

GENDERS = ("girl", "boy", "other")
PREFS = ("any", "girl", "boy")
RATINGS = ("like", "dislike")
AGE_MIN = 18
AGE_MAX = 99

# Daily search quota: free users get settings.daily_search_limit searches per day.
# A Like after a chat earns +2 searches, a Dislike costs -2 (never below 0).
LIKE_SEARCH_BONUS = 2
DISLIKE_SEARCH_PENALTY = 2
# Sri Lanka Standard Time (UTC+5:30, no DST): the daily quota resets at local midnight.
SEARCH_DAY_TZ = timezone(timedelta(hours=5, minutes=30))


def search_day(now: datetime | None = None) -> str:
    """Today's date in Sri Lanka time as YYYY-MM-DD (the daily quota key)."""
    moment = now or datetime.now(SEARCH_DAY_TZ)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=SEARCH_DAY_TZ)
    return moment.astimezone(SEARCH_DAY_TZ).strftime("%Y-%m-%d")


class ChatService:
    def __init__(self, db: Database, settings: Settings):
        self.db = db
        self.settings = settings
        # Single-process bot: this lock serialises queue changes and prevents
        # two users from grabbing the same waiting partner at the same time.
        self._lock = asyncio.Lock()
        self.gate = AIGate(
            settings.gemini_api_keys,
            model=settings.gemini_model,
            min_confidence=settings.gate_min_confidence,
        )

    # ------------------------------------------------------------- helpers
    @staticmethod
    def premium_active(user: dict[str, Any] | None, now: str | None = None) -> bool:
        if not user:
            return False
        until = user.get("premium_until")
        return bool(until and until > (now or utcnow()))

    @staticmethod
    def wants(user_pref: str | None, other_gender: str | None) -> bool:
        if user_pref in (None, "any"):
            return True
        return other_gender == user_pref

    @staticmethod
    def is_filtered(user: dict[str, Any]) -> bool:
        """A gender-wise search (Girls/Boys) is a Premium feature."""
        return (user.get("pref") or "any") in ("girl", "boy")

    @classmethod
    def is_compatible(cls, a: dict[str, Any], b: dict[str, Any]) -> bool:
        return cls.wants(a.get("pref"), b.get("gender")) and cls.wants(
            b.get("pref"), a.get("gender")
        )

    # --------------------------------------------------------- search quota
    async def _quota_locked(self, user_id: int) -> dict[str, Any]:
        limit = self.settings.daily_search_limit
        user = await self.db.get_user(user_id)
        if user is None:
            return {"searches_left": 0, "limit": limit, "unlimited": False}
        left = await self.db.get_daily_searches(user_id, search_day(), limit)
        return {
            "searches_left": left,
            "limit": limit,
            "unlimited": self.premium_active(user),
        }

    async def search_quota(self, user_id: int) -> dict[str, Any]:
        """Remaining searches for today, the daily limit and whether it applies."""
        async with self._lock:
            return await self._quota_locked(user_id)

    # ------------------------------------------------------------- matching
    async def start_search(self, user_id: int) -> dict[str, Any]:
        """Put a user in the queue and match them immediately if possible.

        Random searches (pref "any") are free for everyone, up to the daily
        search limit. Premium users have unlimited searches. Gender-wise
        searches (pref "girl" or "boy") are a Premium feature.
        """
        async with self._lock:
            now = utcnow()
            user = await self.db.get_user(user_id)
            if user is None or not user["verified_at"]:
                return {"status": "not_verified"}
            if user["banned_at"]:
                return {"status": "banned"}
            if not user.get("age"):
                return {"status": "no_age"}
            if not user["gender"]:
                return {"status": "no_gender"}
            if await self.db.get_active_chat(user_id) is not None:
                return {"status": "in_chat"}
            if self.is_filtered(user) and not self.premium_active(user, now):
                return {"status": "premium_required"}

            limit = self.settings.daily_search_limit
            unlimited = self.premium_active(user, now)
            already_searching = await self.db.is_queued(user_id)
            if not unlimited and not already_searching:
                left = await self.db.get_daily_searches(user_id, search_day(), limit)
                if left <= 0:
                    return {"status": "limit_reached", "searches_left": 0, "limit": limit}
                await self.db.spend_search(user_id, search_day(), limit)

            await self.db.add_to_queue(user_id, now)
            candidates = await self.db.list_queue_candidates(user_id, now)

            for candidate in candidates:
                if not candidate.get("gender"):
                    await self.db.remove_from_queue(candidate["user_id"])
                    continue
                if self.is_filtered(candidate) and not self.premium_active(candidate, now):
                    # A filtered waiter whose Premium ran out is no longer eligible.
                    await self.db.remove_from_queue(candidate["user_id"])
                    continue
                if not self.is_compatible(user, candidate):
                    continue

                await self.db.remove_from_queue(user_id)
                await self.db.remove_from_queue(candidate["user_id"])
                session = await self.db.create_match(user_id, candidate["user_id"], now)
                return {
                    "status": "matched",
                    "session": session,
                    "user": user,
                    "partner": candidate,
                    "already_searching": already_searching,
                }

            return {"status": "searching", "already_searching": already_searching, "user": user}

    async def cancel_search(self, user_id: int) -> bool:
        async with self._lock:
            return await self.db.remove_from_queue(user_id)

    async def end_chat(
        self, user_id: int, reason: str = "left", ended_by: int | None = None
    ) -> dict[str, Any] | None:
        async with self._lock:
            return await self.db.end_chat(user_id, ended_by or user_id, reason)

    async def abort_match(self, session_id: int) -> dict[str, Any] | None:
        async with self._lock:
            return await self.db.abort_match(session_id)

    # ------------------------------------------------------------- feedback
    async def rate_partner(
        self, session_id: int, rater_id: int, rating: str
    ) -> dict[str, Any]:
        async with self._lock:
            if rating not in RATINGS:
                return {"status": "invalid"}
            session = await self.db.get_session(session_id)
            if session is None:
                return {"status": "invalid"}
            if rater_id not in (session["user_a"], session["user_b"]):
                return {"status": "forbidden"}
            if session["ended_at"] is None:
                return {"status": "active"}
            partner_id = (
                session["user_b"] if rater_id == session["user_a"] else session["user_a"]
            )
            inserted = await self.db.add_feedback(session_id, rater_id, partner_id, rating)
            if not inserted:
                return {"status": "duplicate"}
            # A good reaction earns searches, a bad reaction costs searches.
            limit = self.settings.daily_search_limit
            day = search_day()
            before = await self.db.get_daily_searches(rater_id, day, limit)
            delta = LIKE_SEARCH_BONUS if rating == "like" else -DISLIKE_SEARCH_PENALTY
            after = await self.db.adjust_searches(rater_id, day, limit, delta)
            rater = await self.db.get_user(rater_id)
            return {
                "status": "ok",
                "partner_id": partner_id,
                "rating": rating,
                "searches_left": after,
                "searches_delta": after - before,
                "unlimited": self.premium_active(rater),
            }

    # --------------------------------------------------------------- safety
    async def block_user(self, blocker_id: int, blocked_id: int) -> dict[str, Any] | None:
        async with self._lock:
            if blocker_id == blocked_id:
                return None
            target = await self.db.get_user(blocked_id)
            if target is None:
                return None
            await self.db.block_user(
                blocker_id, blocked_id, target.get("username"), target.get("first_name")
            )
            return target

    async def report_user(
        self,
        reporter_id: int,
        reported_id: int,
        session_id: int | None,
        reason: str,
        details: str | None = None,
    ) -> int | None:
        async with self._lock:
            if reporter_id == reported_id:
                return None
            if session_id is not None:
                session = await self.db.get_session(session_id)
                if session is None:
                    return None
                participants = {session["user_a"], session["user_b"]}
                if reporter_id not in participants or reported_id not in participants:
                    return None
            return await self.db.add_report(
                reporter_id, reported_id, session_id, reason, details
            )

    async def ban_user(
        self, target_id: int, reason: str | None, admin_id: int | None = None
    ) -> dict[str, Any] | None:
        async with self._lock:
            target = await self.db.get_user(target_id)
            if target is None:
                return None
            ended = await self.db.end_chat(target_id, admin_id or target_id, "banned")
            await self.db.remove_from_queue(target_id)
            await self.db.ban_user(target_id, reason)
            return {"target": target, "ended": ended}

    async def unban_user(self, target_id: int) -> bool:
        async with self._lock:
            return await self.db.unban_user(target_id)

    async def reset_all_users(self) -> dict[str, int]:
        """Reset every user's verification so they must pass the Sri Lanka check again."""
        async with self._lock:
            return await self.db.reset_all_verification()

    # ------------------------------------------------------ community check
    async def judge_gate(self, question: str, answer: str) -> GateVerdict:
        """Ask the AI gatekeeper whether an answer shows genuine local context."""
        return await self.gate.judge(question, answer)

    async def pass_gate(self, user_id: int) -> dict[str, Any]:
        """Mark a user as verified after they pass the AI Sri Lanka check."""
        async with self._lock:
            user = await self.db.get_user(user_id)
            if user is None:
                return {"status": "no_user"}
            if user["banned_at"]:
                return {"status": "banned"}
            if user["verified_at"]:
                return {"status": "already_verified", "user": user}

            await self.db.mark_verified(user_id)
            updated = await self.db.get_user(user_id)
            referral = await self._reward_referral_locked(user_id)
            return {"status": "ok", "user": updated, "referral": referral}

    async def _reward_referral_locked(self, invited_id: int) -> dict[str, Any] | None:
        user = await self.db.get_user(invited_id)
        if user is None or not user["referred_by"] or user["referral_rewarded"]:
            return None
        inviter_id = int(user["referred_by"])
        if inviter_id == invited_id:
            return None
        inviter = await self.db.get_user(inviter_id)
        if inviter is None or not inviter["verified_at"] or inviter["banned_at"]:
            return None
        return await self.db.reward_referral(
            invited_id, inviter_id, self.settings.invite_reward_days
        )

    # --------------------------------------------------------------- premium
    async def grant_premium(
        self,
        user_id: int,
        days: int,
        *,
        charge_id: str | None = None,
        amount: int = 0,
        currency: str = "XTR",
    ) -> dict[str, Any]:
        async with self._lock:
            if charge_id is not None and await self.db.get_payment(charge_id) is not None:
                return {"status": "duplicate"}
            result = await self.db.grant_premium(
                user_id, days, charge_id=charge_id, amount=amount, currency=currency
            )
            if result is None:
                return {"status": "duplicate" if charge_id is not None else "not_found"}
            return {"status": "ok", **result}

    async def revoke_premium(self, user_id: int) -> bool:
        async with self._lock:
            return await self.db.revoke_premium(user_id)
