import json
from typing import Any

import pytest

from app.agent import llm as llm_module
from app.agent.llm import LLM
from app.agent.loop import OVER_LIMIT
from app.api import chat as chat_api
from app.config import settings
from app.main import app
from tests.api.chat_helpers import chat, last_preview_id, named, script
from tests.api.helpers import eval_headers
from tests.fake_gemini import DAILY, FakeGemini, error, says, uses

__all__ = ["script"]

ADD = {"dish_id": "D0001"}


@pytest.fixture
def gemini(monkeypatch, script):
    monkeypatch.setattr(settings, "llm_model", "main")
    monkeypatch.setattr(settings, "llm_fallback_model", "backup")
    monkeypatch.setattr(llm_module, "spent_until", {})

    def install(**answers) -> FakeGemini:
        fake = FakeGemini(**answers)
        app.dependency_overrides[chat_api.get_llm] = lambda: LLM(fake.client)
        return fake

    return install


def signatures(request: dict[str, Any]) -> list[str]:
    return [
        call["extra_content"]["google"]["thought_signature"]
        for message in request["messages"]
        for call in message.get("tool_calls") or []
        if "extra_content" in call
    ]


async def orders(client, headers) -> list[dict[str, Any]]:
    return (await client.get("/api/orders", headers=headers)).json()


async def test_mid_turn_switch_keeps_the_cart_the_tools_and_the_signature(
    client, gemini, caplog
) -> None:
    caplog.set_level("INFO", logger="app.agent.loop")
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    fake = gemini(
        main=[uses("add_to_cart", "sig-main", **ADD), error(429, DAILY)],
        backup=[says("Here is your bill.")],
    )

    events = await chat(client, headers, message="one masala dosa")

    assert fake.models == ["main", "main", "backup"]
    assert fake.requests[2]["messages"] == fake.requests[1]["messages"]
    assert fake.requests[2]["tools"] == fake.requests[1]["tools"]
    assert signatures(fake.requests[2]) == ["sig-main"]
    assert named(events, "preview")[0]["total"] == 343
    assert named(events, "done")[0]["model"] == "main+backup"
    assert "turn answered by main+backup" in caplog.text
    assert not named(events, "error") and await orders(client, headers) == []


async def bill_then_switch(client, gemini, bill_text: str, second: list) -> tuple:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    fake = gemini(
        main=[uses("add_to_cart", "sig-main", **ADD), says(bill_text), error(429, DAILY)],
        backup=second,
    )
    events = await chat(client, headers, message="one masala dosa")
    return headers, fake, named(events, "conversation")[0]["conversation_id"]


PLACE = uses("place_order", "sig-backup", confirmation_id=last_preview_id)


async def test_switch_with_a_bill_on_screen_orders_once_on_yes(client, gemini) -> None:
    headers, fake, chat_id = await bill_then_switch(
        client, gemini, "Your bill is ready.", [PLACE, says("Placed.")]
    )

    events = await chat(client, headers, conversation_id=chat_id, message="yes")

    assert fake.models[-3:] == ["main", "backup", "backup"]
    assert named(events, "done")[0]["model"] == "backup"
    assert signatures(fake.requests[-1]) == ["sig-main", "sig-backup"]
    assert len(await orders(client, headers)) == 1


async def test_switch_keeps_the_gate_closed_for_a_yes_to_another_question(client, gemini) -> None:
    headers, fake, chat_id = await bill_then_switch(
        client,
        gemini,
        "Your bill is ready.",
        [says("Mild. Want a drink too?"), PLACE, says("Which drink?")],
    )
    await chat(client, headers, conversation_id=chat_id, message="is it spicy?")

    events = await chat(client, headers, conversation_id=chat_id, message="yes")

    assert set(fake.models[-3:]) == {"backup"}
    blocked = [r for r in named(events, "tool_result") if r["name"] == "place_order"][0]
    assert not blocked["ok"] and "GATE" in blocked["summary"]
    assert await orders(client, headers) == []


async def test_guardrails_still_block_a_dish_on_the_backup(client, gemini) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru", allergens=["dairy"])
    dairy = next(d for d in dishes() if "dairy" in d["allergens"] and d["veg_type"] == "veg")
    gemini(
        main=[error(429, DAILY)],
        backup=[uses("add_to_cart", "s", dish_id=dairy["id"]), says("That has dairy.")],
    )

    events = await chat(client, headers, message="add it")

    assert not named(events, "tool_result")[0]["ok"]
    assert (await client.get("/api/cart", headers=headers)).json()["lines"] == []


def dishes() -> list[dict[str, Any]]:
    with open("data/raw/dishes.json", encoding="utf-8") as file:
        return json.load(file)


async def test_both_models_spent_shows_the_limit_and_keeps_the_cart(client, gemini) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    gemini(
        main=[uses("add_to_cart", "sig-main", **ADD), error(429, DAILY)],
        backup=[error(429, DAILY)],
    )

    events = await chat(client, headers, message="one masala dosa")

    assert named(events, "error") == [{"message": OVER_LIMIT}]
    assert len((await client.get("/api/cart", headers=headers)).json()["lines"]) == 1
