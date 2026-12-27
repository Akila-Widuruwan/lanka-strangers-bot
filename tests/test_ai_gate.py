from __future__ import annotations

import json

import aiohttp
import pytest

from bot.ai_gate import (
    GATEKEEPER_PROMPT,
    MAX_ANSWER_CHARS,
    QUESTIONS,
    AIGate,
    GateUnavailable,
    new_question,
    parse_verdict,
)


def _gemini_body(text: str) -> str:
    return json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]})


def _verdict_json(is_lk: bool = True, confidence: float = 0.95, reason: str = "patta!") -> str:
    return json.dumps({"is_lk": is_lk, "confidence": confidence, "reason": reason})


# ---------------------------------------------------------------- questions
def test_question_bank_is_well_formed_and_rotates():
    assert len(QUESTIONS) >= 5
    assert len(set(QUESTIONS)) == len(QUESTIONS)
    for question in QUESTIONS:
        assert question.strip()

    # A new question never repeats the previous one when there are alternatives.
    previous = QUESTIONS[0]
    for _ in range(50):
        assert new_question(exclude=previous) != previous


# ------------------------------------------------------------ verdict parsing
def test_parse_verdict_accepts_valid_json_and_applies_threshold():
    passed = parse_verdict(_verdict_json(True, 0.9, "Ela kiri machan!"), 0.6)
    assert passed.is_lk is True
    assert passed.passed is True
    assert passed.confidence == 0.9
    assert passed.reason == "Ela kiri machan!"

    # is_lk true but not confident enough → fails the gate.
    unsure = parse_verdict(_verdict_json(True, 0.4), 0.6)
    assert unsure.is_lk is True
    assert unsure.passed is False

    # is_lk false always fails, even with high confidence.
    rejected = parse_verdict(_verdict_json(False, 0.99, "Pizza nemei bng"), 0.6)
    assert rejected.passed is False


def test_parse_verdict_handles_code_fences_strings_and_clamping():
    fenced = '```json\n{"is_lk": true, "confidence": 1.7, "reason": "ok"}\n```'
    verdict = parse_verdict(fenced, 0.6)
    assert verdict.passed is True
    assert verdict.confidence == 1.0

    as_string = '{"is_lk": "true", "confidence": "0.8", "reason": "casual reply"}'
    assert parse_verdict(as_string, 0.6).passed is True

    low = '{"is_lk": true, "confidence": -2, "reason": "x"}'
    assert parse_verdict(low, 0.0).confidence == 0.0

    long_reason = _verdict_json(True, 0.9, "a" * 500)
    assert len(parse_verdict(long_reason, 0.6).reason) == 160


def test_parse_verdict_rejects_unusable_output():
    for raw in ("not json", "[]", '{"confidence": 0.9}', '{"is_lk": "maybe", "confidence": 0.9}', ""):
        with pytest.raises((ValueError, TypeError)):
            parse_verdict(raw, 0.6)


# ------------------------------------------------------------------ AIGate
def _gate(keys=("key-1", "key-2"), post=None, **kwargs) -> AIGate:
    return AIGate(
        keys,
        model="model-a",
        fallback_models=("model-b",),
        retry_delay=0.0,
        http_post=post,
        **kwargs,
    )


async def test_judge_sends_prompt_and_returns_verdict():
    calls: list[tuple[str, dict, dict]] = []

    async def post(url, headers, payload):
        calls.append((url, headers, payload))
        return 200, _gemini_body(_verdict_json(True, 0.97, "ow bn, patta answer eka!"))

    gate = _gate(post=post)
    verdict = await gate.judge("Question?", "ow bn kottu thama")

    assert verdict.passed is True
    assert verdict.reason == "ow bn, patta answer eka!"
    assert len(calls) == 1
    url, headers, payload = calls[0]
    assert url.endswith("/models/model-a:generateContent")
    assert headers["x-goog-api-key"] == "key-1"
    assert payload["systemInstruction"]["parts"][0]["text"] == GATEKEEPER_PROMPT
    assert payload["generationConfig"]["responseMimeType"] == "application/json"
    user_text = payload["contents"][0]["parts"][0]["text"]
    assert "Question?" in user_text and "ow bn kottu thama" in user_text


async def test_judge_truncates_very_long_answers():
    seen: list[str] = []

    async def post(url, headers, payload):
        seen.append(payload["contents"][0]["parts"][0]["text"])
        return 200, _gemini_body(_verdict_json(True, 0.9))

    gate = _gate(post=post)
    await gate.judge("Q", "x" * (MAX_ANSWER_CHARS + 500))
    answer_part = seen[0].split("User's answer", 1)[1]
    assert "x" * (MAX_ANSWER_CHARS + 1) not in answer_part


async def test_judge_rotates_keys_on_rate_limit_and_auth_errors():
    used_keys: list[str] = []

    async def post(url, headers, payload):
        used_keys.append(headers["x-goog-api-key"])
        if headers["x-goog-api-key"] == "key-1":
            return 429, "quota"
        return 200, _gemini_body(_verdict_json(True, 0.9))

    gate = _gate(post=post)
    verdict = await gate.judge("Q", "ane manda")
    assert verdict.passed is True
    assert used_keys == ["key-1", "key-2"]

    # The working key is remembered for the next call.
    await gate.judge("Q", "ane manda")
    assert used_keys[-1] == "key-2"

    rejected_keys: list[str] = []

    async def post_rejected(url, headers, payload):
        rejected_keys.append(headers["x-goog-api-key"])
        if headers["x-goog-api-key"] == "key-1":
            return 403, "API key not valid"
        return 200, _gemini_body(_verdict_json(True, 0.9))

    gate2 = _gate(post=post_rejected)
    assert (await gate2.judge("Q", "ow bn")).passed is True
    assert rejected_keys == ["key-1", "key-2"]


async def test_judge_falls_back_to_another_model_on_404():
    calls: list[str] = []

    async def post(url, headers, payload):
        calls.append(url)
        if "model-a" in url:
            return 404, "model not available"
        return 200, _gemini_body(_verdict_json(True, 0.9))

    gate = _gate(post=post)
    verdict = await gate.judge("Q", "ow bn")
    assert verdict.passed is True
    assert len(calls) == 2
    assert "model-a" in calls[0] and "model-b" in calls[1]


async def test_judge_raises_gate_unavailable_when_all_attempts_fail():
    async def post_503(url, headers, payload):
        return 503, "high demand"

    with pytest.raises(GateUnavailable):
        await _gate(post=post_503, max_attempts=3).judge("Q", "ow bn")

    async def post_garbage(url, headers, payload):
        return 200, _gemini_body("I think this person is Sri Lankan!")

    with pytest.raises(GateUnavailable):
        await _gate(post=post_garbage, max_attempts=2).judge("Q", "ow bn")

    async def post_network(url, headers, payload):
        raise aiohttp.ClientConnectionError("offline")

    with pytest.raises(GateUnavailable):
        await _gate(post=post_network, max_attempts=2).judge("Q", "ow bn")

    with pytest.raises(GateUnavailable):
        await _gate(keys=(), post=post_503).judge("Q", "ow bn")


async def test_judge_fails_low_confidence_and_respects_min_confidence():
    async def post(url, headers, payload):
        return 200, _gemini_body(_verdict_json(True, 0.55))

    gate = _gate(post=post, min_confidence=0.6)
    assert (await gate.judge("Q", "kottu")).passed is False

    lenient = _gate(post=post, min_confidence=0.5)
    assert (await lenient.judge("Q", "kottu")).passed is True
