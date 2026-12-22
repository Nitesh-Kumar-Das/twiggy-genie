import json
import re
from typing import Any

CART_MUTATIONS = {"add_to_cart", "update_cart_item", "clear_cart"}
BLOCKED = (
    "GATE: place_order is only allowed after the user explicitly confirms the latest preview. "
    "Ask the user to confirm."
)
AFFIRMATIVE = re.compile(
    r"^(yes|y|yeah|yep|yup|ok|okay|sure|confirm|confirmed|place it|place the order|go ahead|"
    r"do it|haan|ha|haa|theek hai|kar do|order kar do)"
    r"([, ]+(confirm(ed)? *)?(₹|rs\.? *|inr *)?\d[\d,]{2,})?[.! ]*$",
    re.IGNORECASE,
)

Message = dict[str, Any]


def is_confirmation(text: str) -> bool:
    return AFFIRMATIVE.match(text.strip()) is not None


def _tool_names(messages: list[Message]) -> dict[str, str]:
    names = {}
    for message in messages:
        for tool_call in message.get("tool_calls") or []:
            names[tool_call["id"]] = tool_call["function"]["name"]
    return names


def _succeeded(message: Message) -> dict[str, Any] | None:
    try:
        body = json.loads(message["content"])
    except (TypeError, ValueError):
        return None
    if not isinstance(body, dict) or "error" in body:
        return None
    return body


def _latest_preview(messages: list[Message], names: dict[str, str]) -> str | None:
    preview = None
    for message in messages:
        if message.get("role") != "tool":
            continue
        name = names.get(message["tool_call_id"])
        body = _succeeded(message)
        if body is None:
            continue
        if name == "preview_order":
            preview = body.get("confirmation_id")
        elif name in CART_MUTATIONS:
            preview = None
    return preview


def allows_place(
    history: list[Message],
    turn: list[Message],
    user_message: str,
    confirm: bool,
    args: dict[str, Any],
) -> bool:
    if not (confirm or is_confirmation(user_message)):
        return False
    names = _tool_names(history + turn)
    shown = _latest_preview(history, names)
    if shown is None or _latest_preview(history + turn, names) != shown:
        return False
    return args.get("confirmation_id") == shown
