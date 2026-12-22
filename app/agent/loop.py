import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

from openai import APIError, BadRequestError, RateLimitError

from app import clock
from app.agent import events, gate
from app.agent.events import Event
from app.agent.gate import Message
from app.agent.llm import Reply, cost_usd
from app.agent.prompt import NOTHING_TO_REFER_TO, SYSTEM_PROMPT, context_block
from app.config import settings

log = logging.getLogger(__name__)

OUT_OF_STEPS = "Sorry, I couldn't finish that. Could you say it again more simply?"
EMPTY_REPLY = "Sorry, I didn't get that. Could you rephrase?"
UNAVAILABLE = "The assistant is unavailable right now. Try again in a minute."
OVER_LIMIT = "Genie has reached its request limit for now. Your cart is saved. Try again later."
BROKEN_CHAT = "This chat hit an error I can't recover from. Please start a new chat."
ASK = "Place this order for ₹{total}?"
ASK_ABOVE_LIMIT = (
    'Place this order for ₹{total}? It is above ₹2,000, so reply "yes, confirm {total}" '
    "or tap Place order."
)
HOW_TO_ORDER = 'To order, say "place it" or tap Place order.'


class ChatModel(Protocol):
    def stream(
        self, messages: list[Message], tools: list[dict[str, Any]], reply: Reply
    ) -> AsyncIterator[str]: ...


class ToolRunner(Protocol):
    async def openai_tools(self) -> list[dict[str, Any]]: ...

    async def call(self, name: str, args: dict[str, Any]) -> tuple[bool, str]: ...


@dataclass
class Turn:
    history: list[Message]
    user_message: str
    confirm: bool
    usual: str
    pending: str | None
    asked: str | None = None
    bare_blocked: bool = False


def _failure_text(err: APIError) -> str:
    if isinstance(err, BadRequestError):
        return BROKEN_CHAT
    return OVER_LIMIT if isinstance(err, RateLimitError) else UNAVAILABLE


def _tool_message(call_id: str, text: str) -> Message:
    return {"role": "tool", "tool_call_id": call_id, "content": text}


def _error_text(code: str, message: str) -> str:
    return json.dumps({"error": {"code": code, "message": message}})


async def _context(mcp: ToolRunner, turn: Turn) -> Message:
    profile_ok, profile = await mcp.call("get_profile", {})
    cart_ok, cart = await mcp.call("view_cart", {})
    if not (profile_ok and cart_ok):
        log.warning("context tools failed: profile=%s cart=%s", profile[:200], cart[:200])
    content = context_block(profile, cart, turn.usual, clock.now())
    no_tools_yet = not any(message.get("tool_calls") for message in turn.history)
    if no_tools_yet and turn.usual == "none" and cart_ok and not json.loads(cart)["lines"]:
        content += f"\n\n{NOTHING_TO_REFER_TO}"
    return {"role": "system", "content": content}


async def _run_tool(
    mcp: ToolRunner, turn: Turn, messages: list[Message], call: dict[str, Any]
) -> AsyncIterator[Event]:
    call_id, name = call["id"], call["function"]["name"]
    try:
        args = json.loads(call["function"]["arguments"] or "{}")
    except ValueError:
        args = None
    started = time.monotonic()
    blocked = None
    if not isinstance(args, dict):
        log.warning("bad tool arguments for %s: %s", name, call["function"]["arguments"][:200])
        ok, text = False, _error_text("BAD_ARGUMENTS", "Tool arguments must be a JSON object.")
    elif name == "place_order":
        blocked = gate.check_place(
            turn.history, messages, turn.user_message, turn.confirm, turn.pending, args
        )
        turn.bare_blocked = turn.bare_blocked or blocked == gate.BLOCKED_BARE
    if blocked:
        ok, text = False, _error_text("GATE", blocked)
    elif isinstance(args, dict):
        ok, text = await mcp.call(name, args)
    yield events.tool_call(call_id, name, args if isinstance(args, dict) else {})
    for event in events.tool_results(call_id, name, ok, text, _ms(started)):
        yield event
    messages.append(_tool_message(call_id, text))


def complete_steps(messages: list[Message]) -> list[Message]:
    for index in range(len(messages) - 1, -1, -1):
        calls = messages[index].get("tool_calls")
        if calls:
            finished = len(messages) - index - 1 >= len(calls)
            return messages if finished else messages[:index]
    return messages


