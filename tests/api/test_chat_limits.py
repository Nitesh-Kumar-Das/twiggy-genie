import httpx
import httpx2
import pytest
from openai import APIConnectionError, BadRequestError

from app.agent.loop import BROKEN_CHAT, OUT_OF_STEPS, UNAVAILABLE
from app.api import chat as chat_api
from app.api.ratelimit import chat_limit
from app.config import settings
from app.main import app
from app.services.chat_service import HISTORY_MESSAGES, _from_user_turn
from tests.api.chat_helpers import chat, named, say, script, use
from tests.api.helpers import bearer, eval_headers

__all__ = ["script"]

REQUEST = httpx.Request("POST", "https://llm.invalid")


async def test_T11_message_over_2000_chars_is_rejected(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    response = await client.post("/api/chat", json={"message": "a" * 2001}, headers=headers)
    assert response.status_code == 422


async def test_T11_empty_message_without_confirm_is_rejected(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    response = await client.post("/api/chat", json={"message": "  "}, headers=headers)
    assert response.status_code == 422


async def test_T11_chat_needs_a_token(client, script) -> None:
    response = await client.post("/api/chat", json={"message": "hi"})
    assert response.status_code == 401
    bad = await client.post("/api/chat", json={"message": "hi"}, headers=bearer("nope"))
    assert bad.status_code == 401


async def test_T11_rate_limit_is_per_user(client, script, monkeypatch) -> None:
    assert chat_limit.per_minute == 20
    monkeypatch.setattr(chat_limit, "per_minute", 2)
    first = await eval_headers(client, diet="veg", city="Bengaluru")
    second = await eval_headers(client, diet="veg", city="Bengaluru")
    script([say("a"), say("b"), say("c")])

    await chat(client, first, message="hi")
    await chat(client, first, message="hi")
    limited = await client.post("/api/chat", json={"message": "hi"}, headers=first)
    assert limited.status_code == 429
    assert named(await chat(client, second, message="hi"), "done")


async def test_T11_max_steps_stops_the_loop(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([use(("view_cart", {}))] * settings.agent_max_steps)

    events = await chat(client, headers, message="loop forever")

    assert settings.agent_max_steps == 8
    assert named(events, "done")[0]["tool_calls"] == settings.agent_max_steps
    assert named(events, "done")[0]["out_of_steps"] is True
    assert named(events, "token")[-1] == {"text": OUT_OF_STEPS}


def failing(error):
    def step(messages):
        raise error

    return step


async def test_T11_llm_failure_emits_error_and_keeps_the_turn(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([failing(APIConnectionError(request=REQUEST))])

    events = await chat(client, headers, message="hi")

    assert named(events, "error") == [{"message": UNAVAILABLE}]
    assert not named(events, "done")
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    history = await client.get(f"/api/chat/{conversation_id}", headers=headers)
    assert history.json() == [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": UNAVAILABLE},
    ]


async def test_T11_rejected_request_asks_for_a_new_chat(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    response = httpx.Response(400, request=REQUEST)
    script([failing(BadRequestError("bad history", response=response, body=None))])

    events = await chat(client, headers, message="hi")

    assert named(events, "error") == [{"message": BROKEN_CHAT}]


async def test_T11_confirm_with_a_message_is_rejected(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    body = {"message": "actually add a coke", "confirm": True}
    response = await client.post("/api/chat", json=body, headers=headers)
    assert response.status_code == 422


def test_history_starts_at_a_user_message() -> None:
    tool = {"role": "tool", "tool_call_id": "c1", "content": "{}"}
    user = {"role": "user", "content": "hi"}
    reply = {"role": "assistant", "content": "hello"}
    assert _from_user_turn([tool, reply, user, reply]) == [user, reply]
    assert _from_user_turn([tool, reply]) == []
    assert HISTORY_MESSAGES == 40


async def test_chat_other_users_conversation_is_not_found(client, script) -> None:
    owner = await eval_headers(client, diet="veg", city="Bengaluru")
    intruder = await eval_headers(client, diet="veg", city="Bengaluru")
    script([say("hello")])
    events = await chat(client, owner, message="hi")
    conversation_id = named(events, "conversation")[0]["conversation_id"]

    reply = await client.post(
        "/api/chat", json={"conversation_id": conversation_id, "message": "hi"}, headers=intruder
    )
    history = await client.get(f"/api/chat/{conversation_id}", headers=intruder)

    assert reply.status_code == 404
    assert reply.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"
    assert history.status_code == 404


@pytest.mark.parametrize("bad", ["not-a-uuid", 12])
async def test_chat_bad_conversation_id_is_422(client, script, bad) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    response = await client.post(
        "/api/chat", json={"conversation_id": bad, "message": "hi"}, headers=headers
    )
    assert response.status_code == 422


async def test_chat_unreachable_mcp_ends_with_error_and_saves_nothing(client, script) -> None:
    def refuse(request):
        raise httpx2.ConnectError("connection refused")

    app.dependency_overrides[chat_api.mcp_transport] = lambda: httpx2.MockTransport(refuse)
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([say("never reached")])

    events = await chat(client, headers, message="hi")

    assert named(events, "error")
    assert not named(events, "done")
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    history = await client.get(f"/api/chat/{conversation_id}", headers=headers)
    assert history.json() == []
