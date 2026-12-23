import httpx
import pytest
from openai import APIConnectionError, RateLimitError

from app.agent.bill import NAMED_DISH_FOUND
from app.agent.gate import BLOCKED
from app.agent.loop import EMPTY_REPLY, OVER_LIMIT
from app.agent.prompt import NOTHING_TO_REFER_TO
from app.api.chat import TURN_FAILED
from app.config import settings
from tests.api.chat_helpers import chat, last_preview_id, named, say, script, use
from tests.api.helpers import add_item, eval_headers

__all__ = ["script"]


async def order_rows(client, headers) -> list:
    return (await client.get("/api/orders", headers=headers)).json()


async def previewed(client, script):
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script(
        [
            use(("add_to_cart", {"dish_id": "D0001"})),
            use(("preview_order", {})),
            say("Total ₹343."),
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
    assert "Usual: none" in context


async def test_G2_context_block_carries_the_usual_order(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    await add_item(client, headers, "D0001")
    pv = (await client.post("/api/orders/preview", headers=headers)).json()
    await client.post(
        "/api/orders", json={"confirmation_id": pv["confirmation_id"]}, headers=headers
    )
    usual = (await client.get("/api/me/usual", headers=headers)).json()
    llm = script([say("ok")])

    await chat(client, headers, message="the usual please")

    context = llm.seen[0][1]["content"]
    usual_line = next(line for line in context.splitlines() if line.startswith("Usual: "))
    assert usual["dish_name"] in usual_line and usual["restaurant_name"] in usual_line
    assert '"dish_id":"D0001"' in usual_line
    assert NOTHING_TO_REFER_TO not in context


async def test_M4_3_nothing_to_refer_to_until_a_tool_has_run(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    search = use(("search_restaurants", {"query": "dosa"}))
    llm = script([say("Hello! Hungry?"), search, say("Try a dosa?"), say("Which one?")])

    events = await chat(client, headers, message="hi")
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    await chat(client, headers, conversation_id=conversation_id, message="any dosa?")
    await chat(client, headers, conversation_id=conversation_id, message="double it")

    first, after_hi, _, after_search = [seen[1]["content"] for seen in llm.seen]
    assert first.endswith(NOTHING_TO_REFER_TO)
    assert after_hi.endswith(NOTHING_TO_REFER_TO)
    assert NOTHING_TO_REFER_TO not in after_search


def spoken(events) -> str:
    return "".join(token["text"] for token in named(events, "token"))


CHATTY = "Two of which dish? Dosa Hub is open. Or a drink?"
QUESTION_LAST = "Dosa Hub is open. Two of which dish?"


@pytest.mark.parametrize("tools", [[], [use(("search_restaurants", {}))]])
async def test_M4_3_with_nothing_to_refer_to_the_question_comes_last(
    client, script, caplog, tools
) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([*tools, say(CHATTY)])

    events = await chat(client, headers, message="make it two")

    assert spoken(events) == QUESTION_LAST
    assert "Or a drink?" in caplog.text
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert history[-1]["content"] == QUESTION_LAST


async def test_M4_3_the_reply_is_untouched_with_a_cart_or_after_a_cart_change(
    client, script
) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    add, clear = ("add_to_cart", {"dish_id": "D0001"}), ("clear_cart", {})
    script([use(add, clear), say(CHATTY)])
    assert spoken(await chat(client, headers, message="hello")) == CHATTY

    await add_item(client, headers, "D0001")
    script([say(CHATTY)])
    assert spoken(await chat(client, headers, message="make it two")) == CHATTY


async def cart_names(client, headers) -> list[str]:
    return [
        line["name"] for line in (await client.get("/api/cart", headers=headers)).json()["lines"]
    ]


async def test_an_unclear_remove_never_empties_a_cart_of_two(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Chennai")
    await add_item(client, headers, "D0128")
    await add_item(client, headers, "D0129")
    before = await cart_names(client, headers)
    llm = script([use(("clear_cart", {})), say("Which one?")])

    events = await chat(client, headers, message="remove it")

    assert len(before) == 2 and await cart_names(client, headers) == before
    result = named(events, "tool_result")[0]
    assert result["name"] == "clear_cart" and result["ok"] is False
    told = llm.seen[1][-1]["content"]
    assert all(name in told for name in before)
    assert "Ask which one" in told and "replace_cart" in told


async def test_clear_cart_runs_when_the_user_means_everything(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Chennai")
    await add_item(client, headers, "D0128")
    await add_item(client, headers, "D0129")
    script([use(("clear_cart", {})), say("Done.")])

    await chat(client, headers, message="remove everything")

    assert await cart_names(client, headers) == []


async def test_clear_cart_runs_on_a_single_dish(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Chennai")
    await add_item(client, headers, "D0128")
    script([use(("clear_cart", {})), say("Done.")])

    await chat(client, headers, message="remove it")

    assert await cart_names(client, headers) == []


SEARCH_DOSA = use(("search_restaurants", {"query": "masala dosa"}))
OPTIONS = "Here are two places. Which one do you want?"


async def test_a_named_dish_is_billed_in_the_same_turn_instead_of_listed(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    add = use(("add_to_cart", {"dish_id": "D0001", "quantity": 3}), ("preview_order", {}))
    llm = script([SEARCH_DOSA, say(OPTIONS), add])

    events = await chat(client, headers, message="3 masala dosas for my team")

    assert OPTIONS not in spoken(events)
    assert named(events, "preview")[-1]["lines"][0]["quantity"] == 3
    assert NAMED_DISH_FOUND in llm.seen[1][-1]["content"]
    assert llm.seen[2][-2]["content"] == OPTIONS
    assert NAMED_DISH_FOUND in llm.seen[2][-1]["content"]
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    later = script([say("ok")])
    await chat(client, headers, conversation_id=conversation_id, message="hm")
    assert NAMED_DISH_FOUND not in str(later.seen[0])


async def test_a_plain_text_tool_error_after_the_search_does_not_end_the_chat(
    client, script
) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    bad_menu = use(("get_menu", {"restaurant_id": "nope"}))
    add = use(("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {}))
    script([SEARCH_DOSA, bad_menu, add])

    events = await chat(client, headers, message="masala dosa")

    assert not named(events, "error") and named(events, "preview")


async def test_a_second_listing_is_shown_so_the_turn_always_ends(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    llm = script([SEARCH_DOSA, say(OPTIONS), say(OPTIONS)])

    events = await chat(client, headers, message="masala dosa")

    assert spoken(events) == OPTIONS and len(llm.seen) == 3


async def test_a_question_about_a_dish_is_simply_answered(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    llm = script([SEARCH_DOSA, say("It is mild.")])

    events = await chat(client, headers, message="is the masala dosa spicy?")

    assert spoken(events) == "It is mild." and len(llm.seen) == 2


async def test_M4_3_a_cart_item_is_something_to_refer_to(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    await add_item(client, headers, "D0001")
    llm = script([say("ok")])

    await chat(client, headers, message="double it")

    assert NOTHING_TO_REFER_TO not in llm.seen[0][1]["content"]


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
    headers, events = await previewed(client, script)
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    script(
        [
            use(("add_to_cart", {"dish_id": "D0001", "quantity": 2})),
            lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]),
            say("Shall I place it?"),
        ]
    )

    events = await chat(client, headers, conversation_id=conversation_id, message="yes")

    blocked = [r for r in named(events, "tool_result") if r["name"] == "place_order"][0]
    assert not blocked["ok"] and "GATE" in blocked["summary"]
    assert not named(events, "order")
    assert await order_rows(client, headers) == []


async def test_llm_rate_limit_says_so_and_keeps_the_cart(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    response = httpx.Response(429, request=httpx.Request("POST", "https://llm.invalid"))

    def limited(messages):
        raise RateLimitError("quota", response=response, body=None)

    script([use(("add_to_cart", {"dish_id": "D0001"})), limited])
    events = await chat(client, headers, message="one masala dosa")

    assert named(events, "error") == [{"message": OVER_LIMIT}]
    cart = (await client.get("/api/cart", headers=headers)).json()
    assert [(line["dish_id"], line["quantity"]) for line in cart["lines"]] == [("D0001", 1)]


async def test_I11_order_is_kept_when_the_llm_fails_after_placing(client, script) -> None:
    headers, events = await previewed(client, script)
    conversation_id = named(events, "conversation")[0]["conversation_id"]

    def broken(messages):
        raise APIConnectionError(request=httpx.Request("POST", "https://llm.invalid"))

    script([lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]), broken])
    events = await chat(client, headers, conversation_id=conversation_id, message="yes")
    assert named(events, "order") and named(events, "error")

    llm = script(
        [lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]), say("ok")]
    )
    await chat(client, headers, conversation_id=conversation_id, message="yes")

    assert any('"order_id"' in (m.get("content") or "") for m in llm.seen[0])
    assert len(await order_rows(client, headers)) == 1


async def test_I11_order_is_kept_when_the_turn_fails_after_placing(client, script) -> None:
    headers, events = await previewed(client, script)
    conversation_id = named(events, "conversation")[0]["conversation_id"]

    def broken(messages):
        raise ValueError("unreadable stream chunk")

    script([lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]), broken])
    events = await chat(client, headers, conversation_id=conversation_id, message="yes")
    assert named(events, "order") and named(events, "error") == [{"message": TURN_FAILED}]

    llm = script([say("Your order is placed.")])
    await chat(client, headers, conversation_id=conversation_id, message="did it go through?")

    assert any('"order_id"' in (m.get("content") or "") for m in llm.seen[0])
    history = (await client.get(f"/api/chat/{conversation_id}", headers=headers)).json()
    assert {"role": "assistant", "content": TURN_FAILED} in history


async def test_chat_bad_tool_arguments_reach_the_model_and_turn_finishes(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([use(("place_order", [1])), say("Sorry.")])

    events = await chat(client, headers, message="order")

    result = named(events, "tool_result")[0]
    assert not result["ok"] and "BAD_ARGUMENTS" in result["summary"]
    assert named(events, "done")
    assert await order_rows(client, headers) == []


async def test_chat_empty_llm_reply_gets_an_apology(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([say("")])

    events = await chat(client, headers, message="hi")

    assert named(events, "token") == [{"text": EMPTY_REPLY}]
    assert named(events, "done")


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


async def test_I11_runtime_previews_a_cart_change_the_model_left_unpreviewed(
    client, script
) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    llm = script([use(("add_to_cart", {"dish_id": "D0001"})), say("Added. Proceed?")])

    events = await chat(client, headers, message="one masala dosa")

    assert [call["name"] for call in named(events, "tool_call")] == [
        "add_to_cart",
        "preview_order",
    ]
    assert named(events, "preview")[0]["total"] == 343
    assert "confirmation_id" in llm.seen[1][-1]["content"]
    conversation_id = named(events, "conversation")[0]["conversation_id"]
    script(
        [lambda m: ("", [("place_order", {"confirmation_id": last_preview_id(m)})]), say("Placed!")]
    )
    events = await chat(client, headers, conversation_id=conversation_id, confirm=True)
    assert named(events, "order")[0]["status"] == "PLACED"


async def test_runtime_preview_skips_batches_already_previewed_or_left_empty(
    client, script
) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([use(("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {})), say("Place it?")])
    events = await chat(client, headers, message="one masala dosa")
    assert len(named(events, "preview")) == 1

    script([use(("clear_cart", {})), say("Cleared.")])
    events = await chat(client, headers, message="clear my cart")
    assert named(events, "preview") == []


async def test_runtime_preview_reruns_when_the_cart_changes_after_the_models_preview(
    client, script
) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script(
        [
            use(
                ("add_to_cart", {"dish_id": "D0001"}),
                ("preview_order", {}),
                ("update_cart_item", {"dish_id": "D0001", "quantity": 2}),
            ),
            say("Place it?"),
        ]
    )

    events = await chat(client, headers, message="two masala dosas")

    names = [call["name"] for call in named(events, "tool_call")]
    assert names == ["add_to_cart", "preview_order", "update_cart_item", "preview_order"]
    previews = named(events, "preview")
    assert len(previews) == 2
    assert previews[-1]["total"] == 2 * previews[0]["total"]


async def test_runtime_preview_skips_a_failed_cart_change(client, script) -> None:
    headers = await eval_headers(client, diet="veg", city="Bengaluru")
    script([use(("add_to_cart", {"dish_id": "D9999"})), say("That dish doesn't exist.")])

    events = await chat(client, headers, message="add D9999")

    assert [call["name"] for call in named(events, "tool_call")] == ["add_to_cart"]
    assert named(events, "preview") == []
