import logging
from collections.abc import AsyncIterable
from typing import Annotated, Any
from uuid import UUID

import httpx2
from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.agent import mcp_client
from app.agent.llm import LLM
from app.agent.loop import ChatModel, Turn, complete_steps, run_turn
from app.api.deps import CurrentUser, Token
from app.api.ratelimit import chat_limit
from app.models import ChatIn, ChatMessage
from app.services import chat_service, order_service

router = APIRouter(prefix="/api/chat")
log = logging.getLogger(__name__)
TURN_FAILED = "Something went wrong. Check your cart and orders before you try again."

CONFIRM_TEXT = "Yes, place this order."


def get_llm() -> ChatModel:
    return LLM()


def mcp_transport() -> httpx2.AsyncBaseTransport | None:
    return None


def limit_per_user(user: CurrentUser) -> None:
    chat_limit.hit(str(user.id))


Opened = tuple[UUID, list[dict[str, Any]], str | None]


async def opened(data: ChatIn, user: CurrentUser) -> Opened:
    return await chat_service.open_conversation(user, data.conversation_id)


@router.post("", response_class=EventSourceResponse, dependencies=[Depends(limit_per_user)])
async def chat(
    data: ChatIn,
    user: CurrentUser,
    token: Token,
    conversation: Annotated[Opened, Depends(opened)],
    llm: Annotated[ChatModel, Depends(get_llm)],
    transport: Annotated[httpx2.AsyncBaseTransport | None, Depends(mcp_transport)],
) -> AsyncIterable[ServerSentEvent]:
    conversation_id, history, pending = conversation
    yield ServerSentEvent(event="conversation", data={"conversation_id": str(conversation_id)})
    messages: list[dict[str, Any]] = []
    ended = False
    try:
        usual = await order_service.usual(user)
        message = data.message.strip() or CONFIRM_TEXT
        usual_json = usual.model_dump_json() if usual else "none"
        turn = Turn(history, message, data.confirm, usual_json, pending)
        async with mcp_client.connect(token, transport) as mcp:
            async for name, payload in run_turn(llm, mcp, turn, messages):
                if name in ("done", "error"):
                    await chat_service.save_turn(conversation_id, messages, turn.asked)
                    ended = True
                yield ServerSentEvent(event=name, data=payload)
    except Exception:
        log.exception("chat turn failed in conversation %s", conversation_id)
        if not ended:
            await _save_failed_turn(conversation_id, messages)
            yield ServerSentEvent(event="error", data={"message": TURN_FAILED})


async def _save_failed_turn(conversation_id: UUID, messages: list[dict[str, Any]]) -> None:
    if not messages:
        return
    saved = [*complete_steps(messages), {"role": "assistant", "content": TURN_FAILED}]
    try:
        await chat_service.save_turn(conversation_id, saved, None)
    except Exception:
        log.exception("could not save the failed turn in conversation %s", conversation_id)


@router.get("/{conversation_id}")
async def history(conversation_id: UUID, user: CurrentUser) -> list[ChatMessage]:
    return await chat_service.history(user, conversation_id)
