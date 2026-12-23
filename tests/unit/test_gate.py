import json

import pytest

from app.agent.gate import (
    BLOCKED_AMOUNT,
    BLOCKED_BARE,
    amount_due,
    check_place,
    confirmation_kind,
    means_everything,
)

PREVIEW_ID = "11111111-1111-1111-1111-111111111111"


def call(call_id: str, name: str, args: dict | None = None) -> dict:
    function = {"name": name, "arguments": json.dumps(args or {})}
    tool_call = {"id": call_id, "type": "function", "function": function}
    return {"role": "assistant", "tool_calls": [tool_call]}


def result(call_id: str, body: dict) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(body)}


def previewed() -> list[dict]:
    return [
        {"role": "user", "content": "one masala dosa"},
        call("c1", "add_to_cart", {"dish_id": "D0001"}),
        result("c1", {"lines": [], "total": 343}),
        call("c2", "preview_order"),
        result("c2", {"confirmation_id": PREVIEW_ID, "total": 343}),
        {"role": "assistant", "content": "Total ₹343. Shall I place this order?"},
    ]


PLACE = {"confirmation_id": PREVIEW_ID}


def allows_place(history, turn, user_message, confirm, args, pending=PREVIEW_ID) -> bool:
    return check_place(history, turn, user_message, confirm, pending, args) is None


def high_value_preview() -> list[dict]:
    body = {"confirmation_id": PREVIEW_ID, "total": 2280, "requires_amount_ack": True}
    return [
        {"role": "user", "content": "10 biryanis"},
        call("c1", "preview_order"),
        result("c1", body),
        {"role": "assistant", "content": "Total ₹2280. Please confirm the amount."},
    ]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("yes", "bare"),
        ("Yes!", "bare"),
        ("y", "bare"),
        ("ok", "bare"),
        ("okay.", "bare"),
        ("sure", "bare"),
        ("go ahead", "bare"),
        ("haan", "bare"),
        ("theek hai", "bare"),
        ("kar do", "bare"),
        ("  YES  ", "bare"),
        ("ok 2280", "bare"),
        ("yes please", "bare"),
        ("yes pls", "bare"),
        ("haan ji", "bare"),
        ("ji haan", "bare"),
        ("okay yes", "bare"),
        ("ha kar do", "bare"),
        ("sure, go ahead", "bare"),
        ("हाँ", "bare"),
        ("हां", "bare"),
        ("जी हाँ", "bare"),
        ("yes please 2280", "bare"),
        ("place this order", "explicit"),
        ("yes place this order", "explicit"),
        ("yes please, place it", "explicit"),
        ("place it please", "explicit"),
        ("confirm", "explicit"),
        ("place it", "explicit"),
        ("Place the order.", "explicit"),
        ("order kar do", "explicit"),
        ("yes, place it", "explicit"),
        ("haan, order kar do", "explicit"),
        ("yes, confirm ₹2280", "explicit"),
        ("yes confirm rs 2,280", "explicit"),
        ("confirm 2280", "explicit"),
        ("haan 2280", "bare"),
        ("₹2,280", "amount"),
        ("2280", "amount"),
    ],
)
def test_I11_confirmations_are_bare_or_explicit(text: str, kind: str) -> None:
    assert confirmation_kind(text) == kind


@pytest.mark.parametrize(
    "text",
    [
        "yes but make it two",
        "no",
        "yes, and add a coke",
        "maybe",
        "what is the total?",
        "",
        "yesterday",
        "ok wait",
        "yes but add 2",
        "yes, 2 more",
        "yes 2",
        "ok, 10",
        "10",
        "₹2,280 is too much",
        "yes and add a coke",
        "ok what about dessert",
        "yes please make it two",
        "haan ji do kar do",
        "please",
        "ji",
        "haha",
        "place this order for two",
        "हाँ लेकिन दो",
    ],
)
def test_I11_anything_else_is_not_a_confirmation(text: str) -> None:
    assert confirmation_kind(text) is None


def test_I11_bare_yes_needs_the_runtimes_question_about_this_bill() -> None:
    assert allows_place(previewed(), [], "yes", False, PLACE, pending=PREVIEW_ID)
    assert check_place(previewed(), [], "yes", False, None, PLACE) == BLOCKED_BARE
    other = "22222222-2222-2222-2222-222222222222"
    assert check_place(previewed(), [], "haan", False, other, PLACE) == BLOCKED_BARE