def _needs_preview(batch: list[Event]) -> bool:
    needed = has_lines = False
    for name, data in batch:
        if name == "cart":
            has_lines = bool(data.get("lines"))
        elif name == "tool_result" and data["name"] == "preview_order":
            needed = False
        elif name == "tool_result" and data["ok"] and data["name"] in gate.CART_MUTATIONS:
            needed = True
    return needed and has_lines


def _preview_call() -> dict[str, Any]:
    return {
        "id": f"call_{uuid.uuid4().hex[:16]}",
        "type": "function",
        "function": {"name": "preview_order", "arguments": "{}"},
    }


def _ms(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


async def _run_batch(
    mcp: ToolRunner, turn: Turn, messages: list[Message], reply: Reply
) -> AsyncIterator[Event]:
    batch: list[Event] = []
    for call in reply.tool_calls:
        async for event in _run_tool(mcp, turn, messages, call):
            batch.append(event)
            yield event
    if _needs_preview(batch):
        log.info("cart changed without a preview: the runtime calls preview_order")
        call = _preview_call()
        reply.tool_calls.append(call)
        async for event in _run_tool(mcp, turn, messages, call):
            yield event


def _ask_to_place(turn: Turn, messages: list[Message]) -> Event | None:
    preview = gate.latest_preview(messages)
    said = messages[-1].get("content") or ""
    if preview is None:
        if not (turn.bare_blocked and gate.standing_preview(turn.history, messages)):
            return None
        text = HOW_TO_ORDER
    elif "?" in said:
        text = HOW_TO_ORDER
    else:
        template = ASK_ABOVE_LIMIT if preview.get("requires_amount_ack") else ASK
        text, turn.asked = template.format(total=preview["total"]), preview["confirmation_id"]
    messages[-1]["content"] = f"{said}\n\n{text}"
    return "token", {"text": f"\n\n{text}"}


def _done(
    started: float, prompt: int, completion: int, tool_calls: int, answered: bool, model: str
) -> Event:
    usage = {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cost_usd": cost_usd(prompt, completion),
    }
    return (
        "done",
        {
            "usage": usage,
            "latency_ms": _ms(started),
            "tool_calls": tool_calls,
            "model": model,
            "out_of_steps": not answered,
        },
    )


async def run_turn(
    llm: ChatModel, mcp: ToolRunner, turn: Turn, messages: list[Message]
) -> AsyncIterator[Event]:
    started = time.monotonic()
    system = [{"role": "system", "content": SYSTEM_PROMPT}, await _context(mcp, turn)]
    tools = await mcp.openai_tools()
    messages.append({"role": "user", "content": turn.user_message})
    prompt_tokens = completion_tokens = tool_calls = 0
    answered = False
    models: list[str] = []
    for _ in range(settings.agent_max_steps):
        reply = Reply()
        try:
            async for text in llm.stream(system + turn.history + messages, tools, reply):
                yield "token", {"text": text}
        except APIError as err:
            log.error("LLM call failed: %s %s", type(err).__name__, err)
            message = _failure_text(err)
            messages.append({"role": "assistant", "content": message})
            yield "error", {"message": message}
            return
        prompt_tokens += reply.prompt_tokens
        completion_tokens += reply.completion_tokens
        if reply.model and reply.model not in models:
            models.append(reply.model)
        if not reply.tool_calls and not reply.text.strip():
            log.warning("empty LLM reply, finish_reason=%s", reply.finish_reason)
            reply.text = EMPTY_REPLY
            yield "token", {"text": EMPTY_REPLY}
        assistant: Message = {"role": "assistant", "content": reply.text or None}
        if reply.tool_calls:
            assistant["tool_calls"] = reply.tool_calls
        messages.append(assistant)
        if not reply.tool_calls:
            answered = True
            break
        async for event in _run_batch(mcp, turn, messages, reply):
            yield event
        tool_calls += len(reply.tool_calls)
    if not answered:
        log.warning("turn hit AGENT_MAX_STEPS=%s", settings.agent_max_steps)
        messages.append({"role": "assistant", "content": OUT_OF_STEPS})
        yield "token", {"text": OUT_OF_STEPS}
    ask = _ask_to_place(turn, messages) if answered else None
    if ask:
        yield ask
    model = "+".join(models) or settings.llm_model
    log.info("turn answered by %s", model)
    yield _done(started, prompt_tokens, completion_tokens, tool_calls, answered, model)
