from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection


async def insert_token(
    conn: AsyncConnection,
    token_hash: str,
    user_id: UUID,
    created_at: datetime,
    expires_at: datetime,
) -> None:
    await conn.execute(
        "INSERT INTO api_tokens (token_hash, user_id, created_at, expires_at)"
        " VALUES (%s, %s, %s, %s)",
        (token_hash, user_id, created_at, expires_at),
    )


async def user_for_token(
    conn: AsyncConnection, token_hash: str, now: datetime
) -> dict[str, Any] | None:
    cur = await conn.execute(
        "SELECT u.id, u.email, u.name, u.city, u.address_text, u.lat, u.lng, u.diet, u.allergens,"
        " u.default_budget, u.is_eval FROM api_tokens t JOIN users u ON u.id = t.user_id"
        " WHERE t.token_hash = %s AND t.revoked_at IS NULL AND t.expires_at > %s",
        (token_hash, now),
    )
    return await cur.fetchone()


async def revoke(conn: AsyncConnection, token_hash: str, now: datetime) -> None:
    await conn.execute(
        "UPDATE api_tokens SET revoked_at = %s WHERE token_hash = %s AND revoked_at IS NULL",
        (now, token_hash),
    )
