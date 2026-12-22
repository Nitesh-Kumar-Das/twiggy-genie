from app.agent.gate import BLOCKED
from app.config import settings
from tests.api.chat_helpers import chat, last_preview_id, named, say, script, use
from tests.api.helpers import eval_headers

__all__ = ["script"]


async def order_rows(client, headers) -> list:
    return (await client.get("/api/orders", headers=headers)).json()


async def previewed(client, script):
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script(
        [
            use(("add_to_cart", {"dish_id": "D0001"})),
            use(("preview_order", {})),
            say("Total ₹343. Shall I place this order?"),
        ]
    )
    events = await chat(client, headers, message="one masala dosa")
    return headers, events


async def test_chat_text_reply_streams_tokens_and_saves_history(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([say("What would you like to eat?")])

    events = await chat(client, headers, message="I'm hungry")

    conversation_id = named(events, "conversation")[0]["conversation_id"]
    assert named(events, "token") == [{"text": "What would you like to eat?"}]
    done = named(events, "done")[0]
    assert done["tool_calls"] == 0
    assert done["usage"]["prompt_tokens"] == 100
    assert done["model"] == settings.llm_model
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert history == [
        {"role": "user", "content": "I'm hungry"},
        {"role": "assistant", "content": "What would you like to eat?"},
    ]


async def test_chat_context_block_carries_profile_and_cart(client, script) -> None:
    headers = await eval_headers(client, diet="jain", city="Mumbai")
    llm = script([say("ok")])

    await chat(client, headers, message="hi")

    context = llm.seen[0][1]["content"]
    assert context.startswith("Context from the server")
    assert '"diet":"jain"' in context and '"city":"Mumbai"' in context
    assert "Cart:" in context and "IST" in context


async def test_I11_preview_then_yes_places_order(client, script) -> None:
    headers, events = await previewed(client, script)
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    assert named(events, "cart")[0]["total"] == 343
    assert named(events, "preview")[0]["total"] == 343

    script(
        [lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]), say("Placed!")]
    )
    events = await chat(client, headers, conversation_id=conversation_id, message="yes")

    order = named(events, "order")[0]
    assert order["status"] == "PLACED" and order["total"] == 343
    assert len(await order_rows(client, headers)) == 1


async def test_I11_confirm_button_places_order(client, script) -> None:
    headers, events = await previewed(client, script)
    conversation_id = named(events, "conversation")[0]["conversation_id"]

    script(
        [lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]), say("Placed!")]
    )
    events = await chat(client, headers, conversation_id=conversation_id, confirm=True)

    assert named(events, "order")


async def test_I11_gate_blocks_place_in_the_same_turn_as_preview(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script(
        [
            use(("add_to_cart", {"dish_id": "D0001"})),
            use(("preview_order", {})),
            lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]),
            say("Shall I place it?"),
        ]
    )

    events = await chat(client, headers, message="yes")

    blocked = [r for r in named(events, "tool_result") if r["name"] == "place_order"][0]
    assert not blocked["ok"] and "GATE" in blocked["summary"]
    assert not named(events, "order")
    assert await order_rows(client, headers) == []


async def test_I11_gate_blocks_place_without_a_plain_yes(client, script) -> None:
    headers, events = await previewed(client, script)
    conversation_id = named(events, "conversation")[0]["conversation_id"]

    llm = script(
        [lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]), say("Okay.")]
    )
    events = await chat(
        client, headers, conversation_id=conversation_id, message="yes but make it two"
    )

    assert not named(events, "order")
    assert BLOCKED in llm.seen[1][-1]["content"]
    assert await order_rows(client, headers) == []


async def test_chat_tool_error_reaches_the_model_as_json(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru", allergens=["peanut"])
    llm = script([use(("add_to_cart", {"dish_id": "D0156"})), say("That has peanuts.")])

    events = await chat(client, headers, message="add D0156")

    assert named(events, "tool_result")[0]["ok"] is False
    assert not named(events, "cart")
    assert '"ALLERGEN_VIOLATION"' in llm.seen[1][-1]["content"]
