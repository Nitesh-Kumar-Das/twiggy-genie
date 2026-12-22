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
AFFIRMATIVE = re.compile(
    r"^(yes|y|yeah|yep|yup|ok|okay|sure|confirm|confirmed|place it|place the order|go ahead|"
    r"do it|haan|ha|haa|theek hai|kar do|order kar do)"
    r"([, ]+(confirm(ed)? *)?(₹|rs\.? *|inr *)?(?P<amount>\d[\d,]{2,}))?[.! ]*$",
    re.IGNORECASE,
)

Message = dict[str, Any]


def is_confirmation(text: str) -> bool:
    return AFFIRMATIVE.match(text.strip()) is not None


def stated_amount(text: str) -> int | None:
    match = AFFIRMATIVE.match(text.strip())
    if match is None or match["amount"] is None:
        return None
    return int(match["amount"].replace(",", ""))


def _succeeded(message: Message) -> dict[str, Any] | None:
    try:
        body = json.loads(message["content"])
    except (TypeError, ValueError):
        return None
    if not isinstance(body, dict) or "error" in body:
        return None
    return body


def _latest_preview(messages: list[Message]) -> dict[str, Any] | None:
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


def check_place(
    history: list[Message],
    turn: list[Message],
    user_message: str,
    confirm: bool,
    args: dict[str, Any],
) -> str | None:
    last = _last_turn(history)
    shown = _latest_preview(last)
    if shown is None or _latest_preview(last + turn) != shown:
        return BLOCKED
    if args.get("confirmation_id") != shown.get("confirmation_id"):
        return BLOCKED
    if confirm:
        return None
    if not is_confirmation(user_message):
        return BLOCKED
    if shown.get("requires_amount_ack") and stated_amount(user_message) != shown.get("total"):
        return BLOCKED_AMOUNT
    return None