def test_I11_explicit_phrase_or_button_needs_no_runtime_question() -> None:
    assert allows_place(previewed(), [], "place it", False, PLACE, pending=None)
    assert allows_place(previewed(), [], "yes, order kar do", False, PLACE, pending=None)
    assert allows_place(previewed(), [], "", True, PLACE, pending=None)


def test_I11_yes_after_preview_allows_place() -> None:
    assert allows_place(previewed(), [], "yes", False, PLACE)


def test_I11_confirm_button_allows_place_without_text() -> None:
    assert allows_place(previewed(), [], "", True, PLACE)


def test_I11_no_confirmation_blocks() -> None:
    assert not allows_place(previewed(), [], "yes but make it two", False, PLACE)


def test_I11_no_preview_blocks() -> None:
    history = previewed()[:3] + [{"role": "assistant", "content": "Added. Anything else?"}]
    assert not allows_place(history, [], "yes", False, PLACE)


def test_I11_cart_change_after_preview_in_history_blocks() -> None:
    history = previewed() + [
        {"role": "user", "content": "make it two"},
        call("c3", "update_cart_item", {"dish_id": "D0001", "quantity": 2}),
        result("c3", {"total": 686}),
        {"role": "assistant", "content": "Done, two dosas."},
    ]
    assert not allows_place(history, [], "yes", False, PLACE)


def test_I11_cart_change_in_this_turn_blocks() -> None:
    turn = [call("c3", "add_to_cart", {"dish_id": "D0002"}), result("c3", {"total": 600})]
    assert not allows_place(previewed(), turn, "yes", False, PLACE)


def test_I11_preview_made_in_this_turn_was_never_shown_so_it_blocks() -> None:
    history = previewed()[:3] + [{"role": "assistant", "content": "Added."}]
    turn = [call("c2", "preview_order"), result("c2", {"confirmation_id": PREVIEW_ID})]
    assert not allows_place(history, turn, "yes", False, PLACE)


def test_I11_failed_cart_change_does_not_invalidate_the_preview() -> None:
    turn = [
        call("c3", "add_to_cart", {"dish_id": "D0156"}),
        result("c3", {"error": {"code": "ALLERGEN_VIOLATION", "message": "m", "hint": "h"}}),
    ]
    assert allows_place(previewed(), turn, "yes", False, PLACE)


def test_I11_confirmation_id_mismatch_blocks() -> None:
    other = {"confirmation_id": "22222222-2222-2222-2222-222222222222"}
    assert not allows_place(previewed(), [], "yes", False, other)


def test_I11_failed_preview_does_not_count() -> None:
    history = previewed()[:3] + [
        call("c2", "preview_order"),
        result("c2", {"error": {"code": "RESTAURANT_CLOSED", "message": "m", "hint": "h"}}),
        {"role": "assistant", "content": "It closed."},
    ]
    assert not allows_place(history, [], "yes", False, PLACE)


def test_I11_newer_preview_wins() -> None:
    newer = "33333333-3333-3333-3333-333333333333"
    history = previewed() + [
        {"role": "user", "content": "make it two"},
        call("c3", "update_cart_item", {"dish_id": "D0001", "quantity": 2}),
        result("c3", {"total": 686}),
        call("c4", "preview_order"),
        result("c4", {"confirmation_id": newer, "total": 686}),
        {"role": "assistant", "content": "Total ₹686. Shall I place it?"},
    ]
    assert allows_place(history, [], "yes", False, {"confirmation_id": newer}, pending=newer)
    assert not allows_place(history, [], "yes", False, PLACE)


def test_I11_preview_from_an_older_turn_blocks() -> None:
    history = previewed() + [
        {"role": "user", "content": "is it spicy?"},
        {"role": "assistant", "content": "Mild. Want a drink with it?"},
    ]
    assert not allows_place(history, [], "ok", False, PLACE)


def test_I11_repeated_call_ids_still_see_the_cart_change() -> None:
    history = previewed()[:-1] + [
        call("c0", "update_cart_item", {"dish_id": "D0001", "quantity": 2}),
        result("c0", {"total": 686}),
        call("c0", "view_cart"),
        result("c0", {"total": 686}),
        {"role": "assistant", "content": "Updated. Shall I place it?"},
    ]
    assert not allows_place(history, [], "yes", False, PLACE)


