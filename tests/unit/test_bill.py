import pytest

from app.agent.bill import OVER_BUDGET, Speech, bill_text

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
    assert text.endswith('reply "yes, confirm 2058" or tap Place order.')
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
