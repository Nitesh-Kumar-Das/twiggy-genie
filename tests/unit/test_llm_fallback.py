import json
from datetime import UTC, datetime

import pytest
from openai import InternalServerError, RateLimitError

from app import clock
from app.agent import llm as llm_module
from app.agent.llm import LLM, Reply
from app.config import settings
from tests.fake_gemini import DAILY, MINUTE, FakeGemini, error, says

NO_QUOTA_NAME = json.dumps([{"error": {"code": 429, "details": [{"violations": [{}]}]}}])


@pytest.fixture(autouse=True)
def two_models(monkeypatch) -> list[float]:
    waits: list[float] = []

    async def record(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(llm_module.asyncio, "sleep", record)
    monkeypatch.setattr(settings, "llm_requests_per_minute", 0)
    monkeypatch.setattr(settings, "llm_model", "main")
    monkeypatch.setattr(settings, "llm_fallback_model", "backup")
    monkeypatch.setattr(llm_module, "spent_until", {})
    return waits


async def ask(llm: LLM) -> Reply:
    reply = Reply()
    async for _ in llm.stream([{"role": "user", "content": "hi"}], [], reply):
        pass
    return reply


async def test_daily_limit_switches_at_once_and_names_the_model(two_models) -> None:
    gemini = FakeGemini(main=[error(429, DAILY)], backup=[says("ok")])
    reply = await ask(LLM(gemini.client))
    assert (reply.text, reply.model) == ("ok", "backup")
    assert gemini.models == ["main", "backup"] and two_models == []


@pytest.mark.parametrize("body", [MINUTE, NO_QUOTA_NAME, "", "<html>busy</html>", "[]", "null"])
async def test_any_other_429_never_switches(two_models, body) -> None:
    gemini = FakeGemini(main=[error(429, body)] * 3)
    with pytest.raises(RateLimitError):
        await ask(LLM(gemini.client))
    assert gemini.models == ["main"] * 3 and two_models == [1.0, 4.0]


async def test_an_overloaded_model_never_switches() -> None:
    gemini = FakeGemini(main=[error(503, DAILY)] * 3)
    with pytest.raises(InternalServerError):
        await ask(LLM(gemini.client))
    assert gemini.models == ["main"] * 3


async def test_empty_setting_turns_it_off(monkeypatch, two_models) -> None:
    monkeypatch.setattr(settings, "llm_fallback_model", "")
    gemini = FakeGemini(main=[error(429, DAILY)] * 3)
    with pytest.raises(RateLimitError):
        await ask(LLM(gemini.client))
    assert gemini.models == ["main"] * 3 and two_models == [1.0, 4.0]


async def test_the_backup_keeps_the_turn_and_new_turns_skip_the_spent_model() -> None:
    gemini = FakeGemini(main=[error(429, DAILY)], backup=[says("a"), says("b"), says("c")])
    turn = LLM(gemini.client)
    await ask(turn)
    await ask(turn)
    await ask(LLM(gemini.client))
    assert gemini.models == ["main", "backup", "backup", "backup"]


async def test_main_returns_after_pacific_midnight_only_at_a_new_turn(monkeypatch) -> None:
    now = [datetime(2026, 12, 23, 7, 59, tzinfo=UTC)]
    monkeypatch.setattr(clock, "now", lambda: now[0])
    gemini = FakeGemini(main=[error(429, DAILY), says("m")], backup=[says("a"), says("b")])
    turn = LLM(gemini.client)
    await ask(turn)
    now[0] = datetime(2026, 12, 23, 8, 0, tzinfo=UTC)
    await ask(turn)
    await ask(LLM(gemini.client))
    assert gemini.models == ["main", "backup", "backup", "main"]


async def test_both_models_spent_raises_without_going_back(two_models) -> None:
    gemini = FakeGemini(main=[error(429, DAILY)], backup=[error(429, DAILY)])
    with pytest.raises(RateLimitError):
        await ask(LLM(gemini.client))
    assert gemini.models == ["main", "backup"] and two_models == []


async def test_the_backup_gets_the_usual_retries(two_models) -> None:
    gemini = FakeGemini(main=[error(429, DAILY)], backup=[error(503), says("ok")])
    assert (await ask(LLM(gemini.client))).text == "ok"
    assert gemini.models == ["main", "backup", "backup"] and two_models == [1.0]


async def test_a_backup_equal_to_the_main_model_is_ignored(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_fallback_model", "main")
    gemini = FakeGemini(main=[error(429, DAILY)] * 3)
    with pytest.raises(RateLimitError):
        await ask(LLM(gemini.client))
    assert gemini.models == ["main"] * 3


def test_the_day_ends_at_pacific_midnight_in_winter_and_summer() -> None:
    winter = llm_module.next_quota_day(datetime(2026, 12, 23, 7, 59, tzinfo=UTC))
    summer = llm_module.next_quota_day(datetime(2026, 7, 1, 6, 59, tzinfo=UTC))
    assert winter == datetime(2026, 12, 23, 8, 0, tzinfo=UTC)
    assert summer == datetime(2026, 7, 1, 7, 0, tzinfo=UTC)
