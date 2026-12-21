from datetime import datetime

from app.core.guardrails import check_amount, check_cart, check_dish
from app.core.hours import IST
from tests.unit.dataset import dishes, profile, restaurant


def codes(violations) -> list[str]:
    return [v.code for v in violations]


def test_I1_allergen_message_names_dish_and_allergen() -> None:
    (v,) = check_dish(profile("veg", ["peanut"]), dishes()["D0156"], restaurant("R007"))
    assert v.code == "ALLERGEN_VIOLATION" and v.dish_id == "D0156"
    assert v.message == (
        'BLOCKED: "Peanut Chikki (Regular)" (D0156) contains peanut, which is in this '
        "user's allergen list."
    )


def test_I1_diet_violations() -> None:
    (v,) = check_dish(profile("veg"), dishes()["D0091"], restaurant("R004"))
    assert v.code == "DIET_VIOLATION" and "nonveg" in v.message and "veg." in v.message
    (v,) = check_dish(profile("jain"), dishes()["D0001"], restaurant("R001"))
    assert "not Jain-friendly" in v.message


def test_I8_closed_restaurant() -> None:
    (v,) = check_dish(profile(), dishes()["D0301"], restaurant("R013"))
    assert v.code == "RESTAURANT_CLOSED" and v.dish_id is None and "R013" in v.message


def test_A4_hours_checked_only_when_now_is_given() -> None:
    three_am = datetime(2026, 12, 22, 3, 0, tzinfo=IST)
    assert check_dish(profile(), dishes()["D0001"], restaurant("R001")) == []
    assert codes(check_dish(profile(), dishes()["D0001"], restaurant("R001"), three_am)) == [
        "RESTAURANT_CLOSED"
    ]


def test_I1_all_violations_reported_together_in_contract_order() -> None:
    p = profile("veg", ["peanut", "dairy"])
    cart = [dishes()["D0156"], dishes()["D0301"], dishes()["D0091"]]
    found = check_cart(p, cart, restaurant("R013"))
    assert codes(found)[0] == "RESTAURANT_CLOSED"
    assert codes(found) == sorted(
        codes(found), key=["RESTAURANT_CLOSED", "DIET_VIOLATION", "ALLERGEN_VIOLATION"].index
    )
    assert "DIET_VIOLATION" in codes(found) and "ALLERGEN_VIOLATION" in codes(found)
    assert check_cart(profile(), [dishes()["D0001"]], restaurant("R001")) == []


def test_I3_amount_ack() -> None:
    assert check_amount(2000, None) == []
    assert codes(check_amount(2280, None)) == ["AMOUNT_ACK_REQUIRED"]
    assert codes(check_amount(2280, 2279)) == ["AMOUNT_ACK_MISMATCH"]
    assert check_amount(2280, 2280) == []
    assert check_amount(500, 1) == []
