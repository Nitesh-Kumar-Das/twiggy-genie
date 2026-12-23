import json

import pytest

from app.agent.bill import OVER_BUDGET, Speech, bill_text, missing_note, named_dish_found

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
@pytest.mark.parametrize(
    ("text", "shown", "dropped"),
    [
        (
            "Hello! Which dish do you want two of? I can show menus. Or a drink? Tell me!",
            "Hello! I can show menus. Tell me! Which dish do you want two of?",
            ["Or a drink?"],
        ),
        (
            "Two of what?\n\nPopular places:\n* Dosa Hub\n* Biryani Co\n",
            "Popular places:\n* Dosa Hub\n* Biryani Co\n\nTwo of what?",
            [],
        ),
        ("آپ کیا چاہیں گے؟ Dosa Hub is open.", "Dosa Hub is open. آپ کیا چاہیں گے؟", []),
        ("Two of what?", "Two of what?", []),
        ("Hello! Tell me what you want.", "Hello! Tell me what you want.", []),
    ],
)
def test_the_first_question_moves_to_the_end(size, text, shown, dropped) -> None:
    speech = Speech()
    pieces = [speech.feed(text[i : i + size]) for i in range(0, len(text), size)]
    pieces.append(speech.finish(drop_questions=False, question_last=True))
    assert "".join(pieces) == speech.shown == shown
    assert speech.dropped == dropped


def test_an_arabic_question_mark_is_a_question_next_to_a_bill() -> None:
    assert spoken("Dosa it is. آرڈر کروں؟ ", 500, drop=True)[1] == "Dosa it is. "


def tool(name: str, args: dict, body: dict, call_id: str = "c1") -> list[dict]:
    function = {"name": name, "arguments": json.dumps(args)}
    return [
        {"role": "assistant", "tool_calls": [{"id": call_id, "function": function}]},
        {"role": "tool", "tool_call_id": call_id, "content": json.dumps(body)},
    ]


def search(args: dict, results: int = 0, hidden: tuple[str, ...] = ()) -> list[dict]:
    reasons = [{"reason": reason, "count": 1} for reason in hidden]
    return tool("search_restaurants", args, {"results": [{}] * results, "hidden_matches": reasons})


def typed(text: str) -> list[dict]:
    return [{"role": "user", "content": text}]


@pytest.mark.parametrize("args", [{"cuisine": "North Indian"}, {"query": "jain thali"}])
def test_missing_note_skips_a_search_the_user_did_not_type(args) -> None:
    turn = typed("get me a light jain lunch") + search(args)
    assert missing_note([], turn, billed("Quinoa Salad")) == ""


def test_missing_note_counts_only_what_the_user_typed_not_what_genie_said() -> None:
    history = [*typed("lunch"), {"role": "assistant", "content": "North Indian?"}]
    assert missing_note(history, search({"cuisine": "North Indian"}), PREVIEW) == ""


def test_missing_note_matches_plurals_the_user_typed() -> None:
    turn = typed("10 paneer biryanis") + search({"query": "paneer biryani"})
    note = missing_note([], turn, billed("Veg Dum Biryani"))
    assert note == 'No exact match for "paneer biryani".'


def test_missing_note_names_the_search_that_found_nothing() -> None:
    turn = (
        typed("a paneer dosa")
        + search({"query": "paneer dosa"})
        + search({"query": "dosa"}, results=2)
    )
    assert missing_note([], turn, PREVIEW) == 'No exact match for "paneer dosa".'


def test_missing_note_lists_every_failed_search_once() -> None:
    turn = typed("idli or something chinese") + search({"query": "idli"})
    turn += search({"cuisine": "Chinese"}) + search({"query": "Idli"})
    assert missing_note([], turn, PREVIEW) == 'No exact match for "Chinese", "Idli".'


def test_missing_note_remembers_a_failed_search_from_the_turn_before() -> None:
    history = typed("chicken biryani for two") + search({"query": "chicken biryani"})
    assert '"chicken biryani"' in missing_note(history, [], PREVIEW)


def test_missing_note_forgets_searches_from_before_the_last_bill() -> None:
    history = typed("chicken biryani") + search({"query": "chicken biryani"})
    history += tool("preview_order", {}, {"confirmation_id": "x"})
    assert missing_note(history, [], PREVIEW) == ""


def billed(*names: str) -> dict:
    return PREVIEW | {"lines": [{"name": n, "quantity": 1, "line_total": 1} for n in names]}


