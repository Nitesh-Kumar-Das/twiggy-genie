from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb


async def insert(
    conn: AsyncConnection,
    user_id: UUID,
    cart_hash: str,
    total: int,
    address: dict[str, Any],
    created_at: datetime,
    expires_at: datetime,
) -> UUID:
    cur = await conn.execute(
        "INSERT INTO confirmations (user_id, cart_hash, total, address_snapshot, created_at,"
        " expires_at) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
        (user_id, cart_hash, total, Jsonb(address), created_at, expires_at),
    )
    return (await cur.fetchone())["id"]


async def lock(conn: AsyncConnection, confirmation_id: UUID) -> dict[str, Any] | None:
    cur = await conn.execute(
        "SELECT id, user_id, cart_hash, total, address_snapshot, expires_at, used_at"
        " FROM confirmations WHERE id = %s FOR UPDATE",
        (confirmation_id,),
    )
    return await cur.fetchone()


async def mark_used(conn: AsyncConnection, confirmation_id: UUID, now: datetime) -> None:
    await conn.execute(
        "UPDATE confirmations SET used_at = %s WHERE id = %s", (now, confirmation_id)
    )
