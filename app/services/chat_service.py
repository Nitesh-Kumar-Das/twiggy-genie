from typing import Any
from uuid import UUID

from app import clock, db
from app.errors import DomainError
from app.models import ChatMessage, Profile
from app.repo import conversations

HISTORY_MESSAGES = 40


def _from_user_turn(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for index, message in enumerate(messages):
        if message["role"] == "user":
            return messages[index:]
    return []


async def _check_owner(conn: Any, user: Profile, conversation_id: UUID) -> None:
    if not await conversations.owned(conn, conversation_id, user.id):
        raise DomainError("CONVERSATION_NOT_FOUND", "No chat with that id for this user.")


async def open_conversation(
    user: Profile, conversation_id: UUID | None
) -> tuple[UUID, list[dict[str, Any]], str | None]:
    async with db.connection() as conn:
        if conversation_id is None:
            return await conversations.create(conn, user.id, clock.now()), [], None
        await _check_owner(conn, user, conversation_id)
        recent = await conversations.recent_messages(conn, conversation_id, HISTORY_MESSAGES)
        pending = await conversations.take_pending(conn, conversation_id)
    return conversation_id, _from_user_turn(recent), pending


async def save_turn(
    conversation_id: UUID, messages: list[dict[str, Any]], asked: str | None
) -> None:
    async with db.connection() as conn:
        await conversations.insert_messages(conn, conversation_id, messages, clock.now())
        await conversations.set_pending(conn, conversation_id, asked)


async def history(user: Profile, conversation_id: UUID) -> list[ChatMessage]:
    async with db.connection() as conn:
        await _check_owner(conn, user, conversation_id)
        recent = await conversations.recent_messages(conn, conversation_id, 200)
    return [
        ChatMessage(role=m["role"], content=m["content"])
        for m in recent
        if m["role"] in ("user", "assistant") and m.get("content")
    ]
