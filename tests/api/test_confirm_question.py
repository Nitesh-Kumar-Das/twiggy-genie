import pytest

from app.agent.bill import bill_text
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


def tokens(events) -> str:
    return "".join(t["text"] for t in named(events, "token"))


def previewing(text: str = ""):
    return lambda messages: (text, [("preview_order", {})])


async def bill(client, script, said: str = "", quantity: int = 1):
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([use(("add_to_cart", {"dish_id": "D0001", "quantity": quantity})), previewing(said)])
    events = await chat(client, headers, message="masala dosa")
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    return headers, conversation_id, tokens(events)


async def answer(client, script, headers, conversation_id, message, ack=None):
    llm = script([place(ack), say("ok")])
    events = await chat(client, headers, conversation_id=conversation_id, message=message)
    return events, llm


async def test_I11_the_code_writes_the_bill_and_ends_the_turn(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    llm = script([use(("add_to_cart", {"dish_id": "D0001"})), previewing()])

    events = await chat(client, headers, message="masala dosa")

    shown = named(events, "preview")[-1]
    assert len(llm.seen) == 2 and named(events, "done")[0]["out_of_steps"] is False
    assert tokens(events) == bill_text(shown)
    assert tokens(events).endswith("Place this order for ₹343? (yes / haan)")
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert history[-1]["content"] == bill_text(shown)


@pytest.mark.parametrize("reply", ["yes", "haan", "place it"])
async def test_I11_confirming_the_bill_places_exactly_one_order(client, script, reply) -> None:
    headers, conversation_id, _ = await bill(client, script)

    events, _ = await answer(client, script, headers, conversation_id, reply)
    await answer(client, script, headers, conversation_id, reply)

    assert len(named(events, "order")) == 1 and await order_count(client, headers) == 1


async def test_I11_a_question_with_the_bill_is_not_shown_and_yes_orders(client, script) -> None:
    headers, conversation_id, text = await bill(
        client, script, "Paneer dosa is unavailable, so I picked masala dosa. Want a drink too?"
    )
    assert "drink" not in text
    assert text.startswith("Paneer dosa is unavailable, so I picked masala dosa.")

    events, _ = await answer(client, script, headers, conversation_id, "yes")

    assert named(events, "order") and await order_count(client, headers) == 1


async def test_I11_a_dropped_question_still_tells_the_user_about_the_substitution(
    client, script, caplog
) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    question = "Unicorn dosa isn't available, so I picked masala dosa, is that okay?"
    script(
        [
            use(("search_restaurants", {"query": "unicorn dosa"})),
            use(("add_to_cart", {"dish_id": "D0001"})),
            say(question),
        ]
    )

    events = await chat(client, headers, message="unicorn dosa")

    shown = named(events, "preview")[-1]
    picked = shown["lines"][0]["name"]
    assert tokens(events).strip() == (
        f'I couldn\'t find "unicorn dosa", so this bill has {picked}.\n{bill_text(shown)}'
    )
    assert question in caplog.text
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert history[-1]["content"] == tokens(events).strip()


async def test_I11_no_note_when_nothing_was_dropped(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    search = ("search_restaurants", {"query": "unicorn dosa"})
    script([use(search), use(("add_to_cart", {"dish_id": "D0001"})), previewing()])

    events = await chat(client, headers, message="unicorn dosa")

    assert tokens(events) == bill_text(named(events, "preview")[-1])


async def test_I11_a_reply_after_the_apps_own_preview_ends_with_the_bill(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    add = ("add_to_cart", {"dish_id": "D0001"})
    script([use(add), say("Paneer dosa is unavailable. Shall I place this?")])

    events = await chat(client, headers, message="paneer dosa")

    shown = bill_text(named(events, "preview")[-1])
    said = "Paneer dosa is unavailable."
    assert tokens(events) == f"{said} \n\n{shown}"
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert history[-1]["content"] == f"{said}\n\n{shown}"
    await answer(client, script, headers, conversation_id, "yes")
    assert await order_count(client, headers) == 1


async def test_I11_the_apps_own_preview_leaves_room_for_the_second_dish(client, script) -> None:
    headers = await eval_headers(client, diet="nonveg", city="Bengaluru")
    first, second = (("add_to_cart", {"dish_id": d}) for d in ("D0001", "D0002"))
    script([use(first), use(second), previewing()])

    events = await chat(client, headers, message="those two")

    assert len(named(events, "preview")[-1]["lines"]) == 2
    assert tokens(events) == bill_text(named(events, "preview")[-1])


async def test_I11_make_it_two_after_a_bill_shows_a_new_bill(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script)
    script([use(("update_cart_item", {"dish_id": "D0001", "quantity": 2}), ("preview_order", {}))])

    events = await chat(client, headers, conversation_id=conversation_id, message="make it two")

    assert tokens(events).endswith("Place this order for ₹686? (yes / haan)")
    assert await order_count(client, headers) == 0
    await answer(client, script, headers, conversation_id, "yes")
    orders = (await client.get("/api/orders", headers=headers)).json()
    assert [order["total"] for order in orders] == [686]


async def test_I11_a_failed_preview_continues_the_turn(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([previewing(), say("Your cart is empty. What would you like?")])

    events = await chat(client, headers, message="show my bill")

    assert tokens(events) == "Your cart is empty. What would you like?"


REMINDER = "This order is above ₹2,000. To place it, reply 'confirm 2058' or tap Place order."


@pytest.mark.parametrize(
    "reply", ["confirm 2058", "yes 2058", "haan 2058", "₹2,058", "yes, confirm 2058"]
)
async def test_I3_a_bill_above_2000_orders_on_the_exact_total(client, script, reply) -> None:
    headers, conversation_id, text = await bill(client, script, quantity=6)
    assert text.endswith('reply "confirm 2058" or tap Place order.')

    events, _ = await answer(client, script, headers, conversation_id, reply, ack=2058)

    assert named(events, "order")[0]["total"] == 2058
    assert await order_count(client, headers) == 1


@pytest.mark.parametrize("reply", ["yes", "haan", "place it", "yes 2000", "confirm 2085"])
async def test_I3_less_than_the_exact_total_gets_a_fixed_reply_without_the_model(
    client, script, reply
) -> None:
    headers, conversation_id, _ = await bill(client, script, quantity=6)

    events, llm = await answer(client, script, headers, conversation_id, reply, ack=2058)

    assert llm.seen == [] and tokens(events) == REMINDER
    done = named(events, "done")[0]
    assert done["usage"]["prompt_tokens"] == 0 and done["tool_calls"] == 0
    assert await order_count(client, headers) == 0
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert history[-1]["content"] == REMINDER


@pytest.mark.parametrize("body", [{"message": "confirm 2058"}, {"confirm": True}])
async def test_I3_the_exact_total_or_button_orders_after_two_reminders(
    client, script, body
) -> None:
    headers, conversation_id, _ = await bill(client, script, quantity=6)
    first = await chat(client, headers, conversation_id=conversation_id, message="yes")
    await chat(client, headers, conversation_id=conversation_id, message="haan")
    assert named(first, "preview")[0]["total"] == 2058
    script([place(2058), say("ok")])

    events = await chat(client, headers, conversation_id=conversation_id, **body)

    assert named(events, "order") and await order_count(client, headers) == 1


async def test_I3_a_cart_change_after_the_reminder_unbinds_the_bill(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script, quantity=6)
    await chat(client, headers, conversation_id=conversation_id, message="yes")
    method, url, body = CART_CHANGES["update"]
    await client.request(method, url, headers=headers, **body)

    events, _ = await answer(client, script, headers, conversation_id, "confirm 2058", ack=2058)

    assert not named(events, "order") and await order_count(client, headers) == 0


async def test_I11_runtime_question_lasts_one_user_turn(client, script) -> None:
    headers, conversation_id, _ = await bill(client, script)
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
    headers, conversation_id, _ = await bill(client, script)
    response = await client.request(method, url, headers=headers, **body)
    assert response.status_code == 200

    events, llm = await answer(client, script, headers, conversation_id, "yes")

    assert not named(events, "order") and await order_count(client, headers) == 0
    assert BLOCKED_BARE in llm.seen[1][-1]["content"]


async def bill_then_web_change(client, script):
    headers, conversation_id, _ = await bill(client, script)
    method, url, body = CART_CHANGES["update"]
    assert (await client.request(method, url, headers=headers, **body)).status_code == 200
    return headers, conversation_id


async def test_I11_blocked_bare_yes_ends_with_how_to_order(client, script) -> None:
    headers, conversation_id = await bill_then_web_change(client, script)

    events, _ = await answer(client, script, headers, conversation_id, "yes")

    assert tokens(events).endswith(HOW_TO_ORDER) and not named(events, "order")


async def test_I11_no_order_hint_once_the_cart_is_cleared(client, script) -> None:
    headers, conversation_id = await bill_then_web_change(client, script)
    script([place(), use(("clear_cart", {})), say("Cleared your cart.")])

    events = await chat(client, headers, conversation_id=conversation_id, message="yes")

    assert tokens(events) == "Cleared your cart."


async def test_I11_a_turn_that_fails_leaves_no_runtime_question(
    client, script, monkeypatch
) -> None:
    headers, conversation_id, _ = await bill(client, script)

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
    headers, conversation_id = await bill_then_web_change(client, script)
    script([place(), previewing()])

    events = await chat(client, headers, conversation_id=conversation_id, message="yes")

    assert tokens(events).endswith("Place this order for ₹686? (yes / haan)")
    assert not named(events, "order")
    await answer(client, script, headers, conversation_id, "yes")
    orders = (await client.get("/api/orders", headers=headers)).json()
    assert [order["total"] for order in orders] == [686]
