import pytest

from app.agent.gate import BLOCKED_BARE
from app.agent.loop import HOW_TO_ORDER
from app.api import chat as chat_api
from tests.api.chat_helpers import chat, last_preview_id, named, say, script, use
from tests.api.helpers import eval_headers

__all__ = ["script"]


def place(ack: int | None = None):
    def step(messages):
        args = {"confirmation_id": last_preview_id(messages)}
        if ack:
            args["acknowledge_total"] = ack
        return "", [("place_order", args)]

    return step


async def order_count(client, headers) -> int:
    return len((await client.get("/api/orders", headers=headers)).json())


async def bill(client, script, closing: str, quantity: int = 1):
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script(
        [
            use(("add_to_cart", {"dish_id": "D0001", "quantity": quantity})),
            use(("preview_order", {})),
            say(closing),
        ]
    )
    events = await chat(client, headers, message="masala dosa")
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    return headers, conversation_id, "".join(t["text"] for t in named(events, "token"))


async def answer(client, script, headers, conversation_id, message, ack=None):
    llm = script([place(ack), say("ok")])
    events = await chat(client, headers, conversation_id=conversation_id, message=message)
    return events, llm


async def test_I11_runtime_asks_when_the_bill_ends_without_a_question(client, script) -> None:
    headers, conversation_id, text = await bill(client, script, "Total ₹343.")

    assert text.endswith("Place this order for ₹343?")
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert history[-1]["content"].endswith("Place this order for ₹343?")


@pytest.mark.parametrize("reply", ["yes", "haan"])
async def test_I11_bare_yes_to_the_runtimes_question_places_the_order(
    client, script, reply
) -> None:
    headers, conversation_id, _ = await bill(client, script, "Total ₹343.")

    events, _ = await answer(client, script, headers, conversation_id, reply)

    assert named(events, "order") and await order_count(client, headers) == 1


async def test_I11_bare_yes_to_another_question_places_nothing(client, script) -> None:
    headers, conversation_id, text = await bill(client, script, "Total ₹343. Want a drink too?")
    assert text.endswith(HOW_TO_ORDER)

    events, llm = await answer(client, script, headers, conversation_id, "yes")

    assert not named(events, "order") and await order_count(client, headers) == 0
    assert BLOCKED_BARE in llm.seen[1][-1]["content"]


async def test_I11_place_it_after_another_question_places_the_order(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script, "Total ₹343. Want a drink too?")

    events, _ = await answer(client, script, headers, conversation_id, "place it")

    assert named(events, "order") and await order_count(client, headers) == 1


async def test_I11_I3_bare_yes_to_another_question_above_2000_places_nothing(
    client, script
) -> None:
    headers, conversation_id, _ = await bill(
        client, script, "Total ₹2058. Want a drink too?", quantity=6
    )

    events, _ = await answer(client, script, headers, conversation_id, "yes")

    assert not named(events, "order") and await order_count(client, headers) == 0


async def test_I3_runtime_question_above_2000_asks_for_the_exact_total(client, script) -> None:
    headers, conversation_id, text = await bill(client, script, "Total ₹2058.", quantity=6)
    assert text.endswith('reply "yes, confirm 2058" or tap Place order.')

    events, _ = await answer(
        client, script, headers, conversation_id, "yes, confirm 2058", ack=2058
    )

    assert named(events, "order") and await order_count(client, headers) == 1


async def test_I11_runtime_question_lasts_one_user_turn(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script, "Total ₹343.")
    script([say("It's mild.")])
    await chat(client, headers, conversation_id=conversation_id, message="is it spicy?")

    events, _ = await answer(client, script, headers, conversation_id, "yes")

    assert not named(events, "order") and await order_count(client, headers) == 0


CART_CHANGES = {
    "add": ("POST", "/api/cart/items", {"json": {"dish_id": "D0001", "quantity": 1}}),
    "update": ("PATCH", "/api/cart/items/D0001", {"json": {"quantity": 2}}),
    "clear": ("DELETE", "/api/cart", {}),
}


@pytest.mark.parametrize("change", CART_CHANGES.values(), ids=CART_CHANGES.keys())
async def test_I11_cart_change_outside_the_chat_unbinds_the_runtime_question(
    client, script, change
) -> None:
    method, url, body = change
    headers, conversation_id, _ = await bill(client, script, "Total ₹343.")
    response = await client.request(method, url, headers=headers, **body)
    assert response.status_code == 200

    events, llm = await answer(client, script, headers, conversation_id, "yes")

    assert not named(events, "order") and await order_count(client, headers) == 0
    assert BLOCKED_BARE in llm.seen[1][-1]["content"]


def tokens(events) -> str:
    return "".join(t["text"] for t in named(events, "token"))


async def test_I11_blocked_bare_yes_ends_with_how_to_order(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script, "Total ₹343. Shall I place it?")
    script([place(), say("It isn't placed yet.")])

    events = await chat(client, headers, conversation_id=conversation_id, message="yes")

    assert tokens(events).endswith(HOW_TO_ORDER) and not named(events, "order")


async def test_I11_no_order_hint_once_the_cart_is_cleared(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script, "Total ₹343. Want a drink too?")
    script([place(), use(("clear_cart", {})), say("Cleared your cart.")])

    events = await chat(client, headers, conversation_id=conversation_id, message="yes")

    assert HOW_TO_ORDER not in tokens(events)


async def test_I11_a_turn_that_fails_leaves_no_runtime_question(
    client, script, monkeypatch
) -> None:
    headers, conversation_id, _ = await bill(client, script, "Total ₹343.")

    async def broken(user):
        raise RuntimeError("usual order lookup failed")

    with monkeypatch.context() as patch:
        patch.setattr(chat_api.order_service, "usual", broken)
        failed = await chat(client, headers, conversation_id=conversation_id, message="hmm")
    assert named(failed, "error")

    events, llm = await answer(client, script, headers, conversation_id, "yes")

    assert not named(events, "order") and await order_count(client, headers) == 0
    assert BLOCKED_BARE in llm.seen[1][-1]["content"]


async def test_I11_blocked_yes_then_a_new_bill_binds_the_new_question(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script, "Total ₹343. Want a second dosa?")
    script([place(), use(("add_to_cart", {"dish_id": "D0001", "quantity": 1})), say("Added.")])

    events = await chat(client, headers, conversation_id=conversation_id, message="yes")

    total = named(events, "preview")[-1]["total"]
    assert total > 343 and tokens(events).endswith(f"Place this order for ₹{total}?")
    events, _ = await answer(client, script, headers, conversation_id, "yes")
    assert named(events, "order")
    orders = (await client.get("/api/orders", headers=headers)).json()
    assert [o["total"] for o in orders] == [total]
