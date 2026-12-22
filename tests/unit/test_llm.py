from types import SimpleNamespace as NS

import httpx
import pytest
from openai import APIConnectionError, BadRequestError, InternalServerError

from app.agent import llm as llm_module
from app.agent.llm import LLM, Reply, cost_usd
from app.config import settings

REQUEST = httpx.Request("POST", "https://llm.invalid")


def tool_delta(index, call_id=None, name=None, arguments=None, extra=None) -> NS:
    function = NS(name=name, arguments=arguments)
    return NS(index=index, id=call_id, function=function, model_extra=extra or {})


def chunk(content=None, tool_calls=None, usage=None, finish=None) -> NS:
    delta = NS(content=content, tool_calls=tool_calls)
    choices = [] if usage else [NS(delta=delta, finish_reason=finish)]
    return NS(choices=choices, usage=usage)


async def stream_of(chunks):
    for item in chunks:
        if isinstance(item, Exception):
            raise item
        yield item


class FakeClient:
    def __init__(self, *outcomes) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0
        self.kwargs: dict = {}
        self.chat = NS(completions=NS(create=self.create))

    async def create(self, **kwargs):
        self.calls += 1
        self.kwargs = kwargs
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return stream_of(outcome)


async def collect(client: FakeClient) -> tuple[list[str], Reply]:
    reply = Reply()
    texts = [t async for t in LLM(client, model="m").stream([], [], reply)]
    return texts, reply


@pytest.fixture(autouse=True)
def no_wait(monkeypatch) -> list[float]:
    waits: list[float] = []

    async def record(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(llm_module.asyncio, "sleep", record)
    monkeypatch.setattr(settings, "llm_requests_per_minute", 0)
    return waits


async def test_stream_joins_text_tool_call_pieces_and_usage() -> None:
    client = FakeClient(
        [
            chunk(content="Look"),
            chunk(content="ing"),
            chunk(tool_calls=[tool_delta(0, "a", "add_to_", '{"dish_')]),
            chunk(tool_calls=[tool_delta(0, None, "cart", 'id": "D0001"}')]),
            chunk(tool_calls=[tool_delta(1, None, "view_cart", "{}")]),
            chunk(usage=NS(prompt_tokens=120, completion_tokens=30)),
        ]
    )

    texts, reply = await collect(client)

    assert texts == ["Look", "ing"] and reply.text == "Looking"
    assert reply.tool_calls == [
        {
            "id": "a",
            "type": "function",
            "function": {"name": "add_to_cart", "arguments": '{"dish_id": "D0001"}'},
        },
        {
            "id": reply.tool_calls[1]["id"],
            "type": "function",
            "function": {"name": "view_cart", "arguments": "{}"},
        },
    ]
    assert (reply.prompt_tokens, reply.completion_tokens) == (120, 30)


async def test_gemini_calls_without_index_stay_separate_and_keep_signatures() -> None:
    signature = {"google": {"thought_signature": "sig-1"}}
    client = FakeClient(
        [
            chunk(
                tool_calls=[
                    tool_delta(None, "g1", "search_restaurants", "{}", {"extra_content": signature})
                ]
            ),
            chunk(tool_calls=[tool_delta(None, "g2", "view_cart", "{}")]),
        ]
    )

    _, reply = await collect(client)

    assert [c["function"]["name"] for c in reply.tool_calls] == ["search_restaurants", "view_cart"]
    assert reply.tool_calls[0]["extra_content"] == signature
    assert "extra_content" not in reply.tool_calls[1]


async def test_transient_error_is_retried_once() -> None:
    client = FakeClient(APIConnectionError(request=REQUEST), [chunk(content="ok")])
    texts, _ = await collect(client)
    assert texts == ["ok"] and client.calls == 2


async def test_overloaded_model_is_retried_twice_with_growing_waits(no_wait) -> None:
    response = httpx.Response(503, request=REQUEST)
    overloaded = InternalServerError("overloaded", response=response, body=None)
    client = FakeClient(overloaded, overloaded, [chunk(content="ok")])
    texts, _ = await collect(client)
    assert texts == ["ok"] and client.calls == 3
    assert no_wait == [1.0, 4.0]


async def test_third_transient_error_is_raised() -> None:
    error = APIConnectionError(request=REQUEST)
    client = FakeClient(error, error, error)
    with pytest.raises(APIConnectionError):
        await collect(client)
    assert client.calls == 3


async def test_stream_that_breaks_midway_becomes_a_connection_error() -> None:
    client = FakeClient([chunk(content="Hel"), httpx.ReadTimeout("read timed out")])
    with pytest.raises(APIConnectionError):
        await collect(client)
    assert client.calls == 1


async def test_bad_request_is_not_retried() -> None:
    response = httpx.Response(400, request=REQUEST)
    client = FakeClient(BadRequestError("bad key", response=response, body=None))
    with pytest.raises(BadRequestError):
        await collect(client)
    assert client.calls == 1


def test_cost_uses_prices_per_million_tokens(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_price_in_per_mtok", 0.5)
    monkeypatch.setattr(settings, "llm_price_out_per_mtok", 2.0)
    assert cost_usd(1_000_000, 500_000) == pytest.approx(1.5)


async def test_rate_gate_waits_once_the_minute_is_full(monkeypatch) -> None:
    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(llm_module.asyncio, "sleep", fake_sleep)
    gate = llm_module.RateGate()
    for _ in range(3):
        await gate.wait(2)
    assert len(slept) == 1 and 59 < slept[0] <= 60


async def test_rate_gate_is_off_at_zero(monkeypatch) -> None:
    gate = llm_module.RateGate()
    for _ in range(100):
        await gate.wait(0)
    assert not gate.calls


def test_default_client_times_out_and_does_not_retry_itself() -> None:
    client = LLM(model="m").client
    assert client.timeout == llm_module.TIMEOUT_SECONDS
    assert client.max_retries == 0


def test_missing_key_does_not_break_client_creation(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert LLM(model="m").client.api_key == llm_module.NO_KEY


async def test_T11_request_caps_tokens_and_asks_for_usage() -> None:
    client = FakeClient([chunk(content="ok", finish="stop")])
    _, reply = await collect(client)
    assert client.kwargs["max_tokens"] == settings.llm_max_tokens
    assert client.kwargs["stream_options"] == {"include_usage": True}
    assert client.kwargs["stream"] is True
    assert reply.finish_reason == "stop"


async def test_missing_ids_get_unique_fallbacks() -> None:
    calls = [tool_delta(0, None, "view_cart", "{}"), tool_delta(1, None, "get_profile", "{}")]
    _, first = await collect(FakeClient([chunk(tool_calls=calls)]))
    _, second = await collect(FakeClient([chunk(tool_calls=calls)]))
    ids = [c["id"] for c in first.tool_calls + second.tool_calls]
    assert len(set(ids)) == 4 and all(i.startswith("call_") for i in ids)


async def test_missing_usage_numbers_count_as_zero() -> None:
    client = FakeClient([chunk(usage=NS(prompt_tokens=None, completion_tokens=None))])
    _, reply = await collect(client)
    assert (reply.prompt_tokens, reply.completion_tokens) == (0, 0)
