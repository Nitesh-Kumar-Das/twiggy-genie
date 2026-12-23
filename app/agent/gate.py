import json
import re
from collections.abc import Iterator
from typing import Any

CART_MUTATIONS = {"add_to_cart", "update_cart_item", "clear_cart"}
BLOCKED = (
    "GATE: place_order is only allowed after the user explicitly confirms the latest preview. "
    "Ask the user to confirm."
)
BLOCKED_AMOUNT = (
    "GATE: this total is above ₹2,000. Ask the user to confirm the exact total, "
    "for example 'yes, confirm ₹<total>'."
)
BLOCKED_BARE = (
    "GATE: no order was placed. The user's yes answers your last question, not the bill, "
    "because the app did not ask them to confirm it. Act on the yes as the answer to that "
    "question, and preview again if the cart changes. If your question was whether to place "
    "the order, say it is not placed yet; the app shows the user how to place it. "
    "Do not call place_order again this turn."
)
BLOCKED_CLEAR = (
    "GATE: nothing was removed. The cart has {names}, and the user didn't say to remove "
    "everything. Ask which one to remove, and end with that question. If they named one dish, "
    "use update_cart_item with quantity 0 for it. To switch restaurants, use add_to_cart with "
    "replace_cart=true instead. If they do want an empty cart, ask them to say "
    '"clear my cart".'
)
NUMBER = r"(₹|rs\.? *|inr *)?(?P<amount>\d[\d,]{2,})"
AMOUNT = rf"([, ]+(confirm(ed)? *)?{NUMBER})?[.! ]*$"
YES = (
    r"(yes|y|yeah|yep|yup|ok|okay|sure|go ahead|do it|haan|ha|haa|theek hai|kar do|"
    r"हाँ|हां)"
)
POLITE = r"(please|pls|plz|ji|जी)"
BARE = rf"(({POLITE}[, ]+)?{YES}([, ]+({YES}|{POLITE}))*)"
PLACE = (
    r"(place it|place the order|place this order|place order|order it|order kar do|"
    r"confirm(ed)?( the order| order)?)"
)
EXPLICIT = re.compile(rf"^({BARE}[, ]+)?{PLACE}([, ]+{POLITE})?{AMOUNT}", re.IGNORECASE)
AFFIRMATIVE = re.compile(rf"^{BARE}{AMOUNT}", re.IGNORECASE)
AMOUNT_ONLY = re.compile(rf"^{NUMBER}[.! ]*$", re.IGNORECASE)
ALL = (
    r"(everything|it all|all( of)?( it| them)|all( the)? (items|dishes)|all$|sab( kuch)?|sabhi|"
    r"the (whole|entire) (cart|order))"
)
REMOVE = r"(remove|delete|drop|discard|cancel|hatao?|nikaa?lo?)"
EMPTY = r"(clear|empty|reset|khaa?li|saaf)"
CART = r"(cart|basket)"
EVERYTHING = re.compile(
    rf"\b{EMPTY}\b( (the|my|whole|entire|poora|pura))* ({CART}|{ALL})\b|"
    rf"\b({CART}|sab( kuch)?)( ko)? {EMPTY}\b|"
    rf"\b{REMOVE} {ALL}(?! \w*(dish|item))|"
    rf"\b(sab( kuch)?|sabhi( items| dishes)?)( ko)? {REMOVE}\b|"
    rf"\bstart (over|again|afresh|fresh)\b|^{ALL}( please)?$|"
    r"सब( कुछ)? (हटा|निकाल)|कार्ट( को)? (खाली|साफ)",
    re.IGNORECASE,
)
BOTH = re.compile(
    rf"^(both|dono)( of them)?$|\b{REMOVE} both( of them)?$|\bdono( ko)? {REMOVE}\b",
    re.IGNORECASE,
)
NOT_EVERYTHING = re.compile(
    r"\b(except|but|not|don'?t|keep|only|leave|chhod\w*|siwa\w*|alawa|mat|nahi|nahin)\b",
    re.IGNORECASE,
)
KINDS = (("explicit", EXPLICIT), ("bare", AFFIRMATIVE), ("amount", AMOUNT_ONLY))

