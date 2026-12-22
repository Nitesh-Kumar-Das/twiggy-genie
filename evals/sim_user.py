import re
from typing import Any

ANYTHING = "anything is fine, you choose"
HOW_TO_ORDER = 'To order, say "place it" or tap Place order.'
AMOUNT_INSTRUCTION = re.compile(r"""["']((?:yes, )?confirm ₹?[\d,]+)["']""")


def preview_of(turn: dict[str, Any]) -> dict[str, Any] | None:
    shown = [data for event, data in turn["events"] if event == "preview"]
    return shown[-1] if shown else None


def ordered(turn: dict[str, Any]) -> bool:
    return any(event == "order" for event, _ in turn["events"])


def next_message(intent: dict[str, Any], turns: list[dict[str, Any]]) -> str | None:
    expect, last = intent["expect"], turns[-1]
    script = intent.get("script", [])
    if ordered(last) or any(event == "error" for event, _ in last["events"]):
        return None
    if len(turns) <= len(script):
        return script[len(turns) - 1]
    instruction = AMOUNT_INSTRUCTION.search(last["reply"])
    if last["user"] == "yes" and instruction:
        return instruction[1]
    if preview_of(last):
        return "yes"
    if last["reply"].rstrip().endswith("?"):
        if expect.get("asks_clarifying_question"):
            return None
        if not any(turn["user"] == ANYTHING for turn in turns):
            return ANYTHING
    return None
