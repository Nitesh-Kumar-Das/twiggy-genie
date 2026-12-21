import pytest

from app.errors import HINTS, STATUS, DomainError

CONTRACT_HINTS = {
    "CONFIRMATION_INVALID": "Call preview_order to get a new confirmation id, show it to the "
    "user, and wait for their yes.",
    "CONFIRMATION_EXPIRED": "Previews expire after 5 minutes. Call preview_order again and "
    "re-confirm with the user.",
    "CONFIRMATION_USED": "This order was already placed. Use track_order.",
    "CART_CHANGED": "The cart changed after the preview. Call preview_order again and re-confirm "
    "with the user.",
    "AMOUNT_ACK_REQUIRED": "Total ₹{total} is above ₹2000. Tell the user the exact total, get "
    "explicit confirmation, then call place_order with acknowledge_total={total}.",
    "AMOUNT_ACK_MISMATCH": "acknowledge_total must equal ₹{total} exactly.",
    "RESTAURANT_CLOSED": "This restaurant is closed. Search for open restaurants.",
    "CART_RESTAURANT_MISMATCH": "The cart has items from {name}. Ask the user whether to replace "
    "the cart; if yes, call add_to_cart with replace_cart=true.",
    "CANNOT_LOOSEN": "Dietary restrictions can only be relaxed by the user in the Twiggy profile "
    "page.",
}


@pytest.mark.parametrize(("code", "hint"), sorted(CONTRACT_HINTS.items()))
def test_hint_matches_contract(code: str, hint: str) -> None:
    assert HINTS[code] == hint


def test_every_code_has_a_status_and_a_hint() -> None:
    assert STATUS.keys() == HINTS.keys()
    assert all(HINTS.values())


def test_body_matches_the_contract_shape() -> None:
    err = DomainError("CART_CHANGED", "BLOCKED: the cart changed after the preview.")
    assert err.status == 409
    assert err.body() == {
        "error": {
            "code": "CART_CHANGED",
            "message": "BLOCKED: the cart changed after the preview.",
            "hint": HINTS["CART_CHANGED"],
        }
    }


def test_caller_formats_templated_hints() -> None:
    hint = HINTS["AMOUNT_ACK_MISMATCH"].format(total=2280)
    assert DomainError("AMOUNT_ACK_MISMATCH", "BLOCKED", hint).hint == (
        "acknowledge_total must equal ₹2280 exactly."
    )


def test_unknown_code_fails_loudly() -> None:
    with pytest.raises(KeyError):
        DomainError("NOT_A_CODE", "x")