@pytest.mark.parametrize(
    ("query", "names"),
    [
        ("kadai paneer and jeera rice", ["Kadai Paneer (Regular)", "Jeera Rice (Large)"]),
        ("kadai paneer aur jeera rice", ["Jeera Rice", "Kadai Paneer"]),
        ("two masala dosas", ["Masala Dosa"]),
        ("and", ["Masala Dosa"]),
    ],
)
def test_missing_note_is_hidden_when_the_bill_has_every_word(query, names) -> None:
    assert missing_note([], typed(query) + search({"query": query}), billed(*names)) == ""


@pytest.mark.parametrize(
    ("query", "names"),
    [
        ("paneer biryani", ["Veg Dum Biryani"]),
        ("kadai paneer and jeera rice", ["Kadai Paneer"]),
    ],
)
def test_missing_note_is_shown_when_a_word_is_not_on_the_bill(query, names) -> None:
    note = missing_note([], typed(query) + search({"query": query}), billed(*names))
    assert note == f'No exact match for "{query}".'


def test_missing_note_ignores_what_was_found_later() -> None:
    retried = (
        typed("idli")
        + search({"query": "Idli", "max_price": 50})
        + search({"query": "idli"}, results=1)
    )
    assert missing_note([], retried, PREVIEW) == ""


def test_missing_note_ignores_failed_or_unnamed_searches() -> None:
    failed = typed("idli") + tool("search_restaurants", {"query": "idli"}, {"error": {"code": "X"}})
    assert missing_note([], failed + search({"max_price": 50}), PREVIEW) == ""


def found(query: str, *dishes: str, is_open: bool = True) -> list[dict]:
    top = [{"name": name} for name in dishes]
    body = {"results": [{"is_open": is_open, "top_dishes": top}], "hidden_matches": []}
    return tool("search_restaurants", {"query": query}, body)


@pytest.mark.parametrize(
    ("said", "query", "dish"),
    [
        ("10 veg thalis for the office", "veg thali", "Royal Veg Thali"),
        ("masala dosa chahiye", "masala dosa", "Masala Dosa"),
        ("masala dosa", "masala dosa", "Masala Dosa"),
        ("order 10 chicken biryanis", "chicken biryani", "Hyderabadi Chicken Biryani"),
        ("do masala dosa bhejo", "masala dosa", "Masala Dosa"),
        ("batata vada bhejo", "batata vada", "Batata Vada"),
    ],
)
def test_a_named_dish_that_the_search_found_is_ready_to_add(said, query, dish) -> None:
    assert named_dish_found(said, found(query, dish))


@pytest.mark.parametrize(
    ("said", "messages"),
    [
        ("is the masala dosa spicy?", found("masala dosa", "Masala Dosa")),
        ("anything is fine, you choose", found("masala dosa", "Masala Dosa")),
        ("order from Dosa Hub", found("dosa hub", "Masala Dosa")),
        ("masala dosa", found("masala dosa", "Masala Dosa", is_open=False)),
        ("masala dosa", search({"query": "masala dosa"})),
        ("paneer dosa", search({"query": "paneer dosa"}) + found("dosa", "Masala Dosa")),
        ("masala dosa", found("masala dosa", "Masala Dosa") + tool("add_to_cart", {}, {})),
        (
            "masala dosa",
            found("masala dosa", "Masala Dosa") + tool("add_to_cart", {}, {"error": {}}, "c2"),
        ),
        ("masala dosa", []),
    ],
)
def test_otherwise_genie_may_answer_without_a_bill(said, messages) -> None:
    assert not named_dish_found(said, messages)


@pytest.mark.parametrize(
    "said",
    [
        "show me masala dosa options",
        "list masala dosa places",
        "masala dosa dikhao",
        "masala dosa ke options batao",
        "compare masala dosa prices",
        "which masala dosa is best",
        "kaunsa masala dosa accha hai",
        "what masala dosa do you have",
        "masala dosa menu",
        "I don't want masala dosa today",
        "I don\u2019t want masala dosa",
        "masala dosa nahi chahiye",
    ],
)
def test_browsing_comparing_or_refusing_is_not_an_order(said) -> None:
    assert not named_dish_found(said, found("masala dosa", "Masala Dosa"))


def test_comparing_prices_is_not_an_order() -> None:
    dishes = found("paneer biryani", "Paneer Biryani")
    assert not named_dish_found("compare paneer biryani prices", dishes)
