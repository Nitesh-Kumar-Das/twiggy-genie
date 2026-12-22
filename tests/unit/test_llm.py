from types import SimpleNamespace as NS

import httpx
import pytest
from openai import APIConnectionError, BadRequestError

from app.agent import llm as llm_module
from app.agent.llm import LLM, Reply, cost_usd
from app.config import settings

REQUEST = httpx.Request("POST", "https://llm.invalid")


def tool_delta(index: int, call_id=None, name=None, arguments=None) -> NS:
    return NS(index=index, id=call_id, function=NS(name=name, arguments=arguments))


def chunk(content=None, tool_calls=None, usage=None) -> NS:
    choices = [] if usage else [NS(delta=NS(content=content, tool_calls=tool_calls))]
    return NS(choices=choices, usage=usage)


async def stream_of(chunks):
    for item in chunks:
        yield item


class FakeClient:
    def __init__(self, *outcomes) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0
        self.chat = NS(completions=NS(create=self.create))

    async def create(self, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return stream_of(outcome)


async def collect(client: FakeClient) -> tuple[list[str], Reply]:
    reply = Reply()
    texts = [t async for t in LLM(client, model="m").stream([], [], reply)]
    return texts, reply


@pytest.fixture(autouse=True)
def no_wait(monkeypatch) -> None:
    monkeypatch.setattr(llm_module, "RETRY_DELAY_SECONDS", 0)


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
        {"id": "call_1", "type": "function", "function": {"name": "view_cart", "arguments": "{}"}},
    ]
    assert (reply.prompt_tokens, reply.completion_tokens) == (120, 30)


async def test_transient_error_is_retried_once() -> None:
    client = FakeClient(APIConnectionError(request=REQUEST), [chunk(content="ok")])
    texts, _ = await collect(client)
    assert texts == ["ok"] and client.calls == 2


async def test_second_transient_error_is_raised() -> None:
    error = APIConnectionError(request=REQUEST)
    client = FakeClient(error, error)
    with pytest.raises(APIConnectionError):
        await collect(client)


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