def test_I3_high_value_needs_the_exact_total_in_the_reply() -> None:
    history = high_value_preview()
    assert allows_place(history, [], "yes, confirm ₹2280", False, PLACE)
    assert allows_place(history, [], "yes 2,280", False, PLACE)
    assert check_place(history, [], "yes", False, PREVIEW_ID, PLACE) == BLOCKED_AMOUNT
    assert check_place(history, [], "yes", False, None, PLACE) == BLOCKED_BARE
    assert allows_place(history, [], "yes, confirm ₹2280", False, PLACE, pending=None)
    assert not allows_place(history, [], "yes, confirm ₹100", False, PLACE)


def test_I3_high_value_place_button_needs_no_typed_amount() -> None:
    assert allows_place(high_value_preview(), [], "", True, PLACE)


CONFIRMS_2280 = ["confirm 2280", "yes 2280", "haan 2280", "₹2,280", "yes, confirm ₹2280"]


@pytest.mark.parametrize("text", CONFIRMS_2280)
def test_I3_the_exact_amount_confirms_a_high_bill(text: str) -> None:
    assert allows_place(high_value_preview(), [], text, False, PLACE)
    assert amount_due(high_value_preview(), text, PREVIEW_ID) is None


@pytest.mark.parametrize(
    "text",
    ["yes", "haan", "yes please", "place this order", "yes 2000", "confirm 228", "₹2,281"],
)
def test_I3_anything_less_than_the_exact_amount_is_answered_by_the_app(text: str) -> None:
    assert check_place(high_value_preview(), [], text, False, PREVIEW_ID, PLACE) == BLOCKED_AMOUNT
    assert amount_due(high_value_preview(), text, PREVIEW_ID)["total"] == 2280


def test_I3_the_app_answers_only_about_the_bill_it_just_asked_about() -> None:
    assert amount_due(high_value_preview(), "yes", None) is None
    assert amount_due(high_value_preview(), "make it two", PREVIEW_ID) is None
    assert amount_due(previewed(), "yes", PREVIEW_ID) is None


def test_I3_the_bill_still_stands_after_the_apps_reminder() -> None:
    reminded = high_value_preview() + [
        {"role": "user", "content": "yes"},
        {"role": "assistant", "content": "This order is above ₹2,000."},
    ]
    assert allows_place(reminded, [], "confirm 2280", False, PLACE)
    assert allows_place(reminded, [], "", True, PLACE)
    assert amount_due(reminded, "yes", PREVIEW_ID)["total"] == 2280
    assert not allows_place(reminded, [], "confirm 2280", False, PLACE, pending=None)
    changed = reminded[:4] + [call("c9", "clear_cart"), result("c9", {"lines": []})] + reminded[4:]
    assert not allows_place(changed, [], "confirm 2280", False, PLACE)


@pytest.mark.parametrize("text", ["yes 500", "confirm 344", "₹343", "500"])
def test_I11_a_wrong_or_lone_amount_never_orders_a_small_bill(text: str) -> None:
    assert not allows_place(previewed(), [], text, False, PLACE)


def test_I11_the_right_amount_with_a_yes_orders_a_small_bill() -> None:
    assert allows_place(previewed(), [], "yes 343", False, PLACE)


@pytest.mark.parametrize(
    "text",
    [
        "clear my cart",
        "Please empty the cart.",
        "clear everything",
        "remove everything",
        "remove all of them",
        "delete all items please",
        "sab hata do",
        "sab kuch hatao",
        "cart khali karo",
        "poora cart clear kar do",
        "start over",
        "let's start again",
        "clear the cart and get me a dosa",
        "everything",
        "सब हटा दो",
    ],
)
def test_clear_cart_wording_that_means_everything(text: str) -> None:
    assert means_everything(text, 3)


@pytest.mark.parametrize(
    "text",
    [
        "remove it",
        "remove that",
        "hata do",
        "isko hata do",
        "remove the dosa from my cart",
        "remove all the paneer dishes",
        "sab paneer hata do",
        "clear everything except the dosa",
        "remove everything but the rice",
        "don't clear my cart",
        "cart mat khali karo",
        "make it two",
        "yes",
        "everything looks good",
        "both",
    ],
)
def test_clear_cart_wording_that_does_not_mean_everything(text: str) -> None:
    assert not means_everything(text, 3)


@pytest.mark.parametrize("text", ["both", "remove both", "dono hata do"])
def test_both_means_everything_only_with_two_dishes(text: str) -> None:
    assert means_everything(text, 2) and not means_everything(text, 3)
