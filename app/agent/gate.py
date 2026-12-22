import json
import re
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
AMOUNT = r"([, ]+(confirm(ed)? *)?(₹|rs\.? *|inr *)?(?P<amount>\d[\d,]{2,}))?[.! ]*$"
BARE = r"(yes|y|yeah|yep|yup|ok|okay|sure|go ahead|do it|haan|ha|haa|theek hai|kar do)"
PLACE = (
    r"(place it|place the order|place order|order it|order kar do|"
    r"confirm(ed)?( the order| order)?)"
)
EXPLICIT = re.compile(rf"^({BARE}[, ]+)?{PLACE}{AMOUNT}", re.IGNORECASE)
AFFIRMATIVE = re.compile(rf"^{BARE}{AMOUNT}", re.IGNORECASE)

Message = dict[str, Any]


def _match(text: str) -> tuple[str, re.Match[str]] | None:
    for kind, pattern in (("explicit", EXPLICIT), ("bare", AFFIRMATIVE)):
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


def _succeeded(message: Message) -> dict[str, Any] | None:
    try:
        body = json.loads(message["content"])
    except (TypeError, ValueError):
        return None
    if not isinstance(body, dict) or "error" in body:
        return None
    return body


def latest_preview(messages: list[Message]) -> dict[str, Any] | None:
    names: dict[str, str] = {}
    preview = None
    for message in messages:
        for tool_call in message.get("tool_calls") or []:
            names[tool_call["id"]] = tool_call["function"]["name"]
        if message.get("role") != "tool":
            continue
        body = _succeeded(message)
        name = names.get(message["tool_call_id"])
        if body is None:
            continue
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


def check_place(
    history: list[Message],
    turn: list[Message],
    user_message: str,
    confirm: bool,
    pending: str | None,
    args: dict[str, Any],
) -> str | None:
    last = _last_turn(history)
    shown = latest_preview(last)
    if shown is None or latest_preview(last + turn) != shown:
        return BLOCKED
    if args.get("confirmation_id") != shown.get("confirmation_id"):
        return BLOCKED
    if confirm:
        return None
    kind = confirmation_kind(user_message)
    if kind is None:
        return BLOCKED
    if kind == "bare" and pending != shown.get("confirmation_id"):
        return BLOCKED_BARE
    if shown.get("requires_amount_ack") and stated_amount(user_message) != shown.get("total"):
        return BLOCKED_AMOUNT
    return None
