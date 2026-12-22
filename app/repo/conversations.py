from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb


async def create(conn: AsyncConnection, user_id: UUID, now: datetime) -> UUID:
    cur = await conn.execute(
        "INSERT INTO conversations (user_id, created_at) VALUES (%s, %s) RETURNING id",
        (user_id, now),
    )
    row = await cur.fetchone()
    return row["id"]


async def owned(conn: AsyncConnection, conversation_id: UUID, user_id: UUID) -> bool:
    cur = await conn.execute(
        "SELECT 1 FROM conversations WHERE id = %s AND user_id = %s", (conversation_id, user_id)
    )
    return await cur.fetchone() is not None


async def take_pending(conn: AsyncConnection, conversation_id: UUID) -> str | None:
    cur = await conn.execute(
        "SELECT pending_confirmation FROM conversations WHERE id = %s FOR UPDATE",
        (conversation_id,),
    )
    row = await cur.fetchone()
    await conn.execute(
        "UPDATE conversations SET pending_confirmation = NULL WHERE id = %s", (conversation_id,)
    )
    return str(row["pending_confirmation"]) if row and row["pending_confirmation"] else None


async def set_pending(
    conn: AsyncConnection, conversation_id: UUID, confirmation_id: str | None
) -> None:
    await conn.execute(
        "UPDATE conversations SET pending_confirmation = %s WHERE id = %s",
        (UUID(confirmation_id) if confirmation_id else None, conversation_id),
    )


async def unbind_questions(conn: AsyncConnection, user_id: UUID) -> None:
    await conn.execute(
        "UPDATE conversations SET pending_confirmation = NULL"
        " WHERE user_id = %s AND pending_confirmation IS NOT NULL",
        (user_id,),
    )


async def recent_messages(
    conn: AsyncConnection, conversation_id: UUID, limit: int
) -> list[dict[str, Any]]:
    cur = await conn.execute(
        "SELECT content FROM (SELECT id, content FROM messages WHERE conversation_id = %s"
        " ORDER BY id DESC LIMIT %s) recent ORDER BY id",
        (conversation_id, limit),
    )
    return [row["content"] for row in await cur.fetchall()]


async def insert_messages(
    conn: AsyncConnection, conversation_id: UUID, messages: list[dict[str, Any]], now: datetime
) -> None:
    async with conn.cursor() as cur:
        await cur.executemany(
            "INSERT INTO messages (conversation_id, role, content, created_at)"
            " VALUES (%s, %s, %s, %s)",
            [(conversation_id, m["role"], Jsonb(m), now) for m in messages],
        )
