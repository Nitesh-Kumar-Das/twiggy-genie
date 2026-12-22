import json
from typing import Any

Event = tuple[str, dict[str, Any]]

CART_TOOLS = {"add_to_cart", "update_cart_item", "clear_cart", "view_cart"}
SUMMARY_CHARS = 200


def tool_call(call_id: str, name: str, args: dict[str, Any]) -> Event:
    return "tool_call", {"id": call_id, "name": name, "args": args}


def tool_results(call_id: str, name: str, ok: bool, text: str, latency_ms: int) -> list[Event]:
    result = {
        "id": call_id,
        "name": name,
        "ok": ok,
        "summary": text[:SUMMARY_CHARS],
        "latency_ms": latency_ms,
    }
    events: list[Event] = [("tool_result", result)]
    if not ok:
        return events
    body = json.loads(text)
    if name in CART_TOOLS:
        events.append(("cart", body))
    elif name == "preview_order":
        events.append(("preview", body))
    elif name == "place_order":
        keys = ("order_id", "status", "total", "eta_minutes")
        events.append(("order", {key: body[key] for key in keys}))
    return events