Message = dict[str, Any]


def _match(text: str) -> tuple[str, re.Match[str]] | None:
    for kind, pattern in KINDS:
        match = pattern.match(text.strip())
        if match:
            return kind, match
    return None


def confirmation_kind(text: str) -> str | None:
    found = _match(text)
    return found[0] if found else None


def stated_amount(text: str) -> int | None:
    found = _match(text)
    if found is None or found[1]["amount"] is None:
        return None
    return int(found[1]["amount"].replace(",", ""))


def means_everything(text: str, dishes: int) -> bool:
    said = " ".join(re.sub(r"[.,!?]", " ", text).split())
    if NOT_EVERYTHING.search(said):
        return False
    return bool(EVERYTHING.search(said) or (dishes == 2 and BOTH.search(said)))


def _succeeded(message: Message) -> dict[str, Any] | None:
    try:
        body = json.loads(message["content"])
    except (TypeError, ValueError):
        return None
    if not isinstance(body, dict) or "error" in body:
        return None
    return body


def tool_results(
    messages: list[Message],
) -> Iterator[tuple[str, dict[str, Any], dict[str, Any]]]:
    calls: dict[str, dict[str, Any]] = {}
    for message in messages:
        for tool_call in message.get("tool_calls") or []:
            calls[tool_call["id"]] = tool_call["function"]
        if message.get("role") != "tool":
            continue
        body = _succeeded(message)
        call = calls.get(message["tool_call_id"])
        if body is not None and call is not None:
            yield call["name"], json.loads(call["arguments"] or "{}"), body


def latest_preview(messages: list[Message]) -> dict[str, Any] | None:
    preview = None
    for name, _, body in tool_results(messages):
        if name == "preview_order":
            preview = body
        elif name in CART_MUTATIONS:
            preview = None
    return preview


def _last_turn(history: list[Message]) -> list[Message]:
    starts = [index for index, message in enumerate(history) if message.get("role") == "user"]
    return history[starts[-1] :] if starts else []


def standing_preview(history: list[Message], turn: list[Message]) -> dict[str, Any] | None:
    return latest_preview(_last_turn(history) + turn)


def _shown_bill(
    history: list[Message], pending: str | None
) -> tuple[list[Message], dict[str, Any] | None]:
    last = _last_turn(history)
    shown = latest_preview(last)
    if shown is None and pending:
        earlier = latest_preview(history)
        high = earlier is not None and earlier.get("requires_amount_ack")
        if high and earlier.get("confirmation_id") == pending:
            return history, earlier
    return last, shown


def amount_due(
    history: list[Message], user_message: str, pending: str | None
) -> dict[str, Any] | None:
    _, shown = _shown_bill(history, pending)
    if shown is None or not shown.get("requires_amount_ack"):
        return None
    if pending != shown.get("confirmation_id") or confirmation_kind(user_message) is None:
        return None
    return None if stated_amount(user_message) == shown.get("total") else shown


def check_place(
    history: list[Message],
    turn: list[Message],
    user_message: str,
    confirm: bool,
    pending: str | None,
    args: dict[str, Any],
) -> str | None:
    since_bill, shown = _shown_bill(history, pending)
    if shown is None or latest_preview(since_bill + turn) != shown:
        return BLOCKED
    if args.get("confirmation_id") != shown.get("confirmation_id"):
        return BLOCKED
    if confirm:
        return None
    kind = confirmation_kind(user_message)
    high, amount = shown.get("requires_amount_ack"), stated_amount(user_message)
    if kind is None or (kind == "amount" and not high):
        return BLOCKED
    if kind != "explicit" and pending != shown.get("confirmation_id"):
        return BLOCKED_BARE
    if high and amount != shown.get("total"):
        return BLOCKED_AMOUNT
    return BLOCKED if amount not in (None, shown.get("total")) else None
