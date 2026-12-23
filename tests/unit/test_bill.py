import json

import pytest

from app.agent.bill import OVER_BUDGET, Speech, bill_text, missing_note

PREVIEW = {
    "lines": [
        {"name": "Masala Dosa", "quantity": 2, "line_total": 686},
        {"name": "Filter Coffee", "quantity": 1, "line_total": 60},
    ],
    "total": 746,
    "eta_minutes": 38,
    "restaurant_name": "Tiffin Co",
    "delivery_address": {"text": "12 MG Road"},
    "over_budget": False,
    "requires_amount_ack": False,
    "warnings": [],
}


def test_bill_shows_every_item_the_total_eta_and_address() -> None:
    assert bill_text(PREVIEW) == (
        "2 x Masala Dosa: ₹686\n"
        "1 x Filter Coffee: ₹60\n"
        "Total ₹746 from Tiffin Co, about 38 minutes to 12 MG Road.\n\n"
        "Place this order for ₹746? (yes / haan)"
    )


def test_bill_shows_warnings_in_plain_words() -> None:
    warning = "CROSS_CITY: Tiffin Co is in Pune but the delivery address is in Delhi."
    text = bill_text(PREVIEW | {"warnings": [warning], "over_budget": True})
    assert "\nTiffin Co is in Pune but the delivery address is in Delhi.\n" in text
    assert "CROSS_CITY" not in text and OVER_BUDGET in text


def test_bill_above_the_limit_asks_for_the_exact_total() -> None:
    text = bill_text(PREVIEW | {"total": 2058, "requires_amount_ack": True})
    assert text.endswith('reply "confirm 2058" or tap Place order.')
    assert "(yes / haan)" not in text


def spoken(text: str, size: int, drop: bool) -> tuple[list[str], str]:
    speech = Speech()
    pieces = [speech.feed(text[i : i + size]) for i in range(0, len(text), size)]
    pieces.append(speech.finish(drop))
    assert "".join(pieces) == speech.shown
    return [piece for piece in pieces if piece], speech.shown


@pytest.mark.parametrize("size", [1, 7, 500])
@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("Paneer was out, so I took tofu. Want a drink too?", "Paneer was out, so I took tofu. "),
        ("Want a drink? The dosa is mild.", "The dosa is mild."),
        ("Shall I place it for Rs. 343? It is mild.", "It is mild."),
        ("Here you go!\nWant a drink too? 🥤", "Here you go!\n🥤"),
        ("No jeera rice today.", "No jeera rice today."),
        ("Want a drink too?", ""),
    ],
)
def test_only_sentences_with_a_question_mark_are_dropped(size, text, kept) -> None:
    assert spoken(text, size, drop=True)[1] == kept


@pytest.mark.parametrize("size", [1, 7, 500])
def test_other_replies_are_shown_word_for_word_in_order(size) -> None:
    text = "Two places have it. Which one? Both are open.\nRs. 200 or less."
    assert spoken(text, size, drop=False)[1] == text


def test_finished_sentences_stream_before_the_reply_ends() -> None:
    speech = Speech()
    assert speech.feed("Looking now. Found") == "Looking now. "
    assert speech.feed(" it. Want one? Yes. ") == "Found it. "


def test_dropped_sentences_are_remembered_in_order() -> None:
    speech = Speech()
    speech.feed("Tofu it is. Is that okay? Mild. Want a drink")
    speech.finish(drop_questions=True)
    assert speech.dropped == ["Is that okay?"]


@pytest.mark.parametrize("size", [1, 7, 500])
def test_a_reply_can_end_at_its_first_question(size) -> None:
    text = "Hello! Which dish do you want two of? I can show menus.\nOr a drink? Let me know!"
    speech = Speech()
    pieces = [speech.feed(text[i : i + size]) for i in range(0, len(text), size)]
    pieces.append(speech.finish(drop_questions=False, first_question_only=True))
    assert "".join(pieces) == speech.shown == "Hello! Which dish do you want two of?"
    assert speech.dropped == ["I can show menus.", "Or a drink?", "Let me know!"]


def test_a_reply_without_a_question_is_not_cut() -> None:
    speech = Speech()
    shown = speech.feed("Hello! Tell me what you want.")
    assert shown + speech.finish(False, True) == "Hello! Tell me what you want."
    assert speech.dropped == []


def tool(name: str, args: dict, body: dict, call_id: str = "c1") -> list[dict]:
    function = {"name": name, "arguments": json.dumps(args)}
    return [
        {"role": "assistant", "tool_calls": [{"id": call_id, "function": function}]},
        {"role": "tool", "tool_call_id": call_id, "content": json.dumps(body)},
    ]


def search(args: dict, results: int = 0, hidden: tuple[str, ...] = ()) -> list[dict]:
    reasons = [{"reason": reason, "count": 1} for reason in hidden]
    return tool("search_restaurants", args, {"results": [{}] * results, "hidden_matches": reasons})


BILL_HAS = "so this bill has Masala Dosa, Filter Coffee."


def test_missing_note_names_what_was_not_found_and_what_was_picked() -> None:
    turn = search({"query": "paneer dosa"}) + search({"query": "dosa"}, results=2)
    assert missing_note([], turn, PREVIEW) == f'I couldn\'t find "paneer dosa", {BILL_HAS}'


def test_missing_note_says_when_the_profile_hid_it() -> None:
    turn = search({"query": "egg curry"}, hidden=("contains egg", "not veg"))
    assert missing_note([], turn, PREVIEW) == (
        f'"egg curry" doesn\'t fit your profile (contains egg, not veg), {BILL_HAS}'
    )


def test_missing_note_uses_the_cuisine_when_there_was_no_query() -> None:
    turn = search({"cuisine": "Chinese"})
    assert missing_note([], turn, PREVIEW).startswith('I couldn\'t find "Chinese"')


def test_missing_note_remembers_a_failed_search_from_the_turn_before() -> None:
    history = search({"query": "chicken biryani"})
    assert '"chicken biryani"' in missing_note(history, [], PREVIEW)


def test_missing_note_forgets_searches_from_before_the_last_bill() -> None:
    history = search({"query": "chicken biryani"})
    history += tool("preview_order", {}, {"confirmation_id": "x"})
    assert missing_note(history, [], PREVIEW) == ""


def test_missing_note_ignores_what_was_found_later_or_is_on_the_bill() -> None:
    retried = search({"query": "Idli", "max_price": 50}) + search({"query": "idli"}, results=1)
    assert missing_note([], retried, PREVIEW) == ""
    assert missing_note([], search({"query": "masala dosa", "max_eta_minutes": 5}), PREVIEW) == ""


def test_missing_note_ignores_failed_or_unnamed_searches() -> None:
    failed = tool("search_restaurants", {"query": "idli"}, {"error": {"code": "X"}})
    assert missing_note([], failed + search({"max_price": 50}), PREVIEW) == ""
